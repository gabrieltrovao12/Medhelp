#!/usr/bin/env python3
"""
tutoria/pdf_engine.py — Motor editorial A4 Variação C (ReportLab + PyPDF, links `/Link` e rodapé).
"""

from __future__ import annotations

import html
import io
import os
import re
import tempfile
import unicodedata
from typing import Any, Sequence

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

from tutoria.schemas import (
    DEFAULT_ROUTER,
    TAMANHO_MINIMO_PDF_BYTES,
    TutoriaWorkerError,
    formatar_paginas,
    is_valid_youtube_id,
    nome_legivel,
    sanitizar_nome_arquivo,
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
