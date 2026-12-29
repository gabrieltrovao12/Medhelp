#!/usr/bin/env python3
"""
tutoria_worker.py — Worker Cloud (GitHub Actions) do Orquestrador Híbrido de Tutoria PBL (Fase 3 — Item 43).

Port integral do motor Variação C de `scripts/colab/Orquestrador_Hibrido.ipynb` para execução serverless:
  - Conversão OCANES do roteiro NotebookLM (`SYSTEM_PROMPT_CONVERSAO` + `IntervaloPaginas` expandido em Python)
  - Resolução resiliente de PDFs (`resolver_arquivo_pdf`), offsets determinísticos idempotentes (`paginas_originais`),
    respeito a `pagina_do_leitor`, roteamento inteligente entre partes fatiadas (`_parte1`/`_parte2`) e `[COMPLETO]`
  - Consolidação de cortes contíguos e desduplicação automática de páginas de fronteira
  - Fusão determinística de objetivos em memória (`aplicar_fusoes`) + `sincronizar_videos_config_base`
  - Curadoria de videoaulas do YouTube em 2 camadas (Tier 1 Whitelist `maxResults=25` + Busca 2 condicional,
    `8–90 min`, selo `Canal · XX min`) com Exponential Backoff e proteção de cota
  - Diagramação editorial A4 Variação C (Capa bipartida + Pergunta Norteadora + Tópicos Importantes +
    Fontes Incluídas clicáveis + Separadores 28/72 com `↑ Voltar à Capa` + links `/Link` ISO 32000-1)
  - Carimbo vetorial discreto de progresso (`Obj. XX · k/N`) nas páginas recortadas (`mediabox ∩ cropbox`, `/Rotate`)
  - PDF único consolidado opcional (`{PROBLEMA_NOME} — Completo.pdf`) com bookmarks hierárquicos de 2 níveis
  - Operação na nuvem em 2 modos (Decisão D5):
      * `modo=preview`: gera/atualiza `config.json` e grava `PREVIEW.md` privado na pasta da sessão no Drive
      * `modo=gerar`: gera e faz upload atômico dos PDFs Variação C na pasta de saída no Drive
  - Download sob demanda (*Lazy Book Cache*) + suporte nativo a Google Docs e logs 100% blindados (Decisão D9)
"""

from __future__ import annotations

import argparse
import ast
import copy
import hashlib
import html
import io
import json
import logging
import os
import random
import re
import shutil
import sys
import tempfile
import time
import unicodedata
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime, timezone
from difflib import get_close_matches
from pathlib import Path
from typing import Any, Callable, Sequence

import httpx
import pydantic
from google import genai
from google.genai import types as genai_types
from pypdf import PdfReader, PdfWriter
from pypdf.annotations import Link as PdfLink
from pypdf.generic import ArrayObject, NameObject, NumberObject
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (
    BaseDocTemplate,
    Flowable,
    Frame,
    Indenter,
    NextPageTemplate,
    PageTemplate,
    Paragraph,
    Spacer,
)

_WORKERS_DIR = Path(__file__).resolve().parent
if str(_WORKERS_DIR) not in sys.path:
    sys.path.insert(0, str(_WORKERS_DIR))

from common.drive_client import (  # noqa: E402
    FOLDER_MIME_TYPE,
    GOOGLE_DOC_MIME_TYPE,
    DriveClient,
    DriveError,
)
from common.log_guard import (  # noqa: E402
    SafeDiagnosticError,
    anonymize_item,
    configure_safe_logging,
    register_filename_masks,
    register_json_masks,
    register_mask,
    sanitize_exception,
)

# Silencia avisos internos do pypdf que poderiam expor metadados de PDFs em logs públicos
logging.getLogger("pypdf").setLevel(logging.ERROR)

# ==============================================================================
# CONFIGURAÇÕES E CONSTANTES CENTRALIZADAS (TOPO — CICLO V.L.A.E.G.)
# ==============================================================================

TAMANHO_MINIMO_PDF_BYTES: int = 1024

CONFIG_FILENAME: str = "config.json"
OFFSETS_FILENAME: str = "offsets.json"
SESSAO_FILENAME: str = "sessao.json"
PREVIEW_FILENAME: str = "PREVIEW.md"
SAIDA_FOLDER_NAME: str = "saida"

DEFAULT_ROUTER: dict[str, dict[str, str]] = {
    "UNDB": {
        "monitor": "João Gabriel R. Trovão",
        "sufixo": " - UNDB",
        "tutoria_saida_anchor_id": "1woWImU-UQFDEEFPUBrOu9S1s7LJU16TB",
    },
    "CEUMA": {
        "monitor": "Gabriel Torquato",
        "sufixo": " - CEUMA",
        "tutoria_saida_anchor_id": "1f6yaGoYPaBVgUsw5db08H79yu3ptPJkj",
    },
}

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

# ── YouTube: Busca em 2 Camadas (Whitelist Tier 1 + Fallback Tier 2) ──
DURACAO_MIN_SEG: int = 480        # 8 minutos (exclui cortes/shorts)
DURACAO_PREF_MAX_SEG: int = 5400  # 90 minutos (teto preferencial contra lives extensas)
MAX_CANDIDATOS_TIER1: int = 5
MAX_CANDIDATOS_TIER2: int = 3
MAX_CANDIDATOS_FALLBACK_PURO: int = 5

WHITELIST_CANAL_REGEX: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bestrategia\s*med\b"),
    re.compile(r"\bmedway\b"),
    re.compile(r"\bsanar(?:\s*flix|\s*med|\s*residencia|\s*saude)?\b"),
    re.compile(r"\bmedcel\b"),
    re.compile(r"\bjaleko\b"),
    re.compile(r"\bmedcof\b"),
    re.compile(r"\beu\s*medico\s*residente\b|\beumedicoresidente\b"),
    re.compile(r"\bafya\b"),
    re.compile(r"\bmedcurso\b"),
    re.compile(r"\bmedgrupo\b"),
    re.compile(r"\baristo\b"),
    re.compile(r"\brevisamed\b"),
    re.compile(r"\b(?:fm)?usp\b|\bunivesp\b|\buniversidade\s+de\s+sao\s+paulo\b|\bhcfmusp\b"),
    re.compile(r"\bunifesp\b|\bepm\b|\bescola\s+paulista\s+de\s+medicina\b"),
    re.compile(r"\bufmg\b"),
    re.compile(r"\bufrj\b|\bhucff\b"),
    re.compile(
        r"\b(?:hospital\s+israelita\s+)?albert\s+einstein\b"
        r"|\b(?:ensino|faculdade|saude|instituto)\s+einstein\b"
        r"|\beinstein\s+(?:ensino|saude|medicina)\b"
    ),
    re.compile(r"\bsirio[\s-]*libanes\b"),
)

QUERY_REFORCO_CANAIS: str = (
    '("Estratégia MED"|"Medway"|"SanarFlix"|"Medcel"|"Jaleko"|"MedCof"|"Afya")'
)

TERMOS_PROIBIDOS_YT: tuple[str, ...] = (
    "música",
    "musica",
    "clipe",
    "official video",
    "video oficial",
    "karaoke",
    "paródia",
    "parodia",
    "rick astley",
)

ENGLISH_TERMS: tuple[str, ...] = (
    "pathology",
    "pathophysiology",
    "surgery",
    "lecture",
    "overview",
    "treatment of",
    "management of",
    "diagnosis of",
    "journal",
    "usmle",
    "role in",
    "review of",
    "case report",
    "clinical trial",
    "definition",
    "understanding",
    "mechanism of",
    "syndrome",
    "explained",
    "clinical features",
    "symptoms and",
    "causes of",
    "pharmacology",
    "anatomy of",
    "physiology of",
    "disease",
    "disorder",
    "guidelines",
)

PT_INDICATORS: tuple[str, ...] = (
    "aula",
    "medicina",
    "resumo",
    "fisiopatologia",
    "tratamento",
    "diagnostico",
    "diagnóstico",
    "doença",
    "doenca",
    "síndrome",
    "sindrome",
    "sanar",
    "jaleko",
    "estrategia",
    "estratégia",
    "medway",
    "afya",
    "medcel",
    "clínica",
    "clinica",
    "farmacologia",
    "anatomia",
    "fisiologia",
    "patologia",
    "revisão",
    "revisao",
)

PALETTE: dict[str, Any] = {
    "olive_dark": colors.HexColor("#3F5022"),
    "moss": colors.HexColor("#556B2F"),
    "sage_accent": colors.HexColor("#A3B18A"),
    "sage_label": colors.HexColor("#657D3B"),
    "sage_surface": colors.HexColor("#F4F6F1"),
    "sage_border": colors.HexColor("#DCE3D3"),
    "sage_rule": colors.HexColor("#D5DDCB"),
    "sage_pill": colors.HexColor("#EEF3E6"),
    "fusion_bg": colors.HexColor("#FAFBF8"),
    "ink_strong": colors.HexColor("#243342"),
    "ink": colors.HexColor("#2C3E50"),
    "ink_body": colors.HexColor("#334155"),
    "muted": colors.HexColor("#5A6872"),
    "divider": colors.HexColor("#E2E8F0"),
    "dots": colors.HexColor("#C5D0DC"),
    "link_blue": colors.HexColor("#1E4F8A"),
    "on_dark_muted": colors.HexColor("#EBF2E1"),
    "on_dark_sub": colors.HexColor("#D4E2C1"),
    "white": colors.white,
}

_FONT_CACHE: dict[str, str] = {}

_PART_BOOK_RE = re.compile(
    r"^(.*?)[-_ ]*(?:parte|vol(?:ume)?)[-_ ]*(\d+)(.*\.pdf)$",
    re.IGNORECASE,
)
_LATER_PART_BOOK_RE = re.compile(
    r"[-_ ]*(?:parte|vol(?:ume)?)[-_ ]*([2-9]|\d{2,})",
    re.IGNORECASE,
)
_GENERATED_OBJ_PDF_RE = re.compile(
    r"^objetivo\s+[0-9a-zA-Z+\-_ ]+\.pdf$",
    re.IGNORECASE,
)
_GENERATED_COMPLETO_PDF_RE = re.compile(
    r"(?:—|-)\s*completo\.pdf$",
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


class GeminiApiFatalError(TutoriaWorkerError):
    """Falha definitiva após esgotar a cascata de modelos Gemini Flash."""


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


def _is_generated_output_pdf_name(filename: str) -> bool:
    clean = normalizar_nfc((filename or "").strip())
    return bool(
        _GENERATED_OBJ_PDF_RE.match(clean)
        or _GENERATED_COMPLETO_PDF_RE.search(clean)
    )


def _parse_bool_flag(raw: Any, default: bool) -> bool:
    if raw is None:
        return default
    if isinstance(raw, bool):
        return raw
    s = str(raw).strip().lower()
    if not s:
        return default
    if s in ("1", "true", "sim", "yes", "y", "on"):
        return True
    if s in ("0", "false", "nao", "não", "no", "n", "off"):
        return False
    return default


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
        elif k_norm in (
            "gerar_pdf_completo",
            "incluir_indice_fontes",
            "incluir_rodape_paginas",
            "curar_videos",
        ):
            meta[k_norm] = _parse_bool_flag(val, True)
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


# ==============================================================================
# CLIENTE GEMINI FLASH COM CASCATA E EXPONENTIAL BACKOFF (BLINDADO D9)
# ==============================================================================


def _build_medical_safety_settings() -> list[genai_types.SafetySetting]:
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


class TutoriaGeminiClient:
    """Cliente Gemini Flash resiliente com cascata de modelos e validação Pydantic estruturada."""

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

        self._client = (
            genai_client
            if genai_client is not None
            else genai.Client(api_key=cleaned_key, http_options={"timeout": 300000})
        )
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
    ) -> "TutoriaGeminiClient":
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

    def generate_structured(
        self,
        contents: str,
        *,
        system_instruction: str,
        response_schema: Any,
        op_label: str = "gemini_call",
        temperature: float = 0.0,
    ) -> Any:
        active_models = [m for m in self._models if m not in self._unavailable_models]
        if not active_models:
            active_models = list(self._models)

        adapter = pydantic.TypeAdapter(response_schema)
        last_status: int | None = None

        for model_name in active_models:
            for attempt in range(self._max_retries):
                try:
                    cfg = genai_types.GenerateContentConfig(
                        system_instruction=system_instruction,
                        temperature=temperature,
                        response_mime_type="application/json",
                        response_schema=response_schema,
                        safety_settings=self._safety_settings,
                    )
                    resp = self._client.models.generate_content(
                        model=model_name,
                        contents=contents,
                        config=cfg,
                    )
                    parsed = getattr(resp, "parsed", None)
                    if parsed is not None:
                        return parsed

                    raw_txt = (getattr(resp, "text", None) or "").strip()
                    if not raw_txt:
                        raise ValueError("Resposta JSON vazia do Gemini.")
                    raw_txt = re.sub(r"^```(?:json)?\s*", "", raw_txt)
                    raw_txt = re.sub(r"\s*```$", "", raw_txt)
                    return adapter.validate_json(raw_txt)
                except Exception as exc:
                    status = _extract_gemini_status_code(exc)
                    last_status = status
                    msg_upper = str(exc).upper()

                    if status in (401, 403) or "API_KEY_INVALID" in msg_upper or "PERMISSION_DENIED" in msg_upper:
                        raise GeminiApiFatalError(
                            f"Credencial GEMINI_API_KEY recusada em {op_label} (HTTP {status or 'AUTH'})."
                        ) from exc

                    if status == 404 or "NOT_FOUND" in msg_upper:
                        self._unavailable_models.add(model_name)
                        self._logger.info(
                            "[GEMINI] Modelo %s indisponivel (404) em %s -> escalando cascata.",
                            model_name,
                            op_label,
                        )
                        break

                    if attempt + 1 < self._max_retries:
                        self._logger.warning(
                            "[GEMINI RETRY] %s falhou em %s (tentativa %d/%d, status=%s): %s",
                            op_label,
                            model_name,
                            attempt + 1,
                            self._max_retries,
                            status or "n/a",
                            sanitize_exception(exc),
                        )
                        self._backoff(attempt)
                    else:
                        self._logger.warning(
                            "[GEMINI CASCATA] %s esgotou tentativas em %s -> tentando proximo modelo.",
                            op_label,
                            model_name,
                        )

        raise GeminiApiFatalError(
            f"Cascata Gemini esgotada em {op_label} (ultimo_status={last_status or 'n/a'})."
        )


# ==============================================================================
# CURADORIA YOUTUBE EM 2 CAMADAS (TIER 1 WHITELIST + TIER 2 FALLBACK)
# ==============================================================================


def _normalizar_texto_yt(texto: Any) -> str:
    nfd = unicodedata.normalize("NFD", str(texto or ""))
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn").lower().strip()


def eh_canal_whitelist(nome_canal: Any) -> bool:
    norm = _normalizar_texto_yt(nome_canal)
    if not norm:
        return False
    return any(rx.search(norm) for rx in WHITELIST_CANAL_REGEX)


def eh_titulo_em_ingles(titulo: Any) -> bool:
    t_lower = str(titulo or "").lower()
    if any(pt in t_lower for pt in PT_INDICATORS):
        return False
    return any(eng in t_lower for eng in ENGLISH_TERMS)


def is_valid_youtube_id(vid_id: Any) -> bool:
    if not vid_id or vid_id in ("placeholder_id", "NENHUM"):
        return False
    return bool(re.fullmatch(r"[A-Za-z0-9_-]{11}", str(vid_id)))


