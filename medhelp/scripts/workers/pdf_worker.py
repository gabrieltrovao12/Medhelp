#!/usr/bin/env python3
"""
pdf_worker.py — Worker Cloud (GitHub Actions) do Gerador de PDFs Premium (Fase 1 — Item 43).

Port integral do motor editorial `colab_gerador_pdf_premium.ipynb` (WeasyPrint A4):
  - Bi-turma (`UNDB` e `CEUMA`) via Google Drive API v3 com OAuth2 pessoal (D8)
  - Visual Editorial Contemporâneo (`Playfair Display` + `Inter`, Verde Musgo `#556B2F`)
  - Pré-processadores defensivos de Markdown (listas soltas, tabelas coladas, sublistas, proteção de fences)
  - Pós-processadores HTML seguros para chips `.fluxo` (`A -> B -> C`), `blockquote` e `.checklist` vetorial
  - Upload atômico *Create-Verify-Then-Swap* (`>= 1024 B` + MD5) antes de arquivar o `.md` (D7)
  - Blindagem estrita de `stdout` para repositório público (`log_guard`, zero nomes/IDs/conteúdo — D9)
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import sys
import tempfile
import time
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Sequence

import markdown

_WORKERS_DIR = Path(__file__).resolve().parent
if str(_WORKERS_DIR) not in sys.path:
    sys.path.insert(0, str(_WORKERS_DIR))

from common.drive_client import DriveClient, DriveError, DriveIntegrityError  # noqa: E402
from common.log_guard import (  # noqa: E402
    SafeDiagnosticError,
    anonymize_item,
    configure_safe_logging,
    register_filename_masks,
    register_json_masks,
    register_mask,
    sanitize_exception,
)

# ==============================================================================
# CONFIGURAÇÕES E CONSTANTES EDITORIAIS
# ==============================================================================

TAMANHO_MINIMO_PDF_BYTES: int = 1024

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

CSS_PREMIUM_TEMPLATE: str = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Playfair+Display:ital,wght@0,600;0,700;0,800;1,600&display=swap');

@page {
    size: A4;
    margin: 18mm 15mm 18mm 15mm;
    @bottom-center {
        content: counter(page);
        font-family: 'Inter', -apple-system, sans-serif;
        font-size: 8.5pt;
        color: #94a3b8;
    }
    @bottom-left {
        content: "© Conteúdo Autoral • {MONITOR_NOME}";
        font-family: 'Inter', -apple-system, sans-serif;
        font-size: 8pt;
        color: #64748b;
    }
}

body {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    font-size: 10pt;
    line-height: 1.6;
    color: #2c3e50;
    background-color: #ffffff;
}

p {
    orphans: 3;
    widows: 3;
}

/* ---- TÍTULOS E CABEÇALHOS (EDITORIAL MÉDICO CONTEMPORÂNEO) ---- */
h1, h2, h3, h4 {
    font-family: 'Playfair Display', Georgia, 'Times New Roman', serif;
    page-break-after: avoid;
}

h1 {
    font-size: 20pt;
    font-weight: 700;
    color: #1a1a1a;
    letter-spacing: -0.3px;
    padding-bottom: 8pt;
    margin-top: 0;
    margin-bottom: 1.2em;
    border-bottom: 1.5pt solid #556B2F;
}

h2 {
    font-size: 13.5pt;
    font-weight: 700;
    color: #556B2F;
    padding-bottom: 5pt;
    border-bottom: 0.5pt solid #e2e8f0;
    margin-top: 1.8em;
    margin-bottom: 0.8em;
}

h3 {
    font-size: 11pt;
    font-weight: 700;
    color: #1e293b;
    margin-top: 1.4em;
    margin-bottom: 0.5em;
}

strong {
    color: #0f172a;
    font-weight: 700;
}

hr {
    border: none;
    border-top: 0.75pt solid #cbd5e1;
    margin: 1.4em 0;
}

code {
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 8.8pt;
    background-color: #f1f5f9;
    color: #1e293b;
    padding: 1pt 3.5pt;
    border-radius: 3pt;
}

pre {
    background-color: #f8fafc;
    border: 0.5pt solid #e2e8f0;
    border-radius: 4pt;
    padding: 8pt 10pt;
    font-size: 8.5pt;
    line-height: 1.45;
    white-space: pre-wrap;
    page-break-inside: avoid;
}

pre code {
    background: none;
    padding: 0;
}

/* Box de Conduta Clínica Estilizado */
blockquote {
    border-left: 3pt solid #556B2F;
    margin: 1.5em 0;
    padding: 10pt 14pt;
    background-color: #f8faf7;
    color: #1e293b;
    font-style: normal;
    page-break-inside: avoid;
    border-radius: 0 4pt 4pt 0;
}

/* ---- TABELAS EXECUTIVAS DE ALTO CONTRASTE ---- */
table {
    width: 100%;
    border-collapse: collapse;
    margin: 1.5em 0;
    font-size: 9pt;
    page-break-inside: auto;
}

thead {
    display: table-header-group;
}

tr {
    page-break-inside: avoid;
}

th {
    background-color: #556B2F;
    color: #ffffff;
    padding: 7pt 10pt;
    text-align: left;
    font-family: 'Inter', -apple-system, sans-serif;
    font-weight: 600;
    font-size: 9pt;
    border: none;
    letter-spacing: 0.2px;
}

td {
    padding: 7pt 10pt;
    border-bottom: 0.5pt solid #e2e8f0;
    vertical-align: top;
    font-family: 'Inter', -apple-system, sans-serif;
    font-size: 9pt;
    color: #334155;
    line-height: 1.5;
}

tbody tr:nth-child(even) {
    background-color: #f9faf8;
}

tbody tr:nth-child(odd) {
    background-color: #ffffff;
}

/* ---- LISTAS E BULLETS NATIVOS ---- */
ul {
    padding-left: 18pt;
    margin: 1em 0;
    list-style-type: disc;
}

ul li::marker {
    color: #556B2F;
}

ul ul {
    padding-left: 16pt;
    margin: 4pt 0 4pt 0;
    list-style-type: circle;
}

ul ul li::marker {
    color: #A3B18A;
}

ol {
    padding-left: 18pt;
    margin: 1em 0;
}

li {
    margin-bottom: 5pt;
    line-height: 1.55;
    font-size: 9.8pt;
}

/* ---- FLUXOS E CASCATAS (A -> B -> C) ---- */
.fluxo {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8pt;
    margin: 1em 0;
    page-break-inside: avoid;
}

.passo {
    background-color: #ffffff;
    border: 0.5pt solid #A3B18A;
    border-radius: 12pt;
    padding: 4pt 10pt;
    font-size: 8.5pt;
    color: #556B2F;
    font-weight: 600;
    font-family: 'Inter', -apple-system, sans-serif;
}

.seta {
    color: #556B2F;
    font-weight: 800;
    font-size: 10.5pt;
}

/* ---- CHECKLIST DE DOMÍNIO / AUTOAVALIAÇÃO (- [ ] ...) ---- */
ul.checklist {
    list-style: none;
    padding-left: 4pt;
    margin: 1em 0;
}

li.checklist-item {
    list-style: none;
    position: relative;
    padding-left: 16pt;
    margin-bottom: 6pt;
    line-height: 1.5;
    font-size: 9.6pt;
    color: #1e293b;
    page-break-inside: avoid;
}

span.checkbox-box {
    position: absolute;
    left: 0;
    top: 2.3pt;
    width: 8.5pt;
    height: 8.5pt;
    border: 1pt solid #556B2F;
    border-radius: 1.8pt;
    background-color: #ffffff;
    box-sizing: border-box;
}

span.checkbox-box-checked {
    background-color: #556B2F;
}
"""

