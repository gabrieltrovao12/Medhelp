#!/usr/bin/env python3
"""
transcribe_worker.py — Worker Cloud (GitHub Actions) de Transcrição de Aulas Médicas (Fase 2 — Item 43).

Port evolutivo do `scripts/colab/Transcribe.ipynb` para execução serverless sem GPU local:
  - Convenção híbrida de entrada por turma (`Entrada - UNDB` / `Entrada - CEUMA` — Decisão D6):
      * Aula simples: arquivo de áudio solto na raiz (ex.: `TFC Clínico - Asma.m4a`)
      * Aula composta: subpasta nomeada (ex.: `LHM - Drogas de Abuso/`) com 1+ áudios e/ou PDFs de slides
  - Janela de estabilização `>= 5 min` (`300s`) sobre arquivo solto ou sobre subpasta + todos os filhos
  - Extração de slides via `pypdf` + **Gemini Flash Vision** (apenas páginas `< 50` chars, em PDFs unitários)
  - Priming lexical automático (`~35 termos médicos`) via **Gemini Flash** (título + amostra de slides)
  - Conversão `.mp3` mono `16 kHz` `64 kbps` e fatiamento `ffmpeg` (`<= 20 min`, overlap `5s`)
  - Transcrição via **Groq (`whisper-large-v3-turbo`, `temperature=0.0`)** com fallback automático
    para **Gemini Audio** em caso de `HTTP 429` / indisponibilidade
  - Deduplicação de fronteira nas junções de `5s` + upload atômico *Create-Verify-Then-Swap* do `.txt`
  - Arquivamento ou envio seguro à Lixeira do Drive apenas após verificação MD5 do `.txt`
  - Disparo do webhook de `automacao-transcricoes` (iniciando a cadeia sequencial D7)
  - Blindagem rigorosa de `stdout` para repositório público (`log_guard` — Decisão D9)
"""

from __future__ import annotations

import argparse
import io
import json
import logging
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Sequence

import httpx
from google import genai
from google.genai import types as genai_types
from pydantic import BaseModel, Field
from pypdf import PdfReader, PdfWriter

_WORKERS_DIR = Path(__file__).resolve().parent
if str(_WORKERS_DIR) not in sys.path:
    sys.path.insert(0, str(_WORKERS_DIR))

from common.drive_client import FOLDER_MIME_TYPE, DriveClient, DriveError  # noqa: E402
from common.log_guard import (  # noqa: E402
    SafeDiagnosticError,
    anonymize_item,
    configure_safe_logging,
    register_filename_masks,
    register_json_masks,
    register_mask,
    sanitize_exception,
)

# Silencia avisos internos do pypdf que poderiam expor metadados de PDFs corrompidos
logging.getLogger("pypdf").setLevel(logging.ERROR)

# ==============================================================================
# CONFIGURAÇÕES E CONSTANTES OPERACIONAIS (TOPO CENTRALIZADO — V.L.A.E.G.)
# ==============================================================================

DEFAULT_ROUTER: dict[str, dict[str, str]] = {
    "UNDB": {
        "monitor": "João Gabriel R. Trovão",
        "sufixo": " - UNDB",
    },
    "CEUMA": {
        "monitor": "Gabriel Torquato",
        "sufixo": " - CEUMA",
    },
}

SUPPORTED_AUDIO_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".m4a",
        ".mp3",
        ".wav",
        ".ogg",
        ".opus",
        ".flac",
        ".aac",
        ".webm",
        ".mp4",
        ".mpeg",
        ".mpga",
    }
)
SUPPORTED_SLIDE_EXTENSIONS: frozenset[str] = frozenset({".pdf"})

DEFAULT_STABILIZATION_SECONDS: int = 300  # 5 minutos (proteção upload 4G)
LIMITE_CHARS_PAGINA: int = 50
MAX_VISION_PAGES_PER_CALL: int = 5
MAX_VISION_BATCH_BYTES: int = 12 * 1024 * 1024  # 12 MB inline PDF limit seguro

MAX_CHUNK_SECONDS: float = 1200.0  # <= 20 min (~9.6 MB @ 64 kbps mono << 25 MB Groq)
CHUNK_OVERLAP_SECONDS: float = 5.0
MIN_TRAILING_CHUNK_SECONDS: float = 15.0
FFMPEG_SAMPLE_RATE: int = 16000
FFMPEG_BITRATE: str = "64k"

GROQ_TRANSCRIPTIONS_URL: str = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_WHISPER_MODEL: str = "whisper-large-v3-turbo"
MAX_PRIMING_CHARS: int = 750  # < 224 tokens do contexto initial_prompt do Whisper
PRIMING_SLIDES_SAMPLE_CHARS: int = 6000

MIN_TXT_UPLOAD_BYTES: int = 64
SEPARADOR_PARTES: str = "\n\n[--- PAUSA NA GRAVAÇÃO / CONTINUAÇÃO DA AULA ---]\n\n"
TEXTO_SEM_SLIDES: str = "Nenhum slide fornecido para esta aula."
MARCADOR_SLIDE_VAZIO: str = "SLIDE_SEM_TEXTO"
MARCADOR_AUDIO_VAZIO: str = "AUDIO_SEM_FALA"

DEFAULT_GEMINI_FLASH_MODELS: tuple[str, ...] = (
    "gemini-2.5-flash",
    "gemini-3-flash-preview",
    "gemini-2.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash-lite",
)

DRIVE_LIST_FIELDS: str = (
    "id, name, mimeType, size, md5Checksum, createdTime, modifiedTime, parents"
)

# ==============================================================================
# PROMPTS OCANES ISOLADOS (ZERO PERSONAS — VERDADE TERRESTRE ESTRITA)
# ==============================================================================

SYSTEM_PROMPT_SLIDE_VISION_OCANES: str = """
### [O] - Objetivo
Extrair integralmente todo o conteúdo textual visível, títulos, subtítulos, tópicos, tabelas, rótulos anatômicos/clínicos e fluxogramas das páginas de slides médicos em PDF fornecidas.

### [C] - Contexto
- Entrada: uma ou mais páginas individuais de slides de aula médica identificadas pelo rótulo `PÁGINA <N>:` imediatamente antes de cada documento PDF de 1 página.
- Verdade Terrestre Estrita: extrair exclusivamente o que está grafado ou diagramado na imagem do slide.
- Idioma predominante: Português (Brasil), podendo conter termos médicos em inglês ou latim que devem ser mantidos na grafia original do slide.

### [A] - Ações
1. Para cada `PÁGINA <N>` recebida, leia toda a superfície visual do slide (cabeçalho, corpo, caixas laterais, tabelas, legendas de gráficos e rodapés técnicos).
2. Converta setas visuais de fluxogramas ou cascatas fisiopatológicas na notação linear `Etapa A -> Etapa B -> Etapa C`.
3. Converta tabelas visuais em linhas estruturadas separadas por ` | `.
4. Se a página for puramente decorativa, em branco ou contiver apenas fotografias/ilustrações sem nenhum texto ou rótulo técnico legível, preencha `texto_extraido` exatamente com `SLIDE_SEM_TEXTO`.

### [N] - Normas (Negativas)
- PROIBIDO inventar, resumir, explicar ou extrapolar conceitos médicos não escritos no slide.
- PROIBIDO omitir valores numéricos, doses, pontos de corte ou siglas presentes na página.
- PROIBIDO retornar blocos Markdown com crases (```json) ou comentários fora do JSON estruturado.

### [E] - Exemplos
Input: PÁGINA 4 contendo título "Choque Séptico" e diagrama "Hipoperfusão -> Lactato > 2 mmol/L -> Noradrenalina".
Output: [{"numero_pagina": 4, "texto_extraido": "Choque Séptico\\nHipoperfusão -> Lactato > 2 mmol/L -> Noradrenalina"}]

### [S] - Saída
Retornar exclusivamente a lista JSON estrita seguindo o schema `[ { "numero_pagina": int, "texto_extraido": str } ]` na mesma ordem das páginas recebidas.
""".strip()

SYSTEM_PROMPT_PRIMING_OCANES: str = """
### [O] - Objetivo
Compilar uma string linear de priming lexical contendo aproximadamente 35 termos técnicos médicos de alta especificidade fonética em Português do Brasil para calibrar o decodificador acústico Whisper.

### [C] - Contexto
- Entrada: título da aula médica (`TITULO_DA_AULA`) e amostra textual dos slides (`AMOSTRA_DOS_SLIDES`, ou `SLIDES_AUSENTES` quando a aula não possuir PDF).
- Função acústica: reduzir erros de homofonia do ASR em fármacos, patologias, epônimos, siglas clínicas, biomarcadores, microrganismos e estruturas anatômicas.

### [A] - Ações
1. Priorize termos técnicos raros, siglas médicas, nomes de fármacos e epônimos explicitamente presentes em `AMOSTRA_DOS_SLIDES`.
2. Complete até cerca de 35 termos com o vocabulário médico canônico estritamente pertencente ao domínio de `TITULO_DA_AULA`.
3. Formate todos os termos separados por vírgula e espaço em uma única linha iniciada exatamente por `Aula de Medicina: `.

### [N] - Normas (Negativas)
- PROIBIDO usar quebras de linha, listas numeradas, bullets, aspas, cercas Markdown (```) ou explicações.
- PROIBIDO ultrapassar 40 termos ou 700 caracteres no total.
- PROIBIDO incluir palavras genéricas não-médicas ("aula", "professor", "slide", "introdução", "conclusão").

### [E] - Exemplos
Input:
TITULO_DA_AULA: LHM - Drogas de Abuso
AMOSTRA_DOS_SLIDES: Síndrome simpaticomimética, cocaína, naloxona, flumazenil, Wernicke-Korsakoff.
Output:
Aula de Medicina: Toxicologia, dependência química, tolerância, síndrome de abstinência, intoxicação aguda, síndrome simpaticomimética, cocaína, crack, tetraidrocanabinol, canabidiol, anfetaminas, metanfetamina, MDMA, opioides, fentanil, morfina, naloxona, flumazenil, benzodiazepínicos, barbitúricos, cetamina, delirium tremens, síndrome de Wernicke-Korsakoff, tiamina, hepatopatia alcoólica, miose puntiforme, midríase, depressão respiratória, taquicardia, agitação psicomotora, psicose tóxica, rabdomiólise, sistema mesolímbico, dopamina

### [S] - Saída
Linha única de texto puro no formato `Aula de Medicina: termo 1, termo 2, ..., termo 35`.
""".strip()

