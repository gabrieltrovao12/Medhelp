#!/usr/bin/env python3
"""
tutoria/schemas.py — Constantes, prompts OCANES, schemas Pydantic, exceções e helpers puros.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import json
import os
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Sequence

import pydantic

from common.folders_config import build_default_router, parse_bool_flag
from common.gemini_client import (
    DEFAULT_GEMINI_FLASH_MODELS,
    GEMINI_HTTP_TIMEOUT_MS,
    BaseGeminiFlashClient,
    GeminiApiFatalError,
    build_medical_safety_settings as _build_medical_safety_settings,
    extract_gemini_status_code as _extract_gemini_status_code,
)
from common.log_guard import SafeDiagnosticError

# ==============================================================================
# CONFIGURAÇÕES E CONSTANTES CENTRALIZADAS
# ==============================================================================

TAMANHO_MINIMO_PDF_BYTES: int = 1024

CONFIG_FILENAME: str = "config.json"
OFFSETS_FILENAME: str = "offsets.json"
SESSAO_FILENAME: str = "sessao.json"
PREVIEW_FILENAME: str = "PREVIEW.md"
SAIDA_FOLDER_NAME: str = "saida"

DEFAULT_ROUTER: dict[str, dict[str, str]] = build_default_router(include_tutoria_anchor=True)

DRIVE_LIST_FIELDS: str = (
    "id, name, mimeType, size, md5Checksum, createdTime, modifiedTime, parents"
)

# Alias retrocompatível unificado sobre common/gemini_client.py (Passo 44.6)
TutoriaGeminiClient = BaseGeminiFlashClient

_PART_BOOK_RE = re.compile(
    r"^(.*?)[-_ (\[]*(?:parte|part|pt\.?|vol(?:ume)?\.?)[-_ .#]*(\d+)([\])\-_ ]*.*\.pdf)$",
    re.IGNORECASE,
)
_LATER_PART_BOOK_RE = re.compile(
    r"(?:[-_ (\[]+|\b)(?:parte|part|pt\.?|vol(?:ume)?\.?)[-_ .#]*0*(?:[2-9]\d*|[1-9]\d+)(?:[\])\-_ .]|\.pdf$)",
    re.IGNORECASE,
)


def parse_book_part_info(filename: str) -> tuple[str, int] | None:
    """
    Extrai `(chave_familia_limpa, indice_parte_int)` de PDFs fatiados
    (ex.: `'Guyton - Parte 01.pdf'` -> `('guyton', 1)`, `'Robbins (Pt 02).pdf'` -> `('robbins', 2)`).
    Retorna `None` se o arquivo não for parte/volume numerado.
    """
    raw = normalizar_nfc(str(filename or "").strip())
    if not raw:
        return None
    candidate = raw if raw.lower().endswith(".pdf") else f"{raw}.pdf"
    m = _PART_BOOK_RE.match(candidate)
    if not m:
        return None
    prefix_raw = re.sub(r"[-_ (\[]+$", "", m.group(1) or "").strip()
    family_key = _limpar_para_busca(prefix_raw)
    if not family_key:
        return None
    try:
        part_idx = int(m.group(2))
    except (TypeError, ValueError):
        return None
    if part_idx <= 0:
        return None
    return family_key, part_idx


def is_later_book_part(filename: str) -> bool:
    """Retorna `True` somente quando o arquivo é Parte/Volume >= 2 (imune a `'parte 01'`)."""
    info = parse_book_part_info(filename)
    return bool(info is not None and info[1] >= 2)
_GENERATED_OBJ_PDF_RE = re.compile(
    r"^objetivo\s+[0-9a-zA-Z+\-_ ]+\.pdf$",
    re.IGNORECASE,
)
_GENERATED_COMPLETO_PDF_RE = re.compile(
    r"(?:—|–|-)\s*completo\.pdf$",
    re.IGNORECASE,
)
_DRIVE_FOLDER_URL_RE = re.compile(r"/folders/([A-Za-z0-9_-]{16,})")
_DRIVE_ID_DIRECT_RE = re.compile(r"^[A-Za-z0-9_-]{20,}$")


# ==============================================================================
# PROMPTS OCANES ISOLADOS (ZERO PERSONAS — VERDADE TERRESTRE ESTRITA)
# ==============================================================================

SYSTEM_PROMPT_CONVERSAO: str = """[O] OBJETIVO
Converter o roteiro de tutoria médica gerado no NotebookLM para uma estrutura JSON estritamente tipada, sintetizando subtópicos de estudo e extraindo as páginas citadas em cada corte.