_PADRAO_FENCE = re.compile(r"^\s*(```|~~~)")
_PADRAO_SUBITEM = re.compile(r"^( +)([-*+]|\d+\.)(\s+)(.*)$")
_PADRAO_ITEM_LISTA = re.compile(r"^\s*([-*+]|\d+\.)\s+")
_PADRAO_SEP_TABELA = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$")
_PADRAO_TAG_HTML = re.compile(r"<(/?)([a-zA-Z][a-zA-Z0-9]*)(?:\s[^>]*)?>")
_VOID_TAGS = {"br", "hr", "img", "input", "meta", "link"}

_PADRAO_LI_CHECKBOX = re.compile(
    r"<li>\s*(?:<p>\s*)?\[([ xX])\]\s*(.*?)(?:\s*</p>)?\s*</li>",
    re.DOTALL,
)
_PADRAO_UL_COM_CHECKLIST = re.compile(
    r"<ul>(\s*(?:<li class=\"checklist-item\">(?:(?!</li>).)*?</li>\s*)+)</ul>",
    re.DOTALL,
)

_ALLOWED_EXTERNAL_FONT_HOSTS = frozenset({"fonts.googleapis.com", "fonts.gstatic.com"})


# ==============================================================================
# MOTOR PURO DE TRANSFORMAÇÃO MARKDOWN -> HTML EDITORIAL
# ==============================================================================