SYSTEM_PROMPT_AUDIO_FALLBACK_OCANES: str = """
### [O] - Objetivo
Realizar a transcrição literal, contínua e integral em Português do Brasil do segmento de áudio de aula médica fornecido.

### [C] - Contexto
- Entrada: arquivo de áudio (`audio/mpeg`) correspondente a uma fatia de gravação de aula médica universitária, acompanhado de glossário de referência (`VOCABULARIO_DE_REFERENCIA`) para desambiguação fonética de termos técnicos.
- Verdade Terrestre Estrita: transcrever apenas as palavras efetivamente pronunciadas no áudio.

### [A] - Ações
1. Transcreva fielmente toda a fala do docente e eventuais perguntas audíveis em sala, aplicando pontuação gramatical natural.
2. Utilize `VOCABULARIO_DE_REFERENCIA` exclusivamente para grafar corretamente fármacos, siglas, epônimos e patologias pronunciados no áudio.
3. Preserve integralmente avisos avaliativos falados pelo docente (ex.: alertas sobre prova, ênfases clínicas e correções de slides).
4. Se todo o segmento contiver apenas silêncio ou ruído ambiente sem nenhuma fala humana inteligível, retorne exatamente `AUDIO_SEM_FALA`.

### [N] - Normas (Negativas)
- PROIBIDO resumir, parafrasear, omitir trechos repetidos pelo professor ou organizar em tópicos/tabelas.
- PROIBIDO inventar frases ou inserir conteúdo do `VOCABULARIO_DE_REFERENCIA` que não tenha sido falado no áudio.
- PROIBIDO incluir timestamps (`[00:12]`), rótulos de locutor inventados, saudações, preâmbulos ou cercas Markdown (```).

### [E] - Exemplos
Input: Áudio com fala "Pessoal, atenção nisso aqui pra prova: na falência hepática aguda o INR passa de um e meio e tem encefalopatia."
Output: Pessoal, atenção nisso aqui pra prova: na falência hepática aguda o INR passa de 1,5 e tem encefalopatia.

### [S] - Saída
Texto corrido puro em Português do Brasil contendo unicamente a transcrição literal do áudio (ou `AUDIO_SEM_FALA`).
""".strip()


# ==============================================================================
# MODELOS DE DADOS E EXCEÇÕES CONTROLADAS (D9 SAFE)
# ==============================================================================


class SlideVisionItem(BaseModel):
    numero_pagina: int = Field(description="Número 1-based da página conforme o rótulo PÁGINA N recebido.")
    texto_extraido: str = Field(description="Texto integral extraído do slide ou SLIDE_SEM_TEXTO.")


class TranscribeWorkerError(SafeDiagnosticError):
    """Erro operacional controlado do transcribe_worker (seguro para logs públicos D9)."""


class AudioProcessingError(TranscribeWorkerError):
    """Falha local de conversão/fatiamento no FFmpeg/FFprobe."""


class GroqQuotaOrUnavailableError(TranscribeWorkerError):
    """Sinaliza HTTP 429, 5xx, timeout ou chave ausente na Groq para acionar fallback Gemini Audio."""


class GeminiApiFatalError(TranscribeWorkerError):
    """Falha definitiva após esgotar a cascata de modelos Gemini Flash."""


@dataclass(frozen=True)
class TurmaTranscribeConfig:
    sigla: str
    monitor: str
    entrada_audios_id: str
    transcricoes_txt_id: str
    audios_arquivados_id: str | None = None


@dataclass
class LessonJob:
    kind: str  # "loose_audio" | "subfolder"
    raw_name: str
    root_item_id: str
    audio_files: list[dict[str, Any]]
    pdf_files: list[dict[str, Any]] = field(default_factory=list)
    latest_activity_ts: float = 0.0


@dataclass
class TranscribeBatchStats:
    turma: str
    processados: int = 0
    aguardando_estabilizacao: int = 0
    ignorados: int = 0
    falhas: int = 0
    fatias_groq: int = 0
    fatias_gemini_fallback: int = 0


# ==============================================================================
# UTILITÁRIOS PUROS (NOMES, DATAS, ORDENAÇÃO NATURAL, OVERLAP E PAYLOAD)
# ==============================================================================

_NATURAL_SPLIT_RE = re.compile(r"(\d+)")
_WORD_NORM_RE = re.compile(r"[^\w]+", re.UNICODE)


def natural_sort_key(text: str) -> list[int | str]:
    """Ordenação natural case-insensitive (`parte 2` antes de `parte 10`)."""
    normalized = unicodedata.normalize("NFC", text or "").casefold()
    parts = _NATURAL_SPLIT_RE.split(normalized)
    return [int(p) if p.isdigit() else p for p in parts]


def is_hidden_or_temp_name(name: str) -> bool:
    cleaned = (name or "").strip()
    return (
        not cleaned
        or cleaned.startswith(".")
        or cleaned.startswith("_")
        or cleaned.startswith("~$")
        or cleaned.lower() in ("thumbs.db", "desktop.ini")
    )


def get_lowercase_ext(filename: str) -> str:
    return os.path.splitext((filename or "").strip())[1].lower()


def strip_known_audio_extension(filename: str) -> str:
    cleaned = unicodedata.normalize("NFC", (filename or "").strip())
    ext = get_lowercase_ext(cleaned)
    if ext in SUPPORTED_AUDIO_EXTENSIONS:
        return cleaned[: -len(ext)].strip()
    return cleaned


def formatar_nome_saida(nome_saida: str) -> str:
    """
    Formata de maneira idempotente o nome final do `.txt` para `automacao-transcricoes`
    (paridade exata com `Transcribe.ipynb`: `{nome_limpo} (Resumo)`).
    """
    nfc = unicodedata.normalize("NFC", (nome_saida or "").strip())
    nfc = re.sub(r"\s+", " ", nfc)
    limpo = re.sub(r"\s*\([Rr]esumo\)\s*$", "", nfc, flags=re.IGNORECASE).strip()
    if not limpo:
        raise TranscribeWorkerError("Nome de aula vazio apos higienizacao.")
    return f"{limpo} (Resumo)"


def limpar_titulo_para_priming(nome_saida: str) -> str:
    """Remove sufixos `(Resumo)` e prefixos de turma `UNDB -` / `CEUMA -` para o priming médico."""
    base = re.sub(r"\s*\([Rr]esumo\)\s*$", "", (nome_saida or "").strip(), flags=re.IGNORECASE)
    base = re.sub(r"^(UNDB|CEUMA)\s*-\s*", "", base, flags=re.IGNORECASE).strip()
    return unicodedata.normalize("NFC", re.sub(r"\s+", " ", base)) or "Medicina Clínica"


def parse_drive_rfc3339(ts_str: str | None) -> float | None:
    """Converte timestamp RFC 3339 da Drive API (`2026-12-28T18:30:00.123Z`) para epoch UTC."""
    raw = (ts_str or "").strip()
    if not raw:
        return None
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except ValueError:
        return None


def extract_item_latest_timestamp(item: dict[str, Any]) -> float | None:
    candidates: list[float] = []
    for key in ("modifiedTime", "createdTime"):
        parsed = parse_drive_rfc3339(item.get(key))
        if parsed is not None:
            candidates.append(parsed)
    return max(candidates) if candidates else None