[C] CONTEXTO
- Entrada: Roteiro bruto de objetivos e cortes gerado no NotebookLM ou digitado.
- Arquivos disponíveis no Drive:
{lista_arquivos}

[A] AÇÕES
1. NUMERAÇÃO, TÍTULO E PERGUNTA NORTEADORA:
   - Preserve a numeração original de cada objetivo em 2 dígitos ("01", "02", "03"...). Se um objetivo anterior for ignorado por "SEM COBERTURA", NÃO renumere os objetivos seguintes. Só atribua numeração sequencial se a entrada não trouxer números.
   - Resuma a pergunta norteadora em um "titulo" curto, direto e estético (máximo 70 caracteres).
   - Preserve a pergunta norteadora ORIGINAL E COMPLETA no campo "pergunta_completa", removendo eventuais comandos operacionais de busca (ex.: "-> APENAS Capítulo 14", "somente pp. 10–20").
2. MAPA DE SUBTÓPICOS DE ESTUDO (CHECKLIST):
   - A partir da "pergunta_completa", sintetize de 3 a 5 subtópicos essenciais e objetivos que delineiam os eixos conceituais do estudo (ex: "Epidemiologia e Fatores de Risco", "Fisiopatologia e Mecanismos Moleculares", "Manifestações Clínicas e Diagnóstico", "Manejo Terapêutico e Prevenção").
   - Atribua a lista de strings curtas ao campo "subtopicos".
3. MAPEAMENTO DE CORTES:
   - Para cada fonte citada no objetivo, identifique: "arquivo", "capitulo" (padronizado como "Capítulo X: [Título]" quando houver numeração capitular, ou o título da parte/eixo em diretrizes sem capítulos) e "secao".
   - O campo "arquivo" deve coincidir com o nome do arquivo PDF mais adequado na lista de arquivos disponíveis.
4. EXTRAÇÃO DIRETA DE INTERVALOS DE PÁGINAS E FLAGS (SEM CÁLCULOS DE OFFSET):
   - Se o corte indicar documento completo (ex.: "[COMPLETO]", "documento completo", "todas as páginas"): defina "documento_completo": true, "pagina_do_leitor": true e "intervalos": [].
   - Caso contrário, defina "documento_completo": false e extraia o(s) intervalo(s) citado(s) (ex.: "pp. 100–103" -> [{"inicio": 100, "fim": 103}]; página única "p. 250" -> [{"inicio": 250, "fim": 250}]).
   - Extraia EXATAMENTE os números inicial e final citados no roteiro. NÃO expanda página a página e NÃO realize soma ou subtração de offsets (a expansão e calibragem física são feitas deterministicamente em Python).
   - Defina "pagina_do_leitor" como true quando o corte indicar contagem do leitor ("do leitor", "sem numeração impressa") ou "documento_completo": true; caso contrário, defina como false.

[N] NORMAS
- Cada objetivo da tutoria deve ser mantido como um bloco independente. NÃO funda objetivos diferentes.
- O campo "objetivo" deve conter APENAS o identificador curto (ex: "01", "02", "03"), nunca a palavra "Objetivo".
- NÃO vaze instruções internas de recorte ("APENAS Capítulo X", "-> USAR PDF:...", "-> ADICIONAR PDF:...") para "titulo" ou "pergunta_completa".
- O campo "subtopicos" deve conter estritamente de 3 a 5 strings concisas, sem marcadores de checklist (ex: não use "•", "☐", "1.").
- Se um objetivo indicar "SEM COBERTURA", ignore-o no JSON final e preserve a numeração original dos demais objetivos.