def _escapar_css_string(valor: str) -> str:
    return valor.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def build_css_for_monitor(monitor_nome: str) -> str:
    """Injeta com segurança o nome do monitor no rodapé `@bottom-left` do CSS A4."""
    return CSS_PREMIUM_TEMPLATE.replace("{MONITOR_NOME}", _escapar_css_string(monitor_nome))


def normalizar_nome_pdf(filename: str) -> str:
    """Normalização determinística: garante sempre o sufixo único `(resumo).pdf`."""
    nome_base = re.sub(r"(\.[Pp][Dd][Ff])?\.[Mm][Dd]$", "", filename).strip()
    nome_limpo = re.sub(r"\s*\([Rr]esumo\)$", "", nome_base, flags=re.IGNORECASE).strip()
    return f"{nome_limpo} (resumo).pdf"


def normalizar_indentacao_listas(md_texto: str) -> str:
    """Garante mínimo de 4 espaços de recuo para sublistas, ignorando blocos de código."""
    saida: list[str] = []
    dentro_codigo = False
    for linha in md_texto.split("\n"):
        if _PADRAO_FENCE.match(linha):
            dentro_codigo = not dentro_codigo
            saida.append(linha)
            continue
        if not dentro_codigo:
            m = _PADRAO_SUBITEM.match(linha)
            if m:
                espacos, marcador, sep, resto = m.groups()
                novos_espacos = "    " if len(espacos) < 4 else espacos
                linha = f"{novos_espacos}{marcador}{sep}{resto}"
        saida.append(linha)
    return "\n".join(saida)


def corrigir_listas_soltas(md_texto: str) -> str:
    """Insere linha em branco obrigatória antes de listas grudadas em parágrafos (ignora código)."""
    linhas = md_texto.split("\n")
    saida: list[str] = []
    dentro_de_lista = False
    dentro_codigo = False

    for linha in linhas:
        if _PADRAO_FENCE.match(linha):
            dentro_codigo = not dentro_codigo
            dentro_de_lista = False
            saida.append(linha)
            continue

        if dentro_codigo:
            saida.append(linha)
            continue

        eh_item = bool(_PADRAO_ITEM_LISTA.match(linha))
        linha_vazia = linha.strip() == ""

        if eh_item and not dentro_de_lista and saida and saida[-1].strip() != "":
            saida.append("")

        saida.append(linha)

        if eh_item:
            dentro_de_lista = True
        elif not linha_vazia:
            dentro_de_lista = False

    return "\n".join(saida)


def corrigir_tabelas_soltas(md_texto: str) -> str:
    """Insere linha em branco antes de tabelas Markdown grudadas em parágrafos/títulos."""
    linhas = md_texto.split("\n")
    saida: list[str] = []
    dentro_codigo = False
    n = len(linhas)

    for i, linha in enumerate(linhas):
        if _PADRAO_FENCE.match(linha):
            dentro_codigo = not dentro_codigo
            saida.append(linha)
            continue

        if not dentro_codigo and i + 1 < n and "|" in linha and _PADRAO_SEP_TABELA.match(linhas[i + 1]):
            if saida and saida[-1].strip() != "" and "|" not in saida[-1]:
                saida.append("")

        saida.append(linha)

    return "\n".join(saida)


