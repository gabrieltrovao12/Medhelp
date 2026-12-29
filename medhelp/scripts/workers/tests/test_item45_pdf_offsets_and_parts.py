#!/usr/bin/env python3
"""
test_item45_pdf_offsets_and_parts.py — Suíte de validação de laboratório do Item 45:
  - Parser de partes com zero à esquerda (`parte 01`, `parte 02`, `pt 02`, `(Parte 02)`);
  - Resolução nativa via Sumário Digital (`get_toc`) + higienização de bookmarks mortos pós-split;
  - Resolução nativa via `/PageLabels` (prefácio romano + reinício arábico e `parte 02` rotulada);
  - Auto-calibração por cabeçalho/rodapé sem `offsets.json` + blindagem anti-falso-positivo na `parte 02`;
  - Offset variável (*piecewise*) em livros escaneados com páginas faltando no meio;
  - Desambiguação `Sumario_Digital.md` (físico) vs `offsets.json` + *Snap-to-Heading* (`±3` págs.);
  - E2E Cloud (`run_tutoria_session` sem `offsets.json`) com *Lazy Book Cache* baixando `parte 02` sob demanda
    e auditoria completa (1ª página, última página e número impresso lido) no `PREVIEW.md`;
  - Fallback seguro para PDFs 100% imagem escaneada sem camada de texto/OCR.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import fitz  # PyMuPDF

WORKERS_DIR = Path(__file__).resolve().parents[1]
if str(WORKERS_DIR) not in sys.path:
    sys.path.insert(0, str(WORKERS_DIR))

import tutoria_worker as tw  # noqa: E402
from common import drive_client as dc_mod  # noqa: E402
from tests.test_fase3_tutoria_worker import (  # noqa: E402
    FakeDriveServicePhase3,
    FakeGeminiClientPhase3,
    _FakeMediaIoBaseDownload,
)


def _build_fitz_book_pdf(
    total_pages: int,
    *,
    book_title: str,
    printed_for_phys: dict[int, int] | None = None,
    headings_for_phys: dict[int, tuple[str, float]] | None = None,
    body_for_phys: dict[int, str] | None = None,
    toc: list[list] | None = None,
    page_labels: list[dict] | None = None,
    margin_position: str = "bottom",
) -> bytes:
    """Cria um PDF multipágina realista em memória usando PyMuPDF (`fitz`)."""
    doc = fitz.open()
    for phys in range(1, total_pages + 1):
        page = doc.new_page(width=595, height=842)
        prn = printed_for_phys.get(phys) if printed_for_phys else None
        if prn is not None:
            y_margin = 812 if margin_position == "bottom" else 36
            margin_txt = f"{book_title.upper()}   |   {prn}" if phys % 2 == 0 else f"{prn}   |   CAPÍTULO MÉDICO"
            page.insert_text((48, y_margin), margin_txt, fontsize=9, fontname="helv")

        if headings_for_phys and phys in headings_for_phys:
            h_txt, h_size = headings_for_phys[phys]
            page.insert_text((48, 110), h_txt, fontsize=h_size, fontname="hebo")

        default_body = (
            f"Inicio do texto clinico da folha fisica {phys} ({book_title}).\n"
            f"Discussao fisiopatologica intermediaria com parametros laboratoriais de referencia.\n"
            f"Fechamento conclusivo exclusivo da folha fisica {phys} do tratado."
        )
        body_txt = (body_for_phys or {}).get(phys, default_body)
        page.insert_textbox(
            fitz.Rect(48, 145, 545, 760),
            body_txt,
            fontsize=10.5,
            fontname="helv",
        )

    if toc:
        doc.set_toc(toc)
    if page_labels:
        doc.set_page_labels(page_labels)

    raw = doc.tobytes()
    doc.close()
    return raw


def _build_image_only_scanned_pdf(total_pages: int = 6) -> bytes:
    """Gera um PDF 100% rasterizado (imagem pura, zero caracteres de texto/OCR)."""
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 120, 160), False)
    pix.clear_with(240)
    png_bytes = pix.tobytes("png")

    doc = fitz.open()
    for _ in range(total_pages):
        page = doc.new_page(width=595, height=842)
        page.insert_image(fitz.Rect(40, 40, 555, 800), stream=png_bytes)
    raw = doc.tobytes()
    doc.close()
    return raw


class Item45PdfOffsetsAndPartsTests(unittest.TestCase):
    def test_part_name_parsing_zero_padded_and_variants(self) -> None:
        self.assertEqual(tw.parse_book_part_info("Guyton e Hall - Parte 01.pdf"), ("guyton e hall", 1))
        self.assertEqual(tw.parse_book_part_info("Guyton e Hall - Parte 02.pdf"), ("guyton e hall", 2))
        self.assertEqual(tw.parse_book_part_info("Harrison 21ed (Parte 01).pdf"), ("harrison 21ed", 1))
        self.assertEqual(tw.parse_book_part_info("Harrison 21ed (Parte 2).pdf"), ("harrison 21ed", 2))
        self.assertEqual(tw.parse_book_part_info("Bogliolo_pt01.pdf"), ("bogliolo", 1))
        self.assertEqual(tw.parse_book_part_info("Bogliolo_pt_03.pdf"), ("bogliolo", 3))
        self.assertEqual(tw.parse_book_part_info("Tratado Vol. 10.pdf"), ("tratado", 10))
        self.assertIsNone(tw.parse_book_part_info("Imunologia Abbas 9ed.pdf"))

        # Bug antigo corrigido: "parte 01" NUNCA deve ser classificado como volume posterior (>= 2)
        self.assertFalse(tw.is_later_book_part("Guyton e Hall - Parte 01.pdf"))
        self.assertFalse(tw.is_later_book_part("Harrison (Vol. 01).pdf"))
        self.assertFalse(tw.is_later_book_part("Imunologia Abbas 9ed.pdf"))
        self.assertTrue(tw.is_later_book_part("Guyton e Hall - Parte 02.pdf"))
        self.assertTrue(tw.is_later_book_part("Bogliolo_pt02.pdf"))
        self.assertTrue(tw.is_later_book_part("Tratado Vol. 10.pdf"))

    def test_native_digital_toc_ignores_wrong_offset_and_handles_corrupted_split_bookmarks(self) -> None:
        # Simula uma Parte 02 cujo fatiador deixou 6 capítulos mortos da Parte 01 presos na página 1,
        # seguidos pelos capítulos reais desta parte nas páginas 8..38.
        corrupted_split_toc = [
            [1, "Capítulo 1: Introdução Geral", 1],
            [1, "Capítulo 2: Imunidade Inata", 1],
            [1, "Capítulo 3: Captura de Antígenos", 1],
            [1, "Capítulo 4: Reconhecimento por Células T", 1],
            [1, "Capítulo 5: Anticorpos", 1],
            [1, "Capítulo 6: Citocinas", 1],
            [1, "Capítulo 14: Imunidade Especializada nas Barreiras Epiteliais", 10],
            [2, "Princípios Gerais da Imunidade de Barreira", 10],
            [2, "Imunidade no Sistema Gastrintestinal", 16],
            [2, "Imunidade Cutânea e Respiratória", 24],
            [1, "Capítulo 15: Tolerância Imunológica e Autoimunidade", 31],
        ]
        printed_map = {phys: 322 + phys for phys in range(1, 41)}  # p. física 16 = impressa 338
        headings = {
            16: ("Imunidade no Sistema Gastrintestinal", 15.0),
            24: ("Imunidade Cutânea e Respiratória", 15.0),
        }
        pdf_bytes = _build_fitz_book_pdf(
            40,
            book_title="Abbas Imunologia",
            printed_for_phys=printed_map,
            headings_for_phys=headings,
            toc=corrupted_split_toc,
        )

        with tempfile.TemporaryDirectory() as td:
            pdf_path = Path(td, "Abbas - Parte 02.pdf")
            pdf_path.write_bytes(pdf_bytes)

            prof = tw.build_pdf_pagination_profile(str(pdf_path))
            self.assertIsNotNone(prof)
            assert prof is not None
            self.assertTrue(prof.has_valid_toc)
            # Os capítulos mortos colapsados na pág. 1 foram descartados!
            titles_kept = [it.title for it in prof.toc_items]
            self.assertNotIn("Capítulo 1: Introdução Geral", titles_kept)
            self.assertIn("Imunidade no Sistema Gastrintestinal", titles_kept)

            # Caso 1: Roteiro cita páginas impressas (338..345) SEM offsets.json -> ancora no TOC (16..23)
            cfg_printed = [
                {
                    "objetivo": "01",
                    "titulo": "Imunidade Mucosa",
                    "pergunta_completa": "Como atua a imunidade mucosa?",
                    "cortes": [
                        {
                            "arquivo": "Abbas - Parte 02.pdf",
                            "capitulo": "Capítulo 14: Imunidade Especializada nas Barreiras Epiteliais",
                            "secao": "Imunidade no Sistema Gastrintestinal",
                            "paginas": list(range(338, 346)),
                            "pagina_do_leitor": False,
                            "documento_completo": False,
                        }
                    ],
                }
            ]
            out_printed = tw.aplicar_offsets_deterministicos(cfg_printed, td, {})
            self.assertEqual(out_printed[0]["cortes"][0]["paginas"], list(range(16, 24)))

            # Caso 2: Roteiro veio de Sumario_Digital.md pós-split (já citou páginas físicas 16..23),
            # mas `offsets.json` tinha um offset legado errado (+10) que deslocaria para 26..33!
            cfg_sumario_digital = [
                {
                    "objetivo": "02",
                    "titulo": "Conflito Sumário Digital vs offsets.json",
                    "pergunta_completa": "P2",
                    "cortes": [
                        {
                            "arquivo": "Abbas - Parte 02.pdf",
                            "capitulo": "Capítulo 14: Imunidade Especializada nas Barreiras Epiteliais",
                            "secao": "Imunidade no Sistema Gastrintestinal",
                            "paginas": list(range(16, 24)),
                            "pagina_do_leitor": False,
                            "documento_completo": False,
                        }
                    ],
                }
            ]
            stale_offsets = {"Abbas - Parte 02.pdf": {"offset": 10, "total_paginas": 40}}
            out_sd = tw.aplicar_offsets_deterministicos(cfg_sumario_digital, td, stale_offsets)
            self.assertEqual(out_sd[0]["cortes"][0]["paginas"], list(range(16, 24)))

    def test_native_page_labels_roman_frontmatter_and_split_part2(self) -> None:
        # PDF sem número impresso no texto da página, mas com `/PageLabels` nativo (6 págs romanas + 1..20 arábicas)
        labels_vol1 = [
            {"startpage": 0, "prefix": "", "style": "r", "firstpagenum": 1},
            {"startpage": 6, "prefix": "", "style": "D", "firstpagenum": 1},
        ]
        pdf_vol1 = _build_fitz_book_pdf(26, book_title="Farmacologia Katzung", page_labels=labels_vol1)

        # Parte 02 começando com PageLabel "451" na página física 1
        labels_p2 = [{"startpage": 0, "prefix": "", "style": "D", "firstpagenum": 451}]
        pdf_p2 = _build_fitz_book_pdf(20, book_title="Katzung Parte 2", page_labels=labels_p2)

        with tempfile.TemporaryDirectory() as td:
            Path(td, "Katzung_Unico.pdf").write_bytes(pdf_vol1)
            Path(td, "Katzung - Parte 02.pdf").write_bytes(pdf_p2)

            cfg = [
                {
                    "objetivo": "01",
                    "titulo": "PageLabels",
                    "pergunta_completa": "P1",
                    "cortes": [
                        {
                            "arquivo": "Katzung_Unico.pdf",
                            "capitulo": "Capítulo 1",
                            "secao": "Farmacocinética",
                            "paginas": [5, 6, 7],  # físico esperado: 11, 12, 13 (+6)
                            "pagina_do_leitor": False,
                            "documento_completo": False,
                        },
                        {
                            "arquivo": "Katzung - Parte 02.pdf",
                            "capitulo": "Capítulo 28",
                            "secao": "Opioides",
                            "paginas": [455, 456],  # físico esperado: 5, 6 (-450)
                            "pagina_do_leitor": False,
                            "documento_completo": False,
                        },
                    ],
                }
            ]
            calibrated = tw.aplicar_offsets_deterministicos(cfg, td, {})
            self.assertEqual(calibrated[0]["cortes"][0]["paginas"], [11, 12, 13])
            self.assertEqual(calibrated[0]["cortes"][1]["paginas"], [5, 6])

    def test_auto_calibration_split_parte01_parte02_without_offsets_json_and_anti_false_positive(self) -> None:
        # Parte 01: 30 págs físicas (6 págs de prefácio sem número + págs impressas 1..24 -> offset +6)
        p1_printed = {phys: phys - 6 for phys in range(7, 31)}
        # Parte 02: 40 págs físicas (págs impressas 25..64 -> offset -24)
        p2_printed = {phys: phys + 24 for phys in range(1, 41)}

        with tempfile.TemporaryDirectory() as td:
            p1_file = Path(td, "Fisiologia - Parte 01.pdf")
            p2_file = Path(td, "Fisiologia - Parte 02.pdf")
            p1_file.write_bytes(
                _build_fitz_book_pdf(30, book_title="Guyton P1", printed_for_phys=p1_printed)
            )
            p2_file.write_bytes(
                _build_fitz_book_pdf(40, book_title="Guyton P2", printed_for_phys=p2_printed)
            )

            # Verifica Early-Exit: Parte 02 trava o offset lendo APENAS as 3 primeiras páginas!
            prof_p2 = tw.build_pdf_pagination_profile(str(p2_file))
            assert prof_p2 is not None
            self.assertEqual(prof_p2.pages_inspected_count, 3)
            self.assertEqual(prof_p2.dominant_offset, -24)

            prof_p1 = tw.build_pdf_pagination_profile(str(p1_file))
            assert prof_p1 is not None
            self.assertLessEqual(prof_p1.pages_inspected_count, 8)
            self.assertEqual(prof_p1.dominant_offset, 6)

            cfg = [
                {
                    "objetivo": "01",
                    "titulo": "Cortes em Livro Fatiado sem offsets.json",
                    "pergunta_completa": "Pergunta",
                    "cortes": [
                        {
                            # Armadilha clássica: 28..32 <= 40 págs físicas da Parte 02!
                            # Sem auto-offset cortaria físico 28..32 (impresso 52..56). Com auto-offset (-24) -> físico 4..8!
                            "arquivo": "Fisiologia - Parte 02.pdf",
                            "capitulo": "Capítulo 10",
                            "secao": "Contração Muscular",
                            "paginas": [28, 29, 30, 31, 32],
                            "pagina_do_leitor": False,
                            "documento_completo": False,
                        },
                        {
                            # Citou Parte 01 com pp. 26..28 (26..28 <= 30 físicas da Parte 01, mas Parte 01 só vai até impresso 24!)
                            # Deve re-rotear automaticamente para Parte 02 físico 2..4!
                            "arquivo": "Fisiologia - Parte 01.pdf",
                            "capitulo": "Capítulo 9",
                            "secao": "Potencial de Ação",
                            "paginas": [26, 27, 28],
                            "pagina_do_leitor": False,
                            "documento_completo": False,
                        },
                    ],
                }
            ]

            diags: list[str] = []
            cal1 = tw.aplicar_offsets_deterministicos(cfg, td, {}, diagnostics=diags)
            cons1 = tw.consolidar_cortes_contiguos(cal1, diagnostics=diags)
            # Idempotência estrita em 2ª passada
            cons2 = tw.consolidar_cortes_contiguos(tw.aplicar_offsets_deterministicos(cons1, td, {}))
            self.assertEqual(cons1, cons2)

            self.assertEqual(cons2[0]["cortes"][0]["arquivo"], "Fisiologia - Parte 02.pdf")
            self.assertEqual(cons2[0]["cortes"][0]["paginas"], [4, 5, 6, 7, 8])
            self.assertEqual(cons2[0]["cortes"][1]["arquivo"], "Fisiologia - Parte 02.pdf")
            # Página física 4 (impressa 28) foi desduplicada porque já saiu no 1º corte!
            self.assertEqual(cons2[0]["cortes"][1]["paginas"], [2, 3])
            self.assertEqual(tw.validar_config(cons2, td), [])

    def test_piecewise_variable_offset_in_scanned_ocr_book_with_missing_pages(self) -> None:
        # Físicas 5..28 -> impressas 1..24 (offset +4)
        # Scanner pulou 3 folhas impressas (25, 26, 27 faltando): físicas 29..60 -> impressas 28..59 (offset +1)
        printed_map: dict[int, int] = {}
        for phys in range(5, 29):
            printed_map[phys] = phys - 4
        for phys in range(29, 61):
            printed_map[phys] = phys - 1

        with tempfile.TemporaryDirectory() as td:
            pdf_p = Path(td, "Bogliolo_Scan_OCR.pdf")
            pdf_p.write_bytes(
                _build_fitz_book_pdf(
                    60,
                    book_title="Bogliolo Patologia",
                    printed_for_phys=printed_map,
                    margin_position="top",
                )
            )
            prof = tw.build_pdf_pagination_profile(str(pdf_p))
            assert prof is not None
            # Na sondagem inicial, lê só as primeiras páginas (Early-Exit <= 8 págs) sem varrer o livro de 60 págs!
            self.assertLessEqual(prof.pages_inspected_count, 8)
            self.assertEqual(prof.dominant_offset, 4)

            cfg = [
                {
                    "objetivo": "01",
                    "titulo": "Offset Variável",
                    "pergunta_completa": "P1",
                    "cortes": [
                        {
                            "arquivo": "Bogliolo_Scan_OCR.pdf",
                            "capitulo": "Capítulo 3",
                            "secao": "Inflamação Aguda",
                            "paginas": [10, 11, 12],  # 1ª metade (offset +4) -> físico 14, 15, 16
                            "pagina_do_leitor": False,
                            "documento_completo": False,
                        },
                        {
                            "arquivo": "Bogliolo_Scan_OCR.pdf",
                            "capitulo": "Capítulo 12",
                            "secao": "Neoplasias",
                            "paginas": [42, 43, 44],  # 2ª metade pós-falha de scan (offset +1) -> físico 43, 44, 45 via lazy jump!
                            "pagina_do_leitor": False,
                            "documento_completo": False,
                        },
                    ],
                }
            ]
            cal = tw.aplicar_offsets_deterministicos(cfg, td, {})
            self.assertEqual(cal[0]["cortes"][0]["paginas"], [14, 15, 16])
            self.assertEqual(cal[0]["cortes"][1]["paginas"], [43, 44, 45])

    def test_snap_to_heading_corrects_notebooklm_off_by_two_pages(self) -> None:
        # Offset constante +4 (física 5 = impressa 1).
        # O heading visual real "Árvore Brônquica e Barreira Mucociliar" está na pág. física 14 (impressa 10),
        # enquanto a pág. física 13 só menciona o termo num parágrafo longo de prosa,
        # e o NotebookLM errou citando pp. 12–14 impressas (físicas 16–18, 2 págs atrasado).
        printed_map = {phys: phys - 4 for phys in range(5, 26)}
        headings = {14: ("Árvore Brônquica e Barreira Mucociliar", 16.0)}
        bodies = {
            13: (
                "Neste capitulo introdutorio revisaremos os aspectos gerais do pulmao, "
                "incluindo como a arvore bronquica e barreira mucociliar interagem com macrofagos alveolares "
                "ao longo das vias aereas inferiores durante infeccoes."
            )
        }
        with tempfile.TemporaryDirectory() as td:
            Path(td, "Junqueira_Histologia.pdf").write_bytes(
                _build_fitz_book_pdf(
                    25,
                    book_title="Junqueira",
                    printed_for_phys=printed_map,
                    headings_for_phys=headings,
                    body_for_phys=bodies,
                )
            )
            cfg = [
                {
                    "objetivo": "01",
                    "titulo": "Histologia Respiratória",
                    "pergunta_completa": "P1",
                    "cortes": [
                        {
                            "arquivo": "Junqueira_Histologia.pdf",
                            "capitulo": "Capítulo 17: Sistema Respiratório",
                            "secao": "Árvore Brônquica e Barreira Mucociliar",
                            "paginas": [12, 13, 14],  # +4 daria [16, 17, 18], Snap-to-Heading puxa -2 -> [14, 15, 16]
                            "pagina_do_leitor": False,
                            "documento_completo": False,
                        }
                    ],
                }
            ]
            diags: list[str] = []
            cal = tw.aplicar_offsets_deterministicos(cfg, td, {}, diagnostics=diags)
            self.assertEqual(cal[0]["cortes"][0]["paginas"], [14, 15, 16])
            self.assertTrue(any("Snap-to-Heading" in d for d in diags))

    def test_cloud_e2e_lazy_sibling_download_without_offsets_json_and_rich_preview(self) -> None:
        svc = FakeDriveServicePhase3()
        root_id = svc.add_item(name="DriveRoot", parent_id="", mime_type=dc_mod.FOLDER_MIME_TYPE)
        lib_id = svc.add_item(name="Livros", parent_id=root_id, mime_type=dc_mod.FOLDER_MIME_TYPE)
        sess_id = svc.add_item(name="Sessao_PBL", parent_id=root_id, mime_type=dc_mod.FOLDER_MIME_TYPE)
        saida_id = svc.add_item(name="Saida_Tutoria", parent_id=root_id, mime_type=dc_mod.FOLDER_MIME_TYPE)

        # Parte 01: 20 págs físicas (6 prefácio + impressas 1..14, auto_offset +6)
        p1_bytes = _build_fitz_book_pdf(
            20,
            book_title="Guyton Parte 1",
            printed_for_phys={phys: phys - 6 for phys in range(7, 21)},
        )
        # Parte 02: 20 págs físicas (impressas 15..34, auto_offset -14)
        p2_bytes = _build_fitz_book_pdf(
            20,
            book_title="Guyton Parte 2",
            printed_for_phys={phys: phys + 14 for phys in range(1, 21)},
            headings_for_phys={3: ("Filtração Glomerular Renal", 15.0)},
        )
        svc.add_item(name="Guyton - Parte 01.pdf", parent_id=lib_id, content=p1_bytes)
        svc.add_item(name="Guyton - Parte 02.pdf", parent_id=lib_id, content=p2_bytes)
        svc.add_item(
            name="Harrison_Nao_Citado.pdf",
            parent_id=lib_id,
            content=_build_fitz_book_pdf(10, book_title="Harrison"),
        )
        # ZERO offsets.json no Drive!
        svc.add_item(
            name="roteiro.md",
            parent_id=sess_id,
            mime_type="text/markdown",
            content=(
                "🎯 OBJETIVO 01: Fisiologia da filtração glomerular\n"
                "📚 Guyton - Parte 01.pdf | Capítulo 27: Filtração Glomerular\n"
                "📂 Filtração Glomerular Renal | 📄 pp. 17–19\n"
            ).encode("utf-8"),
        )

        fake_gem_raw = FakeGeminiClientPhase3(
            conversion_payload=[
                tw.ObjetivoJSON(
                    objetivo="01",
                    titulo="Fisiologia da Filtração Glomerular",
                    pergunta_completa="Como ocorre a filtração glomerular?",
                    subtopicos=["Barreira Glomerular", "Pressão Hidrostática", "Autoregulação"],
                    cortes=[
                        tw.CorteJSON(
                            # Citou Parte 01 com pp. 17..19 (<= 20 físicas da Parte 01, mas fora de 1..14 impressas!)
                            arquivo="Guyton - Parte 01.pdf",
                            capitulo="Capítulo 27: Filtração Glomerular",
                            secao="Filtração Glomerular Renal",
                            intervalos=[tw.IntervaloPaginas(inicio=17, fim=19)],
                            pagina_do_leitor=False,
                            documento_completo=False,
                        )
                    ],
                )
            ]
        )
        folders_json = json.dumps(
            {
                "UNDB": {
                    "monitor": "João Gabriel R. Trovão",
                    "tutoria_base_id": root_id,
                    "tutoria_livros_id": lib_id,
                    "tutoria_saida_id": saida_id,
                }
            }
        )
        drive_client = dc_mod.DriveClient(svc, base_delay=0.0, sleep_fn=lambda _: None)
        gem_client = tw.TutoriaGeminiClient(
            "AIzaFakeItem45Key0000000000000",
            genai_client=fake_gem_raw,
            base_delay=0.0,
            sleep_fn=lambda _: None,
        )

        with mock.patch.object(dc_mod, "MediaIoBaseDownload", _FakeMediaIoBaseDownload):
            res_prev = tw.run_tutoria_session(
                tw.SessionParameters(
                    turma="UNDB",
                    modo="preview",
                    pasta_sessao=sess_id,
                    curar_videos=False,
                ),
                drive_client=drive_client,
                raw_folders_json=folders_json,
                gemini_client=gem_client,
                sleep_fn=lambda _: None,
            )
            # No preview: baixou Parte 01 (1x) e puxou Parte 02 sob demanda (1x), sem encostar em Harrison!
            self.assertEqual(svc.download_counts.get("Guyton - Parte 01.pdf"), 1)
            self.assertEqual(svc.download_counts.get("Guyton - Parte 02.pdf"), 1)
            self.assertEqual(svc.download_counts.get("Harrison_Nao_Citado.pdf", 0), 0)

            res_gerar = tw.run_tutoria_session(
                tw.SessionParameters(
                    turma="UNDB",
                    modo="gerar",
                    pasta_sessao=sess_id,
                    curar_videos=False,
                ),
                drive_client=drive_client,
                raw_folders_json=folders_json,
                gemini_client=gem_client,
                sleep_fn=lambda _: None,
            )
        self.assertEqual(res_prev.erros_validacao, 0)
        self.assertEqual(res_gerar.pdfs_gerados, ["Objetivo 01.pdf"])
        # No gerar: como config.json já foi salvo re-roteado para Parte 02, Parte 01 nem foi baixada de novo!
        self.assertEqual(svc.download_counts.get("Guyton - Parte 01.pdf"), 1)
        self.assertEqual(svc.download_counts.get("Guyton - Parte 02.pdf"), 2)
        self.assertEqual(svc.download_counts.get("Harrison_Nao_Citado.pdf", 0), 0)
        # PREVIEW.md documenta o re-roteamento, auto-offset, impresso lido e início + fim do corte!
        self.assertIn("Guyton - Parte 02.pdf", res_prev.preview_markdown)
        self.assertIn("auto-offset -14", res_prev.preview_markdown)
        self.assertIn("impresso lido: `p. 17–19`", res_prev.preview_markdown)
        self.assertIn("1ª pág. inicia com:", res_prev.preview_markdown)
        self.assertIn("Última pág. fecha com:", res_prev.preview_markdown)
        self.assertIn("folha fisica 5", res_prev.preview_markdown)

    def test_scanned_image_only_pdf_graceful_fallback_and_warning(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            scan_path = Path(td, "Apostila_Escaneada_Sem_OCR.pdf")
            scan_path.write_bytes(_build_image_only_scanned_pdf(6))

            prof = tw.build_pdf_pagination_profile(str(scan_path))
            assert prof is not None
            self.assertTrue(prof.is_scanned_no_text)

            cfg = [
                {
                    "objetivo": "01",
                    "titulo": "Scan sem OCR",
                    "pergunta_completa": "P1",
                    "cortes": [
                        {
                            "arquivo": "Apostila_Escaneada_Sem_OCR.pdf",
                            "capitulo": "Cap 1",
                            "secao": "Introdução",
                            "paginas": [10, 11],
                            "pagina_do_leitor": False,
                            "documento_completo": False,
                        }
                    ],
                }
            ]
            # Sem offsets.json -> alerta claro de PDF escaneado sem OCR
            diags_no_off: list[str] = []
            tw.aplicar_offsets_deterministicos(cfg, td, {}, diagnostics=diags_no_off)
            self.assertTrue(any("escaneado sem texto/OCR" in d for d in diags_no_off))

            # Com offsets.json manual (-8) -> honra override soberano (físico 2..3)
            cal_manual = tw.aplicar_offsets_deterministicos(
                cfg,
                td,
                {"Apostila_Escaneada_Sem_OCR.pdf": {"offset": -8, "total_paginas": 6}},
            )
            self.assertEqual(cal_manual[0]["cortes"][0]["paginas"], [2, 3])


if __name__ == "__main__":
    unittest.main()