def formatar_duracao(segundos: float) -> str:
    """Formata segundos no contrato exato esperado nos cabeçalhos de transcrição."""
    if segundos <= 0.0:
        return "Não foi possível determinar (ffprobe falhou)"
    h = int(segundos // 3600)
    m = int((segundos % 3600) // 60)
    s = int(segundos % 60)
    if h > 0:
        return f"{h}h {m}m {s}s"
    if m > 0:
        return f"{m}m {s}s"
    return f"{s}s"


def sanitizar_nome_audio_cabecalho(nome_audio: str) -> str:
    """Substitui vírgulas internas por `;` para não quebrar `split(',')` em `AUDIOS_ORIGEM`."""
    nfc = unicodedata.normalize("NFC", (nome_audio or "").strip())
    return nfc.replace(",", ";")


def montar_payload(
    transcricao: str,
    slides: str,
    nomes_audios: Sequence[str],
    duracao_segundos_total: float,
) -> str:
    """Monta o `.txt` padronizado consumido por `automacao-transcricoes` (`Main.js`/`DriveManager.js`)."""
    cabecalho_audios = ",".join(sanitizar_nome_audio_cabecalho(n) for n in nomes_audios if n)
    duracao_str = formatar_duracao(duracao_segundos_total)
    return (
        f"**AUDIOS_ORIGEM:**{cabecalho_audios}\n\n"
        f"**DURACAO_TOTAL_DA_AULA:**{duracao_str}\n\n"
        "**TRANSCRIÇÃO_DA_AULA_EM_TEXTO_BRUTO:**\n"
        f"{transcricao}\n\n"
        "**CONTEÚDO_DOS_SLIDES_EM_TEXTO:**\n"
        f"{slides}"
    )


def normalizar_prompt_whisper(
    raw_prompt: str | None,
    titulo_aula: str,
    *,
    max_chars: int = MAX_PRIMING_CHARS,
) -> str:
    """
    Higieniza e limita deterministicamente o `prompt_whisper` abaixo do limite de 224 tokens
    da API Groq/Whisper, cortando na última vírgula válida antes de `max_chars`.
    """
    titulo_limpo = limpar_titulo_para_priming(titulo_aula)
    fallback = f"Aula de Medicina: {titulo_limpo}"[:max_chars]

    if not raw_prompt or not raw_prompt.strip():
        return fallback

    cleaned = raw_prompt.strip()
    cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    cleaned = " ".join(line.strip().lstrip("-*•0123456789. ") for line in cleaned.splitlines() if line.strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" \"'")

    if not cleaned:
        return fallback

    prefix = "Aula de Medicina:"
    if not cleaned.lower().startswith(prefix.lower()):
        cleaned = f"{prefix} {cleaned}"
    else:
        cleaned = f"{prefix} {cleaned[len(prefix):].lstrip()}"

    if len(cleaned) <= max_chars:
        return cleaned.rstrip(" ,;")

    truncated = cleaned[:max_chars]
    last_comma = truncated.rfind(",")
    if last_comma > len(prefix) + 5:
        return truncated[:last_comma].rstrip(" ,;")
    last_space = truncated.rfind(" ")
    if last_space > len(prefix) + 5:
        return truncated[:last_space].rstrip(" ,;")
    return truncated.rstrip(" ,;")


def _normalizar_palavra_comparacao(palavra: str) -> str:
    sem_acento = "".join(
        ch
        for ch in unicodedata.normalize("NFD", palavra.casefold())
        if unicodedata.category(ch) != "Mn"
    )
    return _WORD_NORM_RE.sub("", sem_acento)


def mesclar_transcricoes_com_overlap(
    fatias_texto: Sequence[str],
    *,
    min_overlap_words: int = 3,
    max_overlap_words: int = 28,
) -> str:
    """
    Une transcrições de fatias consecutivas da MESMA gravação removendo duplicações
    causadas pelo overlap acústico de 5 segundos na fronteira entre blocos.
    """
    partes_limpas = [re.sub(r"\s+", " ", (t or "").strip()) for t in fatias_texto if (t or "").strip()]
    if not partes_limpas:
        return ""
    if len(partes_limpas) == 1:
        return partes_limpas[0]

    acumulado_tokens = partes_limpas[0].split(" ")

    for proximo in partes_limpas[1:]:
        prox_tokens = proximo.split(" ")
        tail_norm = [_normalizar_palavra_comparacao(tok) for tok in acumulado_tokens[-max_overlap_words:]]
        head_norm = [_normalizar_palavra_comparacao(tok) for tok in prox_tokens[:max_overlap_words]]

        limite_k = min(len(tail_norm), len(head_norm), max_overlap_words)
        melhor_k = 0

        for k in range(limite_k, min_overlap_words - 1, -1):
            sufixo = tail_norm[-k:]
            prefixo = head_norm[:k]
            if all(sufixo) and sufixo == prefixo:
                melhor_k = k
                break

        if melhor_k > 0:
            acumulado_tokens.extend(prox_tokens[melhor_k:])
        else:
            acumulado_tokens.extend(prox_tokens)

    return " ".join(tok for tok in acumulado_tokens if tok).strip()


# ==============================================================================
# MOTOR DE ÁUDIO: FFPROBE + FATIAMENTO FFMPEG (<= 20 MIN, OVERLAP 5S, MP3 64K)
# ==============================================================================


def calcular_janelas_fatiamento(
    duracao_segundos: float,
    *,
    max_chunk_sec: float = MAX_CHUNK_SECONDS,
    overlap_sec: float = CHUNK_OVERLAP_SECONDS,
    min_tail_sec: float = MIN_TRAILING_CHUNK_SECONDS,
) -> list[tuple[float, float | None]]:
    """
    Calcula janelas `(inicio_seg, duracao_seg_ou_None_ate_EOF)` garantindo:
      1. Todo bloco possui duração `<= max_chunk_sec` (`1200s` = `20 min`).
      2. Blocos consecutivos possuem overlap exato de `overlap_sec` (`5s`).
      3. Nenhum bloco residual final fica menor que `min_tail_sec` (`15s`), recuando
         suavemente o corte do penúltimo bloco quando necessário.
    """
    if max_chunk_sec <= overlap_sec or overlap_sec < 0.0:
        raise ValueError("max_chunk_sec deve ser estritamente maior que overlap_sec (>= 0).")

    effective_min_tail = min(
        max(0.0, min_tail_sec),
        max(0.5, (max_chunk_sec - overlap_sec) * 0.25),
    )

    if duracao_segundos <= 0.0 or duracao_segundos <= max_chunk_sec:
        return [(0.0, None)]

    stride = max_chunk_sec - overlap_sec
    windows: list[tuple[float, float | None]] = []
    start = 0.0

    while True:
        remaining = duracao_segundos - start
        if remaining <= max_chunk_sec:
            windows.append((round(start, 3), None))
            break

        next_start = start + stride
        tail_if_normal = duracao_segundos - next_start
        if tail_if_normal < effective_min_tail:
            # Recua o fim deste bloco para deixar pelo menos `effective_min_tail` no último bloco
            adjusted_duration = round(remaining - (effective_min_tail - overlap_sec), 3)
            adjusted_duration = max(effective_min_tail, min(max_chunk_sec, adjusted_duration))
            windows.append((round(start, 3), adjusted_duration))
            final_start = round(start + adjusted_duration - overlap_sec, 3)
            windows.append((max(0.0, final_start), None))
            break

        windows.append((round(start, 3), round(max_chunk_sec, 3)))
        start = next_start

    return windows


def obter_duracao_audio_segundos(
    caminho_audio: str,
    *,
    ffprobe_bin: str = "ffprobe",
    timeout_sec: int = 60,
) -> float:
    """Obtém a duração real do arquivo de áudio via `ffprobe` (retorna `0.0` se indeterminada)."""
    try:
        proc = subprocess.run(
            [
                ffprobe_bin,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                caminho_audio,
            ],
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            check=False,
        )
        if proc.returncode != 0:
            return 0.0
        val = float((proc.stdout or "").strip())
        return val if val > 0.0 else 0.0
    except (ValueError, OSError, subprocess.SubprocessError):
        return 0.0


def _executar_ffmpeg_conversao(
    input_path: str,
    output_mp3_path: str,
    *,
    start_sec: float = 0.0,
    duration_sec: float | None = None,
    ffmpeg_bin: str = "ffmpeg",
    timeout_sec: int = 600,
) -> int:
    cmd: list[str] = [
        ffmpeg_bin,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
    ]
    if start_sec > 0.0:
        cmd.extend(["-ss", f"{start_sec:.3f}"])
    cmd.extend(["-i", input_path])
    if duration_sec is not None and duration_sec > 0.0:
        cmd.extend(["-t", f"{duration_sec:.3f}"])
    cmd.extend(
        [
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(FFMPEG_SAMPLE_RATE),
            "-c:a",
            "libmp3lame",
            "-b:a",
            FFMPEG_BITRATE,
            output_mp3_path,
        ]
    )

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            check=False,
        )
    except subprocess.TimeoutExpired as err:
        raise AudioProcessingError(f"Timeout no ffmpeg apos {timeout_sec}s.") from err
    except OSError as err:
        raise AudioProcessingError(f"Binario ffmpeg indisponivel (errno={err.errno}).") from err

    if proc.returncode != 0 or not os.path.isfile(output_mp3_path):
        raise AudioProcessingError(f"Conversao ffmpeg falhou com exit_code={proc.returncode}.")

    out_size = os.path.getsize(output_mp3_path)
    if out_size <= 0:
        raise AudioProcessingError("Conversao ffmpeg gerou arquivo MP3 de 0 bytes.")
    return out_size


def preparar_fatias_audio_ffmpeg(
    input_audio_path: str,
    work_dir: str,
    *,
    part_index: int = 1,
    max_chunk_sec: float = MAX_CHUNK_SECONDS,
    overlap_sec: float = CHUNK_OVERLAP_SECONDS,
    ffmpeg_bin: str = "ffmpeg",
    ffprobe_bin: str = "ffprobe",
) -> tuple[float, list[str]]:
    """
    Converte um arquivo de áudio de entrada em 1 ou mais fatias `.mp3` mono `16 kHz` `64 kbps`
    com `<= 20 min` e `5s` de overlap.

    Trata inclusive gravações mobile sem duração no cabeçalho do container (`ffprobe == 0.0`),
    convertendo primeiro para `.mp3` íntegro, re-medindo a duração e fatiando se `> 20 min`.
    """
    os.makedirs(work_dir, exist_ok=True)
    duracao = obter_duracao_audio_segundos(input_audio_path, ffprobe_bin=ffprobe_bin)

    source_for_slicing = input_audio_path
    if duracao <= 0.0:
        normalized_full = os.path.join(work_dir, f"part{part_index:02d}_normalized_full.mp3")
        _executar_ffmpeg_conversao(
            input_audio_path,
            normalized_full,
            ffmpeg_bin=ffmpeg_bin,
        )
        duracao = obter_duracao_audio_segundos(normalized_full, ffprobe_bin=ffprobe_bin)
        if duracao <= max_chunk_sec:
            return duracao, [normalized_full]
        source_for_slicing = normalized_full

    janelas = calcular_janelas_fatiamento(
        duracao,
        max_chunk_sec=max_chunk_sec,
        overlap_sec=overlap_sec,
    )

    fatias_paths: list[str] = []
    for chunk_idx, (start_sec, duration_sec) in enumerate(janelas):
        out_mp3 = os.path.join(work_dir, f"part{part_index:02d}_chunk{chunk_idx:03d}.mp3")
        _executar_ffmpeg_conversao(
            source_for_slicing,
            out_mp3,
            start_sec=start_sec,
            duration_sec=duration_sec,
            ffmpeg_bin=ffmpeg_bin,
        )
        fatias_paths.append(out_mp3)

    if source_for_slicing != input_audio_path and os.path.exists(source_for_slicing):
        try:
            os.remove(source_for_slicing)
        except OSError:
            pass

    return duracao, fatias_paths


# ==============================================================================
# CLIENTES DE IA RESILIENTES: GEMINI FLASH (VISION + PRIMING + AUDIO) & GROQ WHISPER
# ==============================================================================


def _build_medical_safety_settings() -> list[genai_types.SafetySetting]:
    """Desativa bloqueios falsos em terminologia médica (toxicologia, trauma, ginecologia, psiquiatria)."""
    return [
        genai_types.SafetySetting(
            category="HARM_CATEGORY_HARASSMENT",
            threshold="BLOCK_NONE",
        ),
        genai_types.SafetySetting(
            category="HARM_CATEGORY_HATE_SPEECH",
            threshold="BLOCK_NONE",
        ),
        genai_types.SafetySetting(
            category="HARM_CATEGORY_SEXUALLY_EXPLICIT",
            threshold="BLOCK_NONE",
        ),
        genai_types.SafetySetting(
            category="HARM_CATEGORY_DANGEROUS_CONTENT",
            threshold="BLOCK_NONE",
        ),
    ]


def _extract_gemini_status_code(exc: BaseException) -> int | None:
    for attr in ("code", "status_code", "http_status"):
        val = getattr(exc, attr, None)
        if isinstance(val, int) and 100 <= val <= 599:
            return val
    msg = str(exc)
    m = re.search(r"\b(400|401|403|404|408|429|500|502|503|504)\b", msg)
    return int(m.group(1)) if m else None


class GeminiFlashClient:
    """
    Cliente unificado Google Gemini Flash para a Fase 2:
      1. Vision OCR estruturado em páginas de slides escaneadas (`< 50` chars)
      2. Geração de priming lexical médico (`~35 termos`)
      3. Fallback de transcrição de áudio (`audio/mpeg`) quando a Groq sofrer 429/indisponibilidade
    """

    def __init__(
        self,
        api_key: str,
        *,
        models: Sequence[str] | None = None,
        genai_client: Any | None = None,
        max_retries_per_model: int = 3,
        base_delay: float = 1.2,
        sleep_fn: Callable[[float], None] = time.sleep,
        logger: logging.Logger | None = None,
    ) -> None:
        cleaned_key = (api_key or "").strip()
        if not cleaned_key and genai_client is None:
            raise GeminiApiFatalError("GEMINI_API_KEY ausente no ambiente.")
        if cleaned_key:
            register_mask(cleaned_key)

        self._client = genai_client if genai_client is not None else genai.Client(api_key=cleaned_key)
        self._models = tuple(models) if models else DEFAULT_GEMINI_FLASH_MODELS
        self._max_retries = max(1, int(max_retries_per_model))
        self._base_delay = max(0.0, float(base_delay))
        self._sleep = sleep_fn
        self._logger = logger or logging.getLogger("medhelp.worker")
        self._unavailable_models: set[str] = set()
        self._safety_settings = _build_medical_safety_settings()

    @classmethod
    def from_env(
        cls,
        *,
        env: dict[str, str] | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        logger: logging.Logger | None = None,
    ) -> "GeminiFlashClient":
        source = env if env is not None else os.environ
        raw_models = (source.get("GEMINI_FLASH_MODELS") or "").strip()
        models = (
            [m.strip() for m in raw_models.split(",") if m.strip()]
            if raw_models
            else list(DEFAULT_GEMINI_FLASH_MODELS)
        )
        return cls(
            source.get("GEMINI_API_KEY", ""),
            models=models,
            sleep_fn=sleep_fn,
            logger=logger,
        )

    def _backoff(self, attempt: int) -> None:
        if self._base_delay <= 0:
            self._sleep(0.0)
            return
        ceiling = min(30.0, self._base_delay * (2**attempt))
        self._sleep(random.uniform(ceiling * 0.25, ceiling))

    def _generate_with_cascade(
        self,
        contents: list[Any],
        *,
        system_instruction: str,
        op_label: str,
        temperature: float = 0.0,
        response_schema: Any | None = None,
    ) -> Any:
        active_models = [m for m in self._models if m not in self._unavailable_models]
        if not active_models:
            active_models = list(self._models)

        last_status: int | None = None

        for model_name in active_models:
            for attempt in range(self._max_retries):
                try:
                    cfg_kwargs: dict[str, Any] = {
                        "system_instruction": system_instruction,
                        "temperature": temperature,
                        "safety_settings": self._safety_settings,
                    }
                    if response_schema is not None:
                        cfg_kwargs["response_mime_type"] = "application/json"
                        cfg_kwargs["response_schema"] = response_schema

                    resp = self._client.models.generate_content(
                        model=model_name,
                        contents=contents,
                        config=genai_types.GenerateContentConfig(**cfg_kwargs),
                    )

                    if response_schema is not None:
                        parsed = getattr(resp, "parsed", None)
                        if parsed is not None:
                            return parsed
                        raw_txt = (getattr(resp, "text", None) or "").strip()
                        if not raw_txt:
                            raise ValueError("Resposta JSON vazia do Gemini.")
                        raw_txt = re.sub(r"^```(?:json)?\s*", "", raw_txt)
                        raw_txt = re.sub(r"\s*```$", "", raw_txt)
                        data = json.loads(raw_txt)
                        return [SlideVisionItem.model_validate(item) for item in data]

                    text_out = (getattr(resp, "text", None) or "").strip()
                    if not text_out:
                        raise ValueError("Resposta textual vazia do Gemini.")
                    return text_out

                except Exception as exc:
                    status = _extract_gemini_status_code(exc)
                    last_status = status
                    msg_upper = str(exc).upper()

                    if status in (401, 403) or "API_KEY_INVALID" in msg_upper:
                        raise GeminiApiFatalError(
                            f"Credencial GEMINI_API_KEY recusada (HTTP {status or 'AUTH'})."
                        ) from exc

                    if status == 404 or "NOT_FOUND" in msg_upper:
                        self._unavailable_models.add(model_name)
                        self._logger.info(
                            "[GEMINI] Modelo %s indisponivel (404) em %s -> escalando cascata.",
                            model_name,
                            op_label,
                        )
                        break

                    if status == 400 and "INVALID_ARGUMENT" in msg_upper and response_schema is None:
                        raise GeminiApiFatalError(
                            f"Requisicao recusada pelo Gemini em {op_label} (HTTP 400)."
                        ) from exc

                    if attempt + 1 < self._max_retries:
                        self._logger.warning(
                            "[GEMINI RETRY] %s falhou em %s (tentativa %d/%d, status=%s): %s",
                            op_label,
                            model_name,
                            attempt + 1,
                            self._max_retries,
                            status or "net",
                            sanitize_exception(exc),
                        )
                        self._backoff(attempt)
                    else:
                        self._logger.warning(
                            "[GEMINI FALLBACK] Esgotadas %d tentativas em %s (%s) -> proximo modelo.",
                            self._max_retries,
                            model_name,
                            op_label,
                        )

        raise GeminiApiFatalError(
            f"Todos os modelos Gemini Flash falharam em {op_label} (ultimo_status={last_status or 'n/a'})."
        )

    def extract_slides_vision_batch(
        self,
        pages_payload: Sequence[tuple[int, bytes]],
    ) -> dict[int, str]:
        """
        Extrai texto via Gemini Flash Vision de um lote de `(numero_pagina_1based, pdf_1pag_bytes)`.
        """
        if not pages_payload:
            return {}

        contents: list[Any] = [
            "Extraia o conteúdo integral de cada página de slide em PDF anexada abaixo:"
        ]
        for page_num, single_pdf_bytes in pages_payload:
            contents.append(f"PÁGINA {page_num}:")
            contents.append(
                genai_types.Part.from_bytes(
                    data=single_pdf_bytes,
                    mime_type="application/pdf",
                )
            )

        parsed_items: list[SlideVisionItem] = self._generate_with_cascade(
            contents,
            system_instruction=SYSTEM_PROMPT_SLIDE_VISION_OCANES,
            op_label="slide_vision",
            temperature=0.0,
            response_schema=list[SlideVisionItem],
        )

        extracted: dict[int, str] = {}
        for idx, item in enumerate(parsed_items):
            pnum = item.numero_pagina
            if pnum not in {p for p, _ in pages_payload} and idx < len(pages_payload):
                pnum = pages_payload[idx][0]
            txt = (item.texto_extraido or "").strip()
            extracted[pnum] = "" if txt == MARCADOR_SLIDE_VAZIO else txt
        return extracted

    def generate_whisper_priming(
        self,
        titulo_aula: str,
        slides_text: str,
    ) -> str:
        """Gera `prompt_whisper` (~35 termos médicos) via Gemini Flash com fallback determinístico."""
        titulo_limpo = limpar_titulo_para_priming(titulo_aula)
        has_real_slides = (
            bool(slides_text)
            and slides_text.strip() != TEXTO_SEM_SLIDES
            and not slides_text.strip().startswith("AVISO:")
        )
        amostra = (
            slides_text.strip()[:PRIMING_SLIDES_SAMPLE_CHARS]
            if has_real_slides
            else "SLIDES_AUSENTES"
        )
        user_msg = f"TITULO_DA_AULA: {titulo_limpo}\nAMOSTRA_DOS_SLIDES:\n{amostra}"

        try:
            raw = self._generate_with_cascade(
                [user_msg],
                system_instruction=SYSTEM_PROMPT_PRIMING_OCANES,
                op_label="whisper_priming",
                temperature=0.1,
            )
            return normalizar_prompt_whisper(str(raw), titulo_limpo)
        except Exception as exc:
            self._logger.warning(
                "[PRIMING FALLBACK] Gemini indisponivel para priming (%s); usando titulo base.",
                sanitize_exception(exc),
            )
            return normalizar_prompt_whisper(None, titulo_limpo)

    def transcribe_audio_chunk(
        self,
        mp3_path: str,
        *,
        prompt_whisper: str = "",
    ) -> str:
        """Fallback de transcrição literal via Gemini Audio (`audio/mpeg` inline `Part.from_bytes`)."""
        with open(mp3_path, "rb") as f:
            audio_bytes = f.read()
        if not audio_bytes:
            raise AudioProcessingError("Fatia MP3 vazia ao acionar fallback Gemini Audio.")

        vocab_hint = (
            f"VOCABULARIO_DE_REFERENCIA: {prompt_whisper.strip()}"
            if prompt_whisper and prompt_whisper.strip()
            else "VOCABULARIO_DE_REFERENCIA: Clínica Médica Geral"
        )
        contents: list[Any] = [
            vocab_hint,
            genai_types.Part.from_bytes(data=audio_bytes, mime_type="audio/mpeg"),
        ]
        raw_text = str(
            self._generate_with_cascade(
                contents,
                system_instruction=SYSTEM_PROMPT_AUDIO_FALLBACK_OCANES,
                op_label="gemini_audio_fallback",
                temperature=0.0,
            )
        ).strip()

        if raw_text == MARCADOR_AUDIO_VAZIO:
            return ""
        return raw_text


class GroqWhisperClient:
    """
    Cliente REST para Groq Audio Transcriptions (`whisper-large-v3-turbo`, `temperature=0.0`)
    com Exponential Backoff + Full Jitter e *circuit breaker* de cota para fallback imediato.
    """

    def __init__(
        self,
        api_key: str | None,
        *,
        model: str = GROQ_WHISPER_MODEL,
        endpoint: str = GROQ_TRANSCRIPTIONS_URL,
        http_client: httpx.Client | None = None,
        max_retries: int = 2,
        base_delay: float = 1.5,
        max_retry_after_sec: float = 20.0,
        chunk_throttle_sec: float = 0.4,
        sleep_fn: Callable[[float], None] = time.sleep,
        logger: logging.Logger | None = None,
    ) -> None:
        self._api_key = (api_key or "").strip()
        if self._api_key:
            register_mask(self._api_key)
        self._model = model
        self._endpoint = endpoint
        self._owns_client = http_client is None
        self._http = http_client or httpx.Client(timeout=httpx.Timeout(180.0, connect=20.0))
        self._max_retries = max(1, int(max_retries))
        self._base_delay = max(0.0, float(base_delay))
        self._max_retry_after = max(1.0, float(max_retry_after_sec))
        self._chunk_throttle_sec = max(0.0, float(chunk_throttle_sec))
        self._sleep = sleep_fn
        self._logger = logger or logging.getLogger("medhelp.worker")
        self._circuit_open_reason: str | None = None
        self._calls_made: int = 0

    def close(self) -> None:
        if self._owns_client:
            self._http.close()

    @property
    def is_available(self) -> bool:
        return bool(self._api_key) and (self._circuit_open_reason is None)

    def transcribe_chunk(
        self,
        mp3_path: str,
        *,
        prompt_whisper: str = "",
    ) -> str:
        if not self._api_key:
            raise GroqQuotaOrUnavailableError("GROQ_API_KEY ausente -> fallback Gemini Audio.")
        if self._circuit_open_reason:
            raise GroqQuotaOrUnavailableError(
                f"Circuit breaker Groq ativo ({self._circuit_open_reason}) -> fallback Gemini Audio."
            )

        if self._calls_made > 0 and self._chunk_throttle_sec > 0:
            self._sleep(self._chunk_throttle_sec)

        with open(mp3_path, "rb") as f:
            mp3_bytes = f.read()

        if not mp3_bytes:
            raise AudioProcessingError("Fatia MP3 vazia antes do envio para Groq.")

        headers = {"Authorization": f"Bearer {self._api_key}"}
        data: dict[str, str] = {
            "model": self._model,
            "language": "pt",
            "temperature": "0",
            "response_format": "json",
        }
        if prompt_whisper and prompt_whisper.strip():
            data["prompt"] = normalizar_prompt_whisper(prompt_whisper, "Medicina")

        for attempt in range(self._max_retries):
            self._calls_made += 1
            try:
                resp = self._http.post(
                    self._endpoint,
                    headers=headers,
                    data=data,
                    files={"file": ("chunk.mp3", mp3_bytes, "audio/mpeg")},
                )
            except httpx.HTTPError as net_err:
                if attempt + 1 < self._max_retries:
                    delay = random.uniform(0.4, max(0.5, self._base_delay * (2**attempt)))
                    self._logger.warning(
                        "[GROQ RETRY] Falha de transporte na tentativa %d/%d -> aguardando %.2fs.",
                        attempt + 1,
                        self._max_retries,
                        delay,
                    )
                    self._sleep(delay)
                    continue
                raise GroqQuotaOrUnavailableError("Falha de rede na API Groq.") from net_err

            code = resp.status_code
            if 200 <= code < 300:
                try:
                    payload = resp.json()
                except ValueError as err:
                    raise GroqQuotaOrUnavailableError("Groq retornou HTTP 200 sem JSON valido.") from err
                return str(payload.get("text") or "").strip()

            if code in (401, 403):
                self._circuit_open_reason = f"auth_http_{code}"
                raise GroqQuotaOrUnavailableError(f"GROQ_API_KEY recusada (HTTP {code}).")

            if code == 429:
                retry_after_raw = resp.headers.get("retry-after", "")
                retry_after: float | None = None
                try:
                    retry_after = float(retry_after_raw)
                except (TypeError, ValueError):
                    retry_after = None

                # Se o Retry-After exceder o limite curto, a cota horária/diária de segundos esgotou
                if retry_after is not None and retry_after > self._max_retry_after:
                    self._circuit_open_reason = "quota_429_long_retry_after"
                    raise GroqQuotaOrUnavailableError(
                        f"Cota Groq HTTP 429 (retry_after={int(retry_after)}s) -> escalando para Gemini Audio."
                    )

                if attempt + 1 < self._max_retries:
                    wait_s = (
                        retry_after
                        if (retry_after is not None and retry_after > 0)
                        else random.uniform(0.5, max(0.8, self._base_delay * (2**attempt)))
                    )
                    self._logger.warning(
                        "[GROQ 429] Rate limit curto na tentativa %d/%d -> aguardando %.2fs.",
                        attempt + 1,
                        self._max_retries,
                        wait_s,
                    )
                    self._sleep(wait_s)
                    continue

                self._circuit_open_reason = "quota_429_exhausted"
                raise GroqQuotaOrUnavailableError("Cota Groq HTTP 429 persistente.")

            if code in (500, 502, 503, 504):
                if attempt + 1 < self._max_retries:
                    delay = random.uniform(0.4, max(0.6, self._base_delay * (2**attempt)))
                    self._logger.warning(
                        "[GROQ %d] Erro 5xx transitorio na tentativa %d/%d -> aguardando %.2fs.",
                        code,
                        attempt + 1,
                        self._max_retries,
                        delay,
                    )
                    self._sleep(delay)
                    continue
                raise GroqQuotaOrUnavailableError(f"Servidor Groq indisponivel (HTTP {code}).")

            raise GroqQuotaOrUnavailableError(f"Rejeicao inesperada da Groq (HTTP {code}).")

        raise GroqQuotaOrUnavailableError("Tentativas esgotadas na Groq.")


# ==============================================================================
# EXTRAÇÃO DE SLIDES: PYPDF + GEMINI FLASH VISION SELETIVO (< 50 CHARS)
# ==============================================================================


def _extrair_pagina_pdf_bytes(reader: PdfReader, page_index_0based: int) -> bytes:
    writer = PdfWriter()
    writer.add_page(reader.pages[page_index_0based])
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def extrair_texto_slides_pdfs(
    pdf_paths: Sequence[str],
    gemini_client: GeminiFlashClient | None,
    *,
    limite_chars_pagina: int = LIMITE_CHARS_PAGINA,
    max_vision_pages_per_call: int = MAX_VISION_PAGES_PER_CALL,
    max_vision_batch_bytes: int = MAX_VISION_BATCH_BYTES,
    logger: logging.Logger | None = None,
) -> str:
    """
    Extrai o texto de 0, 1 ou múltiplos PDFs de slides da aula preservando a numeração
    física contínua `--- Slide N ---` exigida por `automacao-transcricoes/Prompt.js`:
      1. Extrai texto nativo página a página com `pypdf`.
      2. Apenas páginas com `< 50` caracteres são recortadas em PDFs unitários em memória
         e enviadas ao Gemini Flash Vision em micro-lotes (`<= 5` páginas, `<= 12 MB`),
         com fallback página a página se um micro-lote falhar.
    """
    log = logger or logging.getLogger("medhelp.worker")
    if not pdf_paths:
        return TEXTO_SEM_SLIDES

    global_pages_text: list[str] = []
    total_digital = 0
    total_vision_candidates = 0
    total_vision_recovered = 0

    for pdf_path in pdf_paths:
        if not os.path.isfile(pdf_path):
            raise TranscribeWorkerError("Arquivo PDF de slides ausente em disco temporario.")

        try:
            reader = PdfReader(pdf_path)
            num_pages = len(reader.pages)
        except Exception as exc:
            log.warning("[SLIDES] Falha ao abrir PDF com pypdf: %s", sanitize_exception(exc))
            continue

        base_offset = len(global_pages_text)
        local_texts: list[str] = []
        sparse_indices: list[int] = []

        for idx, page in enumerate(reader.pages):
            try:
                txt = (page.extract_text() or "").strip()
            except Exception:
                txt = ""
            local_texts.append(txt)
            if len(txt) < limite_chars_pagina:
                sparse_indices.append(idx)
            else:
                total_digital += 1

        total_vision_candidates += len(sparse_indices)

        if sparse_indices and gemini_client is not None:
            # Monta micro-lotes respeitando contagem de páginas e limite de bytes inline
            batches: list[list[tuple[int, int, bytes]]] = []
            current_batch: list[tuple[int, int, bytes]] = []
            current_bytes = 0

            for local_idx in sparse_indices:
                global_page_num = base_offset + local_idx + 1
                try:
                    page_bytes = _extrair_pagina_pdf_bytes(reader, local_idx)
                except Exception as exc:
                    log.warning(
                        "[SLIDES] Falha ao isolar pagina %d para Vision: %s",
                        global_page_num,
                        sanitize_exception(exc),
                    )
                    continue

                if current_batch and (
                    len(current_batch) >= max_vision_pages_per_call
                    or (current_bytes + len(page_bytes)) > max_vision_batch_bytes
                ):
                    batches.append(current_batch)
                    current_batch = []
                    current_bytes = 0

                current_batch.append((local_idx, global_page_num, page_bytes))
                current_bytes += len(page_bytes)

            if current_batch:
                batches.append(current_batch)

            for batch in batches:
                payload = [(g_num, p_bytes) for _, g_num, p_bytes in batch]
                try:
                    vision_map = gemini_client.extract_slides_vision_batch(payload)
                except Exception as batch_exc:
                    log.warning(
                        "[SLIDES VISION] Lote de %d pag(s) falhou (%s) -> tentando individualmente.",
                        len(batch),
                        sanitize_exception(batch_exc),
                    )
                    vision_map = {}
                    for _, g_num, p_bytes in batch:
                        try:
                            single_res = gemini_client.extract_slides_vision_batch([(g_num, p_bytes)])
                            vision_map.update(single_res)
                        except Exception as single_exc:
                            log.warning(
                                "[SLIDES VISION] Pagina %d sem extracao Vision: %s",
                                g_num,
                                sanitize_exception(single_exc),
                            )

                for local_idx, g_num, _ in batch:
                    recovered = (vision_map.get(g_num) or "").strip()
                    if recovered:
                        local_texts[local_idx] = recovered
                        total_vision_recovered += 1
                    # Se Vision retornou SLIDE_SEM_TEXTO ("") mas pypdf tinha título curto (<50 chars), preserva-o

        global_pages_text.extend(local_texts)

    log.info(
        "[SLIDES] Paginas totais=%d | digitais=%d | escaneadas_curtas=%d | recuperadas_vision=%d",
        len(global_pages_text),
        total_digital,
        total_vision_candidates,
        total_vision_recovered,
    )

    blocos = [
        f"--- Slide {num_pagina} ---\n{texto}\n\n"
        for num_pagina, texto in enumerate(global_pages_text, start=1)
        if texto
    ]
    texto_final = "".join(blocos)
    if not texto_final.strip():
        return (
            "AVISO: Nenhum conteúdo textual legível foi extraído dos slides (pypdf + Gemini Vision). "
            "O resumo será gerado exclusivamente com base na transcrição da aula."
        )
    return texto_final


# ==============================================================================
# DESCOBERTA HÍBRIDA NO GOOGLE DRIVE (D6) + JANELA DE ESTABILIZAÇÃO (>= 5 MIN)
# ==============================================================================


def _pick_first_id(mapping: dict[str, Any], candidate_keys: Sequence[str]) -> str:
    for key in candidate_keys:
        val = mapping.get(key)
        if isinstance(val, str):
            cleaned = val.strip()
            if (
                cleaned
                and not cleaned.startswith("PREENCHER_")
                and "[PENDENTE]" not in cleaned
            ):
                return cleaned
    return ""


def _resolve_existing_or_create_entrada_folder(
    drive_client: DriveClient,
    base_folder_id: str,
    sigla: str,
    sufixo: str,
) -> str:
    """Procura variantes `Entrada - {SIGLA}`, `Entrada {SIGLA}` ou `{SIGLA} - Entrada` antes de criar."""
    candidates = [
        f"Entrada{sufixo}",
        f"Entrada - {sigla}",
        f"Entrada {sigla}",
        f"{sigla} - Entrada",
    ]
    seen: set[str] = set()
    for folder_name in candidates:
        if folder_name in seen:
            continue
        seen.add(folder_name)
        matches = drive_client.find_files_by_name(
            base_folder_id,
            folder_name,
            mime_type=FOLDER_MIME_TYPE,
        )
        if matches:
            found_id = str(matches[0]["id"])
            register_mask(found_id)
            return found_id

    return drive_client.ensure_subfolder(base_folder_id, f"Entrada{sufixo}", create_if_missing=True) or ""


def parse_turmas_from_folders_json(
    raw_json: str,
    *,
    drive_client: DriveClient | None = None,
    target_turmas: Sequence[str] | None = None,
) -> list[TurmaTranscribeConfig]:
    """
    Analisa `MEDHELP_FOLDERS_JSON` para a Fase 2 com retrocompatibilidade integral com o
    segredo já cadastrado na Fase 1 (auto-descobrindo `Entrada - {SIGLA}` e
    `Transcricoes_Medicina - {SIGLA}` via `transcricoes_base_id` quando omitidos).
    """
    cleaned = (raw_json or "").strip()
    if not cleaned:
        raise TranscribeWorkerError("Variavel MEDHELP_FOLDERS_JSON ausente ou vazia.")

    register_json_masks(cleaned)
    try:
        parsed = json.loads(cleaned)
    except ValueError as err:
        raise TranscribeWorkerError("MEDHELP_FOLDERS_JSON nao contem JSON valido.") from err

    if not isinstance(parsed, dict):
        raise TranscribeWorkerError("MEDHELP_FOLDERS_JSON deve ser um objeto JSON por sigla de turma.")

    wanted = [t.strip().upper() for t in (target_turmas or list(DEFAULT_ROUTER.keys())) if t.strip()]
    configs: list[TurmaTranscribeConfig] = []

    for sigla in wanted:
        entry = parsed.get(sigla)
        if not isinstance(entry, dict) or entry.get("ativo") is False:
            continue

        defaults = DEFAULT_ROUTER.get(sigla, {"monitor": "Medhelp", "sufixo": f" - {sigla}"})
        monitor = str(entry.get("monitor") or defaults["monitor"]).strip()
        sufixo = str(entry.get("sufixo") or defaults["sufixo"])

        entrada_id = _pick_first_id(
            entry,
            (
                "entrada_audios_id",
                "entrada_aulas_id",
                "audios_entrada_id",
                "ID_PASTA_ENTRADA_AUDIOS",
            ),
        )
        txt_id = _pick_first_id(
            entry,
            (
                "transcricoes_txt_id",
                "transcricoes_entrada_id",
                "pasta_saida_txt_id",
                "ID_PASTA_ENTRADA_TXT",
                "ID_PASTA_ENTRADA",
            ),
        )
        arq_audios_id = _pick_first_id(
            entry,
            (
                "audios_arquivados_id",
                "entrada_arquivados_id",
                "ID_PASTA_ARQUIVADOS_AUDIOS",
            ),
        )
        base_id = _pick_first_id(entry, ("transcricoes_base_id", "base_folder_id"))

        if base_id and drive_client is not None:
            if not entrada_id:
                entrada_id = _resolve_existing_or_create_entrada_folder(
                    drive_client, base_id, sigla, sufixo
                )
            if not txt_id:
                txt_id = (
                    drive_client.ensure_subfolder(
                        base_id,
                        f"Transcricoes_Medicina{sufixo}",
                        create_if_missing=True,
                    )
                    or ""
                )

        if entrada_id and txt_id:
            configs.append(
                TurmaTranscribeConfig(
                    sigla=sigla,
                    monitor=monitor,
                    entrada_audios_id=entrada_id,
                    transcricoes_txt_id=txt_id,
                    audios_arquivados_id=arq_audios_id or None,
                )
            )

    return configs


def resolve_target_turmas(
    cli_turma: str | None = None,
    *,
    env: dict[str, str] | None = None,
) -> list[str]:
    source = env if env is not None else os.environ
    known = tuple(DEFAULT_ROUTER.keys())

    for candidate in (cli_turma, source.get("INPUT_TURMA")):
        val = (candidate or "").strip().upper()
        if val and val != "TODAS":
            if val not in known:
                raise TranscribeWorkerError(f"Turma '{val}' invalida. Use TODAS, UNDB ou CEUMA.")
            return [val]

    dispatch_raw = (source.get("DISPATCH_TURMAS_JSON") or "").strip()
    if dispatch_raw and dispatch_raw.lower() != "null":
        try:
            parsed = json.loads(dispatch_raw)
            if isinstance(parsed, list):
                valid = [str(t).strip().upper() for t in parsed if str(t).strip().upper() in known]
                if valid:
                    return list(dict.fromkeys(valid))
        except ValueError:
            pass

    return list(known)


def discover_stabilized_lessons(
    turma_cfg: TurmaTranscribeConfig,
    drive_client: DriveClient,
     stats: TranscribeBatchStats,
    *,
    now_epoch: float | None = None,
    min_age_seconds: int = DEFAULT_STABILIZATION_SECONDS,
    logger: logging.Logger | None = None,
) -> list[LessonJob]:
    """
    Varre a pasta `Entrada - {TURMA}` implementando a convenção híbrida (D6) e a
    janela de estabilização `>= 5 min` (`min_age_seconds`, padrão `300s`):
      - Áudio solto na raiz -> `LessonJob(kind="loose_audio")`
      - Subpasta na raiz -> `LessonJob(kind="subfolder")` com áudios e PDFs ordenados naturalmente
    """
    log = logger or logging.getLogger("medhelp.worker")
    now_ts = time.time() if now_epoch is None else float(now_epoch)
    min_age = max(0, int(min_age_seconds))

    root_items = drive_client.list_files(
        turma_cfg.entrada_audios_id,
        fields=DRIVE_LIST_FIELDS,
    )

    jobs: list[LessonJob] = []

    for item in root_items:
        item_id = str(item.get("id") or "").strip()
        name = unicodedata.normalize("NFC", str(item.get("name") or "").strip())
        mime = str(item.get("mimeType") or "").strip()
        if not item_id or is_hidden_or_temp_name(name):
            continue

        register_filename_masks(name)
        anon_tag = anonymize_item(f"{turma_cfg.sigla}:{name}")

        # ── CASO B: SUBPASTA COMPOSTA (2+ partes de áudio e/ou PDF de slides) ──
        if mime == FOLDER_MIME_TYPE:
            children = drive_client.list_files(item_id, fields=DRIVE_LIST_FIELDS)
            visible_children = [
                ch
                for ch in children
                if not is_hidden_or_temp_name(str(ch.get("name") or ""))
            ]
            for ch in visible_children:
                register_filename_masks(str(ch.get("name") or ""))

            timestamps: list[float] = []
            folder_ts = extract_item_latest_timestamp(item)
            if folder_ts is not None:
                timestamps.append(folder_ts)

            has_zero_byte_file = False
            audio_children: list[dict[str, Any]] = []
            pdf_children: list[dict[str, Any]] = []

            for ch in visible_children:
                ch_name = unicodedata.normalize("NFC", str(ch.get("name") or "").strip())
                ch_mime = str(ch.get("mimeType") or "")
                if ch_mime == FOLDER_MIME_TYPE:
                    continue

                ch_ts = extract_item_latest_timestamp(ch)
                if ch_ts is not None:
                    timestamps.append(ch_ts)

                ch_size_raw = ch.get("size")
                if ch_size_raw is not None and int(ch_size_raw) <= 0:
                    has_zero_byte_file = True

                ext = get_lowercase_ext(ch_name)
                if ext in SUPPORTED_AUDIO_EXTENSIONS:
                    audio_children.append(ch)
                elif ext in SUPPORTED_SLIDE_EXTENSIONS:
                    pdf_children.append(ch)

            latest_ts = max(timestamps) if timestamps else now_ts
            age_sec = max(0.0, now_ts - latest_ts)

            if has_zero_byte_file or age_sec < min_age:
                stats.aguardando_estabilizacao += 1
                log.info(
                    "[%s] Subpasta %s aguardando estabilizacao (idade=%ds < %ds ou upload 0B).",
                    turma_cfg.sigla,
                    anon_tag,
                    int(age_sec),
                    min_age,
                )
                continue

            if not audio_children:
                stats.ignorados += 1
                log.warning(
                    "[%s] Subpasta %s ignorada (0 arquivos de audio encontrados; mantida intacta).",
                    turma_cfg.sigla,
                    anon_tag,
                )
                continue

            audio_children.sort(key=lambda f: natural_sort_key(str(f.get("name") or "")))
            pdf_children.sort(key=lambda f: natural_sort_key(str(f.get("name") or "")))

            jobs.append(
                LessonJob(
                    kind="subfolder",
                    raw_name=name,
                    root_item_id=item_id,
                    audio_files=audio_children,
                    pdf_files=pdf_children,
                    latest_activity_ts=latest_ts,
                )
            )
            continue

        # ── CASO A: ARQUIVO SOLTO NA RAIZ ──
        ext = get_lowercase_ext(name)
        if ext in SUPPORTED_AUDIO_EXTENSIONS:
            size_val = int(item.get("size") or 0)
            item_ts = extract_item_latest_timestamp(item)
            latest_ts = item_ts if item_ts is not None else now_ts
            age_sec = max(0.0, now_ts - latest_ts)

            if size_val <= 0 or age_sec < min_age:
                stats.aguardando_estabilizacao += 1
                log.info(
                    "[%s] Audio solto %s aguardando estabilizacao (idade=%ds < %ds, size=%dB).",
                    turma_cfg.sigla,
                    anon_tag,
                    int(age_sec),
                    min_age,
                    size_val,
                )
                continue

            jobs.append(
                LessonJob(
                    kind="loose_audio",
                    raw_name=strip_known_audio_extension(name),
                    root_item_id=item_id,
                    audio_files=[item],
                    pdf_files=[],
                    latest_activity_ts=latest_ts,
                )
            )
        elif ext in SUPPORTED_SLIDE_EXTENSIONS:
            stats.ignorados += 1
            log.warning(
                "[%s] PDF solto %s na raiz ignorado (D6: agrupe slides + audio dentro de uma subpasta).",
                turma_cfg.sigla,
                anon_tag,
            )
        else:
            stats.ignorados += 1
            log.info(
                "[%s] Item %s com extensao nao suportada (%s) ignorado.",
                turma_cfg.sigla,
                anon_tag,
                ext or "sem_ext",
            )

    jobs.sort(key=lambda j: natural_sort_key(j.raw_name))
    return jobs


# ==============================================================================
# WEBHOOK DOWNSTREAM -> AUTOMACAO-TRANSCRICOES (APPS SCRIPT)
# ==============================================================================


def acionar_webhook_transcricoes(
    webhook_url: str,
    *,
    webhook_secret: str | None = None,
    turmas_processadas: Sequence[str] | None = None,
    http_client: httpx.Client | None = None,
    timeout_sec: float = 30.0,
    max_retries: int = 3,
    base_delay: float = 1.5,
    sleep_fn: Callable[[float], None] = time.sleep,
    logger: logging.Logger | None = None,
) -> bool:
    """
    Aciona o endpoint `doPost` do `automacao-transcricoes` (seguindo `302 -> GET` do Apps Script)
    com Exponential Backoff + Full Jitter e validação do JSON `status in ('agendado', 'sucesso')`.
    """
    log = logger or logging.getLogger("medhelp.worker")
    url = (webhook_url or "").strip()
    if not url:
        log.warning("[WEBHOOK] GAS_WEBHOOK_TRANSCRICOES_URL nao configurada; disparo pulado.")
        return False

    register_mask(url)
    secret = (webhook_secret or "").strip()
    if secret:
        register_mask(secret)

    payload: dict[str, Any] = {"origem": "github-actions-transcribe"}
    if turmas_processadas:
        payload["turmas"] = list(turmas_processadas)
    if secret:
        payload["token"] = secret

    owns_client = http_client is None
    client = http_client or httpx.Client(
        follow_redirects=True,
        timeout=httpx.Timeout(timeout_sec, connect=15.0),
    )

    try:
        for attempt in range(max(1, max_retries)):
            try:
                resp = client.post(url, json=payload)
                code = resp.status_code

                if code == 200:
                    try:
                        body = resp.json()
                    except ValueError:
                        log.error("[WEBHOOK] HTTP 200 sem JSON valido (verifique implantacao Web App do GAS).")
                        return False

                    status = str(body.get("status") or "").strip().lower()
                    if status in ("agendado", "sucesso"):
                        log.info("[WEBHOOK] automacao-transcricoes acionado com sucesso (status=%s).", status)
                        return True

                    log.error("[WEBHOOK] Apps Script rejeitou o disparo (status=%s).", status or "desconhecido")
                    return False

                if code in (429, 500, 502, 503, 504) and attempt + 1 < max_retries:
                    delay = random.uniform(0.5, max(0.8, base_delay * (2**attempt)))
                    log.warning(
                        "[WEBHOOK RETRY] HTTP %d na tentativa %d/%d -> aguardando %.2fs.",
                        code,
                        attempt + 1,
                        max_retries,
                        delay,
                    )
                    sleep_fn(delay)
                    continue

                log.error("[WEBHOOK] Falha HTTP %d ao acionar automacao-transcricoes.", code)
                return False

            except httpx.HTTPError as err:
                if attempt + 1 < max_retries:
                    delay = random.uniform(0.5, max(0.8, base_delay * (2**attempt)))
                    log.warning(
                        "[WEBHOOK RETRY] Excecao de rede na tentativa %d/%d (%s) -> aguardando %.2fs.",
                        attempt + 1,
                        max_retries,
                        sanitize_exception(err),
                        delay,
                    )
                    sleep_fn(delay)
                    continue
                log.error("[WEBHOOK] Falha definitiva de rede ao acionar GAS: %s", sanitize_exception(err))
                return False
    finally:
        if owns_client:
            client.close()

    return False


# ==============================================================================
# ORQUESTRADOR DE LOTE POR TURMA
# ==============================================================================


def transcrever_fatia_com_fallback(
    mp3_path: str,
    *,
    prompt_whisper: str,
    groq_client: GroqWhisperClient | None,
    gemini_client: GeminiFlashClient | None,
    stats: TranscribeBatchStats,
    logger: logging.Logger | None = None,
) -> str:
    """Transcreve uma fatia `.mp3` via Groq Whisper e cai automaticamente para Gemini Audio."""
    log = logger or logging.getLogger("medhelp.worker")

    if groq_client is not None and groq_client.is_available:
        try:
            texto = groq_client.transcribe_chunk(mp3_path, prompt_whisper=prompt_whisper)
            stats.fatias_groq += 1
            return texto
        except GroqQuotaOrUnavailableError as groq_err:
            if gemini_client is None:
                raise
            log.warning(
                "[%s] Fallback acionado para Gemini Audio (%s).",
                stats.turma,
                sanitize_exception(groq_err),
            )

    if gemini_client is None:
        raise TranscribeWorkerError(
            "Nenhum motor de transcricao disponivel (Groq indisponivel e GEMINI_API_KEY ausente)."
        )

    texto_fallback = gemini_client.transcribe_audio_chunk(mp3_path, prompt_whisper=prompt_whisper)
    stats.fatias_gemini_fallback += 1
    return texto_fallback


def processar_aula_job(
    job: LessonJob,
    turma_cfg: TurmaTranscribeConfig,
    drive_client: DriveClient,
    groq_client: GroqWhisperClient | None,
    gemini_client: GeminiFlashClient | None,
    stats: TranscribeBatchStats,
    *,
    dry_run: bool = False,
    force: bool = False,
    existing_txt_names: set[str] | None = None,
    max_chunk_sec: float = MAX_CHUNK_SECONDS,
    overlap_sec: float = CHUNK_OVERLAP_SECONDS,
    ffmpeg_bin: str = "ffmpeg",
    ffprobe_bin: str = "ffprobe",
    logger: logging.Logger | None = None,
) -> bool:
    """
    Executa o pipeline completo de uma única aula em diretório `/tmp` isolado:
      1. Verifica deduplicação em `Transcricoes_Medicina` (salvo `force=True`).
      2. Baixa PDFs de slides (se houver) -> `pypdf` + Gemini Flash Vision (`< 50` chars).
      3. Gera `prompt_whisper` automático (`~35` termos médicos) via Gemini Flash.
      4. Baixa cada parte de áudio -> `ffprobe` + `ffmpeg` (`.mp3` mono 64k, `<= 20 min`, overlap `5s`).
      5. Transcreve cada fatia via Groq `whisper-large-v3-turbo` (fallback Gemini Audio),
         deduplica fronteiras de `5s` e une múltiplas gravações com `SEPARADOR_PARTES`.
      6. Faz upload atômico verificado (`size` + `md5Checksum`) do `.txt` no Drive.
      7. Só após confirmação MD5 do `.txt`, arquiva ou envia o item de entrada à Lixeira.
    """
    log = logger or logging.getLogger("medhelp.worker")
    t0 = time.monotonic()

    nome_saida_formatado = formatar_nome_saida(job.raw_name)
    txt_filename = f"{nome_saida_formatado}.txt"
    register_filename_masks(nome_saida_formatado)
    register_filename_masks(txt_filename)
    anon_tag = anonymize_item(f"{turma_cfg.sigla}:{nome_saida_formatado}")

    if existing_txt_names is not None and txt_filename in existing_txt_names and not force:
        log.info(
            "[%s] %s ja possui .txt pendente na fila de resumos -> arquivando entrada duplicada.",
            turma_cfg.sigla,
            anon_tag,
        )
        if not dry_run:
            _finalizar_item_entrada_drive(job, turma_cfg, drive_client)
        stats.ignorados += 1
        return False

    work_dir = tempfile.mkdtemp(prefix="medhelp_transcribe_")
    try:
        # Passo 1: Slides (pypdf + Gemini Flash Vision seletivo)
        local_pdfs: list[str] = []
        for idx_pdf, pdf_meta in enumerate(job.pdf_files, start=1):
            local_pdf = os.path.join(work_dir, f"slides_{idx_pdf:02d}.pdf")
            drive_client.download_file_to_path(str(pdf_meta["id"]), local_pdf)
            local_pdfs.append(local_pdf)

        texto_slides = extrair_texto_slides_pdfs(
            local_pdfs,
            gemini_client,
            logger=log,
        )

        # Passo 2: Priming lexical automático (~35 termos médicos)
        if gemini_client is not None:
            prompt_whisper = gemini_client.generate_whisper_priming(job.raw_name, texto_slides)
        else:
            prompt_whisper = normalizar_prompt_whisper(None, job.raw_name)

        # Passo 3: Download, fatiamento FFmpeg e transcrição de cada parte de áudio
        nomes_audios_origem: list[str] = []
        textos_partes: list[str] = []
        duracao_total_seg = 0.0
        total_fatias_aula = 0

        for idx_audio, audio_meta in enumerate(job.audio_files, start=1):
            orig_name = unicodedata.normalize("NFC", str(audio_meta.get("name") or f"parte_{idx_audio}.m4a"))
            register_filename_masks(orig_name)
            nomes_audios_origem.append(orig_name)

            ext = get_lowercase_ext(orig_name) or ".m4a"
            local_audio_in = os.path.join(work_dir, f"raw_part_{idx_audio:02d}{ext}")
            drive_client.download_file_to_path(str(audio_meta["id"]), local_audio_in)

            slices_dir = os.path.join(work_dir, f"slices_part_{idx_audio:02d}")
            duracao_parte, fatias_mp3 = preparar_fatias_audio_ffmpeg(
                local_audio_in,
                slices_dir,
                part_index=idx_audio,
                max_chunk_sec=max_chunk_sec,
                overlap_sec=overlap_sec,
                ffmpeg_bin=ffmpeg_bin,
                ffprobe_bin=ffprobe_bin,
            )
            duracao_total_seg += duracao_parte
            total_fatias_aula += len(fatias_mp3)

            # Remove o áudio bruto original da parte logo após fatiar para economizar /tmp no runner
            try:
                os.remove(local_audio_in)
            except OSError:
                pass

            fatias_transcritas: list[str] = []
            for mp3_chunk in fatias_mp3:
                chunk_txt = transcrever_fatia_com_fallback(
                    mp3_chunk,
                    prompt_whisper=prompt_whisper,
                    groq_client=groq_client,
                    gemini_client=gemini_client,
                    stats=stats,
                    logger=log,
                )
                if chunk_txt:
                    fatias_transcritas.append(chunk_txt)

            texto_parte_unificado = mesclar_transcricoes_com_overlap(fatias_transcritas)
            textos_partes.append(texto_parte_unificado)

        transcricao_completa = SEPARADOR_PARTES.join(t for t in textos_partes if t).strip()
        if not transcricao_completa:
            raise TranscribeWorkerError("Transcricao resultou em 0 caracteres uteis.")

        payload_txt = montar_payload(
            transcricao=transcricao_completa,
            slides=texto_slides,
            nomes_audios=nomes_audios_origem,
            duracao_segundos_total=duracao_total_seg,
        )

        local_txt_path = os.path.join(work_dir, "output_payload.txt")
        with open(local_txt_path, "w", encoding="utf-8") as f:
            f.write(payload_txt)
            f.flush()
            os.fsync(f.fileno())

        txt_bytes_len = os.path.getsize(local_txt_path)
        elapsed = time.monotonic() - t0

        if dry_run:
            stats.processados += 1
            log.info(
                "[%s][DRY-RUN] %s validado (%s | partes=%d | fatias=%d | slides_pdfs=%d | txt=%dB em %.2fs).",
                turma_cfg.sigla,
                anon_tag,
                job.kind,
                len(job.audio_files),
                total_fatias_aula,
                len(job.pdf_files),
                txt_bytes_len,
                elapsed,
            )
            return True

        # Passo 4: Upload atômico Create-Verify-Then-Swap (size + MD5) na fila de resumos
        drive_client.upload_file_atomic(
            local_txt_path,
            turma_cfg.transcricoes_txt_id,
            txt_filename,
            mime_type="text/plain",
            min_bytes=MIN_TXT_UPLOAD_BYTES,
            replace_existing=True,
        )
        if existing_txt_names is not None:
            existing_txt_names.add(txt_filename)

        # Passo 5: Limpeza/arquivamento atômico da entrada APENAS após o .txt estar salvo e verificado
        _finalizar_item_entrada_drive(job, turma_cfg, drive_client)

        stats.processados += 1
        log.info(
            "[%s] %s concluido (%s | partes=%d | fatias=%d | slides_pdfs=%d | duracao_aula=%ds | txt=%dB em %.2fs).",
            turma_cfg.sigla,
            anon_tag,
            job.kind,
            len(job.audio_files),
            total_fatias_aula,
            len(job.pdf_files),
            int(duracao_total_seg),
            txt_bytes_len,
            elapsed,
        )
        return True

    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def _finalizar_item_entrada_drive(
    job: LessonJob,
    turma_cfg: TurmaTranscribeConfig,
    drive_client: DriveClient,
) -> None:
    """Move o áudio solto ou a subpasta da aula para `audios_arquivados_id` (ou Lixeira 30 dias)."""
    if turma_cfg.audios_arquivados_id:
        drive_client.move_file_atomic(
            job.root_item_id,
            turma_cfg.audios_arquivados_id,
            filename=job.raw_name if job.kind == "subfolder" else None,
            source_folder_id=turma_cfg.entrada_audios_id,
            replace_existing_in_dest=True,
        )
    else:
        drive_client.trash_file(job.root_item_id)


def processar_turma_drive(
    turma_cfg: TurmaTranscribeConfig,
    drive_client: DriveClient,
    groq_client: GroqWhisperClient | None,
    gemini_client: GeminiFlashClient | None,
    *,
    dry_run: bool = False,
    force: bool = False,
    min_age_seconds: int = DEFAULT_STABILIZATION_SECONDS,
    now_epoch: float | None = None,
    max_chunk_sec: float = MAX_CHUNK_SECONDS,
    overlap_sec: float = CHUNK_OVERLAP_SECONDS,
    ffmpeg_bin: str = "ffmpeg",
    ffprobe_bin: str = "ffprobe",
    logger: logging.Logger | None = None,
) -> TranscribeBatchStats:
    """Varre e transcreve todas as aulas estabilizadas pendentes de uma turma."""
    log = logger or logging.getLogger("medhelp.worker")
    stats = TranscribeBatchStats(turma=turma_cfg.sigla)

    jobs = discover_stabilized_lessons(
        turma_cfg,
        drive_client,
        stats,
        now_epoch=now_epoch,
        min_age_seconds=min_age_seconds,
        logger=log,
    )

    if not jobs:
        log.info(
            "[%s] 0 aulas estabilizadas prontas (aguardando=%d | ignorados=%d).",
            turma_cfg.sigla,
            stats.aguardando_estabilizacao,
            stats.ignorados,
        )
        return stats

    existing_txts = drive_client.list_files(turma_cfg.transcricoes_txt_id, name_suffix=".txt")
    existing_txt_names = {
        unicodedata.normalize("NFC", str(item.get("name") or "").strip())
        for item in existing_txts
        if int(item.get("size") or 0) >= MIN_TXT_UPLOAD_BYTES
    }

    log.info("[%s] Iniciando lote: %d aula(s) estabilizada(s).", turma_cfg.sigla, len(jobs))

    for job in jobs:
        anon_tag = anonymize_item(f"{turma_cfg.sigla}:{formatar_nome_saida(job.raw_name)}")
        try:
            processar_aula_job(
                job,
                turma_cfg,
                drive_client,
                groq_client,
                gemini_client,
                stats,
                dry_run=dry_run,
                force=force,
                existing_txt_names=existing_txt_names,
                max_chunk_sec=max_chunk_sec,
                overlap_sec=overlap_sec,
                ffmpeg_bin=ffmpeg_bin,
                ffprobe_bin=ffprobe_bin,
                logger=log,
            )
        except (DriveError, TranscribeWorkerError, OSError, Exception) as err:
            stats.falhas += 1
            log.error(
                "[%s] Falha ao transcrever %s (mantido na pasta de entrada para retry): %s",
                turma_cfg.sigla,
                anon_tag,
                sanitize_exception(err),
            )

    log.info(
        "[%s] Resumo da turma: processados=%d | aguardando=%d | ignorados=%d | falhas=%d | fatias_groq=%d | fatias_gemini=%d",
        turma_cfg.sigla,
        stats.processados,
        stats.aguardando_estabilizacao,
        stats.ignorados,
        stats.falhas,
        stats.fatias_groq,
        stats.fatias_gemini_fallback,
    )
    return stats


# ==============================================================================
# CLI & ENTRYPOINT PRINCIPAL
# ==============================================================================


def _parse_bool_env(value: str | None) -> bool:
    return (value or "").strip().lower() in ("1", "true", "yes", "on")


def _parse_int_env(value: str | None, default: int) -> int:
    raw = (value or "").strip()
    if not raw:
        return default
    try:
        return max(0, int(raw))
    except ValueError:
        return default


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Medhelp Transcribe Cloud Worker (Groq Whisper + Gemini Flash + Google Drive API v3)"
    )
    parser.add_argument(
        "--turma",
        default=None,
        help="Turma alvo: TODAS, UNDB ou CEUMA (padrao: INPUT_TURMA / DISPATCH_TURMAS_JSON ou TODAS)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Executa extracao/fatiamento/transcricao local sem gravar .txt, sem limpar entrada e sem acionar webhook",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Reprocessa aula mesmo se ja existir .txt homonimo pendente na pasta Transcricoes_Medicina",
    )
    parser.add_argument(
        "--min-age-seconds",
        type=int,
        default=None,
        help=f"Janela minima de estabilizacao em segundos (padrao: {DEFAULT_STABILIZATION_SECONDS}s = 5 min)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    logger = configure_safe_logging()
    t_start = time.monotonic()

    args = build_arg_parser().parse_args(list(argv) if argv is not None else None)
    dry_run = bool(args.dry_run or _parse_bool_env(os.environ.get("INPUT_DRY_RUN")))
    force = bool(args.force or _parse_bool_env(os.environ.get("INPUT_FORCE")))
    min_age_seconds = (
        max(0, args.min_age_seconds)
        if args.min_age_seconds is not None
        else _parse_int_env(os.environ.get("INPUT_MIN_AGE_SECONDS"), DEFAULT_STABILIZATION_SECONDS)
    )

    for required_bin in ("ffmpeg", "ffprobe"):
        if not shutil.which(required_bin):
            logger.error("Binario obrigatorio ausente no container/host: %s", required_bin)
            return 1

    groq_client: GroqWhisperClient | None = None
    try:
        target_turmas = resolve_target_turmas(args.turma)
        drive_client = DriveClient.from_env(logger=logger)
        turmas_cfg = parse_turmas_from_folders_json(
            os.environ.get("MEDHELP_FOLDERS_JSON", ""),
            drive_client=drive_client,
            target_turmas=target_turmas,
        )
        if not turmas_cfg:
            logger.error(
                "Nenhuma turma configurada com pastas validas de entrada/saida (%s).",
                ",".join(target_turmas),
            )
            return 1

        groq_key = (os.environ.get("GROQ_API_KEY") or "").strip()
        gemini_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
        if not groq_key and not gemini_key:
            logger.error("Credenciais ausentes: configure GROQ_API_KEY e GEMINI_API_KEY.")
            return 1

        groq_client = GroqWhisperClient(groq_key, logger=logger) if groq_key else None
        gemini_client = GeminiFlashClient.from_env(logger=logger) if gemini_key else None

    except Exception as err:
        if groq_client is not None:
            groq_client.close()
        logger.error("Falha na inicializacao do transcribe_worker: %s", sanitize_exception(err))
        return 1

    logger.info(
        "Iniciando transcribe_worker | turmas=%s | dry_run=%s | force=%s | min_age=%ds | groq=%s | gemini=%s",
        ",".join(c.sigla for c in turmas_cfg),
        dry_run,
        force,
        min_age_seconds,
        bool(groq_client),
        bool(gemini_client),
    )

    total_proc = 0
    total_wait = 0
    total_ign = 0
    total_fail = 0
    turmas_com_novos_txts: list[str] = []

    try:
        for cfg in turmas_cfg:
            try:
                st = processar_turma_drive(
                    cfg,
                    drive_client,
                    groq_client,
                    gemini_client,
                    dry_run=dry_run,
                    force=force,
                    min_age_seconds=min_age_seconds,
                    logger=logger,
                )
                total_proc += st.processados
                total_wait += st.aguardando_estabilizacao
                total_ign += st.ignorados
                total_fail += st.falhas
                if st.processados > 0:
                    turmas_com_novos_txts.append(cfg.sigla)
            except Exception as err:
                total_fail += 1
                logger.error("[%s] Erro fatal na varredura da turma: %s", cfg.sigla, sanitize_exception(err))

        if total_proc > 0 and not dry_run:
            webhook_ok = acionar_webhook_transcricoes(
                os.environ.get("GAS_WEBHOOK_TRANSCRICOES_URL", ""),
                webhook_secret=os.environ.get("WEBHOOK_SECRET", ""),
                turmas_processadas=turmas_com_novos_txts,
                logger=logger,
            )
            if not webhook_ok and (os.environ.get("GAS_WEBHOOK_TRANSCRICOES_URL") or "").strip():
                logger.warning(
                    "[WEBHOOK] O disparo imediato falhou; os .txt permanecem seguros na fila do Drive para o trigger periodico do GAS."
                )
    finally:
        if groq_client is not None:
            groq_client.close()

    elapsed_total = time.monotonic() - t_start
    logger.info(
        "Ciclo transcribe_worker finalizado em %.2fs | processados=%d | aguardando=%d | ignorados=%d | falhas=%d",
        elapsed_total,
        total_proc,
        total_wait,
        total_ign,
        total_fail,
    )
    return 1 if total_fail > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