def _tags_balanceadas(trecho_html: str) -> bool:
    """Garante que um fragmento HTML não possua tags abertas/fechadas de forma cruzada."""
    pilha: list[str] = []
    for fechamento, tag in _PADRAO_TAG_HTML.findall(trecho_html):
        t = tag.lower()
        if t in _VOID_TAGS:
            continue
        if fechamento:
            if not pilha or pilha[-1] != t:
                return False
            pilha.pop()
        else:
            pilha.append(t)
    return len(pilha) == 0


def estilizar_fluxos_html(html_str: str) -> str:
    """Transforma parágrafos curtos de cascata ('A -> B -> C' ou 'A → B → C') em chips seguros."""
    padrao_fluxo = re.compile(
        r"<p>((?:(?!</p>).)*?(?:-&gt;|→|&#8594;)(?:(?!</p>).)*?)</p>",
        re.DOTALL,
    )
    splitter = re.compile(r"(?:-&gt;|→|&#8594;)")

    def substituir(m: re.Match[str]) -> str:
        conteudo = m.group(1)
        if any(tag in conteudo.lower() for tag in ("<code", "<a ", "<img", "<br", "<table")):
            return m.group(0)

        passos = [p.strip() for p in splitter.split(conteudo)]
        if not (2 <= len(passos) <= 10):
            return m.group(0)

        for p in passos:
            texto_limpo = re.sub(r"<[^>]+>", "", p).strip()
            if not texto_limpo or len(texto_limpo) > 95 or not _tags_balanceadas(p):
                return m.group(0)

        miolo = '<span class="seta">→</span>'.join(f'<span class="passo">{p}</span>' for p in passos)
        return f'<div class="fluxo">{miolo}</div>'

    return padrao_fluxo.sub(substituir, html_str)


def estilizar_checklists_html(html_str: str) -> str:
    """Converte itens Markdown '- [ ]' e '- [x]' (listas compactas ou espaçadas) em checkboxes vetoriais CSS."""

    def _sub_li(m: re.Match[str]) -> str:
        marcado = m.group(1).lower() == "x"
        conteudo = m.group(2).strip()
        if "<li" in conteudo.lower() or "<ul" in conteudo.lower():
            return m.group(0)
        cls_box = "checkbox-box checkbox-box-checked" if marcado else "checkbox-box"
        return f'<li class="checklist-item"><span class="{cls_box}"></span>{conteudo}</li>'

    convertido = _PADRAO_LI_CHECKBOX.sub(_sub_li, html_str)
    convertido = _PADRAO_UL_COM_CHECKLIST.sub(
        lambda m: f'<ul class="checklist">{m.group(1)}</ul>',
        convertido,
    )
    return convertido


def converter_markdown_para_html_completo(md_content: str) -> str:
    """Executa o pipeline completo de higienização Markdown e pós-processamento HTML editorial."""
    normalizado = md_content.replace("\r\n", "\n").replace("\r", "\n")
    normalizado = normalizar_indentacao_listas(normalizado)
    normalizado = corrigir_listas_soltas(normalizado)
    normalizado = corrigir_tabelas_soltas(normalizado)

    html_body = markdown.markdown(
        normalizado,
        extensions=["tables", "fenced_code", "sane_lists"],
    )

    html_body = estilizar_fluxos_html(html_body)
    html_body = estilizar_checklists_html(html_body)

    return (
        "<!DOCTYPE html>\n"
        '<html lang="pt-BR">\n'
        "<head>\n"
        '    <meta charset="utf-8">\n'
        "</head>\n"
        "<body>\n"
        f"    {html_body}\n"
        "</body>\n"
        "</html>"
    )


# ==============================================================================
# RENDERIZADOR WEASYPRINT COM ISOLAMENTO DE REDE E FALLBACK DE FONTES LOCAIS
# ==============================================================================