def _selecionar_pool_curadoria(
    tier1: Sequence[dict[str, Any]],
    tier2: Sequence[dict[str, Any]],
) -> list[dict[str, Any]]:
    def _ordenar_por_teto(lista: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        dentro = [v for v in lista if not v.get("acima_teto_pref")]
        acima = [v for v in lista if v.get("acima_teto_pref")]
        return dentro + acima

    t1_ord = _ordenar_por_teto(tier1)
    t2_ord = _ordenar_por_teto(tier2)
    if t1_ord:
        return t1_ord[:MAX_CANDIDATOS_TIER1] + t2_ord[:MAX_CANDIDATOS_TIER2]
    return t2_ord[:MAX_CANDIDATOS_FALLBACK_PURO]


def _youtube_get_with_retry(
    http_client: httpx.Client,
    url: str,
    *,
    op_label: str,
    max_retries: int = 3,
    base_delay: float = 1.0,
    sleep_fn: Callable[[float], None] = time.sleep,
    logger: logging.Logger | None = None,
) -> httpx.Response:
    log = logger or logging.getLogger("medhelp.worker")
    last_exc: BaseException | None = None

    for attempt in range(max(1, max_retries)):
        try:
            resp = http_client.get(url)
            if resp.status_code in (400, 403):
                raise YouTubeQuotaError(f"YouTube API recusou requisicao em {op_label} (HTTP {resp.status_code}).")
            if resp.status_code in (429, 500, 502, 503, 504) and attempt + 1 < max_retries:
                log.warning(
                    "[YOUTUBE RETRY] %s retornou HTTP %d (tentativa %d/%d).",
                    op_label,
                    resp.status_code,
                    attempt + 1,
                    max_retries,
                )
                ceiling = min(20.0, base_delay * (2**attempt))
                sleep_fn(random.uniform(ceiling * 0.25, ceiling) if base_delay > 0 else 0.0)
                continue
            return resp
        except YouTubeQuotaError:
            raise
        except httpx.HTTPError as exc:
            last_exc = exc
            if attempt + 1 >= max_retries:
                break
            log.warning(
                "[YOUTUBE RETRY] Falha de transporte em %s (tentativa %d/%d): %s",
                op_label,
                attempt + 1,
                max_retries,
                sanitize_exception(exc),
            )
            ceiling = min(20.0, base_delay * (2**attempt))
            sleep_fn(random.uniform(ceiling * 0.25, ceiling) if base_delay > 0 else 0.0)

    assert last_exc is not None
    raise last_exc


def _executar_busca_youtube(
    http_client: httpx.Client,
    query_str: str,
    max_results: int,
    api_key: str,
    ids_usados: set[str],
    ids_vistos: set[str],
    *,
    sleep_fn: Callable[[float], None] = time.sleep,
    logger: logging.Logger | None = None,
) -> list[dict[str, Any]]:
    register_mask(api_key)
    query = urllib.parse.quote(query_str)
    url = (
        f"https://www.googleapis.com/youtube/v3/search"
        f"?part=snippet&q={query}&type=video&maxResults={max_results}"
        f"&key={api_key}&relevanceLanguage=pt&regionCode=BR"
    )
    r = _youtube_get_with_retry(
        http_client,
        url,
        op_label="youtube.search",
        sleep_fn=sleep_fn,
        logger=logger,
    )
    if r.status_code != 200:
        return []

    data = r.json()
    resultados_brutos: list[dict[str, Any]] = []
    for item in data.get("items", []):
        vid_id = item.get("id", {}).get("videoId")
        if not vid_id or vid_id in ids_usados or vid_id in ids_vistos:
            continue
        ids_vistos.add(vid_id)
        snippet = item.get("snippet", {})
        title = html.unescape(snippet.get("title", ""))
        t_lower = title.lower()
        if any(p in t_lower for p in TERMOS_PROIBIDOS_YT) or eh_titulo_em_ingles(title):
            continue
        resultados_brutos.append(
            {
                "id": vid_id,
                "title": title,
                "channel": html.unescape(snippet.get("channelTitle", "")),
                "description": html.unescape(snippet.get("description", ""))[:600],
            }
        )

    if not resultados_brutos:
        return []

    ids_str = ",".join(v["id"] for v in resultados_brutos)
    url_details = (
        f"https://www.googleapis.com/youtube/v3/videos"
        f"?part=contentDetails&id={ids_str}&key={api_key}"
    )
    r_det = _youtube_get_with_retry(
        http_client,
        url_details,
        op_label="youtube.videos",
        sleep_fn=sleep_fn,
        logger=logger,
    )

    durations: dict[str, int] = {}
    if r_det.status_code == 200:
        for item in r_det.json().get("items", []):
            dur = item.get("contentDetails", {}).get("duration", "")
            match = re.match(r"P(?:(\d+)D)?T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", dur)
            if match:
                d, h, m, s = (int(x) if x else 0 for x in match.groups())
                durations[item["id"]] = d * 86400 + h * 3600 + m * 60 + s

    resultados_finais: list[dict[str, Any]] = []
    for v in resultados_brutos:
        segundos = durations.get(v["id"], 0)
        if segundos < DURACAO_MIN_SEG:
            continue
        v["duration_mins"] = segundos // 60
        v["duration_secs"] = segundos
        v["tier"] = 1 if eh_canal_whitelist(v["channel"]) else 2
        v["acima_teto_pref"] = segundos > DURACAO_PREF_MAX_SEG
        resultados_finais.append(v)

    return resultados_finais


def buscar_youtube(
    termo: str,
    api_key: str,
    ids_usados: set[str] | None = None,
    *,
    http_client: httpx.Client | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    logger: logging.Logger | None = None,
) -> list[dict[str, Any]]:
    log = logger or logging.getLogger("medhelp.worker")
    used = ids_usados if ids_usados is not None else set()

    def _run(client: httpx.Client) -> list[dict[str, Any]]:
        ids_vistos: set[str] = set()
        lote1 = _executar_busca_youtube(
            client,
            f"{termo} medicina aula",
            25,
            api_key,
            used,
            ids_vistos,
            sleep_fn=sleep_fn,
            logger=log,
        )
        tier1 = [v for v in lote1 if v["tier"] == 1]
        tier2 = [v for v in lote1 if v["tier"] == 2]

        if not tier1:
            lote2 = _executar_busca_youtube(
                client,
                f"{termo} {QUERY_REFORCO_CANAIS}",
                10,
                api_key,
                used,
                ids_vistos,
                sleep_fn=sleep_fn,
                logger=log,
            )
            for v in lote2:
                if v["tier"] == 1:
                    tier1.append(v)
                else:
                    tier2.append(v)

        return _selecionar_pool_curadoria(tier1, tier2)

    try:
        if http_client is not None:
            return _run(http_client)
        with httpx.Client(timeout=httpx.Timeout(15.0)) as client:
            return _run(client)
    except YouTubeQuotaError:
        raise
    except Exception as exc:
        log.warning("[YOUTUBE] Falha nao-fatal na busca de candidatos: %s", sanitize_exception(exc))
        return []


def planejar_videos(
    gemini_client: TutoriaGeminiClient,
    objetivo_contexto: str,
) -> PlanejamentoVideos | None:
    try:
        return gemini_client.generate_structured(
            f"OBJETIVO:\n{objetivo_contexto}",
            system_instruction=SYSTEM_PROMPT_PLANEJAR_VIDEOS,
            response_schema=PlanejamentoVideos,
            op_label="planejar_videos",
        )
    except GeminiApiFatalError:
        raise
    except Exception:
        return None


def avaliar_com_llm(
    gemini_client: TutoriaGeminiClient,
    termo: str,
    resultados: Sequence[dict[str, Any]],
) -> CuradoriaVideo | None:
    if not resultados:
        return None
    resultados_txt = ""
    for i, vid in enumerate(resultados):
        tier_label = (
            "TIER 1 - CANAL PRIORITÁRIO"
            if vid.get("tier") == 1
            else "TIER 2 - CANAL FALLBACK"
        )
        dur = f"{vid.get('duration_mins', '?')} min"
        if vid.get("acima_teto_pref"):
            dur += " (acima do teto preferencial de 90 min — live/aula longa)"
        resultados_txt += (
            f"\nOpção {i+1} [{tier_label}]:\n"
            f'- ID: {vid["id"]}\n'
            f'- Título: {vid["title"]}\n'
            f'- Canal: {vid["channel"]}\n'
            f"- Duração: {dur}\n"
            f'- Descrição: {vid["description"]}\n'
        )
    prompt = f"Tema/Termo: {termo}\n\nOpções:\n{resultados_txt}"
    try:
        return gemini_client.generate_structured(
            prompt,
            system_instruction=SYSTEM_PROMPT_CURADORIA_VIDEO,
            response_schema=CuradoriaVideo,
            op_label="curadoria_video",
        )
    except GeminiApiFatalError:
        raise
    except Exception:
        return None


def adicionar_videos(
    config: list[dict[str, Any]],
    *,
    gemini_client: TutoriaGeminiClient,
    youtube_api_key: str | None,
    http_client: httpx.Client | None = None,
    diagnostics: list[str] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    logger: logging.Logger | None = None,
) -> tuple[list[dict[str, Any]], int, int]:
    """
    Executa curadoria YouTube em 2 camadas para cada objetivo de `config`,
    retornando `(config_curado, count_tier1, count_tier2)`.
    """
    log = logger or logging.getLogger("medhelp.worker")
    yt_key = (youtube_api_key or "").strip()
    if not yt_key:
        log.info("[YOUTUBE] YOUTUBE_API_KEY ausente -> curadoria de videoaulas ignorada.")
        if diagnostics is not None:
            diagnostics.append("ℹ️ `YOUTUBE_API_KEY` não configurada — curadoria de videoaulas omitida.")
        return config, 0, 0

    register_mask(yt_key)
    cfg_out = copy.deepcopy(config)
    ids_usados: set[str] = set()
    tier1_total = 0
    tier2_total = 0

    def _curar_com_client(client: httpx.Client) -> None:
        nonlocal tier1_total, tier2_total
        for obj in cfg_out:
            obj["videos"] = []
            contexto_obj = str(obj.get("titulo") or "")
            perg = str(obj.get("pergunta_completa") or "")
            if perg and perg != contexto_obj:
                contexto_obj = f"{contexto_obj} — {perg}"
            elif obj.get("fusao"):
                fusao_ctx = " | ".join(str(x) for x in obj["fusao"] if x)
                if fusao_ctx:
                    contexto_obj = f"{contexto_obj} — {fusao_ctx}"

            plan = planejar_videos(gemini_client, contexto_obj)
            if not (plan and plan.termos_busca):
                continue

            for termo in plan.termos_busca[:2]:
                try:
                    resultados = buscar_youtube(
                        termo,
                        yt_key,
                        ids_usados,
                        http_client=client,
                        sleep_fn=sleep_fn,
                        logger=log,
                    )
                except YouTubeQuotaError as qe:
                    log.warning("[YOUTUBE] Curadoria interrompida por limite de cota/chave: %s", sanitize_exception(qe))
                    if diagnostics is not None:
                        diagnostics.append(
                            "⚠️ **YouTube API:** cota diária esgotada ou chave recusada — curadoria interrompida parcialmente."
                        )
                    return

                valid_map = {vid["id"]: vid for vid in resultados}
                curadoria = avaliar_com_llm(gemini_client, termo, resultados)
                if (
                    curadoria
                    and curadoria.video_escolhido_id in valid_map
                    and is_valid_youtube_id(curadoria.video_escolhido_id)
                ):
                    vid_escolhido = valid_map[curadoria.video_escolhido_id]
                    final_title = curadoria.titulo_formatado or vid_escolhido["title"]
                    canal_nome = (vid_escolhido.get("channel") or "").strip()
                    dur_raw = vid_escolhido.get("duration_mins")
                    duracao_min = (
                        int(dur_raw)
                        if isinstance(dur_raw, (int, float))
                        and not isinstance(dur_raw, bool)
                        and int(dur_raw) > 0
                        else None
                    )
                    ids_usados.add(curadoria.video_escolhido_id)
                    video_entry: dict[str, Any] = {
                        "termo_busca": termo,
                        "video_id": curadoria.video_escolhido_id,
                        "titulo_formatado": final_title,
                    }
                    if canal_nome:
                        video_entry["canal"] = canal_nome
                    if duracao_min is not None:
                        video_entry["duracao_min"] = duracao_min
                    obj["videos"].append(video_entry)
                    if vid_escolhido.get("tier") == 1:
                        tier1_total += 1
                    else:
                        tier2_total += 1

    if http_client is not None:
        _curar_com_client(http_client)
    else:
        with httpx.Client(timeout=httpx.Timeout(15.0)) as owned_client:
            _curar_com_client(owned_client)

    return cfg_out, tier1_total, tier2_total


# ==============================================================================
# RESOLUÇÃO RESILIENTE, OFFSETS DETERMINÍSTICOS, CONSOLIDAÇÃO E FUSÕES
# ==============================================================================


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


def _obter_total_paginas(caminho: str, cache_totais: dict[str, int]) -> int:
    if caminho not in cache_totais:
        cache_totais[caminho] = len(PdfReader(caminho).pages)
    return cache_totais[caminho]


def resolver_arquivo_pdf(
    arquivo_citado: str,
    pasta_livros: str | None = None,
    arquivos_reais: Sequence[str] | None = None,
) -> str:
    """Resolve o arquivo citado para o nome real existente no catálogo/pasta de livros."""
    if not arquivo_citado:
        return arquivo_citado
    arquivo_citado_nfc = unicodedata.normalize("NFC", arquivo_citado.strip())

    if arquivos_reais is None:
        if pasta_livros and os.path.isdir(pasta_livros):
            arquivos_reais = [f for f in os.listdir(pasta_livros) if f.lower().endswith(".pdf")]
        else:
            arquivos_reais = []
    if not arquivos_reais:
        return arquivo_citado

    # 1. Match exato NFC
    for real in arquivos_reais:
        if unicodedata.normalize("NFC", real) == arquivo_citado_nfc:
            return real

    # 2. Match sem extensão .pdf
    sem_ext_citado = (
        arquivo_citado_nfc[:-4]
        if arquivo_citado_nfc.lower().endswith(".pdf")
        else arquivo_citado_nfc
    )
    for real in arquivos_reais:
        real_sem_ext = real[:-4] if real.lower().endswith(".pdf") else real
        if unicodedata.normalize("NFC", real_sem_ext).lower() == sem_ext_citado.lower():
            return real

    # 3. Match limpo (sem acentos e pontuações)
    clean_citado = _limpar_para_busca(sem_ext_citado)
    for real in arquivos_reais:
        clean_real = _limpar_para_busca(real[:-4] if real.lower().endswith(".pdf") else real)
        if clean_real == clean_citado:
            return real

    # 4. Fuzzy match com difflib
    candidatos = {
        _limpar_para_busca(real[:-4] if real.lower().endswith(".pdf") else real): real
        for real in arquivos_reais
    }
    matches = get_close_matches(clean_citado, list(candidatos.keys()), n=1, cutoff=0.55)
    if matches:
        return candidatos[matches[0]]

    return arquivo_citado


def _tentar_roteamento_partes(
    nome_real: str,
    pags_raw: Sequence[int],
    arquivos_pasta: Sequence[str],
    offsets_dict: dict[str, Any],
    pasta_livros: str,
    cache_totais: dict[str, int],
) -> tuple[str, list[int] | None]:
    """Verifica se as páginas pertencem a outra parte do mesmo livro fatiado."""
    m = _PART_BOOK_RE.match(nome_real)
    if not m:
        return nome_real, None
    base_prefix = m.group(1).strip()

    for arq in arquivos_pasta:
        if arq == nome_real:
            continue
        m_outro = _PART_BOOK_RE.match(arq)
        if m_outro and _limpar_para_busca(m_outro.group(1)) == _limpar_para_busca(base_prefix):
            entrada = offsets_dict.get(unicodedata.normalize("NFC", arq))
            if entrada is None:
                entrada = offsets_dict.get(arq, {})
            outro_offset = (
                int(entrada.get("offset", 0))
                if isinstance(entrada, dict)
                else int(entrada or 0)
            )
            outro_total = (
                int(entrada.get("total_paginas", 0))
                if isinstance(entrada, dict) and entrada.get("total_paginas")
                else 0
            )
            if outro_total <= 0:
                try:
                    caminho_outro = os.path.join(pasta_livros, arq)
                    if os.path.exists(caminho_outro):
                        outro_total = _obter_total_paginas(caminho_outro, cache_totais)
                except Exception:
                    continue
            pags_cand = [p + outro_offset for p in pags_raw]
            if outro_total > 0 and all(1 <= p <= outro_total for p in pags_cand):
                return arq, pags_cand
    return nome_real, None


def _extrair_offset_e_total_salvo(
    offsets_dict: dict[str, Any],
    nome_real: str,
) -> tuple[int, int | None, bool]:
    """Retorna `(offset_int, total_salvo_ou_None, estava_mapeado)`."""
    nfc_key = unicodedata.normalize("NFC", nome_real)
    if nfc_key in offsets_dict:
        entrada = offsets_dict[nfc_key]
    elif nome_real in offsets_dict:
        entrada = offsets_dict[nome_real]
    else:
        return 0, None, False

    if isinstance(entrada, dict):
        off = int(entrada.get("offset", 0) or 0)
        tot_raw = entrada.get("total_paginas")
        tot = int(tot_raw) if isinstance(tot_raw, int) and tot_raw > 0 else None
        return off, tot, True
    return int(entrada or 0), None, True


def aplicar_offsets_deterministicos(
    config: Sequence[dict[str, Any]],
    pasta_livros: str,
    offsets_dict: dict[str, Any],
    *,
    arquivos_catalogo: Sequence[str] | None = None,
    diagnostics: list[str] | None = None,
) -> list[dict[str, Any]]:
    """
    Aplica offsets matematicamente em Python puro com idempotência e auto-cura:
      - Preserva `paginas_originais` para permitir recalibragens sem dupla soma;
      - Resolução resiliente de nomes de arquivos;
      - Expansão automática de `documento_completo` (`[COMPLETO]`);
      - Roteamento inteligente de partes fatiadas ANTES de testar inversão de sinal;
      - Detecção de páginas que já correspondem ao leitor físico;
      - Emite alertas estruturados em `diagnostics` para `PREVIEW.md` (sem poluir logs públicos).
    """
    cfg_out = copy.deepcopy(list(config))
    arquivos_pasta = (
        list(arquivos_catalogo)
        if arquivos_catalogo is not None
        else [f for f in os.listdir(pasta_livros) if f.lower().endswith(".pdf")]
    )
    cache_totais: dict[str, int] = {}
    livros_alertados_offset: set[str] = set()

    for obj in cfg_out:
        rotulo = f"Objetivo {obj.get('objetivo', '?')}"
        for corte in obj.get("cortes", []):
            arquivo_original = corte.get("arquivo", "")
            nome_real = resolver_arquivo_pdf(
                arquivo_original,
                pasta_livros,
                arquivos_reais=arquivos_pasta,
            )
            corte["arquivo"] = nome_real

            caminho = os.path.join(pasta_livros, nome_real)
            if not os.path.exists(caminho):
                continue

            try:
                total_paginas = _obter_total_paginas(caminho, cache_totais)
            except Exception:
                continue

            if corte.get("documento_completo"):
                corte["paginas"] = list(range(1, total_paginas + 1))
                corte["paginas_originais"] = list(corte["paginas"])
                corte["pagina_do_leitor"] = True
                if diagnostics is not None:
                    diagnostics.append(
                        f"📄 **[{rotulo}]** `{nome_real}`: documento completo expandido (`1–{total_paginas}`)."
                    )
                continue

            offset, total_salvo, estava_mapeado = _extrair_offset_e_total_salvo(offsets_dict, nome_real)
            if diagnostics is not None and nome_real not in livros_alertados_offset:
                if not estava_mapeado:
                    livros_alertados_offset.add(nome_real)
                    if _LATER_PART_BOOK_RE.search(nome_real):
                        diagnostics.append(
                            f"⚠️ **Offset não cadastrado em `offsets.json`:** `{nome_real}` aparenta ser Parte/Volume posterior "
                            f"e está usando `offset = 0`. Confira o preview da 1ª página abaixo!"
                        )
                    elif not corte.get("pagina_do_leitor"):
                        diagnostics.append(
                            f"ℹ️ **Livro sem entrada em `offsets.json`:** `{nome_real}` ({total_paginas} págs.) "
                            f"assumiu `offset = 0` (padrão digital/artigo). Confira as 2 primeiras linhas da 1ª página."
                        )
                elif total_salvo is not None and total_salvo != total_paginas:
                    livros_alertados_offset.add(nome_real)
                    diagnostics.append(
                        f"⚠️ **Offset possivelmente desatualizado:** `{nome_real}` tinha `{total_salvo}` páginas em "
                        f"`offsets.json`, mas o PDF atual tem `{total_paginas}` páginas (offset atual `{offset:+d}`)."
                    )

            pags_base = corte.get("paginas_originais")
            if not isinstance(pags_base, list) or not pags_base:
                pags_base = corte.get("paginas", [])
            if not isinstance(pags_base, list) or not pags_base:
                continue

            pags_int: list[int] = []
            for p in pags_base:
                try:
                    pags_int.append(int(p))
                except (ValueError, TypeError):
                    pass
            if not pags_int:
                continue

            corte["paginas_originais"] = list(pags_int)

            if corte.get("pagina_do_leitor"):
                if all(1 <= p <= total_paginas for p in pags_int):
                    if offset != 0 and diagnostics is not None:
                        diagnostics.append(
                            f"ℹ️ **[{rotulo}]** `{nome_real}`: páginas marcadas como do leitor (`{pags_int[0]}–{pags_int[-1]}`). "
                            f"Offset `{offset:+d}` ignorado."
                        )
                    corte["paginas"] = pags_int
                    continue
                outro_arq, pags_outro = _tentar_roteamento_partes(
                    nome_real,
                    pags_int,
                    arquivos_pasta,
                    offsets_dict,
                    pasta_livros,
                    cache_totais,
                )
                if outro_arq and outro_arq != nome_real and pags_outro is not None:
                    if diagnostics is not None:
                        diagnostics.append(
                            f"🔄 **[{rotulo}]** Re-roteado `{nome_real}` → `{outro_arq}` para páginas `{pags_int[0]}–{pags_int[-1]}`."
                        )
                    corte["arquivo"] = outro_arq
                    corte["paginas"] = pags_outro
                    corte["pagina_do_leitor"] = False
                    continue
                pags_off_leitor = [p + offset for p in pags_int]
                if offset != 0 and all(1 <= p <= total_paginas for p in pags_off_leitor):
                    if diagnostics is not None:
                        diagnostics.append(
                            f"🔄 **[{rotulo}]** `{nome_real}`: páginas `{pags_int[0]}–{pags_int[-1]}` excedem a parte "
                            f"({total_paginas} págs.); aplicado offset da parte (`{offset:+d}`)."
                        )
                    corte["paginas"] = pags_off_leitor
                    continue
                if diagnostics is not None:
                    diagnostics.append(
                        f"⚠️ **[{rotulo}]** `{nome_real}`: páginas do leitor `{pags_int[0]}–{pags_int[-1]}` fora do total ({total_paginas} págs.)."
                    )
                corte["paginas"] = pags_int
                continue

            if offset == 0:
                if any(p < 1 or p > total_paginas for p in pags_int):
                    outro_arq, pags_outro = _tentar_roteamento_partes(
                        nome_real,
                        pags_int,
                        arquivos_pasta,
                        offsets_dict,
                        pasta_livros,
                        cache_totais,
                    )
                    if outro_arq and outro_arq != nome_real and pags_outro is not None:
                        if diagnostics is not None:
                            diagnostics.append(
                                f"🔄 **[{rotulo}]** Re-roteado `{nome_real}` → `{outro_arq}` para páginas `{pags_int[0]}–{pags_int[-1]}`."
                            )
                        corte["arquivo"] = outro_arq
                        corte["paginas"] = pags_outro
                        continue
                corte["paginas"] = pags_int
                continue

            pags_com_offset = [p + offset for p in pags_int]
            todas_offset_ok = all(1 <= p <= total_paginas for p in pags_com_offset)
            todas_raw_ok = all(1 <= p <= total_paginas for p in pags_int)

            if todas_offset_ok:
                corte["paginas"] = pags_com_offset
                continue

            # 1º: Tenta roteamento para outra parte fatiada ANTES de assumir leitor físico ou inversão
            outro_arq, pags_outro = _tentar_roteamento_partes(
                nome_real,
                pags_int,
                arquivos_pasta,
                offsets_dict,
                pasta_livros,
                cache_totais,
            )
            if outro_arq and outro_arq != nome_real and pags_outro is not None:
                if diagnostics is not None:
                    diagnostics.append(
                        f"🔄 **[{rotulo}]** Re-roteado `{nome_real}` → `{outro_arq}` para páginas `{pags_int[0]}–{pags_int[-1]}`."
                    )
                corte["arquivo"] = outro_arq
                corte["paginas"] = pags_outro
                continue

            # 2º: Páginas já correspondiam ao leitor físico
            if todas_raw_ok:
                if diagnostics is not None:
                    diagnostics.append(
                        f"ℹ️ **[{rotulo}]** `{nome_real}`: páginas `{pags_int[0]}–{pags_int[-1]}` já são do leitor físico. "
                        f"Offset `{offset:+d}` não duplicado."
                    )
                corte["paginas"] = pags_int
                continue

            # 3º: Hipótese de inversão acidental de sinal (somente para livros de volume único)
            eh_livro_fatiado = bool(
                re.search(r"[-_ ]*(?:parte|vol(?:ume)?)[-_ ]*\d+", nome_real, re.IGNORECASE)
            )
            pags_inv = [p - offset for p in pags_int]
            if not eh_livro_fatiado and all(1 <= p <= total_paginas for p in pags_inv):
                if diagnostics is not None:
                    diagnostics.append(
                        f"⚠️ **[{rotulo}]** `{nome_real}`: detectada inversão de sinal no offset. Aplicando `{(-offset):+d}`."
                    )
                corte["paginas"] = pags_inv
                continue

            # Fallback: mantém com offset para diagnóstico claro no validador
            corte["paginas"] = pags_com_offset

    return cfg_out


def consolidar_cortes_contiguos(
    config: Sequence[dict[str, Any]],
    *,
    diagnostics: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Merge determinístico de cortes contíguos/sobrepostos e desduplicação de páginas de fronteira."""
    cfg_out = copy.deepcopy(list(config))
    for obj in cfg_out:
        cortes = obj.get("cortes", [])
        if len(cortes) <= 1:
            continue
        merged = [dict(cortes[0])]
        for corte in cortes[1:]:
            ultimo = merged[-1]
            mesmo_arquivo = (
                unicodedata.normalize("NFC", ultimo["arquivo"])
                == unicodedata.normalize("NFC", corte["arquivo"])
            )
            mesmo_cap = ultimo.get("capitulo", "") == corte.get("capitulo", "")
            pags_ant = sorted(ultimo["paginas"]) if isinstance(ultimo.get("paginas"), list) else []
            pags_atu = sorted(corte["paginas"]) if isinstance(corte.get("paginas"), list) else []
            contiguas = bool(
                pags_ant
                and pags_atu
                and (pags_ant[0] - 1 <= pags_atu[-1])
                and (pags_atu[0] <= pags_ant[-1] + 1)
            )
            if mesmo_arquivo and mesmo_cap and contiguas:
                ultimo["paginas"] = sorted(set(pags_ant + pags_atu))
                mesmo_modo_leitor = bool(ultimo.get("pagina_do_leitor")) == bool(
                    corte.get("pagina_do_leitor")
                )
                if (
                    mesmo_modo_leitor
                    and "paginas_originais" in ultimo
                    and "paginas_originais" in corte
                ):
                    ultimo["paginas_originais"] = sorted(
                        set(ultimo["paginas_originais"] + corte["paginas_originais"])
                    )
                elif not mesmo_modo_leitor:
                    ultimo["pagina_do_leitor"] = True
                    ultimo["paginas_originais"] = list(ultimo["paginas"])
                sec_ant = ultimo.get("secao", "")
                sec_atu = corte.get("secao", "")
                if sec_atu and sec_atu != sec_ant:
                    ultimo["secao"] = f"{sec_ant} / {sec_atu}" if sec_ant else sec_atu
            else:
                merged.append(dict(corte))

        vistas_por_arq: dict[str, set[int]] = {}
        deduped: list[dict[str, Any]] = []
        rotulo = f"Objetivo {obj.get('objetivo', '?')}"
        for corte in merged:
            if corte.get("_erro_intervalo"):
                deduped.append(corte)
                continue
            arq_key = unicodedata.normalize("NFC", corte.get("arquivo", ""))
            vistas = vistas_por_arq.setdefault(arq_key, set())
            pags_atuais = corte.get("paginas", [])
            pags_orig = corte.get("paginas_originais")
            tem_orig_alinhado = isinstance(pags_orig, list) and len(pags_orig) == len(pags_atuais)

            novas_pags: list[int] = []
            novas_orig: list[int] = []
            removidas: list[int] = []
            for idx_p, pg in enumerate(pags_atuais):
                if pg in vistas:
                    removidas.append(pg)
                else:
                    vistas.add(pg)
                    novas_pags.append(pg)
                    if tem_orig_alinhado:
                        novas_orig.append(pags_orig[idx_p])

            if removidas:
                if not novas_pags:
                    if diagnostics is not None:
                        diagnostics.append(
                            f"ℹ️ **[{rotulo}]** Corte redundante em `{arq_key}` (págs. `{removidas[0]}–{removidas[-1]}` já incluídas) — removido."
                        )
                    continue
                if diagnostics is not None:
                    diagnostics.append(
                        f"ℹ️ **[{rotulo}]** Página(s) de fronteira `{removidas}` em `{arq_key}` já incluída(s) no corte anterior — desduplicada(s)."
                    )
                corte["paginas"] = novas_pags
                if tem_orig_alinhado:
                    corte["paginas_originais"] = novas_orig
            deduped.append(corte)
        obj["cortes"] = deduped
    return cfg_out


def _encurtar_em_palavra(texto: Any, limite: int) -> str:
    t = " ".join(str(texto or "").split()).strip()
    if len(t) <= limite:
        return t
    corte = limite - 1
    esp = t.rfind(" ", int(corte * 0.6), corte + 1)
    if esp > 0:
        corte = esp
    return t[:corte].rstrip(" ,;:-—•/") + "…"


def _combinar_titulos_fusao(titulos: Sequence[str], max_total: int = 115) -> str:
    unicos: list[str] = []
    vistos: set[str] = set()
    for t in titulos:
        limpo = " ".join(str(t or "").split()).strip().rstrip(".")
        if not limpo:
            continue
        chave = _limpar_para_busca(limpo)
        if chave and chave not in vistos:
            vistos.add(chave)
            unicos.append(limpo)
    if not unicos:
        return "Objetivos Integrados"
    if len(unicos) == 1:
        return unicos[0]

    tem_conjuncao_e = any(re.search(r"\be\b", u, flags=re.IGNORECASE) for u in unicos)

    def _juntar(partes: Sequence[str]) -> str:
        if not tem_conjuncao_e and len(partes) == 2:
            return f"{partes[0]} e {partes[1]}"
        if not tem_conjuncao_e and len(partes) == 3:
            return f"{partes[0]}, {partes[1]} e {partes[2]}"
        return "; ".join(partes)

    combinado = _juntar(unicos)
    if len(combinado) <= max_total:
        return combinado

    cota = max(28, (max_total - (len(unicos) - 1) * 3) // len(unicos))
    partes_curtas = [_encurtar_em_palavra(u, cota) for u in unicos]
    return _juntar(partes_curtas)


def _combinar_subtopicos_fusao(
    lista_objs: Sequence[dict[str, Any]],
    max_itens: int = 6,
) -> list[str]:
    grupos_limpos: list[list[str]] = []
    vistos: set[str] = set()
    for o in lista_objs:
        brutos = o.get("subtopicos") or []
        if isinstance(brutos, str):
            brutos = [brutos]
        itens_obj: list[str] = []
        for st in brutos:
            s = re.sub(r"^[\s•☐☑✓\-–—*]+", "", str(st or "")).strip()
            if not s:
                continue
            chave = _limpar_para_busca(s)
            if chave and chave not in vistos:
                vistos.add(chave)
                itens_obj.append(s)
        grupos_limpos.append(itens_obj)

    if sum(len(g) for g in grupos_limpos) <= max_itens:
        return [st for g in grupos_limpos for st in g]

    n_grupos = len(grupos_limpos)
    escolhidos_por_grupo: list[list[str]] = [[] for _ in range(n_grupos)]
    cursores = [0] * n_grupos
    total_escolhidos = 0
    while total_escolhidos < max_itens:
        avancou = False
        for gi in range(n_grupos):
            if cursores[gi] < len(grupos_limpos[gi]):
                escolhidos_por_grupo[gi].append(grupos_limpos[gi][cursores[gi]])
                cursores[gi] += 1
                total_escolhidos += 1
                avancou = True
                if total_escolhidos >= max_itens:
                    break
        if not avancou:
            break
    return [st for g in escolhidos_por_grupo for st in g]


def aplicar_fusoes(
    config: Sequence[dict[str, Any]] | None,
    fusoes: Any,
    *,
    diagnostics: list[str] | None = None,
) -> list[dict[str, Any]]:
    """
    Funde grupos de objetivos deterministicamente em memória (idempotente, sem mutar `config`),
    normalizando IDs (`'3'` -> `'03'` -> `'03+04'`), preenchendo `fusao` para `FusionBannerFlowable`,
    combinando títulos e até 6 subtópicos limpos, mesclando cortes e desduplicando páginas repetidas.
    """
    cfg_copia = copy.deepcopy(list(config or []))
    if not fusoes or not cfg_copia:
        return cfg_copia

    grupos_entrada: list[Any]
    if isinstance(fusoes, str):
        grupos_entrada = parse_fusoes_spec(fusoes)
    else:
        grupos_entrada = list(fusoes)
        if grupos_entrada and all(isinstance(x, (str, int)) for x in grupos_entrada):
            grupos_entrada = parse_fusoes_spec(grupos_entrada)

    mapa_objs: dict[str, dict[str, Any]] = {}
    ordem_ids: list[str] = []
    for idx, obj in enumerate(cfg_copia, start=1):
        oid = _normalizar_id_objetivo(obj.get("objetivo"), idx_fallback=idx)
        obj["objetivo"] = oid
        mapa_objs[oid] = obj
        ordem_ids.append(oid)

    consumidos: set[str] = set()
    substituicoes: dict[str, dict[str, Any]] = {}

    for grupo_raw in grupos_entrada:
        if not isinstance(grupo_raw, (list, tuple, set)):
            if diagnostics is not None:
                diagnostics.append(
                    f"⚠️ **Aviso em `FUSOES`:** grupo inválido `{grupo_raw!r}` ignorado."
                )
            continue

        ids_norm: list[str] = []
        for item_id in grupo_raw:
            nid = _normalizar_id_objetivo(item_id)
            if nid and nid not in ids_norm:
                ids_norm.append(nid)

        if len(ids_norm) < 2:
            continue

        id_composto_esperado = "+".join(ids_norm)
        if id_composto_esperado in mapa_objs and not any(i in mapa_objs for i in ids_norm):
            continue

        inexistentes = [i for i in ids_norm if i not in mapa_objs]
        ja_usados = [i for i in ids_norm if i in mapa_objs and i in consumidos]
        validos = [i for i in ids_norm if i in mapa_objs and i not in consumidos]

        if inexistentes and diagnostics is not None:
            diagnostics.append(
                f"⚠️ **Aviso em `FUSOES`:** Objetivo(s) `{', '.join(inexistentes)}` não encontrado(s) no `config.json`."
            )
        if ja_usados and diagnostics is not None:
            diagnostics.append(
                f"⚠️ **Aviso em `FUSOES`:** Objetivo(s) `{', '.join(ja_usados)}` já incluído(s) em outra fusão."
            )

        if len(validos) < 2:
            continue

        objs_grupo = [mapa_objs[i] for i in validos]
        novo_id = "+".join(validos)

        linhas_fusao: list[str] = []
        for oid, o in zip(validos, objs_grupo):
            if isinstance(o.get("fusao"), list) and o["fusao"]:
                for lf in o["fusao"]:
                    if lf and str(lf).strip() and str(lf).strip() not in linhas_fusao:
                        linhas_fusao.append(str(lf).strip())
            else:
                perg = (o.get("pergunta_completa") or o.get("titulo") or "").strip()
                if re.match(
                    rf"^(?:objetivo|obj\.?)\s*0*{re.escape(oid.lstrip('0') or '0')}\b",
                    perg,
                    flags=re.IGNORECASE,
                ):
                    linha = perg
                else:
                    linha = f"Objetivo {oid}: {perg}" if perg else f"Objetivo {oid}"
                if linha not in linhas_fusao:
                    linhas_fusao.append(linha)

        titulo_combinado = _combinar_titulos_fusao([o.get("titulo", "") for o in objs_grupo])
        subtopicos_combinados = _combinar_subtopicos_fusao(objs_grupo, max_itens=6)

        cortes_mesclados: list[dict[str, Any]] = []
        for o in objs_grupo:
            cortes_mesclados.extend(copy.deepcopy(o.get("cortes", [])))

        videos_grupos = [list(o.get("videos") or []) for o in objs_grupo]
        videos_mesclados: list[dict[str, Any]] = []
        vids_vistos: set[Any] = set()
        max_vlen = max((len(vg) for vg in videos_grupos), default=0)
        for vi in range(max_vlen):
            for vg in videos_grupos:
                if vi < len(vg):
                    v_item = copy.deepcopy(vg[vi])
                    vid_key = v_item.get("video_id") or id(v_item)
                    if vid_key not in vids_vistos:
                        vids_vistos.add(vid_key)
                        videos_mesclados.append(v_item)

        obj_fundido: dict[str, Any] = {
            "objetivo": novo_id,
            "titulo": titulo_combinado,
            "pergunta_completa": "",
            "fusao": linhas_fusao,
            "subtopicos": subtopicos_combinados,
            "cortes": cortes_mesclados,
        }
        if videos_mesclados:
            obj_fundido["videos"] = videos_mesclados

        obj_fundido = consolidar_cortes_contiguos([obj_fundido], diagnostics=diagnostics)[0]

        primeiro_id = validos[0]
        substituicoes[primeiro_id] = obj_fundido
        consumidos.update(validos)

    if not substituicoes:
        return cfg_copia

    resultado: list[dict[str, Any]] = []
    for oid in ordem_ids:
        if oid in substituicoes:
            resultado.append(substituicoes[oid])
        elif oid not in consumidos:
            resultado.append(mapa_objs[oid])
    return resultado


def sincronizar_videos_config_base(
    config_base: Sequence[dict[str, Any]] | None,
    config_curado: Sequence[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Sincroniza vídeos curados em memória de volta para `config_base` sem destruir objetivos separados."""
    base_out = copy.deepcopy(list(config_base or []))
    mapa_videos: dict[str, list[dict[str, Any]]] = {}
    for idx, obj_c in enumerate(config_curado or [], start=1):
        oid = _normalizar_id_objetivo(obj_c.get("objetivo"), idx_fallback=idx)
        vids = copy.deepcopy(obj_c.get("videos", []))
        mapa_videos[oid] = vids
        if "+" in oid:
            for parte in oid.split("+"):
                p_norm = _normalizar_id_objetivo(parte)
                if p_norm:
                    mapa_videos[p_norm] = copy.deepcopy(vids)
    for idx, obj_b in enumerate(base_out, start=1):
        bid = _normalizar_id_objetivo(obj_b.get("objetivo"), idx_fallback=idx)
        if bid in mapa_videos:
            obj_b["videos"] = mapa_videos[bid]
    return base_out


def validar_config(
    config: Sequence[dict[str, Any]],
    pasta_livros: str,
    *,
    catalogo_nomes_remoto: Sequence[str] | None = None,
) -> list[str]:
    erros: list[str] = []
    if not config:
        return ["Nenhum objetivo com cobertura encontrado em config.json."]

    arquivos_locais = (
        [f for f in os.listdir(pasta_livros) if f.lower().endswith(".pdf")]
        if os.path.isdir(pasta_livros)
        else []
    )
    universo_nomes = list(dict.fromkeys(list(catalogo_nomes_remoto or []) + arquivos_locais))
    mapa_clean_para_real = {_limpar_para_busca(f): f for f in universo_nomes}
    cache_totais: dict[str, int] = {}

    for obj in config:
        rotulo = f'Objetivo {obj["objetivo"]}'
        if not obj.get("cortes"):
            erros.append(f"[{rotulo}] Lista de cortes vazia.")
            continue
        paginas_vistas: dict[tuple[str, int], int] = {}
        for i, corte in enumerate(obj["cortes"]):
            if corte.get("_erro_intervalo"):
                erros.append(
                    f'[{rotulo}] {corte.get("arquivo", "?")}: intervalo de páginas invertido '
                    f'({corte["_erro_intervalo"]}). Confira o número inicial e final no roteiro.'
                )
                continue
            arquivo_resolvido = resolver_arquivo_pdf(
                corte["arquivo"],
                pasta_livros,
                arquivos_reais=arquivos_locais or universo_nomes,
            )
            corte["arquivo"] = arquivo_resolvido
            nome_real = arquivo_resolvido
            caminho = os.path.join(pasta_livros, nome_real)

            if not os.path.exists(caminho):
                sugestao_clean = get_close_matches(
                    _limpar_para_busca(corte["arquivo"]),
                    list(mapa_clean_para_real.keys()),
                    n=1,
                    cutoff=0.55,
                )
                hint = (
                    f' (💡 Sugestão mais próxima: "{mapa_clean_para_real[sugestao_clean[0]]}")'
                    if sugestao_clean
                    else ""
                )
                erros.append(f'[{rotulo}] Arquivo não encontrado no Drive: "{corte["arquivo"]}"{hint}')
                continue

            if not isinstance(corte.get("paginas"), list) or len(corte["paginas"]) == 0:
                erros.append(f'[{rotulo}] {nome_real}: campo "paginas" vazio ou inválido.')
                continue

            total = _obter_total_paginas(caminho, cache_totais)
            for pg in corte["paginas"]:
                if not isinstance(pg, int) or isinstance(pg, bool):
                    erros.append(f'[{rotulo}] {nome_real}: página "{pg}" não é um número inteiro.')
                    continue
                if pg < 1:
                    erros.append(
                        f"[{rotulo}] {nome_real}: página física {pg} inválida (≤ 0). "
                        "O offset configurado gerou um número negativo. Verifique se as páginas no roteiro já eram do leitor."
                    )
                elif pg > total:
                    erros.append(
                        f"[{rotulo}] {nome_real}: página física {pg} inválida (arquivo possui {total} páginas). "
                        "Se o livro foi fatiado em partes, verifique o offset da parte em offsets.json."
                    )
                chave = (nome_real, pg)
                if chave in paginas_vistas:
                    erros.append(
                        f'[{rotulo}] Página {pg} de "{nome_real}" duplicada nos cortes {paginas_vistas[chave]+1} e {i+1}.'
                    )
                else:
                    paginas_vistas[chave] = i
    return erros


def extrair_preview_primeira_pagina(
    caminho_pdf: str,
    pagina_fisica: int,
    readers_cache: dict[str, PdfReader] | None = None,
    max_chars: int = 100,
) -> str:
    """
    Lê a 1ª página física de um corte (reaproveitando cache de PdfReader) e extrai
    as 2 primeiras linhas não-vazias de texto (~100 caracteres) para auditoria visual de offset.
    """
    if readers_cache is None:
        readers_cache = {}
    try:
        if caminho_pdf not in readers_cache:
            readers_cache[caminho_pdf] = PdfReader(caminho_pdf)
        reader = readers_cache[caminho_pdf]
        idx = int(pagina_fisica) - 1
        if not (0 <= idx < len(reader.pages)):
            return "[página fora do intervalo do PDF]"
        bruto = reader.pages[idx].extract_text() or ""
    except Exception as exc:
        return f"[não foi possível ler texto da página: {type(exc).__name__}]"

    limpo = (
        bruto.replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\u00a0", " ")
        .replace("\u00ad", "")
    )
    limpo = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]+", " ", limpo)
    todas_linhas: list[str] = []
    for ln in limpo.split("\n"):
        compacta = " ".join(ln.split()).strip()
        if compacta and any(ch.isalnum() for ch in compacta):
            todas_linhas.append(compacta)

    if not todas_linhas:
        return "[página escaneada / sem texto selecionável]"

    substantivas = [
        ln for ln in todas_linhas if not re.fullmatch(r"[\d\s./\-–—]+", ln)
    ]
    duas_linhas = substantivas[:2] if substantivas else todas_linhas[:2]
    trecho = " ".join(duas_linhas)
    if len(trecho) > max_chars:
        corte_idx = max_chars - 4
        espaco = trecho.rfind(" ", int(corte_idx * 0.65), corte_idx + 1)
        if espaco > 0:
            corte_idx = espaco
        trecho = trecho[:corte_idx].rstrip(" ,;:-—·") + " ..."
    return f'"{trecho}"'


# ==============================================================================
# MOTOR EDITORIAL PDF A4 — VARIAÇÃO C (CAPAS, SEPARADORES, RODAPÉ E CONSOLIDADO)
# ==============================================================================


def _registrar_fontes_editoriais() -> dict[str, str]:
    """Registra famílias TrueType UTF-8 (Noto -> Liberation -> DejaVu -> Type1 fallback)."""
    if _FONT_CACHE:
        return _FONT_CACHE

    candidatos_serif = [
        (
            "/usr/share/fonts/truetype/noto/NotoSerif-Regular.ttf",
            "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf",
            "/usr/share/fonts/truetype/noto/NotoSerif-Italic.ttf",
            "/usr/share/fonts/truetype/noto/NotoSerif-BoldItalic.ttf",
        ),
        (
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSerif-BoldItalic.ttf",
        ),
        (
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-BoldItalic.ttf",
        ),
    ]
    candidatos_sans = [
        (
            "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Italic.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-BoldItalic.ttf",
        ),
        (
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Italic.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-BoldItalic.ttf",
        ),
        (
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-BoldOblique.ttf",
        ),
    ]

    serif_map = {
        "serif": "Times-Roman",
        "serif_bold": "Times-Bold",
        "serif_italic": "Times-Italic",
        "serif_bold_italic": "Times-BoldItalic",
    }
    for reg, bld, ita, bita in candidatos_serif:
        if all(os.path.exists(p) for p in (reg, bld, ita, bita)):
            try:
                pdfmetrics.registerFont(TTFont("MedSerif", reg))
                pdfmetrics.registerFont(TTFont("MedSerif-Bold", bld))
                pdfmetrics.registerFont(TTFont("MedSerif-Italic", ita))
                pdfmetrics.registerFont(TTFont("MedSerif-BoldItalic", bita))
                pdfmetrics.registerFontFamily(
                    "MedSerif",
                    normal="MedSerif",
                    bold="MedSerif-Bold",
                    italic="MedSerif-Italic",
                    boldItalic="MedSerif-BoldItalic",
                )
                serif_map = {
                    "serif": "MedSerif",
                    "serif_bold": "MedSerif-Bold",
                    "serif_italic": "MedSerif-Italic",
                    "serif_bold_italic": "MedSerif-BoldItalic",
                }
                break
            except Exception:
                pass

    sans_map = {
        "sans": "Helvetica",
        "sans_bold": "Helvetica-Bold",
        "sans_italic": "Helvetica-Oblique",
        "sans_bold_italic": "Helvetica-BoldOblique",
    }
    for reg, bld, ita, bita in candidatos_sans:
        if all(os.path.exists(p) for p in (reg, bld, ita, bita)):
            try:
                pdfmetrics.registerFont(TTFont("MedSans", reg))
                pdfmetrics.registerFont(TTFont("MedSans-Bold", bld))
                pdfmetrics.registerFont(TTFont("MedSans-Italic", ita))
                pdfmetrics.registerFont(TTFont("MedSans-BoldItalic", bita))
                pdfmetrics.registerFontFamily(
                    "MedSans",
                    normal="MedSans",
                    bold="MedSans-Bold",
                    italic="MedSans-Italic",
                    boldItalic="MedSans-BoldItalic",
                )
                sans_map = {
                    "sans": "MedSans",
                    "sans_bold": "MedSans-Bold",
                    "sans_italic": "MedSans-Italic",
                    "sans_bold_italic": "MedSans-BoldItalic",
                }
                break
            except Exception:
                pass

    _FONT_CACHE.update(serif_map)
    _FONT_CACHE.update(sans_map)
    return _FONT_CACHE


def _tracked_width(texto: str, font_name: str, font_size: float, tracking: float = 0.0) -> float:
    if not texto:
        return 0.0
    return pdfmetrics.stringWidth(texto, font_name, font_size) + tracking * max(0, len(texto) - 1)


def _draw_tracked_string(
    c: rl_canvas.Canvas,
    x: float,
    y: float,
    texto: str,
    font_name: str,
    font_size: float,
    tracking: float = 0.0,
    color: Any = None,
    align: str = "left",
) -> None:
    if not texto:
        return
    w = _tracked_width(texto, font_name, font_size, tracking)
    draw_x = x
    if align == "center":
        draw_x = x - (w / 2.0)
    elif align == "right":
        draw_x = x - w
    c.saveState()
    if color is not None:
        c.setFillColor(color)
    t = c.beginText(draw_x, y)
    t.setFont(font_name, font_size)
    t.setCharSpace(tracking)
    t.textLine(texto)
    c.drawText(t)
    c.restoreState()


def _truncar_texto(
    texto: Any,
    font_name: str,
    font_size: float,
    max_width: float,
    tracking: float = 0.0,
) -> str:
    s = str(texto or "").rstrip()
    if not s or _tracked_width(s, font_name, font_size, tracking) <= max_width:
        return s
    reticencias = "…"
    for fim in range(len(s) - 1, 0, -1):
        cand = s[:fim].rstrip() + reticencias
        if _tracked_width(cand, font_name, font_size, tracking) <= max_width:
            return cand
    return reticencias


class CoverBipartiteHeaderFlowable(Flowable):
    """Faixa institucional superior bipartida da Variação C (#3F5022 número + #556B2F título)."""

    LEFT_W = 136.0

    def __init__(
        self,
        objetivo: str,
        titulo: str,
        faculdade: str,
        modulo_nome: str,
        problema_nome: str,
        fonts: dict[str, str],
    ) -> None:
        super().__init__()
        self.objetivo = str(objetivo or "").strip()
        self.titulo = str(titulo or "").strip()
        self.faculdade = str(faculdade or "").strip()
        self.modulo_nome = str(modulo_nome or "").strip()
        self.problema_nome = str(problema_nome or "").strip()
        self.fonts = fonts
        self._sess_para: Paragraph | None = None
        self._sess_h = 0.0
        self._title_para: Paragraph | None = None
        self._title_h = 0.0

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        self.width = availWidth
        right_w = max(120.0, availWidth - self.LEFT_W)
        text_w = right_w - 28.0 - 38.0

        mod_up = html.escape(self.modulo_nome.upper()) if self.modulo_nome else ""
        prob_up = html.escape(self.problema_nome.upper()) if self.problema_nome else ""
        if mod_up and prob_up:
            sess_markup = (
                f'{mod_up}&nbsp;&nbsp;&bull;&nbsp;&nbsp;'
                f'<font name="{self.fonts["sans_bold"]}" color="#FFFFFF">{prob_up}</font>'
            )
        elif prob_up:
            sess_markup = f'<font name="{self.fonts["sans_bold"]}" color="#FFFFFF">{prob_up}</font>'
        else:
            sess_markup = mod_up

        if sess_markup:
            sess_style = ParagraphStyle(
                "cover_sess",
                fontName=self.fonts["sans"],
                fontSize=8.6,
                leading=12.0,
                textColor=PALETTE["on_dark_muted"],
            )
            self._sess_para = Paragraph(sess_markup, sess_style)
            _, self._sess_h = self._sess_para.wrap(text_w, availHeight)
        else:
            self._sess_para = None
            self._sess_h = 0.0

        title_style = ParagraphStyle(
            "cover_title",
            fontName=self.fonts["serif_bold"],
            fontSize=20.5,
            leading=25.5,
            textColor=PALETTE["white"],
        )
        self._title_para = Paragraph(html.escape(self.titulo), title_style)
        _, self._title_h = self._title_para.wrap(text_w, availHeight)

        gap = 10.0 if self._sess_para else 0.0
        content_h = self._sess_h + gap + self._title_h
        self.height = max(124.0, content_h + 48.0)
        return self.width, self.height

    def draw(self) -> None:
        c = self.canv
        c.saveState()

        c.setFillColor(PALETTE["olive_dark"])
        c.rect(0, 0, self.LEFT_W, self.height, fill=1, stroke=0)

        c.setFillColor(PALETTE["moss"])
        c.rect(self.LEFT_W, 0, self.width - self.LEFT_W, self.height, fill=1, stroke=0)

        num_size = 56.0
        while (
            num_size > 20.0
            and pdfmetrics.stringWidth(self.objetivo, self.fonts["serif_bold"], num_size)
            > (self.LEFT_W - 22.0)
        ):
            num_size -= 2.0

        cap_h = num_size * 0.72
        has_fac = bool(self.faculdade)
        stack_h = 7.0 + 10.0 + cap_h + (12.0 + 7.0 if has_fac else 0.0)
        top_y = (self.height + stack_h) / 2.0
        cx = self.LEFT_W / 2.0

        y_lbl = top_y - 7.0
        _draw_tracked_string(
            c,
            cx,
            y_lbl,
            "OBJETIVO",
            self.fonts["sans_bold"],
            8.0,
            tracking=1.4,
            color=PALETTE["on_dark_muted"],
            align="center",
        )

        y_num = y_lbl - 10.0 - cap_h
        c.setFillColor(PALETTE["white"])
        c.setFont(self.fonts["serif_bold"], num_size)
        c.drawCentredString(cx, y_num, self.objetivo)

        if has_fac:
            y_fac = y_num - 12.0 - 7.0
            _draw_tracked_string(
                c,
                cx,
                y_fac,
                self.faculdade.upper(),
                self.fonts["sans_bold"],
                7.8,
                tracking=1.1,
                color=PALETTE["on_dark_sub"],
                align="center",
            )

        gap = 10.0 if self._sess_para else 0.0
        content_h = self._sess_h + gap + self._title_h
        cur_top = (self.height + content_h) / 2.0
        x_right = self.LEFT_W + 28.0

        if self._sess_para is not None:
            self._sess_para.drawOn(c, x_right, cur_top - self._sess_h)
            cur_top -= self._sess_h + gap
        if self._title_para is not None:
            self._title_para.drawOn(c, x_right, cur_top - self._title_h)

        c.restoreState()


class GuidingQuestionBandFlowable(Flowable):
    """Faixa full-bleed verde-sálvia suave dando protagonismo à Pergunta Norteadora."""

    def __init__(self, pergunta_completa: str, fonts: dict[str, str]) -> None:
        super().__init__()
        self.pergunta = str(pergunta_completa or "").strip()
        self.fonts = fonts
        self._para: Paragraph | None = None
        self._para_h = 0.0

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        self.width = availWidth
        q_width = max(120.0, availWidth - 68.0 - 43.0)
        q_style = ParagraphStyle(
            "cover_question",
            fontName=self.fonts["serif_italic"],
            fontSize=13.2,
            leading=19.2,
            textColor=PALETTE["ink_strong"],
        )
        self._para = Paragraph(html.escape(self.pergunta), q_style)
        _, self._para_h = self._para.wrap(q_width, availHeight)
        self.height = 16.0 + 7.5 + 6.0 + self._para_h + 18.0
        return self.width, self.height

    def draw(self) -> None:
        c = self.canv
        c.saveState()

        c.setFillColor(PALETTE["sage_surface"])
        c.rect(0, 0, self.width, self.height, fill=1, stroke=0)

        c.setStrokeColor(PALETTE["sage_border"])
        c.setLineWidth(1.0)
        c.line(0, 0, self.width, 0)

        c.setFillColor(PALETTE["sage_accent"])
        c.setFont(self.fonts["serif_bold"], 36.0)
        c.drawString(42.0, self.height - 16.0 - 23.0, "“")

        y_label = self.height - 16.0 - 7.5
        _draw_tracked_string(
            c,
            68.0,
            y_label,
            "PERGUNTA NORTEADORA",
            self.fonts["sans_bold"],
            8.2,
            tracking=1.2,
            color=PALETTE["moss"],
            align="left",
        )

        y_para = y_label - 6.0 - self._para_h
        if self._para is not None:
            self._para.drawOn(c, 68.0, y_para)

        c.restoreState()


class HairlineDividerFlowable(Flowable):
    def __init__(
        self,
        color: Any = None,
        thickness: float = 0.6,
        space_before: float = 0.0,
        space_after: float = 0.0,
    ) -> None:
        super().__init__()
        self.color = color or PALETTE["divider"]
        self.thickness = thickness
        self.space_before = space_before
        self.space_after = space_after

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        self.width = availWidth
        self.height = self.space_before + self.thickness + self.space_after
        return self.width, self.height

    def draw(self) -> None:
        c = self.canv
        c.saveState()
        c.setStrokeColor(self.color)
        c.setLineWidth(self.thickness)
        y = self.space_after + (self.thickness / 2.0)
        c.line(0, y, self.width, y)
        c.restoreState()


class SectionHeadingFlowable(Flowable):
    def __init__(self, texto: str, fonts: dict[str, str], space_after: float = 8.0) -> None:
        super().__init__()
        self.texto = str(texto or "").upper()
        self.fonts = fonts
        self.space_after = space_after

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        self.width = availWidth
        self.height = 10.0 + self.space_after
        return self.width, self.height

    def draw(self) -> None:
        _draw_tracked_string(
            self.canv,
            0.0,
            self.space_after + 1.5,
            self.texto,
            self.fonts["sans_bold"],
            9.0,
            tracking=1.2,
            color=PALETTE["moss"],
            align="left",
        )


class FusionBannerFlowable(Flowable):
    def __init__(self, fusao: Any, fonts: dict[str, str]) -> None:
        super().__init__()
        linhas = fusao if isinstance(fusao, list) else [fusao]
        self.linhas = [str(x).strip() for x in linhas if x and str(x).strip()]
        self.fonts = fonts
        self._paras: list[tuple[Paragraph, float]] = []

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        self.width = availWidth
        inner_w = max(80.0, availWidth - 24.0)
        st = ParagraphStyle(
            "fusion_item",
            fontName=self.fonts["sans"],
            fontSize=9.2,
            leading=13.2,
            textColor=PALETTE["ink_body"],
        )
        self._paras = []
        total_p = 0.0
        for linha in self.linhas:
            p = Paragraph(f"&bull;&nbsp;&nbsp;{html.escape(linha)}", st)
            _, ph = p.wrap(inner_w, availHeight)
            self._paras.append((p, ph))
            total_p += ph + 2.5
        self.height = 9.0 + 10.0 + 4.0 + max(0.0, total_p - 2.5) + 9.0
        return self.width, self.height

    def draw(self) -> None:
        c = self.canv
        c.saveState()
        c.setFillColor(PALETTE["fusion_bg"])
        c.rect(0, 0, self.width, self.height, fill=1, stroke=0)
        c.setStrokeColor(PALETTE["moss"])
        c.setLineWidth(1.0)
        c.line(0, self.height, self.width, self.height)
        c.line(0, 0, self.width, 0)

        y_hdr = self.height - 9.0 - 8.0
        _draw_tracked_string(
            c,
            12.0,
            y_hdr,
            "ESTE MATERIAL ABRANGE MAIS DE UM OBJETIVO",
            self.fonts["sans_bold"],
            8.0,
            tracking=0.9,
            color=PALETTE["moss"],
            align="left",
        )

        cur_y = y_hdr - 4.0
        for p, ph in self._paras:
            cur_y -= ph
            p.drawOn(c, 12.0, cur_y)
            cur_y -= 2.5
        c.restoreState()


class TopicChecklistItemFlowable(Flowable):
    """Item de Tópicos Importantes com caixa de seleção vetorial nítida."""

    def __init__(self, texto: str, fonts: dict[str, str], compact: bool = False) -> None:
        super().__init__()
        self.texto = str(texto or "").strip()
        self.fonts = fonts
        self.compact = compact
        self._para: Paragraph | None = None
        self._para_h = 0.0

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        self.width = availWidth
        st = ParagraphStyle(
            "topic_item",
            fontName=self.fonts["sans"],
            fontSize=10.2 if self.compact else 10.6,
            leading=14.2 if self.compact else 15.0,
            textColor=PALETTE["ink"],
        )
        self._para = Paragraph(html.escape(self.texto), st)
        _, self._para_h = self._para.wrap(max(80.0, availWidth - 20.0), availHeight)
        gap = 5.0 if self.compact else 7.0
        self.height = max(13.0, self._para_h) + gap
        return self.width, self.height

    def draw(self) -> None:
        c = self.canv
        c.saveState()
        gap = 5.0 if self.compact else 7.0
        top_y = self.height

        box_s = 9.2
        box_y = top_y - box_s - 1.7
        c.setStrokeColor(PALETTE["moss"])
        c.setFillColor(PALETTE["white"])
        c.setLineWidth(1.1)
        c.roundRect(0.5, box_y, box_s, box_s, 1.4, fill=1, stroke=1)

        if self._para is not None:
            self._para.drawOn(c, 20.0, gap)
        c.restoreState()


class SourceIndexRowFlowable(Flowable):
    """Linha de Fontes Incluídas com pontilhado editorial e registro de área clicável (`/Link`)."""

    def __init__(
        self,
        fonte_item: dict[str, Any],
        fonts: dict[str, str],
        link_registry: list[dict[str, Any]] | None = None,
        compact: bool = False,
    ) -> None:
        super().__init__()
        self.livro = str(fonte_item.get("livro", "")).strip()
        self.capitulo = str(fonte_item.get("capitulo", "")).strip()
        self.pag_pdf = fonte_item.get("pag_pdf", 1)
        self.target_page_idx = fonte_item.get("target_page_idx")
        self.fonts = fonts
        self.link_registry = link_registry
        self.compact = compact

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        self.width = availWidth
        self.height = 16.5 if self.compact else 19.0
        return self.width, self.height

    def draw(self) -> None:
        c = self.canv
        c.saveState()

        f_livro = self.fonts["serif_bold"]
        f_cap = self.fonts["sans"]
        f_pag = self.fonts["sans_bold"]
        sz_livro = 10.2 if self.compact else 10.6
        sz_cap = 9.0 if self.compact else 9.3
        sz_pag = 9.6 if self.compact else 10.0
        y_base = 5.0 if self.compact else 6.0

        pag_label = f"p. {self.pag_pdf}"
        pag_w = pdfmetrics.stringWidth(pag_label, f_pag, sz_pag)
        max_left_w = max(100.0, self.width - pag_w - 30.0)

        livro_txt = _truncar_texto(self.livro, f_livro, sz_livro, max_left_w)
        livro_w = pdfmetrics.stringWidth(livro_txt, f_livro, sz_livro)

        c.setFillColor(PALETTE["ink"])
        c.setFont(f_livro, sz_livro)
        c.drawString(0.0, y_base, livro_txt)
        left_end = livro_w

        if self.capitulo and (max_left_w - livro_w) > 42.0:
            cap_gap = 5.0
            cap_raw = f"—  {self.capitulo}"
            cap_txt = _truncar_texto(cap_raw, f_cap, sz_cap, max_left_w - livro_w - cap_gap)
            c.setFillColor(PALETTE["muted"])
            c.setFont(f_cap, sz_cap)
            c.drawString(livro_w + cap_gap, y_base, cap_txt)
            left_end += cap_gap + pdfmetrics.stringWidth(cap_txt, f_cap, sz_cap)

        dots_start = left_end + 8.0
        dots_end = self.width - pag_w - 8.0
        if dots_end > dots_start + 6.0:
            c.setFillColor(PALETTE["dots"])
            dx = dots_start
            while dx < dots_end:
                c.circle(dx, y_base + 2.2, 0.55, fill=1, stroke=0)
                dx += 4.5

        pag_x = self.width - pag_w
        c.setFillColor(PALETTE["moss"])
        c.setFont(f_pag, sz_pag)
        c.drawString(pag_x, y_base, pag_label)
        c.setStrokeColor(PALETTE["moss"])
        c.setLineWidth(0.7)
        c.line(pag_x, y_base - 1.5, self.width, y_base - 1.5)

        if self.link_registry is not None and self.target_page_idx is not None:
            x1, y1 = c.absolutePosition(0.0, 1.0)
            x2, y2 = c.absolutePosition(self.width, self.height - 1.0)
            page_in_capa = c.getPageNumber() - 1
            self.link_registry.append(
                {
                    "src_page_idx": page_in_capa,
                    "rect": (float(x1), float(y1), float(x2), float(y2)),
                    "target_page_idx": int(self.target_page_idx),
                }
            )

        c.restoreState()


def _extrair_duracao_min_video(video_item: Any) -> int | None:
    if not isinstance(video_item, dict):
        return None
    dur_raw = video_item.get("duracao_min")
    if dur_raw is None:
        dur_raw = video_item.get("duration_mins")
    if dur_raw is None or isinstance(dur_raw, bool):
        return None
    try:
        val = int(round(float(str(dur_raw).strip())))
        return val if val > 0 else None
    except (ValueError, TypeError):
        return None


def _formatar_selo_video(video_item: Any) -> str:
    if not isinstance(video_item, dict):
        return ""
    canal = html.unescape(
        str(video_item.get("canal") or video_item.get("channel") or "").strip()
    )
    dur_min = _extrair_duracao_min_video(video_item)
    if canal and dur_min:
        return f"{canal} · {dur_min} min"
    if canal:
        return canal
    if dur_min:
        return f"{dur_min} min"
    return ""


class VideoComplementarItemFlowable(Flowable):
    """Linha de Videoaulas Complementares com ícone play vetorial, link clicável e selo `Canal · XX min`."""

    MAX_BADGE_TXT_W = 178.0

    def __init__(
        self,
        video_item: dict[str, Any],
        fonts: dict[str, str],
        compact: bool = False,
    ) -> None:
        super().__init__()
        self.video_id = str(video_item.get("video_id", "")).strip()
        self.titulo = html.unescape(str(video_item.get("titulo_formatado", "")).strip())
        self.canal = html.unescape(
            str(video_item.get("canal") or video_item.get("channel") or "").strip()
        )
        self.duracao_min = _extrair_duracao_min_video(video_item)
        self.fonts = fonts
        self.compact = compact
        self._para: Paragraph | None = None
        self._para_h = 0.0
        self._badge_w = 0.0
        self._selo_txt = ""

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        self.width = availWidth
        f_badge = self.fonts["sans_bold"]
        sz_badge = 8.2
        if self.canal and self.duracao_min:
            sufixo = f" · {self.duracao_min} min"
            suf_w = pdfmetrics.stringWidth(sufixo, f_badge, sz_badge)
            canal_max_w = max(44.0, self.MAX_BADGE_TXT_W - suf_w)
            canal_fit = _truncar_texto(self.canal, f_badge, sz_badge, canal_max_w)
            self._selo_txt = f"{canal_fit}{sufixo}"
        elif self.canal:
            self._selo_txt = _truncar_texto(self.canal, f_badge, sz_badge, self.MAX_BADGE_TXT_W)
        elif self.duracao_min:
            self._selo_txt = f"{self.duracao_min} min"
        else:
            self._selo_txt = ""

        if self._selo_txt:
            cw = pdfmetrics.stringWidth(self._selo_txt, f_badge, sz_badge)
            self._badge_w = cw + 15.0
        else:
            self._badge_w = 0.0

        right_reserve = (self._badge_w + 12.0) if self._badge_w > 0 else 0.0
        title_avail = max(100.0, availWidth - 14.0 - right_reserve)

        url = f"https://youtube.com/watch?v={self.video_id}"
        safe_url = html.escape(url, quote=True)
        safe_title = html.escape(self.titulo)
        st = ParagraphStyle(
            "video_link",
            fontName=self.fonts["sans"],
            fontSize=9.8 if self.compact else 10.2,
            leading=13.8 if self.compact else 14.5,
            textColor=PALETTE["link_blue"],
        )
        self._para = Paragraph(f'<a href="{safe_url}" color="#1E4F8A"><u>{safe_title}</u></a>', st)
        _, self._para_h = self._para.wrap(title_avail, availHeight)
        gap = 5.0 if self.compact else 7.0
        self.height = max(self._para_h, 16.0 if self._badge_w > 0 else 0.0) + gap
        return self.width, self.height

    def draw(self) -> None:
        c = self.canv
        c.saveState()
        top_y = self.height

        tri_top = top_y - 3.2
        tri_bot = tri_top - 7.0
        tri_mid = (tri_top + tri_bot) / 2.0
        p = c.beginPath()
        p.moveTo(1.0, tri_top)
        p.lineTo(7.2, tri_mid)
        p.lineTo(1.0, tri_bot)
        p.close()
        c.setFillColor(PALETTE["link_blue"])
        c.drawPath(p, fill=1, stroke=0)

        if self._para is not None:
            self._para.drawOn(c, 14.0, self.height - self._para_h)

        if self._badge_w > 0 and self._selo_txt:
            bh = 15.5
            bx = self.width - self._badge_w
            by = top_y - bh - 0.5
            c.setFillColor(PALETTE["sage_pill"])
            c.roundRect(bx, by, self._badge_w, bh, 3.0, fill=1, stroke=0)
            c.setFillColor(PALETTE["olive_dark"])
            c.setFont(self.fonts["sans_bold"], 8.2)
            c.drawCentredString(bx + (self._badge_w / 2.0), by + 5.1, self._selo_txt)

        c.restoreState()


def gerar_capa(
    objetivo: str,
    titulo: str,
    pergunta_completa: str,
    fusao: Any = None,
    videos: Sequence[dict[str, Any]] | None = None,
    subtopicos: Sequence[str] | str | None = None,
    fontes_resumo: Sequence[dict[str, Any]] | None = None,
    incluir_fontes: bool = True,
    faculdade: str = "",
    modulo_nome: str = "",
    problema_nome: str = "",
    monitor_nome: str = "",
    return_links: bool = False,
) -> Any:
    """Gera a capa editorial em tamanho A4 conforme a Variação C definitiva."""
    fonts = _registrar_fontes_editoriais()
    monitor_eff = (
        str(monitor_nome or "").strip()
        or DEFAULT_ROUTER.get(str(faculdade or "").strip().upper(), {}).get("monitor", "Medhelp")
    )
    autoria_texto = f"© Conteúdo Autoral  •  {monitor_eff}"
    W, H = A4
    margin_x = 43.0
    link_registry: list[dict[str, Any]] = []

    def _draw_footer(canv: rl_canvas.Canvas, doc_obj: Any) -> None:
        canv.saveState()
        y_line = 40.0
        canv.setStrokeColor(PALETTE["sage_border"])
        canv.setLineWidth(0.7)
        canv.line(margin_x, y_line, W - margin_x, y_line)

        canv.setFillColor(PALETTE["muted"])
        canv.setFont(fonts["sans"], 8.2)
        canv.drawString(margin_x, 24.5, autoria_texto)

        _draw_tracked_string(
            canv,
            W - margin_x,
            24.5,
            "MEDHELP",
            fonts["serif_bold"],
            8.8,
            tracking=0.8,
            color=PALETTE["moss"],
            align="right",
        )
        canv.restoreState()

    buffer = io.BytesIO()
    doc = BaseDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=0.0,
        rightMargin=0.0,
        topMargin=0.0,
        bottomMargin=0.0,
    )
    frame_first = Frame(
        0.0,
        48.0,
        W,
        H - 48.0,
        leftPadding=0.0,
        rightPadding=0.0,
        topPadding=0.0,
        bottomPadding=6.0,
        id="cover_first",
    )
    frame_later = Frame(
        0.0,
        48.0,
        W,
        H - 48.0,
        leftPadding=0.0,
        rightPadding=0.0,
        topPadding=34.0,
        bottomPadding=6.0,
        id="cover_later",
    )
    doc.addPageTemplates(
        [
            PageTemplate(id="FirstCover", frames=[frame_first], onPage=_draw_footer),
            PageTemplate(id="LaterCover", frames=[frame_later], onPage=_draw_footer),
        ]
    )

    if isinstance(subtopicos, str):
        subtopicos_seq: Sequence[str] = [subtopicos]
    else:
        subtopicos_seq = list(subtopicos or [])

    topicos_limpos = [str(st).strip() for st in subtopicos_seq if st and str(st).strip()]
    fontes_ativas = list(fontes_resumo or []) if incluir_fontes else []
    valid_vids = [v for v in (videos or []) if is_valid_youtube_id(v.get("video_id", ""))]

    compact = bool((fusao and fontes_ativas) or (len(topicos_limpos) + len(fontes_ativas) >= 9))

    elems: list[Any] = [
        NextPageTemplate("LaterCover"),
        CoverBipartiteHeaderFlowable(
            objetivo,
            titulo,
            faculdade,
            modulo_nome,
            problema_nome,
            fonts,
        ),
    ]
    if pergunta_completa and str(pergunta_completa).strip():
        elems.append(GuidingQuestionBandFlowable(pergunta_completa, fonts))

    elems.append(Indenter(left=margin_x, right=margin_x))
    elems.append(Spacer(1, 14.0 if compact else 20.0))

    if fusao:
        elems.append(FusionBannerFlowable(fusao, fonts))
        elems.append(Spacer(1, 12.0 if compact else 16.0))

    has_prev_section = False

    if topicos_limpos:
        elems.append(
            SectionHeadingFlowable(
                "TÓPICOS IMPORTANTES",
                fonts,
                space_after=7.0 if compact else 9.0,
            )
        )
        for st in topicos_limpos:
            elems.append(TopicChecklistItemFlowable(st, fonts, compact=compact))
        has_prev_section = True

    if fontes_ativas:
        if has_prev_section:
            elems.append(
                HairlineDividerFlowable(
                    space_before=6.0 if compact else 10.0,
                    space_after=10.0 if compact else 14.0,
                )
            )
        elems.append(
            SectionHeadingFlowable(
                "FONTES INCLUÍDAS",
                fonts,
                space_after=6.0 if compact else 8.0,
            )
        )
        for f_item in fontes_ativas:
            elems.append(
                SourceIndexRowFlowable(
                    f_item,
                    fonts,
                    link_registry=link_registry,
                    compact=compact,
                )
            )
        has_prev_section = True

    if valid_vids:
        if has_prev_section:
            elems.append(
                HairlineDividerFlowable(
                    space_before=6.0 if compact else 10.0,
                    space_after=10.0 if compact else 14.0,
                )
            )
        elems.append(
            SectionHeadingFlowable(
                "VIDEOAULAS COMPLEMENTARES",
                fonts,
                space_after=7.0 if compact else 9.0,
            )
        )
        for vid in valid_vids[:2]:
            elems.append(VideoComplementarItemFlowable(vid, fonts, compact=compact))

    elems.append(Indenter(left=-margin_x, right=-margin_x))

    doc.build(elems)
    buffer.seek(0)
    if return_links:
        return buffer, link_registry
    return buffer