[E] EXEMPLO
Input:
🎯 OBJETIVO 01: Como a anatomia e os mecanismos de defesa se relacionam com a PAC?
📚 Histologia Básica_parte2.pdf | Capítulo 17: Sistema Respiratório
📂 Árvore Brônquica | 📄 pp. 480–482

🎯 OBJETIVO 02: Epidemiologia local em 2026
⚠️ [SEM COBERTURA]

🎯 OBJETIVO 03: Manejo clínico da fibromialgia
📚 Diretriz_SBR_Fibromialgia_2025.pdf | Diretriz SBR 2025
📂 Documento Completo | 📄 [COMPLETO]

Output:
[
  {
    "objetivo": "01",
    "titulo": "Anatomia e Fisiopatologia da PAC",
    "pergunta_completa": "Como a anatomia e os mecanismos de defesa se relacionam com a PAC?",
    "subtopicos": [
      "Anatomia e Histologia da Árvore Respiratória",
      "Mecanismos de Defesa e Barreira Mucociliar",
      "Fisiopatologia da Invasão Pulmonar"
    ],
    "cortes": [
      {
        "arquivo": "Histologia Básica_parte2.pdf",
        "capitulo": "Capítulo 17: Sistema Respiratório",
        "secao": "Árvore Brônquica",
        "intervalos": [{"inicio": 480, "fim": 482}],
        "pagina_do_leitor": false,
        "documento_completo": false
      }
    ]
  },
  {
    "objetivo": "03",
    "titulo": "Manejo Clínico da Fibromialgia",
    "pergunta_completa": "Manejo clínico da fibromialgia",
    "subtopicos": [
      "Critérios Diagnósticos e Avaliação Clínica",
      "Terapia Não Farmacológica de Primeira Linha",
      "Farmacoterapia e Escalonamento Terapêutico"
    ],
    "cortes": [
      {
        "arquivo": "Diretriz_SBR_Fibromialgia_2025.pdf",
        "capitulo": "Diretriz SBR 2025",
        "secao": "Documento Completo",
        "intervalos": [],
        "pagina_do_leitor": true,
        "documento_completo": true
      }
    ]
  }
]

[S] SAÍDA
Retorne exclusivamente a lista JSON conforme o schema ObjetivoJSON."""

SYSTEM_PROMPT_PLANEJAR_VIDEOS: str = """[O] OBJETIVO
Fragmentar um Objetivo de Aprendizagem médico em termos de busca (queries) objetivos para localizar videoaulas técnicas no YouTube em Português.

[C] CONTEXTO
Entrada: título e descrição de um objetivo de aprendizado da graduação em medicina.

[A] AÇÕES
1. Decomponha o objetivo em seus eixos clínicos ou fisiopatológicos centrais.
2. Avalie se o eixo demanda suporte visual ou revisão estruturada em vídeo.
3. Quando o objetivo envolver múltiplas patologias, agentes ou classes farmacológicas distintas, gere um termo separado por entidade.
4. Formule cada termo de busca em Português técnico e direto.

[N] NORMAS
- PROIBIDO recomendar vídeos para objetivos puramente epidemiológicos ou burocráticos (retorne lista vazia).
- NUNCA inclua as palavras "medicina" ou "aula" nos termos (o sistema anexa automaticamente).
- Gere no máximo 2 termos por objetivo.
- Retorne exclusivamente JSON bruto compatível com o schema, sem blocos markdown.

[E] EXEMPLOS
Input: "Diagnóstico e Tratamento da Hipertensão Arterial Sistêmica"
Output: {"termos_busca": ["Hipertensão Arterial Sistêmica diagnóstico", "Hipertensão Arterial Sistêmica tratamento"]}