class WeasyPrintRenderer:
    """
    Encapsula `weasyprint.HTML` / `CSS` / `FontConfiguration` com:
      - Cache de CSS compilado por monitor/turma (evita recompilar a cada arquivo)
      - `url_fetcher` restrito exclusivamente a Google Fonts com timeout curto (5s) e
        fallback silencioso para as fontes `Playfair Display` e `Inter` pré-instaladas no Docker
    """

    def __init__(self) -> None:
        from weasyprint import CSS, HTML, default_url_fetcher
        from weasyprint.text.fonts import FontConfiguration

        self._HTML = HTML
        self._CSS = CSS
        self._default_url_fetcher = default_url_fetcher
        self._font_config = FontConfiguration()
        self._css_cache: dict[str, Any] = {}

    def _safe_url_fetcher(self, url: str, timeout: int = 5, ssl_context: Any = None) -> dict[str, Any]:
        parsed = urllib.parse.urlparse(url)
        scheme = (parsed.scheme or "").lower()
        host = (parsed.hostname or "").lower()

        if scheme == "data":
            return self._default_url_fetcher(url, timeout=timeout, ssl_context=ssl_context)

        # Bloqueia file:// locais arbitrários e qualquer host externo fora de Google Fonts
        if scheme not in ("http", "https") or host not in _ALLOWED_EXTERNAL_FONT_HOSTS:
            return {"string": "", "mime_type": "text/plain"}

        try:
            return self._default_url_fetcher(url, timeout=timeout, ssl_context=ssl_context)
        except Exception:
            # Fallback gracioso: as fontes Inter e Playfair Display já estão em /usr/local/share/fonts
            return {"string": "", "mime_type": "text/css"}

    def _get_compiled_css(self, monitor_nome: str) -> Any:
        if monitor_nome not in self._css_cache:
            css_str = build_css_for_monitor(monitor_nome)
            self._css_cache[monitor_nome] = self._CSS(
                string=css_str,
                font_config=self._font_config,
                url_fetcher=self._safe_url_fetcher,
            )
        return self._css_cache[monitor_nome]

    def render_markdown_to_pdf_file(self, md_content: str, output_pdf_path: str, monitor_nome: str) -> int:
        """Renderiza `md_content` em `output_pdf_path` e valida assinatura `%PDF-` e tamanho mínimo."""
        final_html = converter_markdown_para_html_completo(md_content)
        css_obj = self._get_compiled_css(monitor_nome)

        self._HTML(
            string=final_html,
            url_fetcher=self._safe_url_fetcher,
        ).write_pdf(
            output_pdf_path,
            stylesheets=[css_obj],
            font_config=self._font_config,
        )

        size = os.path.getsize(output_pdf_path) if os.path.isfile(output_pdf_path) else 0
        if size < TAMANHO_MINIMO_PDF_BYTES:
            raise DriveIntegrityError(f"PDF gerado suspeito/corrompido ({size} B < {TAMANHO_MINIMO_PDF_BYTES} B).")

        with open(output_pdf_path, "rb") as f:
            magic = f.read(5)
        if magic != b"%PDF-":
            raise DriveIntegrityError("Arquivo gerado nao possui cabecalho valido %PDF-.")

        return size


# ==============================================================================
# CONFIGURAÇÃO BI-TURMA E ORQUESTRAÇÃO NO GOOGLE DRIVE
# ==============================================================================


@dataclass(frozen=True)
class TurmaPdfConfig:
    sigla: str
    monitor: str
    resumos_prontos_id: str
    pdfs_premium_id: str
    resumos_arquivados_id: str


@dataclass
class BatchStats:
    turma: str
    processados: int = 0
    ignorados: int = 0
    falhas: int = 0


def _pick_first_id(mapping: dict[str, Any], keys: Sequence[str]) -> str:
    for k in keys:
        val = str(mapping.get(k) or "").strip()
        if val and not val.startswith("PREENCHER_"):
            register_mask(val)
            return val
    return ""