def gerar_separador(
    nome_livro: str,
    capitulo: str = "",
    secao: str = "",
    pagesize: tuple[float, float] = A4,
    objetivo: str = "",
    idx_fonte: int = 1,
    total_fontes: int = 1,
    faculdade: str = "",
    modulo_nome: str = "",
    problema_nome: str = "",
    return_links: bool = False,
) -> Any:
    """Gera o separador interno conforme a Variação C (Faixa bipartida + Coluna lateral 28/72)."""
    fonts = _registrar_fontes_editoriais()
    fac_str = str(faculdade or "").strip()
    mod_str = str(modulo_nome or "").strip()
    prob_str = str(problema_nome or "").strip()
    obj_str = str(objetivo or "").strip()

    buffer = io.BytesIO()
    W, H = pagesize
    c = rl_canvas.Canvas(buffer, pagesize=pagesize)

    sidebar_w = 164.0
    topbar_h = 42.0
    body_h = H - topbar_h

    c.setFillColor(PALETTE["white"])
    c.rect(0, 0, W, H, fill=1, stroke=0)

    c.setFillColor(PALETTE["sage_surface"])
    c.rect(0, 0, sidebar_w, body_h, fill=1, stroke=0)
    c.setStrokeColor(PALETTE["sage_border"])
    c.setLineWidth(1.0)
    c.line(sidebar_w, 0, sidebar_w, body_h)

    c.setFillColor(PALETTE["olive_dark"])
    c.rect(0, body_h, sidebar_w, topbar_h, fill=1, stroke=0)
    c.setFillColor(PALETTE["moss"])
    c.rect(sidebar_w, body_h, W - sidebar_w, topbar_h, fill=1, stroke=0)

    top_text_y = body_h + 17.0
    left_top_label = f"OBJETIVO {obj_str}".strip() if obj_str else "SEPARADOR"
    _draw_tracked_string(
        c,
        22.0,
        top_text_y,
        left_top_label.upper(),
        fonts["sans_bold"],
        8.8,
        tracking=1.1,
        color=PALETTE["white"],
        align="left",
    )

    right_bar_left = (
        mod_str.upper()
        if mod_str
        else (f"MEDHELP  •  {fac_str.upper()}" if fac_str else "MEDHELP")
    )
    right_bar_right = (
        prob_str.upper()
        if prob_str
        else (fac_str.upper() if (mod_str and fac_str) else "")
    )
    right_reserve = (
        _tracked_width(right_bar_right, fonts["sans_bold"], 8.8, 0.9) + 24.0
        if right_bar_right
        else 0.0
    )
    avail_mod_w = max(80.0, (W - 34.0) - (sidebar_w + 30.0) - right_reserve)
    right_bar_left_fit = _truncar_texto(
        right_bar_left,
        fonts["sans"],
        8.6,
        avail_mod_w,
        tracking=0.9,
    )

    _draw_tracked_string(
        c,
        sidebar_w + 30.0,
        top_text_y,
        right_bar_left_fit,
        fonts["sans"],
        8.6,
        tracking=0.9,
        color=PALETTE["on_dark_muted"],
        align="left",
    )
    if right_bar_right:
        _draw_tracked_string(
            c,
            W - 34.0,
            top_text_y,
            right_bar_right,
            fonts["sans_bold"],
            8.8,
            tracking=0.9,
            color=PALETTE["white"],
            align="right",
        )

    _draw_tracked_string(
        c,
        22.0,
        body_h - 36.0,
        "MEDHELP",
        fonts["sans_bold"],
        8.5,
        tracking=1.1,
        color=PALETTE["moss"],
        align="left",
    )
    if fac_str:
        c.setFillColor(PALETTE["muted"])
        c.setFont(fonts["sans"], 8.4)
        c.drawString(22.0, body_h - 50.0, fac_str)

    center_side_y = body_h * 0.50
    _draw_tracked_string(
        c,
        22.0,
        center_side_y + 24.0,
        "FONTE",
        fonts["sans_bold"],
        8.2,
        tracking=1.2,
        color=PALETTE["moss"],
        align="left",
    )
    idx_str = f"{max(1, int(idx_fonte)):02d}"
    tot_str = f"/{max(1, int(total_fontes)):02d}"
    c.setFillColor(PALETTE["ink"])
    c.setFont(fonts["serif_bold"], 48.0)
    c.drawString(21.0, center_side_y - 18.0, idx_str)
    idx_w = pdfmetrics.stringWidth(idx_str, fonts["serif_bold"], 48.0)
    c.setFillColor(PALETTE["muted"])
    c.setFont(fonts["serif"], 20.0)
    c.drawString(21.0 + idx_w + 2.0, center_side_y - 18.0, tot_str)

    c.setStrokeColor(PALETTE["sage_rule"])
    c.setLineWidth(0.7)
    c.line(22.0, 52.0, sidebar_w - 22.0, 52.0)

    arrow_x = 25.0
    arrow_y_bot = 28.5
    arrow_y_top = 37.5
    c.setStrokeColor(PALETTE["moss"])
    c.setLineWidth(1.3)
    c.line(arrow_x, arrow_y_bot, arrow_x, arrow_y_top)
    c.line(arrow_x - 2.8, arrow_y_top - 3.0, arrow_x, arrow_y_top)
    c.line(arrow_x + 2.8, arrow_y_top - 3.0, arrow_x, arrow_y_top)

    back_label = "Voltar à Capa"
    back_x = 34.0
    back_y = 29.5
    c.setFillColor(PALETTE["moss"])
    c.setFont(fonts["sans_bold"], 8.8)
    c.drawString(back_x, back_y, back_label)
    back_w = pdfmetrics.stringWidth(back_label, fonts["sans_bold"], 8.8)
    c.setLineWidth(0.7)
    c.line(back_x, back_y - 1.6, back_x + back_w, back_y - 1.6)
    back_link_rect = (18.0, 22.0, sidebar_w - 18.0, 46.0)

    x_main = sidebar_w + 42.0
    max_main_w = W - x_main - 40.0

    st_livro = ParagraphStyle(
        "sep_livro",
        fontName=fonts["serif_bold"],
        fontSize=27.0,
        leading=33.0,
        textColor=PALETTE["ink"],
    )
    p_livro = Paragraph(html.escape(str(nome_livro or "").strip()), st_livro)
    _, h_livro = p_livro.wrap(max_main_w, body_h)

    p_cap: Paragraph | None = None
    h_cap = 0.0
    if capitulo and str(capitulo).strip():
        st_cap = ParagraphStyle(
            "sep_cap",
            fontName=fonts["sans_bold"],
            fontSize=13.2,
            leading=18.2,
            textColor=PALETTE["ink_body"],
        )
        p_cap = Paragraph(html.escape(str(capitulo).strip()), st_cap)
        _, h_cap = p_cap.wrap(max_main_w, body_h)

    p_sec: Paragraph | None = None
    h_sec = 0.0
    if secao and str(secao).strip():
        st_sec = ParagraphStyle(
            "sep_sec",
            fontName=fonts["serif_italic"],
            fontSize=12.2,
            leading=17.2,
            textColor=PALETTE["muted"],
        )
        p_sec = Paragraph(f"&rsaquo;&nbsp;&nbsp;{html.escape(str(secao).strip())}", st_sec)
        _, h_sec = p_sec.wrap(max_main_w, body_h)

    total_stack = 8.5 + 12.0 + h_livro + 16.0 + 2.6
    if p_cap is not None:
        total_stack += 16.0 + h_cap
    if p_sec is not None:
        total_stack += (7.0 if p_cap is not None else 16.0) + h_sec

    cur_y = (body_h * 0.52) + (total_stack / 2.0)

    cur_y -= 8.5
    _draw_tracked_string(
        c,
        x_main,
        cur_y,
        "FONTE BIBLIOGRÁFICA",
        fonts["sans_bold"],
        8.4,
        tracking=1.3,
        color=PALETTE["sage_label"],
        align="left",
    )

    cur_y -= 12.0 + h_livro
    p_livro.drawOn(c, x_main, cur_y)

    cur_y -= 16.0 + 2.6
    c.setFillColor(PALETTE["moss"])
    c.rect(x_main, cur_y, 50.0, 2.6, fill=1, stroke=0)

    if p_cap is not None:
        cur_y -= 16.0 + h_cap
        p_cap.drawOn(c, x_main, cur_y)

    if p_sec is not None:
        cur_y -= (7.0 if p_cap is not None else 16.0) + h_sec
        p_sec.drawOn(c, x_main, cur_y)

    c.save()
    buffer.seek(0)
    if return_links:
        return buffer, back_link_rect
    return buffer


