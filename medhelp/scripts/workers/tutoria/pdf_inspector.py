#!/usr/bin/env python3
"""
tutoria/pdf_inspector.py — Inspeção determinística de PDFs (0 tokens LLM):
  - Extração e higienização de Sumário Digital nativo (`get_toc` / `outline`), filtrando
    bookmarks mortos gerados por fatiadores (`parte 01` / `parte 02`);
  - Mapeamento nativo via `/PageLabels` não-triviais direto do catálogo (`0` páginas carregadas);
  - Auto-calibração ultraleve restrita às páginas iniciais com *Early-Exit* (para na hora ao travar
    3 páginas concordantes — ex.: apenas 3 cabeçalhos/rodapés lidos em uma `parte 02` de 600 págs.!)
    + correção preguiçosa (*lazy jump*) de drift local apenas na página exata do corte;
  - Desambiguação objetiva `Página do Leitor` vs `Página Impressa` e *Snap-to-Heading* (`±3` págs.).
"""

from __future__ import annotations

import os
import re
import statistics
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any, Sequence

from pypdf import PdfReader

from tutoria.schemas import (
    _limpar_para_busca,
    normalizar_nfc,
    parse_book_part_info,
)

try:
    import fitz  # PyMuPDF

    _HAS_FITZ = True
    try:
        fitz.TOOLS.mupdf_display_errors(False)
    except Exception:
        pass
except Exception:  # pragma: no cover
    fitz = None  # type: ignore[assignment]
    _HAS_FITZ = False


_PRELIMINARY_TITLES = {
    "capa",
    "contraca",
    "contracapa",
    "rosto",
    "pagina de rosto",
    "folha de rosto",
    "frontispicio",
    "creditos",
    "ficha catalografica",
    "ficha tecnica",
    "dedicatoria",
    "prefacio",
    "apresentacao",
    "agradecimentos",
    "colaboradores",
    "autores",
    "organizadores",
    "sumario",
    "sumario detalhado",
    "indice",
    "indice remissivo",
    "indice alfabetico",
    "referencias",
    "bibliografia",
}

_GENERIC_SECTION_PLACEHOLDERS = {
    "",
    "documento completo",
    "trecho selecionado",
    "referencia complementar",
    "texto completo",
    "todas as paginas",
}

_BAD_MARGIN_NUMBER_PREFIX_RE = re.compile(
    r"(?:cap(?:[ií]tulo|\.)?|se[cç](?:[aã]o|\.)?|parte|part|vol(?:ume|\.)?|"
    r"fig(?:ura|\.)?|tab(?:ela|\.)?|quadro|box|ed(?:i[cç][aã]o|\.)?|isbn|issn|"
    r"copyright|©|doi|v\.|n\.|p[aá]g(?:ina)?s?\s*\d+\s*(?:a|de|/|-|–))[-_ .:#]*$",
    re.IGNORECASE,
)

_BAD_MARGIN_NUMBER_SUFFIX_RE = re.compile(
    r"^\s*(?:%|mg|mcg|g|kg|ml|l|dl|mmhg|mmol|meq|bpm|rpm|cm|mm|nm|hz|khz|"
    r"ed\.?|ª\s*ed|°\s*ed|º\s*ed|anos?|meses|dias|h|min|s)\b",
    re.IGNORECASE,
)