Input: "Dados epidemiológicos de dengue no Brasil em 2025"
Output: {"termos_busca": []}

[S] SAÍDA
Retorne apenas o objeto JSON conforme o schema PlanejamentoVideos."""

SYSTEM_PROMPT_CURADORIA_VIDEO: str = """[O] OBJETIVO
Selecionar, entre os candidatos rotulados por tier listados na entrada, a videoaula em Português de maior rigor técnico-científico para estudantes de medicina, ou retornar "NENHUM".

[C] CONTEXTO
Lista fechada de resultados da YouTube Data API v3 (>= 8 min) contendo Tier ([TIER 1 - CANAL PRIORITÁRIO] = cursinhos médicos consolidados e universidades/hospitais de referência; [TIER 2 - CANAL FALLBACK] = outros canais), ID, Título, Canal, Duração e Descrição. Nenhuma fonte externa existe.

[A] AÇÕES
1. Identifique o núcleo clínico/fisiopatológico do tema buscado.
2. Avalie primeiro as opções [TIER 1 - CANAL PRIORITÁRIO]: escolha obrigatoriamente uma opção [TIER 1] sempre que ela cobrir diretamente o núcleo do tema com rigor médico (preferindo durações entre 8 e 90 min frente a lives extensas > 90 min, salvo se apenas a longa cobrir adequadamente o tema).
3. Válvula de escape para [TIER 2 - CANAL FALLBACK]: selecione uma opção [TIER 2] SOMENTE se não houver nenhuma opção [TIER 1] na lista OU se todas as opções [TIER 1] forem tangenciais, genéricas demais ou inadequadas para o núcleo do tema, desde que o vídeo [TIER 2] tenha rigor técnico-científico para estudantes de Medicina.
4. Selecione o ID exato do melhor candidato e produza um título curto e limpo em Português.
5. Caso nenhuma opção seja técnica e em Português, defina `video_escolhido_id` como "NENHUM".

[N] NORMAS
- REJEITE conteúdos voltados a pacientes leigos, cortes virais (< 8 min) ou dicas genéricas.
- PROIBIDO selecionar vídeos em idioma estrangeiro (inglês, espanhol, etc.).
- ALUCINAÇÃO ZERO: o `video_escolhido_id` deve ser obrigatoriamente um dos IDs fornecidos na entrada ou "NENHUM".
- Retorne exclusivamente JSON bruto conforme o schema, sem blocos markdown.

[E] EXEMPLOS
Input: Tema "Fisiopatologia da ICC" com Opção 1 [TIER 1 - CANAL PRIORITÁRIO] (ID: "AbCdEf12345", Canal: "Estratégia MED", Duração: "28 min")
Output: {"video_escolhido_id": "AbCdEf12345", "titulo_formatado": "Fisiopatologia da Insuficiência Cardíaca"}