def _cortes_precisam_separador(
    corte_anterior: dict[str, Any] | None,
    corte_atual: dict[str, Any],
) -> bool:
    if corte_anterior is None:
        return True
    mesmo_arquivo = (
        unicodedata.normalize("NFC", corte_anterior["arquivo"])
        == unicodedata.normalize("NFC", corte_atual["arquivo"])
    )
    mesmo_capitulo = corte_anterior.get("capitulo", "") == corte_atual.get("capitulo", "")
    paginas_ant = sorted(corte_anterior["paginas"]) if corte_anterior.get("paginas") else []
    paginas_atu = sorted(corte_atual["paginas"]) if corte_atual.get("paginas") else []
    contiguas = bool(paginas_ant and paginas_atu and (paginas_ant[-1] + 1 == paginas_atu[0]))
    return not (mesmo_arquivo and mesmo_capitulo and contiguas)


def _aplicar_rodape_pagina_recortada(
    page_no_writer: Any,
    obj_id: str,
    idx_leitura: int,
    total_leitura: int,
) -> None:
    """
    Aplica carimbo vetorial discreto (`Obj. 01 · 4/18`) no canto inferior direito
    apenas nas páginas recortadas já inseridas no `PdfWriter` (sem mutar `PdfReader` em cache).
    Respeita `mediabox ∩ cropbox` e `/Rotate` (`0`, `90`, `180`, `270`).
    """
    fonts = _registrar_fontes_editoriais()
    mb = page_no_writer.mediabox
    mb_left = float(mb.left)
    mb_bottom = float(mb.bottom)
    mb_right = float(mb.right)
    mb_top = float(mb.top)

    vis_left, vis_bottom, vis_right, vis_top = mb_left, mb_bottom, mb_right, mb_top
    if page_no_writer.cropbox is not None:
        cb = page_no_writer.cropbox
        c_l = max(mb_left, float(cb.left))
        c_b = max(mb_bottom, float(cb.bottom))
        c_r = min(mb_right, float(cb.right))
        c_t = min(mb_top, float(cb.top))
        if (c_r - c_l) > 50.0 and (c_t - c_b) > 50.0:
            vis_left, vis_bottom, vis_right, vis_top = c_l, c_b, c_r, c_t

    raw_w = vis_right - vis_left
    raw_h = vis_top - vis_bottom
    if raw_w <= 20.0 or raw_h <= 20.0:
        return

    try:
        rot = int(page_no_writer.get("/Rotate", 0) or 0) % 360
    except (ValueError, TypeError):
        rot = 0
    if rot not in (0, 90, 180, 270):
        rot = 0

    vis_w, vis_h = (raw_h, raw_w) if rot in (90, 270) else (raw_w, raw_h)
    scale = max(0.75, min(2.2, min(vis_w, vis_h) / 595.27))

    label = f"Obj. {str(obj_id).strip()} · {int(idx_leitura)}/{int(total_leitura)}"
    font_name = fonts["sans"]
    font_sz = 7.2 * scale
    txt_w = pdfmetrics.stringWidth(label, font_name, font_sz)

    pad_x = 5.8 * scale
    pad_y = 2.6 * scale
    pill_w = txt_w + (2.0 * pad_x)
    pill_h = (font_sz * 0.82) + (2.0 * pad_y)
    margin_r = 13.5 * scale
    margin_b = 9.5 * scale

    px = vis_w - margin_r - pill_w
    py = margin_b

    canvas_w = max(10.0, abs(mb_right - mb_left))
    canvas_h = max(10.0, abs(mb_top - mb_bottom))
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=(canvas_w, canvas_h))
    c.saveState()

    if rot == 0:
        c.translate(vis_left, vis_bottom)
    elif rot == 90:
        c.translate(vis_right, vis_bottom)
        c.rotate(90)
    elif rot == 180:
        c.translate(vis_right, vis_top)
        c.rotate(180)
    elif rot == 270:
        c.translate(vis_left, vis_top)
        c.rotate(270)

    c.setFillColor(colors.Color(1.0, 1.0, 1.0, alpha=0.88))
    c.setStrokeColor(colors.Color(0.863, 0.890, 0.827, alpha=0.92))
    c.setLineWidth(0.55 * scale)
    c.roundRect(px, py, pill_w, pill_h, 2.8 * scale, fill=1, stroke=1)

    c.setFillColor(PALETTE["muted"])
    c.setFont(font_name, font_sz)
    text_y = py + (pill_h - font_sz * 0.72) / 2.0
    c.drawCentredString(px + (pill_w / 2.0), text_y, label)

    c.restoreState()
    c.save()
    buf.seek(0)

    overlay_page = PdfReader(buf).pages[0]
    overlay_page.mediabox = page_no_writer.mediabox
    if page_no_writer.cropbox is not None:
        overlay_page.cropbox = page_no_writer.cropbox
    page_no_writer.merge_page(overlay_page)