def parse_turmas_from_folders_json(
    raw_folders_json: str,
    *,
    drive_client: DriveClient | None = None,
    target_turmas: Sequence[str] | None = None,
) -> list[TurmaPdfConfig]:
    """
    Carrega configurações de pastas por turma a partir de `MEDHELP_FOLDERS_JSON`.
    Suporta IDs explícitos ou resolução automática via `transcricoes_base_id`.
    """
    cleaned = (raw_folders_json or "").strip()
    if not cleaned:
        raise ValueError("Variável MEDHELP_FOLDERS_JSON ausente ou vazia.")

    register_json_masks(cleaned)
    try:
        parsed = json.loads(cleaned)
    except ValueError as err:
        raise ValueError("MEDHELP_FOLDERS_JSON não contém um JSON válido.") from err

    if not isinstance(parsed, dict):
        raise ValueError("MEDHELP_FOLDERS_JSON deve ser um objeto JSON mapeando siglas de turma.")

    wanted = [t.strip().upper() for t in (target_turmas or list(DEFAULT_ROUTER.keys())) if t.strip()]
    configs: list[TurmaPdfConfig] = []

    for sigla in wanted:
        entry = parsed.get(sigla)
        if not isinstance(entry, dict):
            continue
        if entry.get("ativo") is False:
            continue

        defaults = DEFAULT_ROUTER.get(sigla, {"monitor": "Medhelp", "sufixo": f" - {sigla}"})
        monitor = str(entry.get("monitor") or defaults["monitor"]).strip()
        sufixo = str(entry.get("sufixo") or defaults["sufixo"])

        resumos_id = _pick_first_id(
            entry,
            ("resumos_prontos_id", "resumos_id", "ID_PASTA_RESUMOS", "ID_PASTA_ENTRADA_RESUMOS"),
        )
        pdfs_id = _pick_first_id(
            entry,
            ("pdfs_premium_id", "pdfs_id", "ID_PASTA_PDFS_PREMIUM"),
        )
        arquivados_id = _pick_first_id(
            entry,
            ("resumos_arquivados_id", "arquivados_id", "arquivados_md_id", "ID_PASTA_ARQUIVADOS_MD"),
        )
        base_id = _pick_first_id(
            entry,
            ("transcricoes_base_id", "base_folder_id"),
        )

        # Fallback: se fornecida a pasta-mãe `Transcrições - {TURMA}`, resolve subpastas faltantes
        if base_id and drive_client is not None:
            if not resumos_id:
                resumos_id = drive_client.ensure_subfolder(base_id, f"Resumos_Prontos{sufixo}") or ""
            if not pdfs_id:
                pdfs_id = drive_client.ensure_subfolder(base_id, f"PDFs_Premium{sufixo}") or ""
            if not arquivados_id:
                arquivados_id = drive_client.ensure_subfolder(base_id, f"Arquivados{sufixo}") or ""

        if resumos_id and pdfs_id and arquivados_id:
            configs.append(
                TurmaPdfConfig(
                    sigla=sigla,
                    monitor=monitor,
                    resumos_prontos_id=resumos_id,
                    pdfs_premium_id=pdfs_id,
                    resumos_arquivados_id=arquivados_id,
                )
            )

    return configs


def resolve_target_turmas(
    cli_turma: str | None = None,
    *,
    env: dict[str, str] | None = None,
) -> list[str]:
    """
    Determina quais turmas devem ser varridas:
      1. Argumento CLI `--turma` (se `UNDB` ou `CEUMA`)
      2. `INPUT_TURMA` do `workflow_dispatch`
      3. `DISPATCH_TURMAS_JSON` do `repository_dispatch` (`client_payload.turmas`)
      4. Padrão: todas (`['UNDB', 'CEUMA']`)
    """
    source = env if env is not None else os.environ
    known = tuple(DEFAULT_ROUTER.keys())

    for candidate in (cli_turma, source.get("INPUT_TURMA")):
        val = (candidate or "").strip().upper()
        if val and val != "TODAS":
            if val not in known:
                raise ValueError(f"Turma '{val}' inválida. Use TODAS ou uma de: {list(known)}")
            return [val]

    dispatch_raw = (source.get("DISPATCH_TURMAS_JSON") or "").strip()
    if dispatch_raw and dispatch_raw.lower() != "null":
        try:
            parsed = json.loads(dispatch_raw)
            if isinstance(parsed, list):
                valid = [str(t).strip().upper() for t in parsed if str(t).strip().upper() in known]
                if valid:
                    # Preserva ordem sem duplicatas
                    return list(dict.fromkeys(valid))
        except ValueError:
            pass

    return list(known)