_CHAPTER_NUM_RE = re.compile(
    r"^(?:cap[ií]tulo|cap\.?|chapter|unidade|parte)\s*(\d{1,3})\b|^(\d{1,3})(?:\s*[:.\-–—]|\s+[A-ZÁÉÍÓÚÂÊÔÃÕÇ])",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class TocItem:
    level: int
    title: str
    title_clean: str
    chapter_num: int | None
    start_page: int
    end_page: int


@dataclass
class PdfPaginationProfile:
    path: str
    filename: str
    total_pages: int
    part_info: tuple[str, int] | None = None
    toc_items: list[TocItem] = field(default_factory=list)
    has_valid_toc: bool = False
    page_labels_to_phys: dict[int, int] = field(default_factory=dict)
    phys_to_page_label: dict[int, int] = field(default_factory=dict)
    has_informative_page_labels: bool = False
    sampled_anchors: list[tuple[int, int]] = field(default_factory=list)  # (phys_1based, printed)
    dominant_offset: int | None = None  # phys - printed
    offset_confidence: float = 0.0
    is_piecewise_offset: bool = False
    printed_min: int | None = None
    printed_max: int | None = None
    is_scanned_no_text: bool = False
    pages_inspected_count: int = 0
    _margin_cache: dict[int, list[int]] = field(default_factory=dict, repr=False)

    def map_printed_to_physical(self, printed_page: int) -> tuple[int | None, str]:
        """
        Converte um número de página impressa em página física (1-indexed) sem varrer o PDF inteiro:
          1. `/PageLabels` nativo informativo (`O(1)`, 0 páginas lidas);
          2. Estimativa pelo offset das páginas iniciais (`dominant_offset`) + verificação preguiçosa
             de 1 página no destino (`est`), corrigindo automaticamente eventual drift no meio de
             scans com páginas faltando (*lazy local jump* em 1–2 leituras de margem).
        Retorna `(pagina_fisica_ou_None, origem_metodo)`.
        """
        if self.has_informative_page_labels and printed_page in self.page_labels_to_phys:
            phys = self.page_labels_to_phys[printed_page]
            if 1 <= phys <= self.total_pages:
                return phys, "page_labels"

        if self.dominant_offset is not None and self.offset_confidence >= 0.45:
            est = printed_page + self.dominant_offset
            # Mesmo se `est` passar levemente da borda por páginas faltando em scan (ex: +4 -> +1 no fim),
            # permite sondar a borda quando estiver a até 15 páginas do limite do PDF.
            if 1 <= est <= self.total_pages or (1 <= (est - 15) <= self.total_pages and est > self.total_pages):
                probe_p = min(self.total_pages, max(1, est))
                refined, drifted = self._verify_or_jump_at_target(probe_p, printed_page)
                if refined is not None and 1 <= refined <= self.total_pages:
                    if drifted:
                        self.is_piecewise_offset = True
                        return refined, "piecewise_rodape"
                    return refined, "auto_offset"
                if 1 <= est <= self.total_pages:
                    return est, "auto_offset"
            return None, "fora_faixa_auto_offset"

        if self.sampled_anchors:
            est = self._interpolate_from_anchors(printed_page)
            if est is not None:
                probe_p = min(self.total_pages, max(1, est))
                refined, _ = self._verify_or_jump_at_target(probe_p, printed_page)
                if refined is not None and 1 <= refined <= self.total_pages:
                    return refined, "piecewise_rodape"
                if 1 <= est <= self.total_pages:
                    return est, "piecewise_interpolado"

        return None, "indisponivel"

    def _verify_or_jump_at_target(
        self,
        probe_phys: int,
        target_printed: int,
        *,
        max_drift: int = 25,
    ) -> tuple[int | None, bool]:
        """
        Verifica apenas a margem da página alvo `probe_phys` (1 leitura!).
        Se o número impresso em `probe_phys` acusar desvio local (ex.: páginas faltando no meio do scan),
        salta direto para `probe_phys + (target_printed - prn_lido)` em 1 leitura extra.
        Retorna `(pagina_fisica_confirmada_ou_None, houve_drift_local)`.
        """
        if not os.path.isfile(self.path) or self.total_pages <= 0:
            return None, False

        nums_here = get_page_margin_numbers(self.path, probe_phys, profile=self)
        if target_printed in nums_here:
            drifted = bool(
                self.dominant_offset is not None
                and probe_phys != (target_printed + self.dominant_offset)
            )
            return probe_phys, drifted

        # Se a página de abertura de capítulo omitiu rodapé, mas não há outro número contraditório, mantém estimativa
        if not nums_here:
            if self.dominant_offset is not None and probe_phys == (target_printed + self.dominant_offset):
                return probe_phys, False
            if probe_phys < self.total_pages:
                nums_next = get_page_margin_numbers(self.path, probe_phys + 1, profile=self)
                if (target_printed + 1) in nums_next:
                    drifted = bool(
                        self.dominant_offset is not None
                        and probe_phys != (target_printed + self.dominant_offset)
                    )
                    return probe_phys, drifted
                nums_here = [n - 1 for n in nums_next]

        # Se leu um número impresso próximo (drift <= max_drift), salta cirurgicamente em O(1)
        for prn_read in nums_here:
            diff = target_printed - prn_read
            if 1 <= abs(diff) <= max_drift:
                jumped = probe_phys + diff
                if 1 <= jumped <= self.total_pages:
                    nums_jumped = get_page_margin_numbers(self.path, jumped, profile=self)
                    if target_printed in nums_jumped:
                        return jumped, True
                    prev_ok = (
                        jumped > 1
                        and (target_printed - 1)
                        in get_page_margin_numbers(self.path, jumped - 1, profile=self)
                    )
                    next_ok = (
                        jumped < self.total_pages
                        and (target_printed + 1)
                        in get_page_margin_numbers(self.path, jumped + 1, profile=self)
                    )
                    if prev_ok or next_ok:
                        return jumped, True

        return None, False

    def _interpolate_from_anchors(self, printed_page: int) -> int | None:
        if not self.sampled_anchors:
            return None
        anchors = sorted(self.sampled_anchors, key=lambda x: (x[1], x[0]))
        for phys, prn in anchors:
            if prn == printed_page:
                return phys
        if printed_page < anchors[0][1]:
            phys0, prn0 = anchors[0]
            return phys0 + (printed_page - prn0)
        if printed_page > anchors[-1][1]:
            phys_n, prn_n = anchors[-1]
            return phys_n + (printed_page - prn_n)
        for i in range(len(anchors) - 1):
            p_a, c_a = anchors[i]
            p_b, c_b = anchors[i + 1]
            if c_a <= printed_page <= c_b:
                if c_b == c_a:
                    return p_a
                frac = (printed_page - c_a) / (c_b - c_a)
                return int(round(p_a + frac * (p_b - p_a)))
        return None

    def _refine_physical_around(
        self,
        est_phys: int,
        target_printed: int,
        *,
        radius: int = 6,
    ) -> int | None:
        if not os.path.isfile(self.path):
            return None
        lo = max(1, est_phys - radius)
        hi = min(self.total_pages, est_phys + radius)
        order = sorted(range(lo, hi + 1), key=lambda p: abs(p - est_phys))
        for p in order:
            nums = get_page_margin_numbers(self.path, p, profile=self)
            if target_printed in nums:
                return p
        # Inferência por vizinho imediato (página de abertura de capítulo às vezes omite rodapé)
        for p in order:
            prev_nums = get_page_margin_numbers(self.path, p - 1, profile=self) if p > 1 else []
            next_nums = (
                get_page_margin_numbers(self.path, p + 1, profile=self)
                if p < self.total_pages
                else []
            )
            if (target_printed - 1) in prev_nums or (target_printed + 1) in next_nums:
                return p
        return None


def _extract_chapter_number(text: str) -> int | None:
    s = " ".join(str(text or "").split()).strip()
    if not s:
        return None
    m = _CHAPTER_NUM_RE.search(s)
    if not m:
        return None
    raw_num = m.group(1) or m.group(2)
    try:
        val = int(raw_num)
        return val if 0 < val <= 300 else None
    except (TypeError, ValueError):
        return None


def _strip_heading_prefix(text: str) -> str:
    s = " ".join(str(text or "").split()).strip()
    s = re.sub(
        r"^(?:cap[ií]tulo|cap\.?|se[cç][aã]o|sec\.?|parte|unidade)\s*\d+[A-Za-z]?\s*[:.\-–—]\s*",
        "",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(r"^\d+(?:\.\d+)*\s*[:.\-–—)]?\s*", "", s)
    return _limpar_para_busca(s)


def _extract_candidate_numbers_from_margin_line(
    line: str,
    *,
    total_pages: int,
) -> list[int]:
    """Extrai candidatos plausíveis a número de página impresso de uma linha de cabeçalho/rodapé."""
    s = " ".join(str(line or "").split()).strip()
    if not s or len(s) > 160:
        return []

    # Caso 1: linha composta puramente pelo número (ex: "482", "- 482 -", "| 482", "p. 482")
    m_pure = re.fullmatch(
        r"[\s|•·\-–—\[\]()]*?(?:p(?:[aá]g(?:ina)?)?\.?\s*)?(\d{1,4})[\s|•·\-–—\[\]()]*",
        s,
        flags=re.IGNORECASE,
    )
    if m_pure:
        val = int(m_pure.group(1))
        if 1 <= val <= 5000:
            return [val]

    # Caso 2: número nas extremidades da linha de cabeçalho/rodapé (ex: "482 CAPÍTULO 17" ou "SISTEMA IMUNE | 482")
    candidates: list[int] = []
    for m in re.finditer(r"\b(\d{1,4})\b", s):
        val = int(m.group(1))
        if not (1 <= val <= 5000):
            continue
        start, end = m.span(1)
        near_left = start <= 14
        near_right = (len(s) - end) <= 14
        if not (near_left or near_right):
            continue
        prefix = s[max(0, start - 22) : start]
        suffix = s[end : min(len(s), end + 16)]
        if _BAD_MARGIN_NUMBER_PREFIX_RE.search(prefix):
            continue
        if _BAD_MARGIN_NUMBER_SUFFIX_RE.search(suffix):
            continue
        # Filtra anos típicos de copyright (1970..2035) em livros menores que 1600 págs
        if 1970 <= val <= 2035 and total_pages < 1600:
            if re.search(r"©|copyright|ed\.|edi[cç][aã]o|ltda|editora|todos os direitos", s, re.IGNORECASE):
                continue
        if val not in candidates:
            candidates.append(val)
    return candidates[:3]


def _extract_margin_lines_fitz(doc: Any, page_idx0: int) -> list[str]:
    """Extrai APENAS as tirinhas de cabeçalho e rodapé (~13% topo/base) via PyMuPDF sem ler o corpo da página."""
    page = doc[page_idx0]
    rect = page.rect
    width = float(rect.width)
    height = float(rect.height)
    if width <= 0 or height <= 0:
        return []

    band_h = max(36.0, height * 0.135)
    top_rect = fitz.Rect(rect.x0, rect.y0, rect.x1, min(rect.y1, rect.y0 + band_h))
    bot_rect = fitz.Rect(rect.x0, max(rect.y0, rect.y1 - band_h), rect.x1, rect.y1)

    lines: list[str] = []
    for clip_r in (top_rect, bot_rect):
        txt = page.get_text("text", clip=clip_r) or ""
        for ln in txt.splitlines():
            clean = " ".join(ln.split()).strip()
            if clean:
                lines.append(clean)
    return lines


def _extract_margin_lines_pypdf(reader: PdfReader, page_idx0: int) -> tuple[list[str], int]:
    """Fallback puro em `pypdf` usando `visitor_text` para isolar faixas superior e inferior."""
    page = reader.pages[page_idx0]
    box = page.cropbox or page.mediabox
    y_min = float(box.bottom)
    y_max = float(box.top)
    height = max(1.0, y_max - y_min)
    band_h = max(36.0, height * 0.135)

    margin_chunks: list[str] = []
    all_chunks: list[str] = []

    def _visitor(text: str, cm: Any, tm: Any, font_dict: Any, font_size: float) -> None:
        if not text:
            return
        all_chunks.append(text)
        try:
            y_pos = float(tm[5])
        except Exception:
            y_pos = y_max
        if y_pos >= (y_max - band_h) or y_pos <= (y_min + band_h):
            margin_chunks.append(text)

    try:
        page.extract_text(visitor_text=_visitor)
    except Exception:
        raw = page.extract_text() or ""
        raw_lines = [" ".join(x.split()).strip() for x in raw.splitlines() if x.strip()]
        alnum = sum(1 for ch in raw if ch.isalnum())
        return (raw_lines[:3] + raw_lines[-3:]), alnum

    full_joined = "".join(all_chunks)
    alnum = sum(1 for ch in full_joined if ch.isalnum())
    lines = [" ".join(ln.split()).strip() for ln in "".join(margin_chunks).splitlines() if ln.strip()]
    return lines, alnum


def get_page_margin_numbers(
    caminho_pdf: str,
    pagina_fisica: int,
    *,
    profile: PdfPaginationProfile | None = None,
) -> list[int]:
    """Retorna os candidatos a número impresso detectados no cabeçalho/rodapé de `pagina_fisica` (1-indexed)."""
    if profile is not None and pagina_fisica in profile._margin_cache:
        return list(profile._margin_cache[pagina_fisica])
    if pagina_fisica < 1 or not os.path.isfile(caminho_pdf):
        return []

    nums: list[int] = []
    try:
        if _HAS_FITZ:
            with fitz.open(caminho_pdf) as doc:
                if pagina_fisica > doc.page_count:
                    return []
                lines = _extract_margin_lines_fitz(doc, pagina_fisica - 1)
                tot = doc.page_count
        else:
            reader = PdfReader(caminho_pdf)
            if pagina_fisica > len(reader.pages):
                return []
            lines, _ = _extract_margin_lines_pypdf(reader, pagina_fisica - 1)
            tot = len(reader.pages)

        for ln in lines:
            for c in _extract_candidate_numbers_from_margin_line(ln, total_pages=tot):
                if c not in nums:
                    nums.append(c)
    except Exception:
        return []

    if profile is not None:
        profile._margin_cache[pagina_fisica] = list(nums)
    return nums


def detect_printed_number_on_page(
    caminho_pdf: str,
    pagina_fisica: int,
    *,
    profile: PdfPaginationProfile | None = None,
    expected_offset: int | None = None,
) -> int | None:
    """Retorna o número de página impresso mais provável em `pagina_fisica` (para auditoria e `PREVIEW.md`)."""
    if profile is not None and profile.has_informative_page_labels:
        lbl = profile.phys_to_page_label.get(pagina_fisica)
        if lbl is not None:
            return lbl
    cands = get_page_margin_numbers(caminho_pdf, pagina_fisica, profile=profile)
    if not cands:
        return None
    eff_off = expected_offset
    if eff_off is None and profile is not None:
        eff_off = profile.dominant_offset
    if eff_off is not None:
        expected_prn = pagina_fisica - eff_off
        best = min(cands, key=lambda c: abs(c - expected_prn))
        if abs(best - expected_prn) <= 15:
            return best
    return cands[0]


def _sanitize_raw_toc(
    raw_toc: Sequence[tuple[int, str, int]],
    total_pages: int,
) -> tuple[list[TocItem], bool]:
    """
    Filtra bookmarks fora do intervalo e remove clusters corrompidos por fatiadores de PDF
    (ex.: dezenas de capítulos de outras partes apontando todos para a página 1 ou `total_pages`).
    """
    if not raw_toc or total_pages <= 0:
        return [], False

    valid_entries: list[tuple[int, str, str, int]] = []
    for lvl_raw, title_raw, pg_raw in raw_toc:
        try:
            lvl = max(1, int(lvl_raw))
            pg = int(pg_raw)
        except (TypeError, ValueError):
            continue
        if not (1 <= pg <= total_pages):
            continue
        title = " ".join(str(title_raw or "").split()).strip()
        if not title:
            continue
        t_clean = _limpar_para_busca(title)
        if not t_clean:
            continue
        valid_entries.append((lvl, title, t_clean, pg))

    if not valid_entries:
        return [], False

    # Detecta cluster morto na página 1 (típico de `parte 02` fatiada mantendo TOC da `parte 01` cravado em p=1)
    non_prelim_p1 = [
        idx
        for idx, (_, _, tc, pg) in enumerate(valid_entries)
        if pg == 1 and tc not in _PRELIMINARY_TITLES
    ]
    non_prelim_gt1 = [
        idx for idx, (_, _, tc, pg) in enumerate(valid_entries) if pg > 1 and tc not in _PRELIMINARY_TITLES
    ]
    if len(non_prelim_p1) >= 4:
        if not non_prelim_gt1:
            return [], False
        # Mantém no máximo o último item em p=1 que precede imediatamente a subida monotônica > 1
        first_gt1 = non_prelim_gt1[0]
        keep_p1_idx: int | None = None
        if first_gt1 > 0 and valid_entries[first_gt1 - 1][3] == 1:
            # Só mantém se p_gt1 for próximo do início (ex.: <= 25), indicando capítulo real começando na pág. 1 da parte
            if valid_entries[first_gt1][3] <= 30:
                keep_p1_idx = first_gt1 - 1
        filtered: list[tuple[int, str, str, int]] = []
        for idx, item in enumerate(valid_entries):
            if item[3] == 1 and item[2] not in _PRELIMINARY_TITLES:
                if idx == keep_p1_idx:
                    filtered.append(item)
                continue
            filtered.append(item)
        valid_entries = filtered

    # Similarmente: cluster morto cravado em `pg == total_pages` (capítulos da Parte 2 presos no fim da Parte 1)
    if total_pages >= 10:
        at_end = [
            idx
            for idx, (_, _, tc, pg) in enumerate(valid_entries)
            if pg == total_pages and tc not in _PRELIMINARY_TITLES
        ]
        if len(at_end) >= 4:
            keep_first_end = at_end[0]
            valid_entries = [
                it
                for idx, it in enumerate(valid_entries)
                if not (it[3] == total_pages and it[2] not in _PRELIMINARY_TITLES and idx != keep_first_end)
            ]

    substantive = [it for it in valid_entries if it[2] not in _PRELIMINARY_TITLES]
    distinct_pages = {it[3] for it in substantive}
    if len(substantive) < 2 or (total_pages > 3 and len(distinct_pages) < 2):
        return [], False

    # Calcula `end_page` respeitando a hierarquia de níveis
    toc_items: list[TocItem] = []
    n = len(valid_entries)
    for i, (lvl, title, t_clean, start_pg) in enumerate(valid_entries):
        end_pg = total_pages
        for j in range(i + 1, n):
            nxt_lvl, _, _, nxt_pg = valid_entries[j]
            if nxt_lvl <= lvl and nxt_pg >= start_pg:
                end_pg = max(start_pg, nxt_pg - 1) if nxt_pg > start_pg else start_pg
                break
        toc_items.append(
            TocItem(
                level=lvl,
                title=title,
                title_clean=t_clean,
                chapter_num=_extract_chapter_number(title),
                start_page=start_pg,
                end_page=end_pg,
            )
        )
    return toc_items, True


def _extract_pypdf_outline_flat(reader: PdfReader) -> list[tuple[int, str, int]]:
    out: list[tuple[int, str, int]] = []

    def _walk(nodes: Sequence[Any], level: int) -> None:
        for node in nodes:
            if isinstance(node, list):
                _walk(node, level + 1)
            else:
                try:
                    title = str(getattr(node, "title", "") or "").strip()
                    pg0 = reader.get_destination_page_number(node)
                    if title and pg0 is not None:
                        out.append((level, title, int(pg0) + 1))
                except Exception:
                    continue

    try:
        outline = reader.outline
        if isinstance(outline, list):
            _walk(outline, 1)
    except Exception:
        return []
    return out


def _select_early_probe_pages(total_pages: int) -> list[int]:
    """
    Seleciona uma sequência curta concentrada nas páginas iniciais do PDF (para *Early-Exit* assim que
    3 páginas travarem o offset), evitando varrer livros grandes inteiros.
    """
    if total_pages <= 0:
        return []
    early_candidates = [1, 2, 3, 4, 6, 9, 13, 18, 24, 31, 39, 48]
    fallback_interior = [
        int(round(total_pages * 0.20)),
        int(round(total_pages * 0.35)),
    ]
    ordered: list[int] = []
    for p in early_candidates + fallback_interior:
        if 1 <= p <= total_pages and p not in ordered:
            ordered.append(p)
    return ordered


def _parse_fitz_catalog_page_labels(
    label_rules: Sequence[dict[str, Any]],
    total_pages: int,
) -> tuple[dict[int, int], dict[int, int], bool]:
    """
    Expande o dicionário `/PageLabels` do catálogo PDF em memória (`O(N)` aritmético puro,
    carregando ZERO objetos de página do PDF).
    """
    if not label_rules or total_pages <= 0:
        return {}, {}, False

    sorted_rules = sorted(
        (r for r in label_rules if isinstance(r, dict)),
        key=lambda r: int(r.get("startpage", 0) or 0),
    )
    if not sorted_rules:
        return {}, {}, False

    labels_to_phys: dict[int, int] = {}
    phys_to_label: dict[int, int] = {}
    non_identity = 0

    for idx, rule in enumerate(sorted_rules):
        start0 = max(0, int(rule.get("startpage", 0) or 0))
        end0 = (
            min(total_pages, int(sorted_rules[idx + 1].get("startpage", total_pages) or total_pages))
            if (idx + 1) < len(sorted_rules)
            else total_pages
        )
        style = str(rule.get("style") or "")
        prefix = str(rule.get("prefix") or "").strip()
        if style != "D" or prefix or start0 >= end0:
            continue
        first_num = int(rule.get("firstpagenum", 1) or 1)
        for p0 in range(start0, end0):
            phys_1 = p0 + 1
            val = first_num + (p0 - start0)
            if val > 0:
                phys_to_label[phys_1] = val
                labels_to_phys.setdefault(val, phys_1)
                if val != phys_1:
                    non_identity += 1

    informative = bool(labels_to_phys and non_identity > 0)
    return (labels_to_phys if informative else {}), (phys_to_label if informative else {}), informative


def _calibrate_from_margin_candidates(
    page_candidates: dict[int, list[int]],
    total_pages: int,
) -> tuple[int | None, float, bool, list[tuple[int, int]]]:
    """
    Descobre `(dominant_offset, confidence, is_piecewise, verified_anchors)` via consenso monotônico:
    apenas pares `(p_i, c_i)` e `(p_j, c_j)` onde `p_i - c_i == p_j - c_j` votam entre si.
    """
    pages_with_cands = sorted(p for p, cs in page_candidates.items() if cs)
    if len(pages_with_cands) < 2:
        if len(pages_with_cands) == 1 and total_pages == 1:
            p0 = pages_with_cands[0]
            c0 = page_candidates[p0][0]
            return p0 - c0, 0.7, False, [(p0, c0)]
        return None, 0.0, False, []

    delta_pages: dict[int, list[tuple[int, int]]] = {}
    for p in pages_with_cands:
        seen_d: set[int] = set()
        for c in page_candidates[p]:
            d = p - c
            if d not in seen_d:
                seen_d.add(d)
                delta_pages.setdefault(d, []).append((p, c))

    min_support = 2 if total_pages <= 8 else 3
    supported_deltas = {d: pairs for d, pairs in delta_pages.items() if len(pairs) >= min_support}
    if not supported_deltas and len(pages_with_cands) >= 2:
        # Fallback para PDFs curtos (ex: 4-12 págs) com pelo menos 2 páginas concordando exatamente
        supported_deltas = {d: pairs for d, pairs in delta_pages.items() if len(pairs) >= 2}

    if not supported_deltas:
        return None, 0.0, False, []

    ranked_deltas = sorted(
        supported_deltas.items(),
        key=lambda kv: (len(kv[1]), -abs(kv[0])),
        reverse=True,
    )
    best_delta, best_pairs = ranked_deltas[0]
    denom = max(2, len(pages_with_cands))
    best_conf = min(1.0, len(best_pairs) / float(denom))

    # Verifica se existe um 2º regime local monotônico distinto (ex: scan com páginas faltando no meio)
    all_supported_points: dict[int, tuple[int, int]] = {}
    for d, pairs in ranked_deltas:
        if len(pairs) < min_support:
            continue
        for p, c in pairs:
            if p not in all_supported_points:
                all_supported_points[p] = (c, d)

    ordered_pts = [(p, cd[0], cd[1]) for p, cd in sorted(all_supported_points.items())]
    # Filtra cadeia estritamente monotônica em `printed` (`c_{k+1} > c_k`)
    chain: list[tuple[int, int, int]] = []
    for p, c, d in ordered_pts:
        if not chain:
            chain.append((p, c, d))
            continue
        prev_p, prev_c, _ = chain[-1]
        if p > prev_p and c > prev_c:
            dp = p - prev_p
            dc = c - prev_c
            # Tolera salto razoável (encarte de até ~20 págs ou até 30% do intervalo)
            if abs(dc - dp) <= max(20, int(0.35 * dp)):
                chain.append((p, c, d))

    chain_deltas = {d for _, _, d in chain}
    is_piecewise = len(chain_deltas) >= 2 and len(chain) >= (2 * min_support)
    anchors = [(p, c) for p, c, _ in chain] if is_piecewise else sorted(best_pairs)
    if is_piecewise:
        best_conf = max(best_conf, min(1.0, len(chain) / float(denom)))

    return best_delta, round(best_conf, 3), is_piecewise, anchors


def build_pdf_pagination_profile(
    caminho_pdf: str,
    cache: dict[str, PdfPaginationProfile] | None = None,
) -> PdfPaginationProfile | None:
    """Inspeciona o PDF localmente (0 tokens LLM) e constrói/retorna `PdfPaginationProfile` cacheado."""
    if not caminho_pdf or not os.path.isfile(caminho_pdf):
        return None
    abs_path = os.path.abspath(caminho_pdf)
    if cache is not None and abs_path in cache:
        return cache[abs_path]

    filename = normalizar_nfc(os.path.basename(abs_path))
    part_info = parse_book_part_info(filename)

    raw_toc: list[tuple[int, str, int]] = []
    labels_to_phys: dict[int, int] = {}
    phys_to_label: dict[int, int] = {}
    informative_labels = False
    page_candidates: dict[int, list[int]] = {}
    pages_with_text = 0
    total_pages = 0

    try:
        if _HAS_FITZ:
            with fitz.open(abs_path) as doc:
                total_pages = int(doc.page_count)
                # 1. Metadados do catálogo (0 páginas carregadas!)
                try:
                    raw_toc = [(int(it[0]), str(it[1]), int(it[2])) for it in (doc.get_toc(simple=True) or [])]
                except Exception:
                    raw_toc = []

                try:
                    raw_label_rules = doc.get_page_labels() or []
                except Exception:
                    raw_label_rules = []
                labels_to_phys, phys_to_label, informative_labels = _parse_fitz_catalog_page_labels(
                    raw_label_rules,
                    total_pages,
                )

                # 2. Sondagem ultraleve APENAS das tirinhas de margem das páginas iniciais com Early-Exit!
                early_lock_target = 2 if total_pages <= 6 else 3
                delta_counter: dict[int, int] = {}
                probe_pages = [] if informative_labels else _select_early_probe_pages(total_pages)

                for p1 in probe_pages:
                    lines = _extract_margin_lines_fitz(doc, p1 - 1)
                    if lines:
                        pages_with_text += 1
                    cands: list[int] = []
                    seen_deltas_page: set[int] = set()
                    for ln in lines:
                        for c in _extract_candidate_numbers_from_margin_line(ln, total_pages=total_pages):
                            if c not in cands:
                                cands.append(c)
                            d = p1 - c
                            if d not in seen_deltas_page:
                                seen_deltas_page.add(d)
                                delta_counter[d] = delta_counter.get(d, 0) + 1
                    page_candidates[p1] = cands

                    # Early-Exit imediato assim que `early_lock_target` páginas iniciais travam o mesmo offset!
                    if any(cnt >= early_lock_target for cnt in delta_counter.values()):
                        break

                # 3. Só checa texto de corpo em até 3 páginas iniciais se TODAS as margens vieram vazias
                if pages_with_text == 0 and not informative_labels and total_pages > 0:
                    check_text_pages = [p for p in (1, 2, min(total_pages, 6)) if 1 <= p <= total_pages]
                    for p1 in dict.fromkeys(check_text_pages):
                        if p1 not in page_candidates:
                            page_candidates[p1] = []
                        body_sample = doc[p1 - 1].get_text("text") or ""
                        if sum(1 for ch in body_sample if ch.isalnum()) >= 20:
                            pages_with_text += 1
                            break
        else:
            reader = PdfReader(abs_path)
            total_pages = len(reader.pages)
            raw_toc = _extract_pypdf_outline_flat(reader)
            try:
                raw_labels = list(reader.page_labels)
            except Exception:
                raw_labels = []
            non_identity_count = 0
            for idx0, lbl_raw in enumerate(raw_labels[:total_pages]):
                lbl = str(lbl_raw or "").strip()
                if lbl.isdigit():
                    val = int(lbl)
                    if val > 0:
                        phys_1 = idx0 + 1
                        phys_to_label[phys_1] = val
                        labels_to_phys.setdefault(val, phys_1)
                        if val != phys_1:
                            non_identity_count += 1
            informative_labels = bool(labels_to_phys and non_identity_count > 0)

            early_lock_target = 2 if total_pages <= 6 else 3
            delta_counter = {}
            probe_pages = [] if informative_labels else _select_early_probe_pages(total_pages)
            for p1 in probe_pages:
                lines, alnum = _extract_margin_lines_pypdf(reader, p1 - 1)
                if alnum >= 20:
                    pages_with_text += 1
                cands = []
                seen_deltas_page = set()
                for ln in lines:
                    for c in _extract_candidate_numbers_from_margin_line(ln, total_pages=total_pages):
                        if c not in cands:
                            cands.append(c)
                        d = p1 - c
                        if d not in seen_deltas_page:
                            seen_deltas_page.add(d)
                            delta_counter[d] = delta_counter.get(d, 0) + 1
                page_candidates[p1] = cands
                if any(cnt >= early_lock_target for cnt in delta_counter.values()):
                    break
    except Exception:
        return None

    toc_items, has_valid_toc = _sanitize_raw_toc(raw_toc, total_pages)
    dom_offset, conf, is_piecewise, anchors = _calibrate_from_margin_candidates(
        page_candidates,
        total_pages,
    )

    # Se não achou cabeçalho/rodapé, mas `/PageLabels` é informativo, deriva offset dominante dele
    if dom_offset is None and informative_labels and phys_to_label:
        deltas = [phys - prn for phys, prn in phys_to_label.items()]
        if deltas:
            mode_d = max(set(deltas), key=deltas.count)
            dom_offset = mode_d
            conf = round(deltas.count(mode_d) / float(len(deltas)), 3)

    printed_min: int | None = None
    printed_max: int | None = None
    if informative_labels and phys_to_label:
        vals = list(phys_to_label.values())
        printed_min, printed_max = min(vals), max(vals)
    elif is_piecewise and anchors:
        first_p, first_c = anchors[0]
        last_p, last_c = anchors[-1]
        printed_min = max(1, first_c - (first_p - 1))
        printed_max = last_c + (total_pages - last_p)
    elif dom_offset is not None and conf >= 0.45:
        printed_min = max(1, 1 - dom_offset)
        printed_max = total_pages - dom_offset

    n_sampled = len(page_candidates)
    is_scanned_no_text = (
        not informative_labels
        and not has_valid_toc
        and (pages_with_text == 0)
        and (total_pages > 0)
    )

    prof = PdfPaginationProfile(
        path=abs_path,
        filename=filename,
        total_pages=total_pages,
        part_info=part_info,
        toc_items=toc_items,
        has_valid_toc=has_valid_toc,
        page_labels_to_phys=labels_to_phys if informative_labels else {},
        phys_to_page_label=phys_to_label if informative_labels else {},
        has_informative_page_labels=informative_labels,
        sampled_anchors=anchors,
        dominant_offset=dom_offset,
        offset_confidence=conf,
        is_piecewise_offset=is_piecewise,
        printed_min=printed_min,
        printed_max=printed_max,
        is_scanned_no_text=is_scanned_no_text,
        pages_inspected_count=n_sampled,
        _margin_cache=dict(page_candidates),
    )
    if cache is not None:
        cache[abs_path] = prof
    return prof


def _text_similarity(a_clean: str, b_clean: str) -> float:
    if not a_clean or not b_clean:
        return 0.0
    if a_clean == b_clean:
        return 1.0
    if len(a_clean) >= 6 and (a_clean in b_clean or b_clean in a_clean):
        shorter = min(len(a_clean), len(b_clean))
        longer = max(len(a_clean), len(b_clean))
        ratio = shorter / float(longer)
        if ratio >= 0.55:
            return 0.88 + 0.10 * ratio
    toks_a = [t for t in a_clean.split() if len(t) > 2]
    toks_b = [t for t in b_clean.split() if len(t) > 2]
    seq_ratio = SequenceMatcher(None, a_clean, b_clean).ratio()
    if not toks_a or not toks_b:
        return seq_ratio
    inter = len(set(toks_a) & set(toks_b))
    recall_a = inter / float(len(set(toks_a)))
    jaccard = inter / float(len(set(toks_a) | set(toks_b)))
    return max(seq_ratio, 0.55 * recall_a + 0.45 * jaccard)


def match_toc_section(
    profile: PdfPaginationProfile,
    capitulo: str,
    secao: str,
) -> tuple[TocItem | None, float, bool]:
    """
    Localiza no Sumário Digital nativo o bookmark correspondente a `(capitulo, secao)`.
    Retorna `(TocItem_ou_None, score_0_a_1, matched_specific_section)`.
    """
    if not profile.has_valid_toc or not profile.toc_items:
        return None, 0.0, False

    cap_num = _extract_chapter_number(capitulo)
    cap_core = _strip_heading_prefix(capitulo)
    sec_raw_clean = _limpar_para_busca(secao)
    sec_core = (
        ""
        if sec_raw_clean in _GENERIC_SECTION_PLACEHOLDERS
        else _strip_heading_prefix(secao)
    )

    # 1. Identifica janela de páginas do Capítulo-Âncora no TOC (quando presente)
    chapter_item: TocItem | None = None
    best_cap_score = 0.0
    for idx, item in enumerate(profile.toc_items):
        s_cap = 0.0
        if cap_num is not None and item.chapter_num == cap_num:
            t_core = _strip_heading_prefix(item.title)
            title_sim = _text_similarity(cap_core, t_core) if cap_core and t_core else 0.75
            s_cap = 0.84 + 0.16 * title_sim
        elif cap_core:
            t_core = _strip_heading_prefix(item.title)
            s_cap = _text_similarity(cap_core, t_core or item.title_clean)
            if cap_num is not None and item.chapter_num is not None and item.chapter_num != cap_num:
                s_cap *= 0.4
        if s_cap > best_cap_score:
            best_cap_score = s_cap
            chapter_item = item

    has_anchor_cap = chapter_item is not None and best_cap_score >= 0.76
    cap_range: tuple[int, int] | None = None
    if has_anchor_cap and chapter_item is not None:
        # Expande até o próximo item do mesmo nível (capítulo irmão)
        cap_end = profile.total_pages
        found_self = False
        for it in profile.toc_items:
            if it is chapter_item:
                found_self = True
                continue
            if found_self and it.level <= chapter_item.level and it.start_page > chapter_item.start_page:
                cap_end = it.start_page - 1
                break
        cap_range = (chapter_item.start_page, max(chapter_item.start_page, cap_end))

    # 2. Se `secao` for específica e distinta do capítulo, busca o bookmark da seção
    if sec_core and sec_core != cap_core:
        best_sec_item: TocItem | None = None
        best_sec_score = 0.0
        for item in profile.toc_items:
            in_cap = (
                cap_range is None
                or (cap_range[0] <= item.start_page <= cap_range[1] + 1)
            )
            if cap_range is not None and not in_cap:
                continue
            t_core = _strip_heading_prefix(item.title) or item.title_clean
            sim = _text_similarity(sec_core, t_core)
            if has_anchor_cap and in_cap:
                sim = min(1.0, sim + 0.05)
            if sim > best_sec_score:
                best_sec_score = sim
                best_sec_item = item

        if best_sec_item is not None and best_sec_score >= 0.80:
            return best_sec_item, round(best_sec_score, 3), True

    # 3. Se a seção for o próprio capítulo monotemático (ou igual ao título do capítulo)
    if has_anchor_cap and chapter_item is not None:
        if not sec_core or _text_similarity(sec_core, cap_core) >= 0.78:
            anchored = TocItem(
                level=chapter_item.level,
                title=chapter_item.title,
                title_clean=chapter_item.title_clean,
                chapter_num=chapter_item.chapter_num,
                start_page=chapter_item.start_page,
                end_page=cap_range[1] if cap_range else chapter_item.end_page,
            )
            return anchored, round(best_cap_score, 3), True
        return chapter_item, round(best_cap_score, 3), False

    return None, 0.0, False


def score_heading_on_page(
    caminho_pdf: str,
    pagina_fisica: int,
    *,
    capitulo: str = "",
    secao: str = "",
) -> float:
    """
    Pontua (`0.0..1.0`) a presença visual/textual do título de `secao` (ou `capitulo`)
    como heading na `pagina_fisica` (1-indexed), priorizando linhas curtas e fontes maiores (`PyMuPDF`).
    """
    if pagina_fisica < 1 or not os.path.isfile(caminho_pdf):
        return 0.0

    sec_clean = _limpar_para_busca(secao)
    sec_core = "" if sec_clean in _GENERIC_SECTION_PLACEHOLDERS else _strip_heading_prefix(secao)
    cap_core = _strip_heading_prefix(capitulo)
    cap_num = _extract_chapter_number(capitulo)

    targets: list[tuple[str, float]] = []
    if sec_core and len(sec_core) >= 4:
        targets.append((sec_core, 1.0))
    if cap_core and len(cap_core) >= 4 and cap_core != sec_core:
        targets.append((cap_core, 0.90 if not sec_core else 0.78))
    if not targets:
        return 0.0

    best_score = 0.0
    try:
        if _HAS_FITZ:
            with fitz.open(caminho_pdf) as doc:
                if pagina_fisica > doc.page_count:
                    return 0.0
                page = doc[pagina_fisica - 1]
                data = page.get_text("dict") or {}
                line_entries: list[tuple[str, float, bool]] = []
                all_sizes: list[float] = []
                for blk in data.get("blocks", []):
                    if blk.get("type") != 0:
                        continue
                    for ln in blk.get("lines", []):
                        spans = ln.get("spans", [])
                        txt = " ".join(str(sp.get("text") or "") for sp in spans)
                        txt = " ".join(txt.split()).strip()
                        if not txt:
                            continue
                        max_sz = max((float(sp.get("size") or 10.0) for sp in spans), default=10.0)
                        is_bold = any(
                            bool(int(sp.get("flags") or 0) & 16)
                            or "bold" in str(sp.get("font") or "").lower()
                            for sp in spans
                        )
                        if len(txt) >= 20:
                            all_sizes.append(max_sz)
                        line_entries.append((txt, max_sz, is_bold))

                body_size = statistics.median(all_sizes) if all_sizes else 10.0
                # Combina também pares de linhas consecutivas (títulos quebrados em 2 linhas)
                combined_entries = list(line_entries)
                for idx in range(len(line_entries) - 1):
                    t1, s1, b1 = line_entries[idx]
                    t2, s2, b2 = line_entries[idx + 1]
                    if len(t1) <= 75 and len(t2) <= 75 and abs(s1 - s2) <= 1.5:
                        combined_entries.append((f"{t1} {t2}", max(s1, s2), b1 or b2))

                for txt, sz, is_bold in combined_entries:
                    if len(txt) > 135:
                        continue
                    ln_core = _strip_heading_prefix(txt) or _limpar_para_busca(txt)
                    if not ln_core:
                        continue
                    is_visual_heading = (
                        sz >= body_size * 1.10
                        or is_bold
                        or (txt.isupper() and len(txt) >= 6)
                    )
                    ends_like_prose = txt.endswith(".") and len(txt) > 55 and not is_visual_heading
                    if ends_like_prose:
                        continue
                    for tgt, weight in targets:
                        sim = _text_similarity(tgt, ln_core)
                        if sim >= 0.80:
                            boost = 0.08 if is_visual_heading else -0.04
                            best_score = max(best_score, min(1.0, (sim + boost) * weight))

                    if cap_num is not None and _extract_chapter_number(txt) == cap_num and is_visual_heading:
                        best_score = max(best_score, 0.72)
        else:
            reader = PdfReader(caminho_pdf)
            if pagina_fisica > len(reader.pages):
                return 0.0
            raw = reader.pages[pagina_fisica - 1].extract_text() or ""
            raw_lines = [" ".join(x.split()).strip() for x in raw.splitlines() if x.strip()]
            entries = list(raw_lines)
            for idx in range(len(raw_lines) - 1):
                if len(raw_lines[idx]) <= 75 and len(raw_lines[idx + 1]) <= 75:
                    entries.append(f"{raw_lines[idx]} {raw_lines[idx + 1]}")
            for txt in entries:
                if len(txt) > 120 or (txt.endswith(".") and len(txt) > 55):
                    continue
                ln_core = _strip_heading_prefix(txt) or _limpar_para_busca(txt)
                for tgt, weight in targets:
                    sim = _text_similarity(tgt, ln_core)
                    if sim >= 0.84:
                        best_score = max(best_score, min(1.0, (sim - 0.03) * weight))
    except Exception:
        return 0.0

    return round(best_score, 3)


def snap_pages_to_section_heading(
    caminho_pdf: str,
    paginas: Sequence[int],
    *,
    total_pages: int,
    capitulo: str = "",
    secao: str = "",
    window: int = 3,
) -> tuple[list[int], int]:
    """
    Verifica se o início do corte (`paginas[0]`) já contém o heading da `secao`/`capitulo`.
    Caso não contenha (`score < 0.58`), procura em `±window` páginas por um heading inequívoco
    (`score >= 0.88` para `secao`) e translada/ajusta o corte sem perder páginas válidas.
    Retorna `(paginas_ajustadas, delta_inicio)`.
    """
    pags = [int(p) for p in paginas if 1 <= int(p) <= total_pages]
    if not pags or not os.path.isfile(caminho_pdf):
        return list(paginas), 0

    sec_clean = _limpar_para_busca(secao)
    if sec_clean in _GENERIC_SECTION_PLACEHOLDERS:
        return pags, 0

    p_ini = pags[0]
    p_fim = pags[-1]
    cur_score = score_heading_on_page(
        caminho_pdf,
        p_ini,
        capitulo="",
        secao=secao,
    )
    if cur_score >= 0.72:
        return pags, 0

    best_delta = 0
    best_score = cur_score
    runner_up = 0.0
    for delta in sorted(range(-window, window + 1), key=lambda d: (abs(d), d)):
        if delta == 0:
            continue
        cand_p = p_ini + delta
        if not (1 <= cand_p <= total_pages):
            continue
        sc = score_heading_on_page(caminho_pdf, cand_p, capitulo="", secao=secao)
        if sc > best_score:
            runner_up = max(runner_up, best_score)
            best_score = sc
            best_delta = delta
        else:
            runner_up = max(runner_up, sc)

    # Só aplica snap automático quando o match na vizinhança for forte e claramente único
    if best_delta == 0 or best_score < 0.88 or (best_score - max(cur_score, runner_up)) < 0.12:
        return pags, 0

    new_ini = max(1, min(total_pages, p_ini + best_delta))
    # Se era um intervalo contínuo desplazado por erro de contagem do NotebookLM, preserva a extensão
    is_contiguous = pags == list(range(p_ini, p_fim + 1))
    if is_contiguous:
        if best_delta < 0:
            # Começou antes: translada o intervalo (ou estende se corte era de 1-2 págs)
            new_fim = max(new_ini, min(total_pages, p_fim + best_delta))
        else:
            new_fim = max(new_ini, min(total_pages, p_fim + best_delta))
        return list(range(new_ini, new_fim + 1)), (new_ini - p_ini)

    shifted = sorted({max(1, min(total_pages, p + best_delta)) for p in pags})
    return shifted, (shifted[0] - p_ini)


def extract_page_edge_preview(
    caminho_pdf: str,
    pagina_fisica: int,
    *,
    from_end: bool = False,
    readers_cache: dict[str, PdfReader] | None = None,
    max_chars: int = 105,
) -> str:
    """
    Extrai as 2 primeiras linhas substantivas (`from_end=False`) ou as 2 últimas linhas
    substantivas (`from_end=True`) de `pagina_fisica` para auditoria rápida em `PREVIEW.md`.
    """
    if pagina_fisica < 1 or not os.path.isfile(caminho_pdf):
        return "[página fora do intervalo do PDF]"

    bruto = ""
    try:
        if _HAS_FITZ:
            with fitz.open(caminho_pdf) as doc:
                idx = int(pagina_fisica) - 1
                if not (0 <= idx < doc.page_count):
                    return "[página fora do intervalo do PDF]"
                bruto = doc[idx].get_text("text") or ""
        else:
            if readers_cache is None:
                readers_cache = {}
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
        ln
        for ln in todas_linhas
        if not re.fullmatch(r"[\d\s./\-–—|•·]+", ln)
        and not re.fullmatch(r"obj\.\s*[0-9+]+\s*·\s*\d+/\d+", ln, flags=re.IGNORECASE)
    ]
    pool = substantivas if substantivas else todas_linhas
    chosen = pool[-2:] if from_end else pool[:2]
    trecho = " ".join(chosen)
    if len(trecho) > max_chars:
        if from_end:
            tail = trecho[-(max_chars - 4) :]
            esp = tail.find(" ")
            if 0 < esp < int(len(tail) * 0.4):
                tail = tail[esp + 1 :]
            trecho = "... " + tail.lstrip(" ,;:-—·")
        else:
            corte_idx = max_chars - 4
            espaco = trecho.rfind(" ", int(corte_idx * 0.65), corte_idx + 1)
            if espaco > 0:
                corte_idx = espaco
            trecho = trecho[:corte_idx].rstrip(" ,;:-—·") + " ..."
    return f'"{trecho}"'