def _adicionar_link_interno(
    writer: PdfWriter,
    src_page_idx: int,
    rect: tuple[float, float, float, float],
    target_page_idx: int,
) -> None:
    """Injeta anotação PDF `/Link` sem borda em conformidade com ISO 32000-1 (`IndirectObject` no `/Dest`)."""
    total_pages = len(writer.pages)
    if not (0 <= src_page_idx < total_pages and 0 <= target_page_idx < total_pages):
        return
    lnk = PdfLink(
        rect=rect,
        target_page_index=target_page_idx,
        border=ArrayObject([NumberObject(0), NumberObject(0), NumberObject(0)]),
    )
    annot_ref = writer.add_annotation(page_number=src_page_idx, annotation=lnk)
    annot_obj = annot_ref.get_object()
    annot_obj[NameObject("/Dest")] = ArrayObject(
        [
            writer.pages[target_page_idx].indirect_reference,
            NameObject("/Fit"),
        ]
    )


def _salvar_pdf_atomico(writer: PdfWriter, caminho_saida: str) -> int:
    os.makedirs(os.path.dirname(os.path.abspath(caminho_saida)) or ".", exist_ok=True)
    tmp_pdf: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=os.path.dirname(os.path.abspath(caminho_saida)) or ".",
            suffix=".pdf",
            delete=False,
        ) as tf:
            tmp_pdf = tf.name
            writer.write(tf)
            tf.flush()
            os.fsync(tf.fileno())
        tamanho = os.path.getsize(tmp_pdf) if os.path.exists(tmp_pdf) else 0
        if tamanho < TAMANHO_MINIMO_PDF_BYTES:
            raise TutoriaWorkerError(
                f"PDF gerado invalido ou abaixo do piso minimo ({tamanho} B < {TAMANHO_MINIMO_PDF_BYTES} B)."
            )
        os.replace(tmp_pdf, caminho_saida)
        tmp_pdf = None
        return tamanho
    finally:
        if tmp_pdf and os.path.exists(tmp_pdf):
            try:
                os.remove(tmp_pdf)
            except OSError:
                pass