[S] SAÍDA
Retorne apenas o objeto JSON conforme o schema CuradoriaVideo."""


# ==============================================================================
# SCHEMAS PYDANTIC, DATACLASSES E EXCEÇÕES SEGURAS (D9)
# ==============================================================================

class IntervaloPaginas(pydantic.BaseModel):
    inicio: int
    fim: int


class CorteJSON(pydantic.BaseModel):
    arquivo: str
    capitulo: str
    secao: str
    intervalos: list[IntervaloPaginas]
    pagina_do_leitor: bool
    documento_completo: bool


class ObjetivoJSON(pydantic.BaseModel):
    objetivo: str
    titulo: str
    pergunta_completa: str
    subtopicos: list[str] | None = None
    cortes: list[CorteJSON]


class PlanejamentoVideos(pydantic.BaseModel):
    termos_busca: list[str]


class CuradoriaVideo(pydantic.BaseModel):
    video_escolhido_id: str
    titulo_formatado: str


class TutoriaWorkerError(SafeDiagnosticError):
    """Erro operacional controlado do tutoria_worker (seguro para logs públicos D9)."""


class TutoriaConfigError(TutoriaWorkerError):
    """Configuração de pastas, sessão ou roteiro ausente/inválida."""


class TutoriaValidationError(TutoriaWorkerError):
    """Erros de validação de cortes/páginas/arquivos (detalhados no PREVIEW.md privado)."""


class YouTubeQuotaError(TutoriaWorkerError):
    """Cota diária esgotada ou credencial recusada na YouTube Data API v3."""


@dataclass(frozen=True)
class TurmaTutoriaConfig:
    sigla: str
    monitor: str
    tutoria_base_id: str
    tutoria_livros_id: str
    tutoria_saida_id: str
    tutoria_sessoes_id: str | None = None


@dataclass(frozen=True)
class DriveBookEntry:
    file_id: str
    name: str
    source: str  # "session" | "library"
    size: int = 0
    local_name: str = ""

    def __post_init__(self) -> None:
        if not self.local_name:
            object.__setattr__(
                self,
                "local_name",
                sanitize_local_book_filename(self.name, file_id=self.file_id),
            )


@dataclass
class SessionParameters:
    turma: str
    modo: str  # "preview" | "gerar"
    pasta_sessao: str = ""
    pasta_saida: str = ""
    modulo_nome: str = ""
    problema_nome: str = ""
    fusoes: list[tuple[str, ...]] = field(default_factory=list)
    curar_videos: bool = True
    gerar_pdf_completo: bool = False
    incluir_indice_fontes: bool = True
    incluir_rodape_paginas: bool = True
    disparar_flashcards: bool = True
    forcar_reconversao: bool = False
    recurar_videos: bool = False
    dry_run: bool = False


@dataclass
class TutoriaExecutionResult:
    turma: str
    modo: str
    roteiro_convertido: bool = False
    objetivos_base: int = 0
    objetivos_efetivos: int = 0
    livros_catalogo: int = 0
    livros_baixados: int = 0
    videos_selecionados: int = 0
    erros_validacao: int = 0
    alertas_count: int = 0
    pdfs_gerados: list[str] = field(default_factory=list)
    sobras_saida: list[str] = field(default_factory=list)
    flashcards_webhook_disparado: bool = False
    flashcards_webhook_status: str = ""
    preview_markdown: str = ""


# ==============================================================================
# UTILITÁRIOS PUROS DE TEXTO, FUSÕES E FRONTMATTER
# ==============================================================================

def normalizar_nfc(texto: Any) -> Any:
    return unicodedata.normalize("NFC", texto) if isinstance(texto, str) else texto


def nome_legivel(arquivo: str) -> str:
    nome = re.sub(r"\.pdf$", "", os.path.basename(str(arquivo or "")), flags=re.IGNORECASE)
    return re.sub(r"[_\-]+", " ", nome).title()


def sanitizar_nome_arquivo(texto: Any) -> str:
    return re.sub(r'[\\/:*?"<>|]+', "-", str(texto or "")).strip()


def sanitize_local_book_filename(
    drive_name: str,
    *,
    used_names: set[str] | None = None,
    file_id: str = "",
) -> str:
    """
    Sanitiza o nome de um PDF do Google Drive para uso plano em `local_books_dir`
    (removendo `/`, `\\`, `NUL` e sequências `..` para impedir subdiretórios invisíveis
    a `os.listdir` ou path traversal no Lazy Book Cache), com resolução determinística de colisões.
    """
    raw = normalizar_nfc(str(drive_name or "").strip())
    raw_stem = raw[:-4] if raw.lower().endswith(".pdf") else raw
    safe_stem = re.sub(r"[\\/\x00]+", "-", raw_stem)
    safe_stem = re.sub(r"\.{2,}", ".", safe_stem)
    safe_stem = safe_stem.strip(" .-")
    if not safe_stem:
        digest = hashlib.sha256(f"{raw}:{file_id}".encode("utf-8")).hexdigest()[:8]
        safe = f"livro_{digest}.pdf"
    else:
        safe = f"{safe_stem}.pdf"

    if used_names is not None:
        candidate = safe
        stem, ext = os.path.splitext(safe)
        counter = 2
        while candidate.casefold() in used_names:
            if counter == 2 and file_id:
                short_id = hashlib.sha256(file_id.encode("utf-8")).hexdigest()[:6]
                candidate = f"{stem}_{short_id}{ext}"
            else:
                candidate = f"{stem}_{counter}{ext}"
            counter += 1
        used_names.add(candidate.casefold())
        return candidate
    return safe


def _is_generated_output_pdf_name(filename: str) -> bool:
    clean = normalizar_nfc((filename or "").strip())
    return bool(
        _GENERATED_OBJ_PDF_RE.match(clean)
        or _GENERATED_COMPLETO_PDF_RE.search(clean)
    )


_parse_bool_flag = parse_bool_flag

def _normalizar_id_objetivo(raw_id: Any, idx_fallback: int = 1) -> str:
    s = str(raw_id or "").strip()
    s = re.sub(
        r"^(?:🎯\s*)?(?:objetivo|obj\.?)\s*[:#\-]?\s*",
        "",
        s,
        flags=re.IGNORECASE,
    ).strip()
    if not s:
        return f"{idx_fallback:02d}"
    if re.fullmatch(r"\d+(?:\s*[+e,/&\-]\s*\d+)*", s):
        partes = re.split(r"(\s*[+e,/&\-]\s*)", s)
        out: list[str] = []
        for p in partes:
            if p.strip().isdigit():
                out.append(f"{int(p.strip()):02d}")
            elif p.strip():
                sep = "+" if p.strip().lower() in ("+", "e", "&", "/", ",") else "-"
                out.append(sep)
        return "".join(out)
    return s


def parse_fusoes_spec(raw_fusoes: Any) -> list[tuple[str, ...]]:
    """
    Converte especificações declarativas de fusão vindas de workflow_dispatch, CLI,
    JSON ou Python literal para lista canônica de tuplas normalizadas:
      - `"03+04"` -> `[("03", "04")]`
      - `"3+4, 05+06"` / `"01+02+03; 05+06"` -> `[("03", "04"), ("05", "06")]`
      - `[["03", "04"]]` ou `[("03", "04")]` -> `[("03", "04")]`
      - `"nenhuma"` / `"none"` / `""` / `[]` -> `[]`
    """
    if raw_fusoes is None:
        return []

    if isinstance(raw_fusoes, (list, tuple)):
        if not raw_fusoes:
            return []
        if all(isinstance(x, (str, int)) for x in raw_fusoes):
            # Se for lista de strings compostas ["03+04", "05+06"] vs par direto ("03", "04")
            if any("+" in str(x) for x in raw_fusoes):
                grupos_out: list[tuple[str, ...]] = []
                for token in raw_fusoes:
                    grupos_out.extend(parse_fusoes_spec(str(token)))
                return grupos_out
            norm = tuple(dict.fromkeys(_normalizar_id_objetivo(x) for x in raw_fusoes if str(x).strip()))
            return [norm] if len(norm) >= 2 else []

        grupos_seq: list[tuple[str, ...]] = []
        for grp in raw_fusoes:
            if isinstance(grp, (list, tuple, set)):
                norm_g = tuple(
                    dict.fromkeys(_normalizar_id_objetivo(x) for x in grp if str(x).strip())
                )
                if len(norm_g) >= 2:
                    grupos_seq.append(norm_g)
            elif isinstance(grp, str):
                grupos_seq.extend(parse_fusoes_spec(grp))
        return grupos_seq

    text = str(raw_fusoes).strip()
    if not text or text.lower() in ("nenhuma", "nenhum", "none", "null", "false", "[]"):
        return []

    if text.startswith(("[", "(")):
        for loader in (json.loads, ast.literal_eval):
            try:
                parsed = loader(text)
                return parse_fusoes_spec(parsed)
            except Exception:
                pass

    grupos_str: list[tuple[str, ...]] = []
    for chunk in re.split(r"[;,|\n]+", text):
        token = chunk.strip()
        if not token:
            continue
        partes_raw = [p.strip() for p in re.split(r"\s*(?:\+|\be\b|&|/)\s*", token, flags=re.IGNORECASE) if p.strip()]
        ids_norm: list[str] = []
        for p in partes_raw:
            nid = _normalizar_id_objetivo(p)
            if nid and nid not in ids_norm:
                ids_norm.append(nid)
        if len(ids_norm) >= 2:
            grupos_str.append(tuple(ids_norm))
    return grupos_str


def is_explicit_clear_fusoes(raw_fusoes: str | None) -> bool:
    s = (raw_fusoes or "").strip().lower()
    return s in ("nenhuma", "nenhum", "none", "[]")


def extract_roteiro_frontmatter(raw_text: str) -> tuple[dict[str, Any], str]:
    """
    Extrai frontmatter YAML simples opcional no topo do roteiro (`--- ... ---`)
    para permitir configuração rápida pelo celular/Google Docs, retornando
    `(metadados_dict, corpo_roteiro_sem_frontmatter)`.
    """
    if not raw_text:
        return {}, ""

    text = raw_text.lstrip("\ufeff")
    match = re.match(r"^\s*---\s*\r?\n(.*?)\r?\n---\s*(?:\r?\n|$)", text, flags=re.DOTALL)
    if not match:
        return {}, text

    header_block = match.group(1)
    body = text[match.end() :]
    meta: dict[str, Any] = {}

    key_aliases = {
        "modulo": "modulo_nome",
        "módulo": "modulo_nome",
        "modulo_nome": "modulo_nome",
        "problema": "problema_nome",
        "problema_nome": "problema_nome",
        "fusoes": "fusoes",
        "fusões": "fusoes",
        "fusao": "fusoes",
        "fusão": "fusoes",
        "pdf_completo": "gerar_pdf_completo",
        "gerar_pdf_completo": "gerar_pdf_completo",
        "indice_fontes": "incluir_indice_fontes",
        "incluir_indice_fontes": "incluir_indice_fontes",
        "rodape": "incluir_rodape_paginas",
        "rodape_paginas": "incluir_rodape_paginas",
        "incluir_rodape_paginas": "incluir_rodape_paginas",
        "curar_videos": "curar_videos",
        "videos": "curar_videos",
        "disparar_flashcards": "disparar_flashcards",
        "acionar_flashcards": "disparar_flashcards",
        "flashcards": "disparar_flashcards",
        "pasta_saida": "pasta_saida",
        "saida": "pasta_saida",
        "saída": "pasta_saida",
    }

    bool_defaults = {
        "gerar_pdf_completo": False,
        "incluir_indice_fontes": True,
        "incluir_rodape_paginas": True,
        "curar_videos": True,
        "disparar_flashcards": True,
    }

    for raw_line in header_block.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        k_raw, v_raw = line.split(":", 1)
        k_norm = key_aliases.get(k_raw.strip().lower())
        if not k_norm:
            continue
        val = v_raw.strip().strip("\"'")
        if k_norm == "fusoes":
            meta[k_norm] = val
        elif k_norm in bool_defaults:
            meta[k_norm] = _parse_bool_flag(val, bool_defaults[k_norm])
        else:
            meta[k_norm] = val

    return meta, body


def _limpar_limitadores_busca(texto: Any) -> str:
    if not texto:
        return ""
    t = str(texto).strip()
    t = re.sub(
        r"\s*(?:->|→|—|\|)\s*(?:APENAS|SOMENTE|SÓ|SO|USAR\s+PDF|ADICIONAR\s+PDF|PDF\s*:|FONTE\s*:)\b.*$",
        "",
        t,
        flags=re.IGNORECASE,
    )
    t = re.sub(
        r"\s*\((?:APENAS|SOMENTE|SÓ|SO)\s+[^)]+\)\s*$",
        "",
        t,
        flags=re.IGNORECASE,
    )
    return t.strip()


def normalizar_objetivos_extraidos(
    resposta_llm: Sequence[Any],
    *,
    diagnostics: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Converte intervalos `{inicio, fim}` do LLM em listas sequenciais `paginas`, higienizando IDs e limitadores."""
    config_limpo: list[dict[str, Any]] = []
    for idx, item in enumerate(resposta_llm, start=1):
        raw = item.model_dump(exclude_none=True) if hasattr(item, "model_dump") else copy.deepcopy(item)
        obj_id = _normalizar_id_objetivo(raw.get("objetivo"), idx_fallback=idx)
        raw["objetivo"] = obj_id
        raw["titulo"] = _limpar_limitadores_busca(raw.get("titulo", ""))
        raw["pergunta_completa"] = _limpar_limitadores_busca(raw.get("pergunta_completa", ""))

        cortes_validos: list[dict[str, Any]] = []
        for corte in raw.get("cortes", []):
            c = dict(corte)
            c["arquivo"] = str(c.get("arquivo", "")).replace("*", "").strip()
            c["capitulo"] = str(c.get("capitulo", "")).replace("*", "").strip()
            c["secao"] = str(c.get("secao", "")).replace("*", "").strip()
            c["pagina_do_leitor"] = bool(c.get("pagina_do_leitor", False))
            c["documento_completo"] = bool(c.get("documento_completo", False))

            intervalos = c.pop("intervalos", None)
            if intervalos is not None:
                pags_expandidas: list[int] = []
                erros_inv: list[str] = []
                for itv in intervalos:
                    ini = int(itv["inicio"] if isinstance(itv, dict) else itv.inicio)
                    fim = int(itv["fim"] if isinstance(itv, dict) else itv.fim)
                    if fim < ini:
                        erros_inv.append(f"{ini}–{fim}")
                    else:
                        pags_expandidas.extend(range(ini, fim + 1))
                if erros_inv:
                    c["_erro_intervalo"] = ", ".join(erros_inv)
                c["paginas"] = sorted(set(pags_expandidas))

            if c.get("paginas") or c.get("documento_completo") or c.get("_erro_intervalo"):
                cortes_validos.append(c)

        if not cortes_validos:
            if diagnostics is not None:
                diagnostics.append(
                    f"ℹ️ **[Objetivo {obj_id}]** Sem cortes bibliográficos (`SEM COBERTURA`) — omitido."
                )
            continue

        raw["cortes"] = cortes_validos
        config_limpo.append(raw)
    return config_limpo


def formatar_paginas(paginas: Sequence[int]) -> str:
    if not paginas:
        return ""
    ordenadas = sorted(set(int(p) for p in paginas))
    grupos: list[tuple[int, int]] = []
    inicio = fim = ordenadas[0]
    for p in ordenadas[1:]:
        if p == fim + 1:
            fim = p
        else:
            grupos.append((inicio, fim))
            inicio = fim = p
    grupos.append((inicio, fim))
    return ", ".join(str(a) if a == b else f"{a}–{b}" for a, b in grupos)


def is_valid_youtube_id(vid_id: Any) -> bool:
    if not vid_id or vid_id in ("placeholder_id", "NENHUM"):
        return False
    return bool(re.fullmatch(r"[A-Za-z0-9_-]{11}", str(vid_id)))


def _limpar_para_busca(texto: Any) -> str:
    if not texto:
        return ""
    t = (
        unicodedata.normalize("NFKD", str(texto))
        .encode("ASCII", "ignore")
        .decode("ASCII")
        .lower()
    )
    for ch in ("-", "_", ".", ":", ",", "(", ")", "[", "]", "/"):
        t = t.replace(ch, " ")
    return " ".join(t.split())