def processar_turma_drive(
    turma_cfg: TurmaPdfConfig,
    drive_client: DriveClient,
    render_pdf_fn: Callable[[str, str, str], int],
    *,
    dry_run: bool = False,
    force: bool = False,
    logger: logging.Logger | None = None,
) -> BatchStats:
    """
    Processa todos os resumos `.md` pendentes de uma turma no Google Drive:
      1. Lista `.md` únicos em `Resumos_Prontos` e mapeia PDFs existentes em `PDFs_Premium`.
      2. Pula e arquiva `.md` cujo `(resumo).pdf` íntegro (`>= 1024 B`) já exista (salvo `force=True`).
      3. Baixa o `.md`, renderiza em `/tmp/*.pdf`, faz upload atômico verificado e só então
         move o `.md` para `Arquivados`.
    """
    log = logger or logging.getLogger("medhelp.worker")
    stats = BatchStats(turma=turma_cfg.sigla)

    md_candidates = drive_client.list_files(turma_cfg.resumos_prontos_id, name_suffix=".md")

    # Deduplica por nome exato e ignora arquivos ocultos/temporários iniciados por '.' ou '_'
    unique_mds: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    for item in md_candidates:
        name = str(item.get("name") or "").strip()
        if not name or name.startswith(".") or name.startswith("_"):
            continue
        if not name.lower().endswith(".md"):
            continue
        if name in seen_names:
            continue
        seen_names.add(name)
        unique_mds.append(item)

    if not unique_mds:
        log.info("[%s] 0 resumos .md pendentes.", turma_cfg.sigla)
        return stats

    existing_pdfs = drive_client.list_files(turma_cfg.pdfs_premium_id, name_suffix=".pdf")
    existing_pdf_sizes: dict[str, int] = {}
    for pdf_item in existing_pdfs:
        pname = str(pdf_item.get("name") or "").strip()
        psize = int(pdf_item.get("size") or 0)
        if pname:
            existing_pdf_sizes[pname] = max(psize, existing_pdf_sizes.get(pname, 0))

    log.info("[%s] Iniciando lote: %d resumo(s) .md detectado(s).", turma_cfg.sigla, len(unique_mds))

    for md_item in unique_mds:
        t0 = time.monotonic()
        file_id = str(md_item["id"])
        filename = str(md_item["name"])
        register_filename_masks(filename)
        anon_tag = anonymize_item(filename)
        pdf_filename = normalizar_nome_pdf(filename)
        register_filename_masks(pdf_filename)

        ja_integro = existing_pdf_sizes.get(pdf_filename, 0) >= TAMANHO_MINIMO_PDF_BYTES
        if ja_integro and not force:
            stats.ignorados += 1
            if not dry_run:
                try:
                    drive_client.move_file_atomic(
                        file_id,
                        turma_cfg.resumos_arquivados_id,
                        filename=filename,
                        source_folder_id=turma_cfg.resumos_prontos_id,
                    )
                    log.info("[%s] %s ja possuia PDF integro -> .md arquivado.", turma_cfg.sigla, anon_tag)
                except Exception as err:
                    stats.ignorados -= 1
                    stats.falhas += 1
                    log.error(
                        "[%s] Falha ao arquivar %s ja existente: %s",
                        turma_cfg.sigla,
                        anon_tag,
                        sanitize_exception(err),
                    )
            else:
                log.info("[%s][DRY-RUN] %s ja possui PDF integro (seria arquivado).", turma_cfg.sigla, anon_tag)
            continue

        tmp_pdf_path: str | None = None
        try:
            md_text = drive_client.download_file_text(file_id)
            if not md_text.strip():
                raise DriveIntegrityError("Arquivo Markdown vazio (0 caracteres uteis).")

            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
                tmp_pdf_path = tf.name

            pdf_bytes_size = render_pdf_fn(md_text, tmp_pdf_path, turma_cfg.monitor)

            if dry_run:
                elapsed = time.monotonic() - t0
                stats.processados += 1
                log.info(
                    "[%s][DRY-RUN] %s renderizado com sucesso (%d B em %.2fs).",
                    turma_cfg.sigla,
                    anon_tag,
                    pdf_bytes_size,
                    elapsed,
                )
                continue

            drive_client.upload_file_atomic(
                tmp_pdf_path,
                turma_cfg.pdfs_premium_id,
                pdf_filename,
                mime_type="application/pdf",
                min_bytes=TAMANHO_MINIMO_PDF_BYTES,
                replace_existing=True,
            )
            existing_pdf_sizes[pdf_filename] = pdf_bytes_size

            # Só arquiva o .md após confirmação integral (size + MD5) do PDF no Drive (D7)
            drive_client.move_file_atomic(
                file_id,
                turma_cfg.resumos_arquivados_id,
                filename=filename,
                source_folder_id=turma_cfg.resumos_prontos_id,
            )

            elapsed = time.monotonic() - t0
            stats.processados += 1
            log.info(
                "[%s] %s -> PDF gerado e .md arquivado (%d B em %.2fs).",
                turma_cfg.sigla,
                anon_tag,
                pdf_bytes_size,
                elapsed,
            )
        except (DriveError, OSError, Exception) as err:
            stats.falhas += 1
            log.error(
                "[%s] Falha ao processar %s (mantido em Resumos_Prontos): %s",
                turma_cfg.sigla,
                anon_tag,
                sanitize_exception(err),
            )
        finally:
            if tmp_pdf_path and os.path.exists(tmp_pdf_path):
                try:
                    os.remove(tmp_pdf_path)
                except OSError:
                    pass

    log.info(
        "[%s] Resumo da turma: processados=%d | ignorados=%d | falhas=%d",
        turma_cfg.sigla,
        stats.processados,
        stats.ignorados,
        stats.falhas,
    )
    return stats