def _montar_objetivo_no_writer(
    writer: PdfWriter,
    obj: dict[str, Any],
    pasta_livros: str,
    *,
    readers_cache: dict[str, PdfReader] | None = None,
    incluir_fontes: bool = True,
    incluir_rodape: bool = True,
    faculdade: str = "",
    modulo_nome: str = "",
    problema_nome: str = "",
    monitor_nome: str = "",
    modo_consolidado: bool = False,
) -> dict[str, int]:
    """
    Monta capa Variação C, separadores, páginas recortadas (com rodapé discreto opcional),
    bookmarks e links internos `/Link` bidirecionais de um objetivo dentro de `writer`,
    recalibrando automaticamente todos os índices pelo deslocamento `base_page_idx`.
    """
    if readers_cache is None:
        readers_cache = {}

    base_page_idx = len(writer.pages)
    fusao = obj.get("fusao", None)
    videos = obj.get("videos", [])
    subtopicos = obj.get("subtopicos", [])

    separadores_meta: list[dict[str, Any]] = []
    offset_apos_capa = 0
    total_leitura_obj = 0
    corte_ant_scan: dict[str, Any] | None = None

    for corte in obj["cortes"]:
        caminho = os.path.join(pasta_livros, corte["arquivo"])
        if caminho not in readers_cache:
            readers_cache[caminho] = PdfReader(caminho)
        total_livro = len(readers_cache[caminho].pages)
        pags_validas = [pg for pg in corte["paginas"] if 0 <= (pg - 1) < total_livro]

        if _cortes_precisam_separador(corte_ant_scan, corte):
            separadores_meta.append(
                {
                    "livro": nome_legivel(corte["arquivo"]),
                    "capitulo": corte.get("capitulo", ""),
                    "secao": corte.get("secao", ""),
                    "offset_apos_capa": offset_apos_capa,
                }
            )
            offset_apos_capa += 1

        offset_apos_capa += len(pags_validas)
        total_leitura_obj += len(pags_validas)
        corte_ant_scan = corte

    def _montar_fontes_capa(n_pags_capa: int) -> list[dict[str, Any]]:
        return [
            {
                "livro": sm["livro"],
                "capitulo": sm["capitulo"],
                "pag_pdf": base_page_idx + n_pags_capa + sm["offset_apos_capa"] + 1,
                "target_page_idx": base_page_idx + n_pags_capa + sm["offset_apos_capa"],
            }
            for sm in separadores_meta
        ]

    n_capa_est = 1
    capa_buf, capa_links = gerar_capa(
        obj["objetivo"],
        obj["titulo"],
        obj.get("pergunta_completa", ""),
        fusao=fusao,
        videos=videos,
        subtopicos=subtopicos,
        fontes_resumo=_montar_fontes_capa(n_capa_est),
        incluir_fontes=incluir_fontes,
        faculdade=faculdade,
        modulo_nome=modulo_nome,
        problema_nome=problema_nome,
        monitor_nome=monitor_nome,
        return_links=True,
    )
    capa = PdfReader(capa_buf)
    n_capa = len(capa.pages)
    if n_capa != n_capa_est and incluir_fontes and separadores_meta:
        capa_buf, capa_links = gerar_capa(
            obj["objetivo"],
            obj["titulo"],
            obj.get("pergunta_completa", ""),
            fusao=fusao,
            videos=videos,
            subtopicos=subtopicos,
            fontes_resumo=_montar_fontes_capa(n_capa),
            incluir_fontes=incluir_fontes,
            faculdade=faculdade,
            modulo_nome=modulo_nome,
            problema_nome=problema_nome,
            monitor_nome=monitor_nome,
            return_links=True,
        )
        capa = PdfReader(capa_buf)
        n_capa = len(capa.pages)

    for pagina_capa in capa.pages:
        writer.add_page(pagina_capa)

    if modo_consolidado:
        titulo_obj_bm = f"Objetivo {obj['objetivo']} — {obj['titulo']}"
        parent_outline = writer.add_outline_item(titulo_obj_bm, base_page_idx)
    else:
        parent_outline = None
        writer.add_outline_item("Capa", base_page_idx)

    total_seps = len(separadores_meta)
    idx_sep_atual = 0
    back_links_pendentes: list[tuple[int, tuple[float, float, float, float]]] = []
    corte_anterior: dict[str, Any] | None = None
    n_conteudo_adicionado = 0

    for corte in obj["cortes"]:
        nome = nome_legivel(corte["arquivo"])
        capitulo = corte.get("capitulo", "")
        secao = corte.get("secao", "")

        if _cortes_precisam_separador(corte_anterior, corte):
            idx_sep_atual += 1
            sep_buf, back_rect = gerar_separador(
                nome,
                capitulo,
                secao,
                objetivo=obj["objetivo"],
                idx_fonte=idx_sep_atual,
                total_fontes=total_seps,
                faculdade=faculdade,
                modulo_nome=modulo_nome,
                problema_nome=problema_nome,
                return_links=True,
            )
            sep = PdfReader(sep_buf)
            writer.add_page(sep.pages[0])

            pagina_atual_pdf = len(writer.pages) - 1
            back_links_pendentes.append((pagina_atual_pdf, back_rect))

            titulo_bookmark = f"{nome} — {capitulo}" if capitulo else nome
            if secao:
                titulo_bookmark += f" ({secao})"
            if parent_outline is not None:
                writer.add_outline_item(titulo_bookmark, pagina_atual_pdf, parent=parent_outline)
            else:
                writer.add_outline_item(titulo_bookmark, pagina_atual_pdf)

        caminho = os.path.join(pasta_livros, corte["arquivo"])
        reader = readers_cache[caminho]
        total = len(reader.pages)

        for pg in corte["paginas"]:
            idx = pg - 1
            if 0 <= idx < total:
                added_page = writer.add_page(reader.pages[idx])
                n_conteudo_adicionado += 1
                if incluir_rodape:
                    _aplicar_rodape_pagina_recortada(
                        added_page,
                        obj["objetivo"],
                        n_conteudo_adicionado,
                        total_leitura_obj,
                    )

        corte_anterior = corte

    for item_lnk in capa_links:
        _adicionar_link_interno(
            writer,
            base_page_idx + int(item_lnk["src_page_idx"]),
            item_lnk["rect"],
            int(item_lnk["target_page_idx"]),
        )
    for sep_page_idx, back_rect in back_links_pendentes:
        _adicionar_link_interno(writer, sep_page_idx, back_rect, base_page_idx)

    return {
        "n_capa": n_capa,
        "total_seps": total_seps,
        "n_conteudo": n_conteudo_adicionado,
        "total_paginas_obj": len(writer.pages) - base_page_idx,
    }


def gerar_pdf_objetivo(
    obj: dict[str, Any],
    pasta_livros: str,
    pasta_saida: str,
    *,
    readers_cache: dict[str, PdfReader] | None = None,
    incluir_fontes: bool = True,
    incluir_rodape: bool = True,
    faculdade: str = "",
    modulo_nome: str = "",
    problema_nome: str = "",
    monitor_nome: str = "",
) -> tuple[str, dict[str, int]]:
    writer = PdfWriter()
    stats = _montar_objetivo_no_writer(
        writer,
        obj,
        pasta_livros,
        readers_cache=readers_cache,
        incluir_fontes=incluir_fontes,
        incluir_rodape=incluir_rodape,
        faculdade=faculdade,
        modulo_nome=modulo_nome,
        problema_nome=problema_nome,
        monitor_nome=monitor_nome,
        modo_consolidado=False,
    )
    obj_seguro = sanitizar_nome_arquivo(obj["objetivo"])
    nome_arquivo = f"Objetivo {obj_seguro}.pdf"
    caminho_saida = os.path.join(pasta_saida, nome_arquivo)
    _salvar_pdf_atomico(writer, caminho_saida)
    return caminho_saida, stats


def gerar_pdf_completo(
    config: Sequence[dict[str, Any]],
    pasta_livros: str,
    pasta_saida: str,
    *,
    problema_nome: str = "",
    readers_cache: dict[str, PdfReader] | None = None,
    incluir_fontes: bool = True,
    incluir_rodape: bool = True,
    faculdade: str = "",
    modulo_nome: str = "",
    monitor_nome: str = "",
) -> tuple[str, dict[str, int]]:
    """
    Gera PDF único consolidado do problema (`{PROBLEMA_NOME} — Completo.pdf` ou `Tutoria — Completo.pdf`)
    com bookmarks hierárquicos de 2 níveis e links internos `/Link` recalibrados por deslocamento.
    """
    if readers_cache is None:
        readers_cache = {}

    writer = PdfWriter()
    total_capas = 0
    total_seps = 0
    total_leitura = 0

    for obj in config:
        stats = _montar_objetivo_no_writer(
            writer,
            obj,
            pasta_livros,
            readers_cache=readers_cache,
            incluir_fontes=incluir_fontes,
            incluir_rodape=incluir_rodape,
            faculdade=faculdade,
            modulo_nome=modulo_nome,
            problema_nome=problema_nome,
            monitor_nome=monitor_nome,
            modo_consolidado=True,
        )
        total_capas += stats["n_capa"]
        total_seps += stats["total_seps"]
        total_leitura += stats["n_conteudo"]

    prob_limpo = sanitizar_nome_arquivo(str(problema_nome or "").strip()).strip(" -")
    prefixo = prob_limpo if prob_limpo else "Tutoria"
    nome_arquivo = f"{prefixo} — Completo.pdf"
    caminho_saida = os.path.join(pasta_saida, nome_arquivo)
    _salvar_pdf_atomico(writer, caminho_saida)

    return caminho_saida, {
        "n_capa": total_capas,
        "total_seps": total_seps,
        "n_conteudo": total_leitura,
        "total_paginas_obj": len(writer.pages),
    }


# ==============================================================================
# TOPOLOGIA CLOUD NO GOOGLE DRIVE (D5, D8, D9) & LAZY BOOK DOWNLOADER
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


def resolve_turma_tutoria_config(
    raw_folders_json: str,
    sigla_alvo: str,
    drive_client: DriveClient,
) -> TurmaTutoriaConfig:
    """
    Resolve `(tutoria_base_id, tutoria_livros_id, tutoria_saida_id, tutoria_sessoes_id)`
    para a turma escolhida, com retrocompatibilidade automática para `MEDHELP_FOLDERS_JSON`
    gerados nas Fases 1 e 2 (descobrindo via âncora de `TurmaRouter.js` ou pasta-irmã de `Transcrições`).
    """
    sigla = (sigla_alvo or "").strip().upper()
    if sigla not in DEFAULT_ROUTER:
        raise TutoriaConfigError(f"Turma '{sigla}' invalida. Use UNDB ou CEUMA.")

    cleaned = (raw_folders_json or "").strip()
    if not cleaned:
        raise TutoriaConfigError("Variavel MEDHELP_FOLDERS_JSON ausente ou vazia.")

    register_json_masks(cleaned)
    try:
        parsed = json.loads(cleaned)
    except ValueError as err:
        raise TutoriaConfigError("MEDHELP_FOLDERS_JSON nao contem JSON valido.") from err

    if not isinstance(parsed, dict):
        raise TutoriaConfigError("MEDHELP_FOLDERS_JSON deve ser um objeto JSON por sigla de turma.")

    entry = parsed.get(sigla)
    if not isinstance(entry, dict):
        entry = {}

    defaults = DEFAULT_ROUTER[sigla]
    monitor = str(entry.get("monitor") or defaults["monitor"]).strip()
    sufixo = str(entry.get("sufixo") or defaults["sufixo"])

    livros_id = _pick_first_id(
        entry,
        (
            "tutoria_livros_id",
            "tutoria_base_id",
            "pasta_livros_id",
            "livros_id",
        ),
    )
    base_id = _pick_first_id(
        entry,
        (
            "tutoria_base_id",
            "tutoria_livros_id",
            "pasta_tutoria_id",
        ),
    )
    saida_id = _pick_first_id(
        entry,
        (
            "tutoria_saida_id",
            "ID_PASTA_ENTRADA_TUTORIA",
            "pasta_saida_tutoria_id",
        ),
    )
    sessoes_id = _pick_first_id(
        entry,
        (
            "tutoria_sessoes_id",
            "pasta_sessoes_tutoria_id",
        ),
    )

    # Auto-descoberta 1 (Prioridade Máxima — topologia real do Orquestrador_Hibrido):
    # Sobe de `transcricoes_base_id` (ou do pai de `resumos_prontos_id`) até `Logística - {TURMA}`
    # e localiza a pasta irmã `Tutoria - {TURMA}` / `Tutoria`.
    transc_base_id = _pick_first_id(entry, ("transcricoes_base_id", "base_folder_id"))
    if not livros_id and not transc_base_id:
        resumos_id = _pick_first_id(entry, ("resumos_prontos_id", "ID_PASTA_ENTRADA_RESUMOS"))
        if resumos_id:
            try:
                r_meta = drive_client.get_file_metadata(resumos_id, fields="id, name, parents")
                r_parents = [str(p) for p in (r_meta.get("parents") or []) if p]
                if r_parents:
                    transc_base_id = r_parents[0]
            except Exception:
                pass

    if not livros_id and transc_base_id:
        try:
            tr_meta = drive_client.get_file_metadata(
                transc_base_id,
                fields="id, name, parents",
            )
            log_parents = [str(p) for p in (tr_meta.get("parents") or []) if p]
            if log_parents:
                logistica_id = log_parents[0]
                for cand in (f"Tutoria{sufixo}", f"Tutoria - {sigla}", "Tutoria"):
                    found_tut = _find_child_folder_case_insensitive(drive_client, logistica_id, cand)
                    if found_tut:
                        livros_id = found_tut
                        base_id = base_id or livros_id
                        break
        except Exception:
            pass

    # Auto-descoberta 2 (Fallback via âncora `ID_PASTA_ENTRADA_TUTORIA`, apenas se for `saida/`)
    anchor_id = saida_id or defaults.get("tutoria_saida_anchor_id", "")
    if not livros_id and anchor_id:
        try:
            meta = drive_client.get_file_metadata(
                anchor_id,
                fields="id, name, mimeType, parents, trashed",
            )
            if not meta.get("trashed"):
                a_name = str(meta.get("name") or "").strip().lower()
                a_parents = [str(p) for p in (meta.get("parents") or []) if p]
                if a_name.startswith(("saida", "saída")) and a_parents:
                    saida_id = saida_id or anchor_id
                    livros_id = livros_id or a_parents[0]
                    base_id = base_id or livros_id
                else:
                    livros_id = livros_id or anchor_id
                    base_id = base_id or livros_id
        except Exception:
            pass

    if not livros_id:
        raise TutoriaConfigError(
            f"Pasta de Tutoria/Livros da turma {sigla} nao mapeada em MEDHELP_FOLDERS_JSON "
            "(adicione 'tutoria_livros_id' ou execute setup_oauth_refresh_token.py)."
        )

    effective_base_id = base_id or livros_id
    if not saida_id:
        saida_id = (
            drive_client.ensure_subfolder(
                effective_base_id,
                SAIDA_FOLDER_NAME,
                create_if_missing=True,
            )
            or ""
        )

    register_mask(effective_base_id)
    register_mask(livros_id)
    if saida_id:
        register_mask(saida_id)
    if sessoes_id:
        register_mask(sessoes_id)

    return TurmaTutoriaConfig(
        sigla=sigla,
        monitor=monitor,
        tutoria_base_id=effective_base_id,
        tutoria_livros_id=livros_id,
        tutoria_saida_id=saida_id,
        tutoria_sessoes_id=sessoes_id or None,
    )


def _find_child_folder_case_insensitive(
    drive_client: DriveClient,
    parent_id: str,
    target_name: str,
) -> str | None:
    target_nfc = normalizar_nfc(target_name.strip())
    exact = drive_client.find_files_by_name(parent_id, target_nfc, mime_type=FOLDER_MIME_TYPE)
    if exact:
        found_id = str(exact[0]["id"])
        register_mask(found_id)
        return found_id

    subfolders = drive_client.list_files(parent_id, mime_type=FOLDER_MIME_TYPE)
    target_fold = target_nfc.casefold()
    for folder in subfolders:
        f_name = normalizar_nfc(str(folder.get("name") or "").strip())
        if f_name.casefold() == target_fold:
            found_id = str(folder["id"])
            register_mask(found_id)
            return found_id

    target_clean = _limpar_para_busca(target_nfc)
    if target_clean:
        for folder in subfolders:
            f_name = normalizar_nfc(str(folder.get("name") or "").strip())
            if _limpar_para_busca(f_name) == target_clean:
                found_id = str(folder["id"])
                register_mask(found_id)
                return found_id
    return None


def resolve_drive_folder_spec(
    drive_client: DriveClient,
    raw_spec: str,
    *,
    default_folder_id: str,
    root_candidates: Sequence[str],
    create_if_missing: bool = False,
) -> str:
    """
    Resolve especificação flexível de pasta do Drive:
      1. Vazio / `"raiz"` / `"."` -> `default_folder_id`
      2. URL de pasta do Google Drive (`.../folders/<ID>`) -> `<ID>` validado
      3. ID direto de pasta do Drive (`>= 20` chars alfanuméricos) -> validado via `get_file_metadata`
      4. Nome ou caminho relativo (`Problema 04` ou `Módulo IV/Problema 04`) a partir de `root_candidates`
    """
    spec = (raw_spec or "").strip()
    if not spec or spec.lower() in ("raiz", "root", ".", "/"):
        return default_folder_id

    register_mask(spec)

    m_url = _DRIVE_FOLDER_URL_RE.search(spec)
    if m_url:
        extracted_id = m_url.group(1)
        register_mask(extracted_id)
        meta = drive_client.get_file_metadata(extracted_id, fields="id, name, mimeType, trashed")
        if meta.get("trashed") or meta.get("mimeType") != FOLDER_MIME_TYPE:
            raise TutoriaConfigError("URL informada em pasta_sessao nao aponta para uma pasta ativa do Drive.")
        return extracted_id

    if "/" not in spec and " " not in spec and _DRIVE_ID_DIRECT_RE.match(spec):
        try:
            meta = drive_client.get_file_metadata(spec, fields="id, name, mimeType, trashed")
            if not meta.get("trashed") and meta.get("mimeType") == FOLDER_MIME_TYPE:
                return str(meta["id"])
        except Exception:
            pass

    segments = [seg.strip() for seg in spec.replace("\\", "/").split("/") if seg.strip()]
    roots = [r for r in dict.fromkeys(root_candidates) if r]

    for root_id in roots:
        cur_id: str | None = root_id
        for seg in segments:
            assert cur_id is not None
            register_filename_masks(seg)
            nxt = _find_child_folder_case_insensitive(drive_client, cur_id, seg)
            if nxt is None:
                cur_id = None
                break
            cur_id = nxt
        if cur_id is not None:
            return cur_id

    if create_if_missing and roots:
        cur_create = roots[0]
        for seg in segments:
            created = drive_client.ensure_subfolder(cur_create, seg, create_if_missing=True)
            if not created:
                raise TutoriaConfigError("Falha ao criar subpasta solicitada no Drive.")
            cur_create = created
        return cur_create

    raise TutoriaConfigError(
        "Subpasta da sessao nao encontrada no Google Drive (verifique o nome informado em pasta_sessao)."
    )


def discover_roteiro_in_session_folder(
    drive_client: DriveClient,
    session_items: Sequence[dict[str, Any]],
    *,
    preferred_name: str = "",
) -> tuple[dict[str, Any], str] | None:
    """
    Localiza e lê o roteiro do NotebookLM na pasta da sessão (suportando `.md`, `.txt`
    e Google Docs nativos `application/vnd.google-apps.document` — Decisão D5).
    """
    excluded_exact = {
        PREVIEW_FILENAME.casefold(),
        "readme.md",
        CONFIG_FILENAME.casefold(),
        OFFSETS_FILENAME.casefold(),
        SESSAO_FILENAME.casefold(),
    }

    text_candidates: list[dict[str, Any]] = []
    for item in session_items:
        mime = str(item.get("mimeType") or "")
        if mime == FOLDER_MIME_TYPE:
            continue
        name = normalizar_nfc(str(item.get("name") or "").strip())
        if not name or name.startswith((".", "_", "~$")):
            continue
        lower_name = name.casefold()
        if lower_name in excluded_exact or "sumario_digital" in lower_name or "sumário_digital" in lower_name:
            continue
        is_gdoc = mime == GOOGLE_DOC_MIME_TYPE
        is_txt_md = lower_name.endswith((".md", ".txt"))
        if is_gdoc or is_txt_md:
            text_candidates.append(item)

    if not text_candidates:
        return None

    # Ordena mais recentes primeiro para desempate determinístico
    text_candidates.sort(
        key=lambda f: str(f.get("modifiedTime") or ""),
        reverse=True,
    )

    if preferred_name.strip():
        pref_fold = normalizar_nfc(preferred_name.strip()).casefold()
        for item in text_candidates:
            nm = normalizar_nfc(str(item.get("name") or "")).casefold()
            stem = os.path.splitext(nm)[0]
            if nm == pref_fold or stem == pref_fold:
                txt = drive_client.read_text_file(str(item["id"]), mime_type=str(item.get("mimeType") or ""))
                return item, txt

    canonical_stems = {
        "roteiro",
        "roteiro_notebooklm",
        "roteiro-notebooklm",
        "roteiro notebooklm",
        "notebooklm",
        "corte",
        "cortes",
        "objetivos",
    }
    for item in text_candidates:
        nm = normalizar_nfc(str(item.get("name") or "")).casefold()
        stem = os.path.splitext(nm)[0].strip()
        if stem in canonical_stems:
            txt = drive_client.read_text_file(str(item["id"]), mime_type=str(item.get("mimeType") or ""))
            return item, txt

    for item in text_candidates:
        nm = _limpar_para_busca(os.path.splitext(str(item.get("name") or ""))[0])
        if any(kw in nm for kw in ("roteiro", "notebooklm", "corte")):
            txt = drive_client.read_text_file(str(item["id"]), mime_type=str(item.get("mimeType") or ""))
            return item, txt

    # Fallback: se houver apenas 1 documento textual na pasta e contiver marcadores de objetivo PBL
    if len(text_candidates) == 1:
        only = text_candidates[0]
        txt = drive_client.read_text_file(str(only["id"]), mime_type=str(only.get("mimeType") or ""))
        if "🎯" in txt or re.search(r"\bOBJETIVO\b", txt, flags=re.IGNORECASE):
            return only, txt

    return None


def load_json_file_from_items(
    drive_client: DriveClient,
    items: Sequence[dict[str, Any]],
    target_filename: str,
) -> Any | None:
    target_fold = target_filename.casefold()
    matches = [
        it
        for it in items
        if str(it.get("mimeType") or "") != FOLDER_MIME_TYPE
        and normalizar_nfc(str(it.get("name") or "")).casefold() == target_fold
    ]
    if not matches:
        return None
    matches.sort(key=lambda f: str(f.get("modifiedTime") or ""), reverse=True)
    raw = drive_client.read_text_file(
        str(matches[0]["id"]),
        mime_type=str(matches[0].get("mimeType") or ""),
    )
    return json.loads(raw)


def load_merged_offsets(
    drive_client: DriveClient,
    library_items: Sequence[dict[str, Any]],
    session_items: Sequence[dict[str, Any]],
    *,
    same_folder: bool,
) -> dict[str, Any]:
    """Carrega `offsets.json` da biblioteca e mescla eventual `offsets.json` específico da sessão."""
    merged: dict[str, Any] = {}
    try:
        lib_off = load_json_file_from_items(drive_client, library_items, OFFSETS_FILENAME)
        if isinstance(lib_off, dict):
            for k, v in lib_off.items():
                merged[normalizar_nfc(str(k))] = v
    except Exception:
        pass

    if not same_folder:
        try:
            sess_off = load_json_file_from_items(drive_client, session_items, OFFSETS_FILENAME)
            if isinstance(sess_off, dict):
                for k, v in sess_off.items():
                    merged[normalizar_nfc(str(k))] = v
        except Exception:
            pass

    return merged


def build_combined_book_catalog(
    library_items: Sequence[dict[str, Any]],
    session_items: Sequence[dict[str, Any]],
    *,
    same_folder: bool,
) -> dict[str, DriveBookEntry]:
    """
    Indexa todos os PDFs de referência disponíveis na biblioteca (`tutoria_livros_id`)
    e eventuais PDFs externos avulsos depositados na pasta da sessão (`USAR PDF:` / `ADICIONAR PDF:`),
    excluindo PDFs de saída gerados (`Objetivo XX.pdf`, `* — Completo.pdf`).
    """
    catalog: dict[str, DriveBookEntry] = {}

    def _ingest(items: Sequence[dict[str, Any]], source_tag: str) -> None:
        for it in items:
            if str(it.get("mimeType") or "") == FOLDER_MIME_TYPE:
                continue
            name = normalizar_nfc(str(it.get("name") or "").strip())
            if not name.lower().endswith(".pdf") or name.startswith((".", "_", "~$")):
                continue
            if _is_generated_output_pdf_name(name):
                continue
            fid = str(it.get("id") or "").strip()
            if not fid:
                continue
            catalog[name] = DriveBookEntry(
                file_id=fid,
                name=name,
                source=source_tag,
                size=int(it.get("size") or 0),
            )

    _ingest(library_items, "library")
    if not same_folder:
        # PDFs colocados diretamente na pasta da sessão têm precedência (ex.: diretriz/artigo daquela sessão)
        _ingest(session_items, "session")

    return dict(sorted(catalog.items(), key=lambda kv: kv[0]))


def ensure_referenced_books_downloaded(
    config: Sequence[dict[str, Any]],
    catalog: dict[str, DriveBookEntry],
    drive_client: DriveClient,
    local_books_dir: str,
    offsets_dict: dict[str, Any],
) -> int:
    """
    Baixa sob demanda (*Lazy Book Cache*) apenas os PDFs efetivamente citados nos cortes
    (e partes irmãs `_parteN` somente quando um corte exceder os limites da parte citada,
    viabilizando `_tentar_roteamento_partes` sem baixar a biblioteca inteira).
    """
    os.makedirs(local_books_dir, exist_ok=True)
    catalog_names = list(catalog.keys())
    downloaded_count = 0
    cache_totais: dict[str, int] = {}

    def _download_if_needed(book_name: str) -> str | None:
        nonlocal downloaded_count
        entry = catalog.get(book_name)
        if entry is None:
            return None
        dest_path = os.path.join(local_books_dir, entry.name)
        if not os.path.isfile(dest_path):
            drive_client.download_file_to_path(entry.file_id, dest_path)
            downloaded_count += 1
        return dest_path

    for obj in config:
        for corte in obj.get("cortes", []):
            cited = str(corte.get("arquivo") or "").strip()
            if not cited:
                continue
            resolved = resolver_arquivo_pdf(cited, local_books_dir, arquivos_reais=catalog_names)
            local_path = _download_if_needed(resolved)
            if not local_path or corte.get("documento_completo"):
                continue

            # Verifica se o corte é de livro fatiado e pode precisar de roteamento para outra parte
            m_part = _PART_BOOK_RE.match(resolved)
            if not m_part:
                continue

            pags_base = corte.get("paginas_originais") or corte.get("paginas") or []
            pags_int = [int(p) for p in pags_base if isinstance(p, (int, str)) and str(p).lstrip("-").isdigit()]
            if not pags_int:
                continue

            try:
                total_atual = _obter_total_paginas(local_path, cache_totais)
            except Exception:
                continue

            off, _, _ = _extrair_offset_e_total_salvo(offsets_dict, resolved)
            candidate_pags = pags_int if corte.get("pagina_do_leitor") else [p + off for p in pags_int]
            if all(1 <= p <= total_atual for p in candidate_pags):
                continue

            # Fora do intervalo desta parte: baixa partes irmãs para habilitar `_tentar_roteamento_partes`
            prefix_clean = _limpar_para_busca(m_part.group(1))
            for cand_name in catalog_names:
                if cand_name == resolved:
                    continue
                m_sib = _PART_BOOK_RE.match(cand_name)
                if m_sib and _limpar_para_busca(m_sib.group(1)) == prefix_clean:
                    _download_if_needed(cand_name)

    return downloaded_count


# ==============================================================================
# RENDERIZADOR DE `PREVIEW.md` PRIVADO NO GOOGLE DRIVE (D5 & D9)
# ==============================================================================


def render_preview_markdown(
    *,
    turma_cfg: TurmaTutoriaConfig,
    params: SessionParameters,
    config_efetivo: Sequence[dict[str, Any]],
    offsets_dict: dict[str, Any],
    pasta_livros_local: str,
    erros_validacao: Sequence[str],
    diagnostics: Sequence[str],
    pdfs_gerados: Sequence[str] = (),
    sobras_saida: Sequence[str] = (),
    timestamp_utc: str | None = None,
) -> str:
    """
    Gera o relatório editorial `PREVIEW.md` gravado exclusivamente na pasta privada da sessão no Drive,
    contendo status, alertas de offset/fusão, vídeos curados e as 2 primeiras linhas reais da 1ª página
    de cada corte (`extrair_preview_primeira_pagina`).
    """
    ts_str = timestamp_utc or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines: list[str] = []

    if erros_validacao:
        status_badge = "❌ ERROS DE VALIDAÇÃO ENCONTRADOS — CORRIJA ANTES DE GERAR"
    elif params.modo == "gerar" and pdfs_gerados:
        status_badge = f"🎉 PDFs GERADOS COM SUCESSO ({len(pdfs_gerados)} arquivo(s))"
    elif params.modo == "gerar" and params.dry_run:
        status_badge = "✅ SIMULAÇÃO (DRY-RUN) VALIDADA COM SUCESSO"
    else:
        status_badge = "✅ PRONTO PARA GERAR (`modo: gerar`)"

    sessao_partes = [p.strip() for p in (params.modulo_nome, params.problema_nome) if p and p.strip()]
    sessao_str = " • ".join(sessao_partes) if sessao_partes else "*(Não informada — cabeçalho enxuto)*"
    fusoes_str = (
        ", ".join("+".join(g) for g in params.fusoes)
        if params.fusoes
        else "Nenhuma (objetivos separados)"
    )

    lines.append(f"# 📋 Preview de Tutoria PBL — {turma_cfg.sigla}")
    lines.append("")
    lines.append(f"> **Status:** {status_badge}  ")
    lines.append(f"> **Última atualização:** `{ts_str}` • **Modo:** `{params.modo}` • **Monitor:** {turma_cfg.monitor}")
    lines.append("")
    lines.append("## ⚙️ Parâmetros Ativos da Sessão")
    lines.append("")
    lines.append(f"- **Sessão (Módulo • Problema):** {sessao_str}")
    lines.append(f"- **Fusões em memória (`FUSOES`):** `{fusoes_str}`")
    lines.append(f"- **Fontes Incluídas na capa:** `{'Sim (clicável)' if params.incluir_indice_fontes else 'Não'}`")
    lines.append(f"- **Rodapé discreto nas páginas (`Obj. XX · k/N`):** `{'Sim' if params.incluir_rodape_paginas else 'Não'}`")
    lines.append(f"- **PDF único consolidado:** `{'Sim' if params.gerar_pdf_completo else 'Não'}`")
    lines.append("")

    if erros_validacao:
        lines.append("## ❌ Erros Bloqueantes de Validação")
        lines.append("")
        for err in erros_validacao:
            lines.append(f"- {err}")
        lines.append("")

    if diagnostics:
        lines.append("## 🔔 Alertas de Offset, Roteamento e Curadoria")
        lines.append("")
        for diag in dict.fromkeys(diagnostics):
            lines.append(f"- {diag}")
        lines.append("")

    if pdfs_gerados:
        lines.append("## 📦 Arquivos PDF Gerados nesta Execução")
        lines.append("")
        for pdf_name in pdfs_gerados:
            lines.append(f"- ✅ `{pdf_name}`")
        if sobras_saida:
            lines.append("")
            lines.append(
                f"> ⚠️ **Atenção (`saida/`):** há `{len(sobras_saida)}` PDF(s) antigo(s) de execuções anteriores na pasta de saída:"
            )
            for sobra in sobras_saida:
                lines.append(f"> - `{sobra}`")
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## 📚 Mapa Detalhado por Objetivo (Auditoria de Cortes & Offsets)")
    lines.append("")

    total_geral_paginas = 0
    readers_preview_cache: dict[str, PdfReader] = {}
    try:
        for obj in config_efetivo:
            cortes = obj.get("cortes") or []
            n_pags = sum(len(c.get("paginas") or []) for c in cortes if isinstance(c.get("paginas"), list))
            n_seps = sum(
                1
                for i, c in enumerate(cortes)
                if _cortes_precisam_separador(cortes[i - 1] if i > 0 else None, c)
            )
            total_pdf = 1 + n_seps + n_pags
            total_geral_paginas += total_pdf
            fusao_tag = " `[FUSÃO]`" if obj.get("fusao") else ""

            lines.append(
                f"### 🎯 Objetivo {obj.get('objetivo', '?')} — {obj.get('titulo', '')}{fusao_tag} *(~{total_pdf} págs. no PDF final)*"
            )
            lines.append("")

            if obj.get("fusao"):
                for lf in obj["fusao"]:
                    lines.append(f"- ↳ {lf}")
                lines.append("")
            elif obj.get("pergunta_completa"):
                lines.append(f"> *{obj['pergunta_completa']}*")
                lines.append("")

            if obj.get("subtopicos"):
                lines.append("**📋 Tópicos Importantes:**")
                for st in obj["subtopicos"]:
                    lines.append(f"- [ ] {st}")
                lines.append("")

            if obj.get("videos"):
                lines.append("**🎥 Videoaulas Complementares:**")
                for v in obj["videos"]:
                    vid_id = str(v.get("video_id") or "").strip()
                    v_title = str(v.get("titulo_formatado") or "").strip()
                    selo = _formatar_selo_video(v)
                    selo_str = f" — `{selo}`" if selo else ""
                    if is_valid_youtube_id(vid_id):
                        lines.append(f"- ▶ [{v_title}](https://youtube.com/watch?v={vid_id}){selo_str}")
                    else:
                        lines.append(f"- ▶ {v_title}{selo_str}")
                lines.append("")

            lines.append("**📖 Cortes Bibliográficos:**")
            pagina_atual = 2
            for i, corte in enumerate(cortes):
                arq = str(corte.get("arquivo") or "")
                nome = nome_legivel(arq)
                cap = str(corte.get("capitulo") or "").strip()
                sec = str(corte.get("secao") or "").strip()
                pags = corte.get("paginas") if isinstance(corte.get("paginas"), list) else []
                pags_orig = (
                    corte.get("paginas_originais")
                    if isinstance(corte.get("paginas_originais"), list)
                    else pags
                )
                n = len(pags)
                pags_str = formatar_paginas(pags) if pags else "*(vazio)*"
                orig_str = formatar_paginas(pags_orig) if pags_orig else pags_str

                need_sep = _cortes_precisam_separador(cortes[i - 1] if i > 0 else None, corte)
                pg_ini = pagina_atual + 1 if need_sep else pagina_atual
                pg_fim = max(pg_ini, pg_ini + n - 1)

                off_val, _, off_mapped = _extrair_offset_e_total_salvo(offsets_dict, arq)
                if corte.get("documento_completo"):
                    modo_off = "documento completo"
                elif corte.get("pagina_do_leitor"):
                    modo_off = "página do leitor"
                elif off_mapped:
                    modo_off = f"offset {off_val:+d}"
                else:
                    modo_off = "offset +0 (não mapeado)"

                meta_cap = " › ".join(x for x in (cap, sec) if x)
                lines.append(f"1. **{nome}** (`{arq}`)")
                if meta_cap:
                    lines.append(f"   - *Seção:* {meta_cap}")
                lines.append(
                    f"   - *Paginação:* físico `{pags_str}` (citado `{orig_str}` • `{modo_off}`) → **PDF final: p. {pg_ini}–{pg_fim}**"
                )

                caminho_corte = os.path.join(pasta_livros_local, arq)
                if pags and os.path.isfile(caminho_corte):
                    amostra_txt = extrair_preview_primeira_pagina(
                        caminho_corte,
                        pags[0],
                        readers_cache=readers_preview_cache,
                    )
                else:
                    amostra_txt = "[arquivo não disponível localmente para preview]"
                lines.append(f"   - 🔎 *1ª pág. inicia com:* {amostra_txt}")
                if n > 80:
                    lines.append(
                        f"   - ⚠️ *Aviso:* corte extenso (`{n}` páginas) — confira se o intervalo no roteiro está cirúrgico."
                    )

                pagina_atual = pg_fim + 1
            lines.append("")
    finally:
        readers_preview_cache.clear()

    extra_cmp = " + `1` PDF único consolidado" if params.gerar_pdf_completo else ""
    lines.append("---")
    lines.append("")
    lines.append(
        f"**📦 Total estimado:** `{total_geral_paginas}` páginas distribuídas em `{len(config_efetivo)}` PDF(s) por objetivo{extra_cmp}."
    )
    if params.modo == "preview" and not erros_validacao:
        lines.append("")
        lines.append(
            "> 💡 **Próximo passo:** Se as linhas iniciais (`🔎 1ª pág. inicia com`) estiverem corretas, dispare o workflow **Tutoria PBL** com `modo = gerar`."
        )
    lines.append("")
    return "\n".join(lines)


# ==============================================================================
# ORQUESTRAÇÃO END-TO-END DA SESSÃO NA NUVEM (`modo=preview` | `modo=gerar`)
# ==============================================================================


def _merge_session_parameters(
    cli_params: SessionParameters,
    sessao_json: dict[str, Any] | None,
    frontmatter: dict[str, Any] | None,
    *,
    explicit_overrides: dict[str, bool] | None = None,
    cli_direct_overrides: dict[str, bool] | None = None,
) -> SessionParameters:
    """
    Combina parâmetros com precedência determinística:
      `CLI direto` > `workflow_dispatch diferente do default` / `frontmatter explícito` > `workflow_dispatch` > `sessao.json` > `defaults`.
    """
    ov = explicit_overrides or {}
    cli_ov = cli_direct_overrides or {}
    sj = sessao_json if isinstance(sessao_json, dict) else {}
    fm = frontmatter if isinstance(frontmatter, dict) else {}

    modulo = (
        cli_params.modulo_nome
        if ov.get("modulo_nome") or cli_params.modulo_nome
        else str(sj.get("modulo_nome") or fm.get("modulo_nome") or "")
    )
    problema = (
        cli_params.problema_nome
        if ov.get("problema_nome") or cli_params.problema_nome
        else str(sj.get("problema_nome") or fm.get("problema_nome") or "")
    )

    if ov.get("fusoes"):
        fusoes = cli_params.fusoes
    elif cli_params.fusoes:
        fusoes = cli_params.fusoes
    elif "fusoes" in sj:
        fusoes = parse_fusoes_spec(sj.get("fusoes"))
    elif "fusoes" in fm:
        fusoes = parse_fusoes_spec(fm.get("fusoes"))
    else:
        fusoes = []

    def _resolve_bool(key: str, current_val: bool, default_val: bool) -> bool:
        if cli_ov.get(key) or ov.get(f"_cli_{key}"):
            return current_val
        if ov.get(key) and current_val != default_val:
            return current_val
        if key in fm:
            return _parse_bool_flag(fm.get(key), default_val)
        if ov.get(key):
            return current_val
        if key in sj:
            return _parse_bool_flag(sj.get(key), default_val)
        return current_val

    return SessionParameters(
        turma=cli_params.turma,
        modo=cli_params.modo,
        pasta_sessao=cli_params.pasta_sessao,
        pasta_saida=cli_params.pasta_saida or str(sj.get("pasta_saida") or ""),
        modulo_nome=modulo.strip(),
        problema_nome=problema.strip(),
        fusoes=fusoes,
        curar_videos=_resolve_bool("curar_videos", cli_params.curar_videos, True),
        gerar_pdf_completo=_resolve_bool("gerar_pdf_completo", cli_params.gerar_pdf_completo, False),
        incluir_indice_fontes=_resolve_bool(
            "incluir_indice_fontes", cli_params.incluir_indice_fontes, True
        ),
        incluir_rodape_paginas=_resolve_bool(
            "incluir_rodape_paginas", cli_params.incluir_rodape_paginas, True
        ),
        forcar_reconversao=cli_params.forcar_reconversao,
        recurar_videos=cli_params.recurar_videos,
        dry_run=cli_params.dry_run,
    )


def converter_roteiro_para_config_raw(
    texto_roteiro: str,
    catalogo_nomes: Sequence[str],
    gemini_client: TutoriaGeminiClient,
    *,
    diagnostics: list[str] | None = None,
) -> list[dict[str, Any]]:
    cleaned = (texto_roteiro or "").strip()
    if len(cleaned) < 20:
        raise TutoriaConfigError("Roteiro do NotebookLM vazio ou muito curto (< 20 caracteres).")

    lista_arquivos = (
        "\n".join(f"  • {nome}" for nome in sorted(catalogo_nomes))
        if catalogo_nomes
        else "  • (Nenhum PDF listado na biblioteca)"
    )
    sys_prompt = SYSTEM_PROMPT_CONVERSAO.replace("{lista_arquivos}", lista_arquivos)
    prompt = f"ROTEIRO PARA CONVERTER:\n\n{cleaned}"

    resposta = gemini_client.generate_structured(
        prompt,
        system_instruction=sys_prompt,
        response_schema=list[ObjetivoJSON],
        op_label="converter_roteiro_notebooklm",
    )
    if not resposta:
        raise TutoriaConfigError("Conversao do roteiro retornou 0 objetivos estruturados.")

    config_norm = normalizar_objetivos_extraidos(resposta, diagnostics=diagnostics)
    if not config_norm:
        raise TutoriaConfigError("Nenhum objetivo com cobertura bibliografica encontrado no roteiro.")
    return config_norm