def _parse_bool_env(value: str | None) -> bool:
    return (value or "").strip().lower() in ("1", "true", "yes", "on")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Medhelp PDF Premium Cloud Worker (WeasyPrint + Google Drive API v3)")
    parser.add_argument(
        "--turma",
        default=None,
        help="Turma alvo: TODAS, UNDB ou CEUMA (padrão: lê INPUT_TURMA / DISPATCH_TURMAS_JSON ou TODAS)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Renderiza e valida os PDFs localmente sem gravar nem arquivar no Google Drive",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Regera PDFs mesmo quando já existe arquivo íntegro em PDFs_Premium",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    logger = configure_safe_logging()
    t_start = time.monotonic()

    args = build_arg_parser().parse_args(list(argv) if argv is not None else None)
    dry_run = bool(args.dry_run or _parse_bool_env(os.environ.get("INPUT_DRY_RUN")))
    force = bool(args.force or _parse_bool_env(os.environ.get("INPUT_FORCE")))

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
                "Nenhuma turma configurada com pastas validas para o filtro solicitado (%s).",
                ",".join(target_turmas),
            )
            return 1

        renderer = WeasyPrintRenderer()
    except Exception as err:
        logger.error("Falha na inicializacao do pdf_worker: %s", sanitize_exception(err))
        return 1

    logger.info(
        "Iniciando pdf_worker | turmas=%s | dry_run=%s | force=%s",
        ",".join(cfg.sigla for cfg in turmas_cfg),
        dry_run,
        force,
    )

    total_proc = 0
    total_ign = 0
    total_fail = 0

    for cfg in turmas_cfg:
        try:
            st = processar_turma_drive(
                cfg,
                drive_client,
                renderer.render_markdown_to_pdf_file,
                dry_run=dry_run,
                force=force,
                logger=logger,
            )
            total_proc += st.processados
            total_ign += st.ignorados
            total_fail += st.falhas
        except Exception as err:
            total_fail += 1
            logger.error("[%s] Erro fatal na varredura da turma: %s", cfg.sigla, sanitize_exception(err))

    elapsed_total = time.monotonic() - t_start
    logger.info(
        "Ciclo pdf_worker finalizado em %.2fs | processados=%d | ignorados=%d | falhas=%d",
        elapsed_total,
        total_proc,
        total_ign,
        total_fail,
    )
    return 1 if total_fail > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