def run_tutoria_session(
    params: SessionParameters,
    *,
    drive_client: DriveClient,
    raw_folders_json: str,
    gemini_client: TutoriaGeminiClient | None = None,
    youtube_api_key: str | None = None,
    http_client: httpx.Client | None = None,
    explicit_overrides: dict[str, bool] | None = None,
    cli_direct_overrides: dict[str, bool] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    logger: logging.Logger | None = None,
) -> TutoriaExecutionResult:
    """Executa o pipeline completo da Fase 3 (`modo=preview` ou `modo=gerar`) para 1 sessão no Drive."""
    log = logger or logging.getLogger("medhelp.worker")
    modo_norm = (params.modo or "").strip().lower()
    if modo_norm not in ("preview", "gerar"):
        raise TutoriaConfigError(f"Modo '{params.modo}' invalido. Use 'preview' ou 'gerar'.")

    turma_cfg = resolve_turma_tutoria_config(raw_folders_json, params.turma, drive_client)

    session_roots = [
        r
        for r in (turma_cfg.tutoria_sessoes_id, turma_cfg.tutoria_base_id, turma_cfg.tutoria_livros_id)
        if r
    ]
    session_folder_id = resolve_drive_folder_spec(
        drive_client,
        params.pasta_sessao,
        default_folder_id=turma_cfg.tutoria_base_id,
        root_candidates=session_roots,
        create_if_missing=False,
    )
    same_as_library = session_folder_id == turma_cfg.tutoria_livros_id
    sess_tag = anonymize_item(f"{turma_cfg.sigla}:{session_folder_id}")

    # Lista itens da biblioteca e da sessão
    library_items = drive_client.list_files(turma_cfg.tutoria_livros_id, fields=DRIVE_LIST_FIELDS)
    session_items = (
        library_items
        if same_as_library
        else drive_client.list_files(session_folder_id, fields=DRIVE_LIST_FIELDS)
    )

    sessao_saved: dict[str, Any] = {}
    try:
        loaded_sj = load_json_file_from_items(drive_client, session_items, SESSAO_FILENAME)
        if isinstance(loaded_sj, dict):
            sessao_saved = loaded_sj
    except Exception:
        sessao_saved = {}

    roteiro_preferred = str(sessao_saved.get("roteiro_arquivo") or "")
    roteiro_found = discover_roteiro_in_session_folder(
        drive_client,
        session_items,
        preferred_name=roteiro_preferred,
    )

    frontmatter: dict[str, Any] = {}
    roteiro_body = ""
    roteiro_sha256 = ""
    if roteiro_found is not None:
        _, raw_roteiro = roteiro_found
        frontmatter, roteiro_body = extract_roteiro_frontmatter(raw_roteiro)
        if roteiro_body.strip():
            roteiro_sha256 = hashlib.sha256(roteiro_body.strip().encode("utf-8")).hexdigest()

    effective_params = _merge_session_parameters(
        params,
        sessao_saved,
        frontmatter,
        explicit_overrides=explicit_overrides,
        cli_direct_overrides=cli_direct_overrides,
    )
    if effective_params.modulo_nome:
        register_filename_masks(effective_params.modulo_nome)
    if effective_params.problema_nome:
        register_filename_masks(effective_params.problema_nome)

    catalog = build_combined_book_catalog(
        library_items,
        session_items,
        same_folder=same_as_library,
    )
    offsets_dict = load_merged_offsets(
        drive_client,
        library_items,
        session_items,
        same_folder=same_as_library,
    )

    log.info(
        "[%s] Sessao %s iniciada (modo=%s, catalogo_pdfs=%d, offsets_mapeados=%d, dry_run=%s).",
        turma_cfg.sigla,
        sess_tag,
        modo_norm,
        len(catalog),
        len(offsets_dict),
        effective_params.dry_run,
    )

    existing_config: list[dict[str, Any]] | None = None
    try:
        loaded_cfg = load_json_file_from_items(drive_client, session_items, CONFIG_FILENAME)
        if isinstance(loaded_cfg, list):
            existing_config = loaded_cfg
    except Exception:
        existing_config = None

    saved_sha = str(sessao_saved.get("roteiro_sha256") or "")
    roteiro_changed = bool(roteiro_sha256 and roteiro_sha256 != saved_sha)

    must_convert_roteiro = False
    if effective_params.forcar_reconversao:
        must_convert_roteiro = True
    elif existing_config is None:
        must_convert_roteiro = True
    elif modo_norm == "preview" and roteiro_changed:
        must_convert_roteiro = True

    diagnostics: list[str] = []
    roteiro_convertido = False

    if must_convert_roteiro:
        if not roteiro_body.strip():
            raise TutoriaConfigError(
                "Nenhum roteiro do NotebookLM (roteiro.md / roteiro.txt / Google Doc) nem config.json encontrado na pasta da sessao."
            )
        gem = gemini_client or TutoriaGeminiClient.from_env(sleep_fn=sleep_fn, logger=log)
        config_base = converter_roteiro_para_config_raw(
            roteiro_body,
            list(catalog.keys()),
            gem,
            diagnostics=diagnostics,
        )
        roteiro_convertido = True
    else:
        assert existing_config is not None
        config_base = copy.deepcopy(existing_config)

    with tempfile.TemporaryDirectory(prefix="medhelp_tutoria_") as tmp_root:
        local_books_dir = os.path.join(tmp_root, "livros")
        local_out_dir = os.path.join(tmp_root, "saida")
        os.makedirs(local_books_dir, exist_ok=True)
        os.makedirs(local_out_dir, exist_ok=True)

        livros_baixados = ensure_referenced_books_downloaded(
            config_base,
            catalog,
            drive_client,
            local_books_dir,
            offsets_dict,
        )

        # Calibração idempotente de offsets e consolidação sobre `config_base`
        config_base = aplicar_offsets_deterministicos(
            config_base,
            local_books_dir,
            offsets_dict,
            diagnostics=diagnostics,
        )
        config_base = consolidar_cortes_contiguos(config_base, diagnostics=diagnostics)

        # Aplica fusões declarativas apenas em memória (preservando objetivos separados em config_base)
        config_efetivo = aplicar_fusoes(
            config_base,
            effective_params.fusoes,
            diagnostics=diagnostics,
        )

        # Curadoria YouTube em 2 camadas (quando habilitada e necessária)
        videos_ja_tentados = bool(sessao_saved.get("videos_curados_ok")) and not roteiro_convertido
        faltam_videos = any(not obj.get("videos") for obj in config_efetivo)
        should_curate_videos = bool(
            effective_params.curar_videos
            and (
                effective_params.recurar_videos
                or roteiro_convertido
                or (faltam_videos and not videos_ja_tentados)
            )
        )

        videos_curados_flag = bool(sessao_saved.get("videos_curados_ok"))
        if should_curate_videos:
            yt_key_eff = (
                youtube_api_key
                if youtube_api_key is not None
                else os.environ.get("YOUTUBE_API_KEY", "")
            )
            if (yt_key_eff or "").strip():
                gem = gemini_client or TutoriaGeminiClient.from_env(sleep_fn=sleep_fn, logger=log)
                config_efetivo, t1_cnt, t2_cnt = adicionar_videos(
                    config_efetivo,
                    gemini_client=gem,
                    youtube_api_key=yt_key_eff,
                    http_client=http_client,
                    diagnostics=diagnostics,
                    sleep_fn=sleep_fn,
                    logger=log,
                )
                config_base = sincronizar_videos_config_base(config_base, config_efetivo)
                videos_curados_flag = True
                log.info(
                    "[%s] Curadoria YouTube concluida: selecionados=%d (tier1=%d, tier2=%d).",
                    turma_cfg.sigla,
                    t1_cnt + t2_cnt,
                    t1_cnt,
                    t2_cnt,
                )
            else:
                diagnostics.append(
                    "ℹ️ `YOUTUBE_API_KEY` não configurada — videoaulas complementares omitidas."
                )

        total_videos = sum(len(obj.get("videos") or []) for obj in config_efetivo)
        erros_validacao = validar_config(
            config_efetivo,
            local_books_dir,
            catalogo_nomes_remoto=list(catalog.keys()),
        )

        sessao_payload: dict[str, Any] = {
            "turma": turma_cfg.sigla,
            "modulo_nome": effective_params.modulo_nome,
            "problema_nome": effective_params.problema_nome,
            "fusoes": [list(g) for g in effective_params.fusoes],
            "curar_videos": effective_params.curar_videos,
            "gerar_pdf_completo": effective_params.gerar_pdf_completo,
            "incluir_indice_fontes": effective_params.incluir_indice_fontes,
            "incluir_rodape_paginas": effective_params.incluir_rodape_paginas,
            "roteiro_sha256": roteiro_sha256 or saved_sha,
            "videos_curados_ok": videos_curados_flag,
            "updated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        if effective_params.pasta_saida:
            sessao_payload["pasta_saida"] = effective_params.pasta_saida

        pdfs_gerados: list[str] = []
        sobras_saida: list[str] = []

        # ── MODO PREVIEW: persiste config.json + sessao.json + PREVIEW.md ──
        if modo_norm == "preview":
            preview_md = render_preview_markdown(
                turma_cfg=turma_cfg,
                params=effective_params,
                config_efetivo=config_efetivo,
                offsets_dict=offsets_dict,
                pasta_livros_local=local_books_dir,
                erros_validacao=erros_validacao,
                diagnostics=diagnostics,
            )

            if not effective_params.dry_run:
                drive_client.upload_text_atomic(
                    json.dumps(config_base, ensure_ascii=False, indent=2) + "\n",
                    session_folder_id,
                    CONFIG_FILENAME,
                    mime_type="application/json",
                    min_bytes=2,
                )
                drive_client.upload_text_atomic(
                    json.dumps(sessao_payload, ensure_ascii=False, indent=2) + "\n",
                    session_folder_id,
                    SESSAO_FILENAME,
                    mime_type="application/json",
                    min_bytes=2,
                )
                drive_client.upload_text_atomic(
                    preview_md,
                    session_folder_id,
                    PREVIEW_FILENAME,
                    mime_type="text/markdown; charset=utf-8",
                    min_bytes=32,
                )

            log.info(
                "[%s] Preview concluido para %s: objetivos_base=%d, objetivos_efetivos=%d, "
                "livros_baixados=%d, videos=%d, alertas=%d, erros_validacao=%d.",
                turma_cfg.sigla,
                sess_tag,
                len(config_base),
                len(config_efetivo),
                livros_baixados,
                total_videos,
                len(diagnostics),
                len(erros_validacao),
            )
            return TutoriaExecutionResult(
                turma=turma_cfg.sigla,
                modo=modo_norm,
                roteiro_convertido=roteiro_convertido,
                objetivos_base=len(config_base),
                objetivos_efetivos=len(config_efetivo),
                livros_catalogo=len(catalog),
                livros_baixados=livros_baixados,
                videos_selecionados=total_videos,
                erros_validacao=len(erros_validacao),
                alertas_count=len(diagnostics),
                preview_markdown=preview_md,
            )

        # ── MODO GERAR: bloqueia em caso de erro de validação e grava diagnóstico no PREVIEW.md ──
        if erros_validacao:
            preview_err_md = render_preview_markdown(
                turma_cfg=turma_cfg,
                params=effective_params,
                config_efetivo=config_efetivo,
                offsets_dict=offsets_dict,
                pasta_livros_local=local_books_dir,
                erros_validacao=erros_validacao,
                diagnostics=diagnostics,
            )
            if not effective_params.dry_run:
                drive_client.upload_text_atomic(
                    json.dumps(config_base, ensure_ascii=False, indent=2) + "\n",
                    session_folder_id,
                    CONFIG_FILENAME,
                    mime_type="application/json",
                    min_bytes=2,
                )
                drive_client.upload_text_atomic(
                    preview_err_md,
                    session_folder_id,
                    PREVIEW_FILENAME,
                    mime_type="text/markdown; charset=utf-8",
                    min_bytes=32,
                )
            raise TutoriaValidationError(
                f"Validacao bloqueou modo=gerar com {len(erros_validacao)} erro(s). "
                "Consulte PREVIEW.md na pasta privada da sessao no Google Drive."
            )

        # Resolve pasta de saída no Drive
        if effective_params.pasta_saida.strip():
            output_folder_id = resolve_drive_folder_spec(
                drive_client,
                effective_params.pasta_saida,
                default_folder_id=turma_cfg.tutoria_saida_id,
                root_candidates=[session_folder_id, turma_cfg.tutoria_base_id],
                create_if_missing=not effective_params.dry_run,
            )
        elif session_folder_id == turma_cfg.tutoria_base_id and turma_cfg.tutoria_saida_id:
            output_folder_id = turma_cfg.tutoria_saida_id
        else:
            if effective_params.dry_run:
                output_folder_id = (
                    _find_child_folder_case_insensitive(
                        drive_client,
                        session_folder_id,
                        SAIDA_FOLDER_NAME,
                    )
                    or session_folder_id
                )
            else:
                output_folder_id = (
                    drive_client.ensure_subfolder(
                        session_folder_id,
                        SAIDA_FOLDER_NAME,
                        create_if_missing=True,
                    )
                    or session_folder_id
                )

        # Renderiza PDFs Variação C localmente em disco temporário
        readers_cache: dict[str, PdfReader] = {}
        local_generated_paths: list[str] = []
        try:
            for obj in config_efetivo:
                pdf_path, stats = gerar_pdf_objetivo(
                    obj,
                    local_books_dir,
                    local_out_dir,
                    readers_cache=readers_cache,
                    incluir_fontes=effective_params.incluir_indice_fontes,
                    incluir_rodape=effective_params.incluir_rodape_paginas,
                    faculdade=turma_cfg.sigla,
                    modulo_nome=effective_params.modulo_nome,
                    problema_nome=effective_params.problema_nome,
                    monitor_nome=turma_cfg.monitor,
                )
                local_generated_paths.append(pdf_path)
                pdfs_gerados.append(os.path.basename(pdf_path))
                raw_oid = str(obj.get("objetivo") or "?")
                safe_oid = raw_oid if re.fullmatch(r"[0-9+\-]+", raw_oid) else anonymize_item(raw_oid)
                log.info(
                    "[%s] PDF renderizado: Obj %s (%d pags: %d capa, %d seps, %d leitura).",
                    turma_cfg.sigla,
                    safe_oid,
                    stats["total_paginas_obj"],
                    stats["n_capa"],
                    stats["total_seps"],
                    stats["n_conteudo"],
                )

            if effective_params.gerar_pdf_completo:
                comp_path, comp_stats = gerar_pdf_completo(
                    config_efetivo,
                    local_books_dir,
                    local_out_dir,
                    problema_nome=effective_params.problema_nome,
                    readers_cache=readers_cache,
                    incluir_fontes=effective_params.incluir_indice_fontes,
                    incluir_rodape=effective_params.incluir_rodape_paginas,
                    faculdade=turma_cfg.sigla,
                    modulo_nome=effective_params.modulo_nome,
                    monitor_nome=turma_cfg.monitor,
                )
                local_generated_paths.append(comp_path)
                pdfs_gerados.append(os.path.basename(comp_path))
                log.info(
                    "[%s] PDF unico consolidado renderizado (%d pags totais).",
                    turma_cfg.sigla,
                    comp_stats["total_paginas_obj"],
                )
        finally:
            readers_cache.clear()

        if not effective_params.dry_run:
            # Persiste config.json / sessao.json atualizados
            drive_client.upload_text_atomic(
                json.dumps(config_base, ensure_ascii=False, indent=2) + "\n",
                session_folder_id,
                CONFIG_FILENAME,
                mime_type="application/json",
                min_bytes=2,
            )
            drive_client.upload_text_atomic(
                json.dumps(sessao_payload, ensure_ascii=False, indent=2) + "\n",
                session_folder_id,
                SESSAO_FILENAME,
                mime_type="application/json",
                min_bytes=2,
            )

            # Upload atômico Create-Verify-Then-Swap de cada PDF gerado
            for local_pdf in local_generated_paths:
                target_name = os.path.basename(local_pdf)
                register_filename_masks(target_name)
                drive_client.upload_file_atomic(
                    local_pdf,
                    output_folder_id,
                    target_name,
                    mime_type="application/pdf",
                    min_bytes=TAMANHO_MINIMO_PDF_BYTES,
                    replace_existing=True,
                )

            # Detecta eventuais PDFs antigos remanescentes na pasta de saída
            existing_out = drive_client.list_files(output_folder_id, name_suffix=".pdf")
            gerados_set = {normalizar_nfc(nm) for nm in pdfs_gerados}
            sobras_saida = sorted(
                normalizar_nfc(str(f.get("name") or ""))
                for f in existing_out
                if normalizar_nfc(str(f.get("name") or "")) not in gerados_set
            )

        preview_final_md = render_preview_markdown(
            turma_cfg=turma_cfg,
            params=effective_params,
            config_efetivo=config_efetivo,
            offsets_dict=offsets_dict,
            pasta_livros_local=local_books_dir,
            erros_validacao=[],
            diagnostics=diagnostics,
            pdfs_gerados=pdfs_gerados,
            sobras_saida=sobras_saida,
        )
        if not effective_params.dry_run:
            drive_client.upload_text_atomic(
                preview_final_md,
                session_folder_id,
                PREVIEW_FILENAME,
                mime_type="text/markdown; charset=utf-8",
                min_bytes=32,
            )

        log.info(
            "[%s] Geracao concluida para %s: pdfs_enviados=%d, sobras_antigas=%d, livros_baixados=%d.",
            turma_cfg.sigla,
            sess_tag,
            len(pdfs_gerados),
            len(sobras_saida),
            livros_baixados,
        )
        return TutoriaExecutionResult(
            turma=turma_cfg.sigla,
            modo=modo_norm,
            roteiro_convertido=roteiro_convertido,
            objetivos_base=len(config_base),
            objetivos_efetivos=len(config_efetivo),
            livros_catalogo=len(catalog),
            livros_baixados=livros_baixados,
            videos_selecionados=total_videos,
            erros_validacao=0,
            alertas_count=len(diagnostics),
            pdfs_gerados=pdfs_gerados,
            sobras_saida=sobras_saida,
            preview_markdown=preview_final_md,
        )


# ==============================================================================
# CLI & ENTRYPOINT GITHUB ACTIONS (`INPUT_*` + FLAGS)
# ==============================================================================


def build_session_params_from_cli_and_env(
    argv: Sequence[str] | None = None,
    *,
    env: dict[str, str] | None = None,
) -> tuple[SessionParameters, dict[str, bool]]:
    source = env if env is not None else os.environ
    parser = argparse.ArgumentParser(
        description="Worker Cloud do Orquestrador Híbrido de Tutoria PBL Variação C (Fase 3)."
    )
    parser.add_argument("--turma", default=None, help="Turma alvo: UNDB ou CEUMA")
    parser.add_argument("--modo", default=None, help="Modo de operação: preview ou gerar")
    parser.add_argument("--pasta-sessao", default=None, help="Subpasta, caminho, ID ou URL da sessão no Drive")
    parser.add_argument("--pasta-saida", default=None, help="Subpasta, ID ou URL opcional da pasta de saída")
    parser.add_argument("--modulo-nome", default=None, help="Nome do módulo exibido na capa/separadores")
    parser.add_argument("--problema-nome", default=None, help="Nome do problema exibido na capa/PDF consolidado")
    parser.add_argument("--fusoes", default=None, help="Fusões em memória (ex.: '03+04' ou '01+02, 05+06')")
    parser.add_argument("--curar-videos", default=None, help="true/false para curadoria YouTube em 2 camadas")
    parser.add_argument("--gerar-pdf-completo", default=None, help="true/false para gerar PDF único consolidado")
    parser.add_argument("--incluir-indice-fontes", default=None, help="true/false para Fontes Incluídas na capa")
    parser.add_argument("--incluir-rodape-paginas", default=None, help="true/false para carimbo discreto nas páginas")
    parser.add_argument(
        "--forcar-reconversao",
        action="store_true",
        help="Forçar nova conversão Gemini do roteiro mesmo se config.json já estiver atualizado",
    )
    parser.add_argument(
        "--recurar-videos",
        action="store_true",
        help="Forçar nova curadoria de vídeos do YouTube mesmo se config.json já contiver vídeos",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simular execução sem gravar arquivos no Google Drive",
    )

    args = parser.parse_args(list(argv) if argv is not None else None)

    def _pick_raw(cli_val: str | None, env_key: str) -> tuple[str | None, bool]:
        if cli_val is not None:
            return cli_val, True
        if env_key in source and str(source[env_key]).strip() != "":
            return str(source[env_key]), True
        return None, False

    turma_raw, _ = _pick_raw(args.turma, "INPUT_TURMA")
    modo_raw, _ = _pick_raw(args.modo, "INPUT_MODO")
    sessao_raw, _ = _pick_raw(args.pasta_sessao, "INPUT_PASTA_SESSAO")
    saida_raw, _ = _pick_raw(args.pasta_saida, "INPUT_PASTA_SAIDA")
    modulo_raw, ov_mod = _pick_raw(args.modulo_nome, "INPUT_MODULO_NOME")
    problema_raw, ov_prob = _pick_raw(args.problema_nome, "INPUT_PROBLEMA_NOME")
    fusoes_raw, ov_fus = _pick_raw(args.fusoes, "INPUT_FUSOES")
    curar_raw, ov_cur = _pick_raw(args.curar_videos, "INPUT_CURAR_VIDEOS")
    comp_raw, ov_cmp = _pick_raw(args.gerar_pdf_completo, "INPUT_GERAR_PDF_COMPLETO")
    fontes_raw, ov_fnt = _pick_raw(args.incluir_indice_fontes, "INPUT_INCLUIR_INDICE_FONTES")
    rodape_raw, ov_rod = _pick_raw(args.incluir_rodape_paginas, "INPUT_INCLUIR_RODAPE_PAGINAS")

    dry_run_flag = bool(args.dry_run) or _parse_bool_flag(source.get("INPUT_DRY_RUN"), False)
    forcar_flag = bool(args.forcar_reconversao) or _parse_bool_flag(
        source.get("INPUT_FORCAR_RECONVERSAO"), False
    )
    recurar_flag = bool(args.recurar_videos) or _parse_bool_flag(
        source.get("INPUT_RECURAR_VIDEOS"), False
    )

    for sensitive in (sessao_raw, saida_raw, modulo_raw, problema_raw):
        if sensitive:
            register_mask(sensitive)

    explicit_overrides = {
        "modulo_nome": ov_mod and bool((modulo_raw or "").strip()),
        "problema_nome": ov_prob and bool((problema_raw or "").strip()),
        "fusoes": ov_fus and (
            bool(parse_fusoes_spec(fusoes_raw)) or is_explicit_clear_fusoes(fusoes_raw)
        ),
        "curar_videos": ov_cur,
        "gerar_pdf_completo": ov_cmp,
        "incluir_indice_fontes": ov_fnt,
        "incluir_rodape_paginas": ov_rod,
        "_cli_curar_videos": args.curar_videos is not None,
        "_cli_gerar_pdf_completo": args.gerar_pdf_completo is not None,
        "_cli_incluir_indice_fontes": args.incluir_indice_fontes is not None,
        "_cli_incluir_rodape_paginas": args.incluir_rodape_paginas is not None,
    }

    params = SessionParameters(
        turma=(turma_raw or "UNDB").strip().upper(),
        modo=(modo_raw or "preview").strip().lower(),
        pasta_sessao=(sessao_raw or "").strip(),
        pasta_saida=(saida_raw or "").strip(),
        modulo_nome=(modulo_raw or "").strip(),
        problema_nome=(problema_raw or "").strip(),
        fusoes=parse_fusoes_spec(fusoes_raw),
        curar_videos=_parse_bool_flag(curar_raw, True),
        gerar_pdf_completo=_parse_bool_flag(comp_raw, False),
        incluir_indice_fontes=_parse_bool_flag(fontes_raw, True),
        incluir_rodape_paginas=_parse_bool_flag(rodape_raw, True),
        forcar_reconversao=forcar_flag,
        recurar_videos=recurar_flag,
        dry_run=dry_run_flag,
    )
    return params, explicit_overrides


def main(argv: Sequence[str] | None = None) -> int:
    logger = configure_safe_logging()
    started = time.monotonic()

    try:
        params, overrides = build_session_params_from_cli_and_env(argv)
        raw_folders_json = os.environ.get("MEDHELP_FOLDERS_JSON", "")
        drive_client = DriveClient.from_env(logger=logger)

        result = run_tutoria_session(
            params,
            drive_client=drive_client,
            raw_folders_json=raw_folders_json,
            explicit_overrides=overrides,
            logger=logger,
        )
        elapsed = time.monotonic() - started
        logger.info(
            "[%s] tutoria_worker finalizado com sucesso em %.1fs (modo=%s, objetivos=%d, pdfs=%d, erros_preview=%d).",
            result.turma,
            elapsed,
            result.modo,
            result.objetivos_efetivos,
            len(result.pdfs_gerados),
            result.erros_validacao,
        )
        return 0
    except (TutoriaWorkerError, DriveError) as err:
        logger.error("[FATAL] Execucao interrompida: %s", sanitize_exception(err))
        return 1
    except Exception as err:
        logger.error("[FATAL] Erro inesperado no tutoria_worker: %s", sanitize_exception(err))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
