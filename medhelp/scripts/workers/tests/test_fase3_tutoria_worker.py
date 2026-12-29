from __future__ import annotations

import hashlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import httpx
from pypdf import PdfReader, PdfWriter
from pypdf.generic import RectangleObject
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

WORKERS_DIR = Path(__file__).resolve().parents[1]
MEDHELP_ROOT = WORKERS_DIR.parents[1]
GIT_ROOT = MEDHELP_ROOT.parent
if str(WORKERS_DIR) not in sys.path:
    sys.path.insert(0, str(WORKERS_DIR))

import tutoria_worker as tw  # noqa: E402
from common import drive_client as dc_mod  # noqa: E402
from common import log_guard as lg_mod  # noqa: E402
from common import setup_oauth_refresh_token as oauth_setup  # noqa: E402


def _make_synthetic_book_pdf(
    num_pages: int,
    *,
    book_label: str,
    first_printed_page: int = 1,
    rotate_deg: int = 0,
    shift_cropbox: bool = False,
) -> bytes:
    """Gera um PDF multipágina sintético real com texto distinto por página."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for idx in range(num_pages):
        printed_num = first_printed_page + idx
        c.setFont("Helvetica", 9)
        c.drawString(50, 800, f"{printed_num}")
        c.setFont("Helvetica-Bold", 14)
        c.drawString(50, 760, f"{book_label} - Pagina Impressa {printed_num}")
        c.setFont("Helvetica", 11)
        c.drawString(
            50,
            735,
            f"Conteudo biomedico exclusivo da folha fisica {idx + 1} sobre inflamacao neurogenica.",
        )
        c.showPage()
    c.save()
    raw = buf.getvalue()

    if not rotate_deg and not shift_cropbox:
        return raw

    reader = PdfReader(io.BytesIO(raw))
    writer = PdfWriter()
    for p in reader.pages:
        added = writer.add_page(p)
        if rotate_deg:
            added.rotate(rotate_deg)
        if shift_cropbox:
            added.cropbox = RectangleObject((20, 25, 575, 815))
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


class _FakeReq:
    def __init__(self, fn):
        self._fn = fn

    def execute(self):
        return self._fn()


class FakeDriveServicePhase3:
    """Simulador em memória da Google Drive API v3 com suporte a Google Docs export, pastas e downloads contados."""

    def __init__(self) -> None:
        self.store: dict[str, dict] = {}
        self.download_counts: dict[str, int] = {}
        self.export_counts: dict[str, int] = {}
        self._seq = 1

    def add_item(
        self,
        *,
        name: str,
        parent_id: str,
        mime_type: str = "application/pdf",
        content: bytes = b"",
        file_id: str | None = None,
        modified_time: str = "2026-12-29T12:00:00Z",
    ) -> str:
        fid = file_id or f"1FakeP3DriveId_{self._seq:08d}_ABCDEF"
        self._seq += 1
        is_folder = mime_type == dc_mod.FOLDER_MIME_TYPE
        is_gdoc = mime_type == dc_mod.GOOGLE_DOC_MIME_TYPE
        self.store[fid] = {
            "id": fid,
            "name": name,
            "mimeType": mime_type,
            "parents": [parent_id] if parent_id else [],
            "trashed": False,
            "content": b"" if is_folder else content,
            "size": None if (is_folder or is_gdoc) else str(len(content)),
            "md5Checksum": (
                None
                if (is_folder or is_gdoc)
                else hashlib.md5(content).hexdigest().lower()
            ),
            "createdTime": modified_time,
            "modifiedTime": modified_time,
        }
        return fid

    def files(self):
        svc = self

        class _FilesResource:
            def list(self, **kwargs):
                def _run():
                    q = kwargs.get("q", "")
                    m_parent = re.search(r"'([^']+)' in parents", q)
                    parent_id = m_parent.group(1) if m_parent else None
                    m_name = re.search(r"name = '([^']+)'", q)
                    exact_name = m_name.group(1).replace("\\'", "'") if m_name else None
                    m_mime = re.search(r"mimeType = '([^']+)'", q)
                    wanted_mime = m_mime.group(1) if m_mime else None

                    matched = []
                    for item in svc.store.values():
                        if item["trashed"]:
                            continue
                        if parent_id and parent_id not in item["parents"]:
                            continue
                        if exact_name is not None and item["name"] != exact_name:
                            continue
                        if wanted_mime is not None and item["mimeType"] != wanted_mime:
                            continue
                        matched.append(
                            {
                                k: v
                                for k, v in item.items()
                                if k != "content" and v is not None
                            }
                        )
                    return {"files": matched}

                return _FakeReq(_run)

            def get(self, **kwargs):
                def _run():
                    fid = kwargs["fileId"]
                    item = svc.store[fid]
                    return {k: v for k, v in item.items() if k != "content"}

                return _FakeReq(_run)

            def get_media(self, **kwargs):
                fid = kwargs["fileId"]
                item = svc.store[fid]
                if item["mimeType"] == dc_mod.GOOGLE_DOC_MIME_TYPE:
                    raise AssertionError("Google Docs nativos devem usar export/export_media, nunca get_media!")
                svc.download_counts[item["name"]] = svc.download_counts.get(item["name"], 0) + 1
                data = item["content"]

                class _MediaReq:
                    uri = f"https://www.googleapis.com/drive/v3/files/{fid}?alt=media"
                    headers: dict[str, str] = {}

                    def execute(self):
                        return data

                req = _MediaReq()
                req._mock_bytes = data
                return req

            def export(self, **kwargs):
                def _run():
                    fid = kwargs["fileId"]
                    item = svc.store[fid]
                    svc.export_counts[item["name"]] = svc.export_counts.get(item["name"], 0) + 1
                    return b"\xef\xbb\xbf" + item["content"]  # inclui BOM UTF-8 real do Google Docs

                return _FakeReq(_run)

            def create(self, **kwargs):
                body = kwargs.get("body", {})
                media_body = kwargs.get("media_body")

                def _run():
                    content = b""
                    if media_body is not None:
                        filename = getattr(media_body, "_filename", None)
                        if filename:
                            content = Path(filename).read_bytes()
                    mime = body.get("mimeType") or (
                        media_body.mimetype() if media_body is not None else "application/octet-stream"
                    )
                    parents = body.get("parents") or []
                    fid = svc.add_item(
                        name=body["name"],
                        parent_id=parents[0] if parents else "",
                        mime_type=mime,
                        content=content,
                    )
                    item = svc.store[fid]
                    return {k: v for k, v in item.items() if k != "content" and v is not None}

                return _FakeReq(_run)

            def update(self, **kwargs):
                def _run():
                    fid = kwargs["fileId"]
                    item = svc.store[fid]
                    body = kwargs.get("body") or {}
                    if "trashed" in body:
                        item["trashed"] = bool(body["trashed"])
                    add_p = kwargs.get("addParents")
                    rem_p = kwargs.get("removeParents")
                    if rem_p:
                        for rp in rem_p.split(","):
                            if rp in item["parents"]:
                                item["parents"].remove(rp)
                    if add_p and add_p not in item["parents"]:
                        item["parents"].append(add_p)
                    return {k: v for k, v in item.items() if k != "content"}

                return _FakeReq(_run)

        return _FilesResource()


class _FakeMediaIoBaseDownload:
    def __init__(self, fd, request, chunksize=None):
        self._fd = fd
        self._data = getattr(request, "_mock_bytes", b"")
        self._done = False

    def next_chunk(self):
        if not self._done:
            self._fd.write(self._data)
            self._done = True
        return SimpleNamespace(progress=lambda: 1.0), True


class FakeGeminiClientPhase3:
    """Stub determinístico do Gemini Flash para conversão OCANES e curadoria de vídeos."""

    def __init__(self, conversion_payload: list[tw.ObjetivoJSON]) -> None:
        self.conversion_payload = conversion_payload
        self.conversion_calls = 0
        self.plan_calls = 0
        self.curation_calls = 0

        outer = self

        class _Models:
            def generate_content(self, *, model, contents, config):
                schema = getattr(config, "response_schema", None)
                if schema == list[tw.ObjetivoJSON]:
                    outer.conversion_calls += 1
                    return SimpleNamespace(parsed=outer.conversion_payload, text="")
                if schema is tw.PlanejamentoVideos:
                    outer.plan_calls += 1
                    return SimpleNamespace(
                        parsed=tw.PlanejamentoVideos(termos_busca=["Fisiopatologia da Dor Neuropatica"]),
                        text="",
                    )
                if schema is tw.CuradoriaVideo:
                    outer.curation_calls += 1
                    m_id = re.search(r"- ID:\s*([A-Za-z0-9_-]{11})", str(contents))
                    chosen = m_id.group(1) if m_id else "NENHUM"
                    return SimpleNamespace(
                        parsed=tw.CuradoriaVideo(
                            video_escolhido_id=chosen,
                            titulo_formatado="Dor Neuropática: Fisiopatologia e Manejo Clínico",
                        ),
                        text="",
                    )
                raise AssertionError(f"Schema inesperado no stub Gemini: {schema}")

        self.models = _Models()


class Fase3TutoriaWorkerTests(unittest.TestCase):
    def setUp(self) -> None:
        lg_mod.clear_registered_masks()
        self._orig_downloader = dc_mod.MediaIoBaseDownload
        dc_mod.MediaIoBaseDownload = _FakeMediaIoBaseDownload

    def tearDown(self) -> None:
        dc_mod.MediaIoBaseDownload = self._orig_downloader
        lg_mod.clear_registered_masks()

    def test_ocanes_prompt_parity_with_colab_and_normalization(self) -> None:
        nb_path = MEDHELP_ROOT / "scripts" / "colab" / "Orquestrador_Hibrido.ipynb"
        nb = json.loads(nb_path.read_text(encoding="utf-8"))
        cell15_src = "".join(nb["cells"][15]["source"])
        m = re.search(r'SYSTEM_PROMPT_CONVERSAO\s*=\s*"""(.*?)"""', cell15_src, flags=re.DOTALL)
        self.assertIsNotNone(m, "SYSTEM_PROMPT_CONVERSAO deve existir na Célula 15 do notebook")
        assert m is not None
        self.assertEqual(tw.SYSTEM_PROMPT_CONVERSAO, m.group(1))

        # Verifica sanitização de diretivas, preservação de numeração após SEM COBERTURA e [COMPLETO]
        raw_llm = [
            tw.ObjetivoJSON(
                objetivo="Objetivo 1",
                titulo="Fisiopatologia da PAC -> APENAS Capítulo 14",
                pergunta_completa="Como ocorre a PAC? -> USAR PDF: Artigo.pdf",
                subtopicos=["Barreira Mucociliar", "Resposta Imune Alveolar", "Consolidação"],
                cortes=[
                    tw.CorteJSON(
                        arquivo="**Robbins_Parte1.pdf**",
                        capitulo="Capítulo 15: Pulmão",
                        secao="Pneumonia",
                        intervalos=[tw.IntervaloPaginas(inicio=10, fim=12)],
                        pagina_do_leitor=False,
                        documento_completo=False,
                    )
                ],
            ),
            tw.ObjetivoJSON(
                objetivo="02",
                titulo="Objetivo Sem Cobertura",
                pergunta_completa="Sem cobertura",
                subtopicos=[],
                cortes=[],
            ),
            tw.ObjetivoJSON(
                objetivo="03",
                titulo="Manejo da Fibromialgia (SOMENTE Diretriz)",
                pergunta_completa="Manejo clínico -> ADICIONAR PDF: Diretriz_SBR_2025.pdf",
                subtopicos=["Diagnóstico Clínico", "Terapia Não Farmacológica", "Farmacoterapia"],
                cortes=[
                    tw.CorteJSON(
                        arquivo="Diretriz_SBR_2025.pdf",
                        capitulo="Diretriz SBR 2025",
                        secao="Documento Completo",
                        intervalos=[],
                        pagina_do_leitor=True,
                        documento_completo=True,
                    )
                ],
            ),
        ]
        diags: list[str] = []
        norm = tw.normalizar_objetivos_extraidos(raw_llm, diagnostics=diags)
        self.assertEqual([o["objetivo"] for o in norm], ["01", "03"])
        self.assertEqual(norm[0]["titulo"], "Fisiopatologia da PAC")
        self.assertEqual(norm[0]["pergunta_completa"], "Como ocorre a PAC?")
        self.assertEqual(norm[0]["cortes"][0]["arquivo"], "Robbins_Parte1.pdf")
        self.assertEqual(norm[0]["cortes"][0]["paginas"], [10, 11, 12])
        self.assertEqual(norm[1]["titulo"], "Manejo da Fibromialgia")
        self.assertTrue(norm[1]["cortes"][0]["documento_completo"])
        self.assertTrue(any("Objetivo 02" in d for d in diags))

    def test_offsets_part_routing_completo_sign_inversion_and_boundary_dedup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            Path(td, "Histologia_parte1.pdf").write_bytes(
                _make_synthetic_book_pdf(10, book_label="Histologia P1", first_printed_page=1)
            )
            Path(td, "Histologia_parte2.pdf").write_bytes(
                _make_synthetic_book_pdf(12, book_label="Histologia P2", first_printed_page=11)
            )
            Path(td, "Diretriz_SBR_2025.pdf").write_bytes(
                _make_synthetic_book_pdf(4, book_label="Diretriz SBR", first_printed_page=1)
            )
            Path(td, "Tratado_Unico.pdf").write_bytes(
                _make_synthetic_book_pdf(15, book_label="Tratado Unico", first_printed_page=1)
            )

            offsets = {
                "Histologia_parte1.pdf": {"offset": 0, "total_paginas": 10},
                "Histologia_parte2.pdf": {"offset": -10, "total_paginas": 12},
                "Tratado_Unico.pdf": {"offset": 10, "total_paginas": 15},  # sinal invertido (+10 em vez de -10)
            }

            cfg = [
                {
                    "objetivo": "01",
                    "titulo": "Roteamento e Completo",
                    "pergunta_completa": "Pergunta 01",
                    "cortes": [
                        {
                            # Citou parte1 com páginas 14..16 (que pertencem à parte2 com offset -10 -> 4..6)
                            "arquivo": "histologia parte1",
                            "capitulo": "Capítulo 17: Respiratório",
                            "secao": "Brônquios",
                            "paginas": [14, 15, 16],
                            "pagina_do_leitor": False,
                            "documento_completo": False,
                        },
                        {
                            # Corte seguinte compartilhando página de fronteira 16..18 na mesma obra
                            "arquivo": "Histologia_parte2.pdf",
                            "capitulo": "Capítulo 18: Alvéolos",
                            "secao": "Pneumócitos",
                            "paginas": [16, 17, 18],
                            "pagina_do_leitor": False,
                            "documento_completo": False,
                        },
                        {
                            "arquivo": "Diretriz_SBR_2025.pdf",
                            "capitulo": "Diretriz SBR",
                            "secao": "Documento Completo",
                            "paginas": [],
                            "pagina_do_leitor": True,
                            "documento_completo": True,
                        },
                        {
                            # Páginas citadas 17..18 (> 15 págs físicas) com offset +10:
                            # 17+10=27 (>15), raw 17 (>15), inversão 17-10=7 e 18-10=8 (válido!)
                            "arquivo": "Tratado_Unico.pdf",
                            "capitulo": "Capítulo 1: Base",
                            "secao": "Introdução",
                            "paginas": [17, 18],
                            "pagina_do_leitor": False,
                            "documento_completo": False,
                        },
                    ],
                }
            ]

            diags: list[str] = []
            calibrated = tw.aplicar_offsets_deterministicos(cfg, td, offsets, diagnostics=diags)
            consolidated = tw.consolidar_cortes_contiguos(calibrated, diagnostics=diags)

            # Re-execução para provar idempotência absoluta sobre `paginas_originais`
            recalibrated = tw.consolidar_cortes_contiguos(
                tw.aplicar_offsets_deterministicos(consolidated, td, offsets)
            )
            self.assertEqual(consolidated, recalibrated)

            cortes_out = recalibrated[0]["cortes"]
            self.assertEqual(cortes_out[0]["arquivo"], "Histologia_parte2.pdf")
            self.assertEqual(cortes_out[0]["paginas"], [4, 5, 6])
            # Página física 6 foi desduplicada da fronteira do segundo corte!
            self.assertEqual(cortes_out[1]["arquivo"], "Histologia_parte2.pdf")
            self.assertEqual(cortes_out[1]["paginas"], [7, 8])
            # [COMPLETO] expandido para 1..4
            self.assertEqual(cortes_out[2]["paginas"], [1, 2, 3, 4])
            # Inversão de sinal detectada: [17, 18] - (+10) = [7, 8]
            self.assertEqual(cortes_out[3]["paginas"], [7, 8])
            self.assertEqual(tw.validar_config(recalibrated, td), [])

            # Também valida detecção de páginas que já eram do leitor físico (ex.: [7, 8] com offset +10 -> 17..18 > 15, mantém [7, 8])
            cfg_physical = [
                {
                    "objetivo": "02",
                    "titulo": "Já do Leitor",
                    "pergunta_completa": "P2",
                    "cortes": [
                        {
                            "arquivo": "Tratado_Unico.pdf",
                            "capitulo": "Cap 2",
                            "secao": "Sec",
                            "paginas": [7, 8],
                            "pagina_do_leitor": False,
                            "documento_completo": False,
                        }
                    ],
                }
            ]
            cal_phys = tw.aplicar_offsets_deterministicos(cfg_physical, td, offsets)
            self.assertEqual(cal_phys[0]["cortes"][0]["paginas"], [7, 8])

    def test_parse_fusoes_and_in_memory_fusion_idempotency(self) -> None:
        self.assertEqual(tw.parse_fusoes_spec("3+4; 05+06"), [("03", "04"), ("05", "06")])
        self.assertEqual(tw.parse_fusoes_spec("[('01', '02', '03')]"), [("01", "02", "03")])
        self.assertEqual(tw.parse_fusoes_spec("nenhuma"), [])

        base_cfg = [
            {
                "objetivo": "01",
                "titulo": "Anatomia da Dor",
                "pergunta_completa": "Quais as vias ascendentes da dor?",
                "subtopicos": ["Fibras A-delta e C", "Corno Dorsal", "Trato Espinotalâmico", "Tálamo"],
                "cortes": [{"arquivo": "Guyton.pdf", "capitulo": "Cap 49", "secao": "Dor", "paginas": [10, 11]}],
                "videos": [{"video_id": "VidAAAAAAAA", "titulo_formatado": "Vias da Dor", "canal": "Medway", "duracao_min": 22}],
            },
            {
                "objetivo": "02",
                "titulo": "Farmacologia Analgésica",
                "pergunta_completa": "Como atuam os opioides e AINEs?",
                "subtopicos": ["Inibição da COX", "Receptores Mu", "Escada Analgésica", "Efeitos Adversos"],
                "cortes": [{"arquivo": "Guyton.pdf", "capitulo": "Cap 49", "secao": "Analgesia", "paginas": [11, 12]}],
                "videos": [{"video_id": "VidBBBBBBBB", "titulo_formatado": "Opioides na Prática", "canal": "Estratégia MED", "duracao_min": 35}],
            },
        ]

        fused = tw.aplicar_fusoes(base_cfg, [("1", "2")])
        self.assertEqual(len(base_cfg), 2, "config_base original nunca pode ser mutado")
        self.assertEqual(len(fused), 1)
        self.assertEqual(fused[0]["objetivo"], "01+02")
        self.assertEqual(len(fused[0]["fusao"]), 2)
        self.assertLessEqual(len(fused[0]["subtopicos"]), 6)
        self.assertEqual(fused[0]["cortes"][0]["paginas"], [10, 11, 12])
        self.assertEqual([v["video_id"] for v in fused[0]["videos"]], ["VidAAAAAAAA", "VidBBBBBBBB"])

        # Idempotência ao reaplicar sobre objetivo já fundido
        self.assertEqual(tw.aplicar_fusoes(fused, [("01", "02")]), fused)

        # Sincronização de vídeos de volta aos objetivos separados
        synced = tw.sincronizar_videos_config_base(base_cfg, fused)
        self.assertEqual(len(synced), 2)
        self.assertEqual(len(synced[0]["videos"]), 2)
        self.assertEqual(len(synced[1]["videos"]), 2)

    def test_youtube_two_tier_curation_and_quota_guard(self) -> None:
        self.assertTrue(tw.eh_canal_whitelist("Estratégia MED"))
        self.assertTrue(tw.eh_canal_whitelist("SanarFlix Residência"))
        self.assertTrue(tw.eh_canal_whitelist("FMUSP Oficial"))
        self.assertFalse(tw.eh_canal_whitelist("Canal Aleatorio Vlog"))
        self.assertTrue(tw.eh_titulo_em_ingles("Pathophysiology and Management of Neuropathic Pain Lecture"))
        self.assertFalse(tw.eh_titulo_em_ingles("Aula de Fisiopatologia e Tratamento da Dor Neuropática"))

        calls_seen: list[str] = []

        def _handler(request: httpx.Request) -> httpx.Response:
            url_str = str(request.url)
            calls_seen.append(url_str)
            if "/youtube/v3/search" in url_str:
                q_param = request.url.params.get("q", "")
                if "Estratégia MED" not in q_param:
                    # Busca 1 retorna apenas canal Tier 2 -> deve disparar Busca 2!
                    return httpx.Response(
                        200,
                        json={
                            "items": [
                                {
                                    "id": {"videoId": "Tier2Vid001"},
                                    "snippet": {
                                        "title": "Revisão Clínica de Dor Neuropática",
                                        "channelTitle": "Dr. Docente Independente",
                                        "description": "Aula completa em português",
                                    },
                                }
                            ]
                        },
                    )
                # Busca 2 (reforço Whitelist) retorna canal Tier 1!
                return httpx.Response(
                    200,
                    json={
                        "items": [
                            {
                                "id": {"videoId": "Tier1Vid999"},
                                "snippet": {
                                    "title": "Dor Neuropática: Diagnóstico e Tratamento",
                                    "channelTitle": "Estratégia MED",
                                    "description": "Revisão focada para Medicina",
                                },
                            }
                        ]
                    },
                )
            if "/youtube/v3/videos" in url_str:
                ids = (request.url.params.get("id") or "").split(",")
                items = [
                    {
                        "id": vid,
                        "contentDetails": {"duration": "PT28M15S" if vid == "Tier1Vid999" else "PT110M00S"},
                    }
                    for vid in ids
                    if vid
                ]
                return httpx.Response(200, json={"items": items})
            return httpx.Response(404)

        transport = httpx.MockTransport(_handler)
        with httpx.Client(transport=transport) as client:
            pool = tw.buscar_youtube(
                "Dor Neuropática",
                "AIzaFakeYoutubeKey12345678901234",
                http_client=client,
                sleep_fn=lambda _: None,
            )

        # Busca 1 + Busca 2 disparadas, e Tier 1 (28 min) ordenado antes de Tier 2 (110 min)
        self.assertEqual(len([u for u in calls_seen if "/search" in u]), 2)
        self.assertEqual(pool[0]["id"], "Tier1Vid999")
        self.assertEqual(pool[0]["tier"], 1)
        self.assertEqual(pool[1]["id"], "Tier2Vid001")
        self.assertEqual(pool[1]["tier"], 2)
        self.assertTrue(pool[1]["acima_teto_pref"])

        # Verifica formatação do selo `Canal · XX min` com canal longo
        selo = tw._formatar_selo_video({"canal": "Estratégia MED", "duracao_min": 28})
        self.assertEqual(selo, "Estratégia MED · 28 min")

        # Verifica YouTubeQuotaError imediato em HTTP 403
        def _quota_403(request: httpx.Request) -> httpx.Response:
            return httpx.Response(403, text='{"error":{"errors":[{"reason":"quotaExceeded"}]}}')

        with httpx.Client(transport=httpx.MockTransport(_quota_403)) as client_403:
            with self.assertRaises(tw.YouTubeQuotaError):
                tw.buscar_youtube(
                    "Dor",
                    "AIzaFakeYoutubeKey12345678901234",
                    http_client=client_403,
                    sleep_fn=lambda _: None,
                )

    def test_variacao_c_pdf_engine_links_rotated_footer_and_consolidated_bookmarks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            books_dir = os.path.join(td, "livros")
            out_dir = os.path.join(td, "saida")
            os.makedirs(books_dir)
            os.makedirs(out_dir)

            Path(books_dir, "Abbas_9ed.pdf").write_bytes(
                _make_synthetic_book_pdf(
                    5,
                    book_label="Abbas Imunologia",
                    rotate_deg=90,
                    shift_cropbox=True,
                )
            )
            Path(books_dir, "Guyton_Fisiologia.pdf").write_bytes(
                _make_synthetic_book_pdf(5, book_label="Guyton Fisiologia")
            )

            cfg_efetivo = [
                {
                    "objetivo": "01",
                    "titulo": "Mediadores Inflamatórios da Dor Aguda",
                    "pergunta_completa": "Como bradicinina e prostaglandinas sensibilizam nociceptores?",
                    "subtopicos": ["Bradicinina e PGE2", "Sensibilização Periférica", "Hiperalgesia Primária"],
                    "videos": [
                        {
                            "video_id": "AbCdEf12345",
                            "titulo_formatado": "Nocicepção e Mediadores Químicos",
                            "canal": "Estratégia MED",
                            "duracao_min": 28,
                        }
                    ],
                    "cortes": [
                        {
                            "arquivo": "Abbas_9ed.pdf",
                            "capitulo": "Capítulo 3: Inflamação Aguda",
                            "secao": "Mediadores Vasoativos e Dor",
                            "paginas": [1, 2],
                        }
                    ],
                },
                {
                    "objetivo": "02+03",
                    "titulo": "Modulação Descendente e Manejo Analgésico",
                    "pergunta_completa": "",
                    "fusao": [
                        "Objetivo 02: Como atua a substância cinzenta periaquedutal?",
                        "Objetivo 03: Qual o mecanismo central dos opioides?",
                    ],
                    "subtopicos": ["Via Serotoninérgica", "Noradrenalina Espinhal", "Receptores Opioides Mu"],
                    "cortes": [
                        {
                            "arquivo": "Guyton_Fisiologia.pdf",
                            "capitulo": "Capítulo 49: Sensibilidades Somáticas II",
                            "secao": "Sistema de Supressão da Dor",
                            "paginas": [2, 3],
                        }
                    ],
                },
            ]

            readers_cache: dict[str, PdfReader] = {}
            p1_path, stats1 = tw.gerar_pdf_objetivo(
                cfg_efetivo[0],
                books_dir,
                out_dir,
                readers_cache=readers_cache,
                incluir_fontes=True,
                incluir_rodape=True,
                faculdade="UNDB",
                modulo_nome="Módulo de Dor",
                problema_nome="Problema 04",
                monitor_nome="João Gabriel R. Trovão",
            )
            # Garante que o PdfReader em cache permaneceu 100% imutável após merge do rodapé
            cached_abbas_txt = readers_cache[os.path.join(books_dir, "Abbas_9ed.pdf")].pages[0].extract_text() or ""
            self.assertNotIn("Obj. 01", cached_abbas_txt)

            self.assertEqual(stats1["n_capa"], 1)
            self.assertEqual(stats1["total_seps"], 1)
            self.assertEqual(stats1["n_conteudo"], 2)

            r_ind = PdfReader(p1_path)
            self.assertEqual(len(r_ind.pages), 4)
            cover_txt = r_ind.pages[0].extract_text() or ""
            self.assertIn("TÓPICOS IMPORTANTES", cover_txt)
            self.assertIn("FONTES INCLUÍDAS", cover_txt)
            self.assertIn("VIDEOAULAS COMPLEMENTARES", cover_txt)
            self.assertIn("Estratégia MED", cover_txt)
            self.assertIn("28 min", cover_txt)

            sep_txt = r_ind.pages[1].extract_text() or ""
            self.assertIn("Voltar à Capa", sep_txt)
            self.assertNotIn("Obj. 01 ·", sep_txt)

            cropped_txt = r_ind.pages[2].extract_text() or ""
            self.assertIn("Obj. 01 · 1/2", cropped_txt)

            # Gera PDF único consolidado e valida links internos /Link deslocados por base_page_idx
            comp_path, comp_stats = tw.gerar_pdf_completo(
                cfg_efetivo,
                books_dir,
                out_dir,
                problema_nome="Problema 04",
                readers_cache=readers_cache,
                incluir_fontes=True,
                incluir_rodape=True,
                faculdade="UNDB",
                modulo_nome="Módulo de Dor",
                monitor_nome="João Gabriel R. Trovão",
            )
            self.assertTrue(comp_path.endswith("Problema 04 — Completo.pdf"))
            self.assertEqual(comp_stats["total_paginas_obj"], 8)  # 4 + 4 páginas

            r_comp = PdfReader(comp_path)
            self.assertEqual(len(r_comp.pages), 8)
            # Separador do 2º objetivo está no índice 5 (pág. 6) e seu botão Voltar à Capa deve apontar para índice 4 (capa do Obj 02+03, nunca 0!)
            sep2_annots = r_comp.pages[5].get("/Annots") or []
            self.assertGreaterEqual(len(sep2_annots), 1)
            dest_arr = sep2_annots[0].get_object()["/Dest"]
            self.assertEqual(dest_arr[0], r_comp.pages[4].indirect_reference)
            # Outline hierárquico de 2 níveis presente
            self.assertGreaterEqual(len(r_comp.outline), 2)

    def test_cloud_end_to_end_preview_and_gerar_with_google_doc_lazy_cache_and_d9_safety(self) -> None:
        svc = FakeDriveServicePhase3()
        lib_id = svc.add_item(
            name="Tutoria - UNDB",
            parent_id="1LogisticaRootUNDB000000",
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1TutoriaLibSecretUNDB0001",
        )
        saida_global_id = svc.add_item(
            name="saida",
            parent_id=lib_id,
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1woWImU-UQFDEEFPUBrOu9S1s7LJU16TB",
        )
        sess_id = svc.add_item(
            name="Problema 04 Segredo Clinico",
            parent_id=lib_id,
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1SessaoPrivadaProb04UNDB9",
        )
        sess_saida_id = svc.add_item(
            name="saida",
            parent_id=sess_id,
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1SessaoSaidaProb04UNDB999",
        )
        # Semeia um PDF antigo em saida/ para validar alerta de sobras
        svc.add_item(
            name="Objetivo 99.pdf",
            parent_id=sess_saida_id,
            mime_type="application/pdf",
            content=_make_synthetic_book_pdf(1, book_label="Antigo"),
        )

        # Biblioteca com 3 livros (1 deles jamais citado -> NUNCA deve ser baixado!) + offsets.json
        svc.add_item(
            name="Robbins_Patologia_Parte1.pdf",
            parent_id=lib_id,
            mime_type="application/pdf",
            content=_make_synthetic_book_pdf(8, book_label="RobbinsSecretaParte1", first_printed_page=1),
        )
        svc.add_item(
            name="Robbins_Patologia_Parte2.pdf",
            parent_id=lib_id,
            mime_type="application/pdf",
            content=_make_synthetic_book_pdf(10, book_label="RobbinsSecretaParte2", first_printed_page=9),
        )
        svc.add_item(
            name="Harrison_Tratado_Gigante_NaoCitado.pdf",
            parent_id=lib_id,
            mime_type="application/pdf",
            content=_make_synthetic_book_pdf(12, book_label="HarrisonGigante"),
        )
        offsets_json = json.dumps(
            {
                "Robbins_Patologia_Parte1.pdf": {"offset": 0, "total_paginas": 8},
                "Robbins_Patologia_Parte2.pdf": {"offset": -8, "total_paginas": 10},
            }
        ).encode("utf-8")
        svc.add_item(
            name="offsets.json",
            parent_id=lib_id,
            mime_type="application/json",
            content=offsets_json,
        )

        # PDF externo avulso depositado direto na pasta da sessão (USAR PDF:)
        svc.add_item(
            name="Diretriz_SBR_Fibromialgia_2025.pdf",
            parent_id=sess_id,
            mime_type="application/pdf",
            content=_make_synthetic_book_pdf(3, book_label="TrechoSecretoDiretrizSBR"),
        )

        # Roteiro colado como Google Doc nativo na pasta da sessão com frontmatter YAML!
        roteiro_gdoc = (
            "---\n"
            "modulo: Módulo Secreto de Dor\n"
            "problema: Problema 04\n"
            "fusoes: 02+03\n"
            "pdf_completo: true\n"
            "---\n"
            "🎯 OBJETIVO 01: Fisiopatologia da sensibilização central PacienteSecretoSilva\n"
            "📚 Robbins_Patologia_Parte1.pdf | Capítulo 12: Sistema Nervoso\n"
            "📂 Sensibilização Central | 📄 pp. 11–12\n\n"
            "🎯 OBJETIVO 02: Critérios diagnósticos da fibromialgia\n"
            "📚 Diretriz_SBR_Fibromialgia_2025.pdf | Diretriz SBR 2025\n"
            "📂 Documento Completo | 📄 [COMPLETO]\n\n"
            "🎯 OBJETIVO 03: Tratamento não farmacológico da fibromialgia\n"
            "📚 Robbins_Patologia_Parte2.pdf | Capítulo 13: Reabilitação\n"
            "📂 Exercício Aeróbico | 📄 pp. 13–14\n"
        ).encode("utf-8")
        svc.add_item(
            name="Roteiro NotebookLM",
            parent_id=sess_id,
            mime_type=dc_mod.GOOGLE_DOC_MIME_TYPE,
            content=roteiro_gdoc,
        )

        # Simula MEDHELP_FOLDERS_JSON legado (Fase 1/2 sem chaves tutoria_*) para provar auto-descoberta via âncora!
        legacy_folders_json = json.dumps(
            {
                "UNDB": {
                    "monitor": "João Gabriel R. Trovão",
                    "resumos_prontos_id": "1QnAfngespsRRQfEHouqcXq1x2MTxgPa6",
                }
            }
        )

        fake_gemini_raw = FakeGeminiClientPhase3(
            conversion_payload=[
                tw.ObjetivoJSON(
                    objetivo="01",
                    titulo="Fisiopatologia da Sensibilização Central",
                    pergunta_completa="Como ocorre a sensibilização central em PacienteSecretoSilva?",
                    subtopicos=["Receptores NMDA", "Neuroplasticidade Dorsal", "Alodinia"],
                    cortes=[
                        tw.CorteJSON(
                            arquivo="Robbins_Patologia_Parte1.pdf",  # será re-roteado para Parte2 (pp. 11-12 -> físico 3-4)
                            capitulo="Capítulo 12: Sistema Nervoso",
                            secao="Sensibilização Central",
                            intervalos=[tw.IntervaloPaginas(inicio=11, fim=12)],
                            pagina_do_leitor=False,
                            documento_completo=False,
                        )
                    ],
                ),
                tw.ObjetivoJSON(
                    objetivo="02",
                    titulo="Critérios Diagnósticos da Fibromialgia",
                    pergunta_completa="Quais os critérios diagnósticos da fibromialgia?",
                    subtopicos=[" Dor Difusa", "Escala Widespread Pain", "Diagnóstico Clínico"],
                    cortes=[
                        tw.CorteJSON(
                            arquivo="Diretriz_SBR_Fibromialgia_2025.pdf",
                            capitulo="Diretriz SBR 2025",
                            secao="Documento Completo",
                            intervalos=[],
                            pagina_do_leitor=True,
                            documento_completo=True,
                        )
                    ],
                ),
                tw.ObjetivoJSON(
                    objetivo="03",
                    titulo="Manejo Não Farmacológico da Fibromialgia",
                    pergunta_completa="Qual o papel do exercício físico na fibromialgia?",
                    subtopicos=["Exercício Aeróbico", "Higiene do Sono", "Educação em Dor"],
                    cortes=[
                        tw.CorteJSON(
                            arquivo="Robbins_Patologia_Parte2.pdf",
                            capitulo="Capítulo 13: Reabilitação",
                            secao="Exercício Aeróbico",
                            intervalos=[tw.IntervaloPaginas(inicio=13, fim=14)],
                            pagina_do_leitor=False,
                            documento_completo=False,
                        )
                    ],
                ),
            ]
        )

        def _yt_handler(request: httpx.Request) -> httpx.Response:
            url_str = str(request.url)
            if "/youtube/v3/search" in url_str:
                return httpx.Response(
                    200,
                    json={
                        "items": [
                            {
                                "id": {"videoId": "VidFibro001"},
                                "snippet": {
                                    "title": "Fibromialgia e Sensibilização Central — Aula Completa",
                                    "channelTitle": "Medway",
                                    "description": "Revisão de Reumatologia e Dor",
                                },
                            }
                        ]
                    },
                )
            if "/youtube/v3/videos" in url_str:
                return httpx.Response(
                    200,
                    json={"items": [{"id": "VidFibro001", "contentDetails": {"duration": "PT32M00S"}}]},
                )
            return httpx.Response(404)

        log_stream = io.StringIO()
        gh_mask_stdout = io.StringIO()
        orig_stdout = sys.stdout
        old_env = os.environ.copy()
        try:
            sys.stdout = gh_mask_stdout
            os.environ["PUBLIC_LOG_SAFE"] = "true"
            os.environ["GITHUB_ACTIONS"] = "true"
            os.environ["MEDHELP_FOLDERS_JSON"] = legacy_folders_json
            os.environ["YOUTUBE_API_KEY"] = "AIzaSecretYoutubeKeyValue999999999"
            os.environ["GEMINI_API_KEY"] = "AIzaSecretGeminiKeyValue8888888888"

            logger = lg_mod.configure_safe_logging(stream=log_stream, logger_name="medhelp.test.fase3")
            drive_client = dc_mod.DriveClient(svc, base_delay=0.0, sleep_fn=lambda _: None, logger=logger)
            gem_client = tw.TutoriaGeminiClient(
                "AIzaSecretGeminiKeyValue8888888888",
                genai_client=fake_gemini_raw,
                base_delay=0.0,
                sleep_fn=lambda _: None,
                logger=logger,
            )

            with httpx.Client(transport=httpx.MockTransport(_yt_handler)) as yt_http:
                # 1. MODO PREVIEW (primeira execução -> exporta Google Doc, converte via Gemini e cura YouTube)
                params_preview, overrides_preview = tw.build_session_params_from_cli_and_env(
                    [],
                    env={
                        "INPUT_TURMA": "UNDB",
                        "INPUT_MODO": "preview",
                        "INPUT_PASTA_SESSAO": "Problema 04 Segredo Clinico",
                        "INPUT_CURAR_VIDEOS": "true",
                        "INPUT_GERAR_PDF_COMPLETO": "false",  # default unticked -> frontmatter pdf_completo: true vence!
                        "INPUT_INCLUIR_INDICE_FONTES": "true",
                        "INPUT_INCLUIR_RODAPE_PAGINAS": "true",
                    },
                )
                res_prev = tw.run_tutoria_session(
                    params_preview,
                    drive_client=drive_client,
                    raw_folders_json=legacy_folders_json,
                    gemini_client=gem_client,
                    youtube_api_key="AIzaSecretYoutubeKeyValue999999999",
                    http_client=yt_http,
                    explicit_overrides=overrides_preview,
                    sleep_fn=lambda _: None,
                    logger=logger,
                )

                self.assertTrue(res_prev.roteiro_convertido)
                self.assertEqual(res_prev.objetivos_base, 3)
                self.assertEqual(res_prev.objetivos_efetivos, 2)  # 01 e 02+03
                self.assertEqual(res_prev.erros_validacao, 0)
                self.assertEqual(svc.export_counts.get("Roteiro NotebookLM"), 1)
                self.assertEqual(
                    svc.download_counts.get("Harrison_Tratado_Gigante_NaoCitado.pdf", 0),
                    0,
                    "Livro não citado na sessão NUNCA deve ser baixado da nuvem!",
                )
                self.assertIn("TrechoSecretoDiretrizSBR", res_prev.preview_markdown)
                self.assertIn("Medway · 32 min", res_prev.preview_markdown)
                self.assertIn("Objetivo 02+03", res_prev.preview_markdown)

                # 2. Re-executa MODO PREVIEW sem alterar o roteiro -> ZERO chamadas novas de conversão Gemini!
                conv_before = fake_gemini_raw.conversion_calls
                res_prev2 = tw.run_tutoria_session(
                    params_preview,
                    drive_client=drive_client,
                    raw_folders_json=legacy_folders_json,
                    gemini_client=gem_client,
                    youtube_api_key="AIzaSecretYoutubeKeyValue999999999",
                    http_client=yt_http,
                    explicit_overrides=overrides_preview,
                    sleep_fn=lambda _: None,
                    logger=logger,
                )
                self.assertFalse(res_prev2.roteiro_convertido)
                self.assertEqual(fake_gemini_raw.conversion_calls, conv_before)

                # 3. MODO GERAR -> gera Objetivo 01.pdf, Objetivo 02+03.pdf e Problema 04 — Completo.pdf
                params_gerar, overrides_gerar = tw.build_session_params_from_cli_and_env(
                    [],
                    env={
                        "INPUT_TURMA": "UNDB",
                        "INPUT_MODO": "gerar",
                        "INPUT_PASTA_SESSAO": "Problema 04 Segredo Clinico",
                        "INPUT_CURAR_VIDEOS": "true",
                        "INPUT_GERAR_PDF_COMPLETO": "false",  # frontmatter true honrado!
                        "INPUT_INCLUIR_INDICE_FONTES": "true",
                        "INPUT_INCLUIR_RODAPE_PAGINAS": "true",
                    },
                )
                res_gerar = tw.run_tutoria_session(
                    params_gerar,
                    drive_client=drive_client,
                    raw_folders_json=legacy_folders_json,
                    gemini_client=gem_client,
                    youtube_api_key="AIzaSecretYoutubeKeyValue999999999",
                    http_client=yt_http,
                    explicit_overrides=overrides_gerar,
                    sleep_fn=lambda _: None,
                    logger=logger,
                )

                self.assertEqual(
                    res_gerar.pdfs_gerados,
                    [
                        "Objetivo 01.pdf",
                        "Objetivo 02+03.pdf",
                        "Problema 04 — Completo.pdf",
                    ],
                )
                self.assertEqual(res_gerar.sobras_saida, ["Objetivo 99.pdf"])

                # Confirma presença física dos 3 PDFs íntegros na pasta `saida/` da sessão no Drive
                out_files = drive_client.list_files(sess_saida_id, name_suffix=".pdf")
                out_names = {f["name"] for f in out_files}
                self.assertTrue(
                    {
                        "Objetivo 01.pdf",
                        "Objetivo 02+03.pdf",
                        "Problema 04 — Completo.pdf",
                        "Objetivo 99.pdf",
                    }.issubset(out_names)
                )
                # E a saida global permaneceu intocada pois a sessão rodou em subpasta dedicada
                self.assertEqual(drive_client.list_files(saida_global_id, name_suffix=".pdf"), [])

            # 4. Auditoria rigorosa de blindagem D9 nos logs públicos do runner
            # Filtra linhas `::add-mask::` (que o próprio runner do GitHub Actions consome e oculta)
            visible_lines = [
                ln
                for ln in log_stream.getvalue().splitlines()
                if not ln.startswith("::add-mask::")
            ]
            public_logs = "\n".join(visible_lines)
            for forbidden in (
                "1TutoriaLibSecretUNDB0001",
                "1SessaoPrivadaProb04UNDB9",
                "1SessaoSaidaProb04UNDB999",
                "1woWImU-UQFDEEFPUBrOu9S1s7LJU16TB",
                "AIzaSecretYoutubeKeyValue999999999",
                "AIzaSecretGeminiKeyValue8888888888",
                "PacienteSecretoSilva",
                "TrechoSecretoDiretrizSBR",
                "RobbinsSecretaParte",
                "Robbins_Patologia",
                "Diretriz_SBR_Fibromialgia",
                "Problema 04 Segredo Clinico",
                "Módulo Secreto de Dor",
            ):
                self.assertNotIn(
                    forbidden,
                    public_logs,
                    f"Vazamento proibido D9 detectado em stdout público: {forbidden!r}",
                )
            self.assertIn("::add-mask::1SessaoPrivadaProb04UNDB9", gh_mask_stdout.getvalue())
            self.assertIn("::add-mask::AIzaSecretYoutubeKeyValue999999999", gh_mask_stdout.getvalue())
        finally:
            sys.stdout = orig_stdout
            os.environ.clear()
            os.environ.update(old_env)

    def test_setup_oauth_discovers_tutoria_folders_and_workflow_yaml_contract(self) -> None:
        svc = FakeDriveServicePhase3()
        log_undb = svc.add_item(
            name="Logística - UNDB",
            parent_id="",
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1LogisticaUNDBRoot0000000",
        )
        tr_undb = svc.add_item(
            name="Transcrições - UNDB",
            parent_id=log_undb,
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1TranscBaseUNDB0000000000",
        )
        svc.add_item(
            name="Resumos_Prontos - UNDB",
            parent_id=tr_undb,
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1QnAfngespsRRQfEHouqcXq1x2MTxgPa6",
        )
        tut_undb = svc.add_item(
            name="Tutoria - UNDB",
            parent_id=log_undb,
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1TutoriaLivrosUNDB0000000",
        )
        svc.add_item(
            name="saida",
            parent_id=tut_undb,
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1woWImU-UQFDEEFPUBrOu9S1s7LJU16TB",
        )

        # CEUMA sem âncora tutoria semeada mas com pasta irmã em Logística - CEUMA
        log_ceuma = svc.add_item(
            name="Logística - CEUMA",
            parent_id="",
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1LogisticaCEUMARoot000000",
        )
        tr_ceuma = svc.add_item(
            name="Transcrições - CEUMA",
            parent_id=log_ceuma,
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1TranscBaseCEUMA000000000",
        )
        svc.add_item(
            name="Resumos_Prontos - CEUMA",
            parent_id=tr_ceuma,
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1mU2kiF4kLiascykOTXL0Ul0L4qrDY6mT",
        )
        tut_ceuma = svc.add_item(
            name="Tutoria - CEUMA",
            parent_id=log_ceuma,
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1TutoriaLivrosCEUMA000000",
        )

        client = dc_mod.DriveClient(svc, base_delay=0.0, sleep_fn=lambda _: None)
        discovered = oauth_setup.discover_turma_folders(client, svc, create_missing=True)
        self.assertEqual(discovered["UNDB"]["tutoria_livros_id"], tut_undb)
        self.assertEqual(discovered["UNDB"]["tutoria_saida_id"], "1woWImU-UQFDEEFPUBrOu9S1s7LJU16TB")
        self.assertEqual(discovered["CEUMA"]["tutoria_livros_id"], tut_ceuma)
        self.assertTrue(discovered["CEUMA"]["tutoria_saida_id"].startswith("1FakeP3DriveId_"))

        # Valida contrato do workflow GitHub Actions (.github/workflows/tutoria_pbl.yml)
        wf_path = GIT_ROOT / ".github" / "workflows" / "tutoria_pbl.yml"
        wf_symlink = MEDHELP_ROOT / ".github" / "workflows" / "tutoria_pbl.yml"
        self.assertTrue(wf_path.is_file())
        self.assertTrue(wf_symlink.is_file())
        wf_text = wf_path.read_text(encoding="utf-8")
        self.assertIn("ghcr.io/gabrieltrovao12/medhelp-worker:latest", wf_text)
        self.assertIn("python3 -m tutoria_worker", wf_text)
        self.assertIn("PUBLIC_LOG_SAFE: 'true'", wf_text)
        self.assertIn("YOUTUBE_API_KEY: ${{ secrets.YOUTUBE_API_KEY }}", wf_text)

        # Verifica limite rígido do GitHub Actions (<= 10 inputs em workflow_dispatch)
        try:
            import yaml  # type: ignore

            parsed_wf = yaml.safe_load(wf_text)
            on_block = parsed_wf.get("on") or parsed_wf.get(True) or {}
            inputs_map = on_block["workflow_dispatch"]["inputs"]
            self.assertLessEqual(len(inputs_map), 10)
            for req_input in ("turma", "modo", "pasta_sessao"):
                self.assertIn(req_input, inputs_map)
        except ImportError:
            pass

    def test_modo_gerar_blocks_on_validation_error_and_writes_private_preview_diagnosis(self) -> None:
        svc = FakeDriveServicePhase3()
        lib_id = svc.add_item(
            name="Tutoria - UNDB",
            parent_id="",
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1TutoriaLibErrUNDB0000001",
        )
        saida_id = svc.add_item(
            name="saida",
            parent_id=lib_id,
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1TutoriaSaidaErrUNDB00002",
        )
        svc.add_item(
            name="Abbas_Imunologia_9ed.pdf",
            parent_id=lib_id,
            mime_type="application/pdf",
            content=_make_synthetic_book_pdf(5, book_label="Abbas"),
        )
        # config.json aponta para página 50 em um livro de 5 páginas
        bad_cfg = [
            {
                "objetivo": "01",
                "titulo": "Objetivo com Pagina Fora do Limite",
                "pergunta_completa": "Pergunta?",
                "subtopicos": ["A", "B", "C"],
                "cortes": [
                    {
                        "arquivo": "Abbas_Imunologia_9ed.pdf",
                        "capitulo": "Capítulo 1",
                        "secao": "Seção 1",
                        "paginas": [50, 51],
                        "paginas_originais": [50, 51],
                        "pagina_do_leitor": True,
                        "documento_completo": False,
                    }
                ],
            }
        ]
        svc.add_item(
            name="config.json",
            parent_id=lib_id,
            mime_type="application/json",
            content=json.dumps(bad_cfg).encode("utf-8"),
        )

        folders_json = json.dumps(
            {
                "UNDB": {
                    "monitor": "João Gabriel R. Trovão",
                    "tutoria_livros_id": lib_id,
                    "tutoria_saida_id": saida_id,
                }
            }
        )
        drive_client = dc_mod.DriveClient(svc, base_delay=0.0, sleep_fn=lambda _: None)
        params = tw.SessionParameters(turma="UNDB", modo="gerar", curar_videos=False)

        with self.assertRaises(tw.TutoriaValidationError):
            tw.run_tutoria_session(
                params,
                drive_client=drive_client,
                raw_folders_json=folders_json,
                sleep_fn=lambda _: None,
            )

        # Nenhum PDF parcial enviado para saida/, mas PREVIEW.md gravado na sessão com o erro detalhado
        self.assertEqual(drive_client.list_files(saida_id, name_suffix=".pdf"), [])
        preview_files = drive_client.find_files_by_name(lib_id, "PREVIEW.md")
        self.assertEqual(len(preview_files), 1)
        preview_txt = drive_client.read_text_file(preview_files[0]["id"])
        self.assertIn("ERROS DE VALIDAÇÃO ENCONTRADOS", preview_txt)
        self.assertIn("página física 50 inválida", preview_txt)

    def test_auto_discovery_prioritizes_logistica_sibling_over_flashcards_anchor_and_ignores_accents(self) -> None:
        svc = FakeDriveServicePhase3()
        log_undb = svc.add_item(
            name="Logística - UNDB",
            parent_id="",
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1LogisticaUNDBReal000000",
        )
        tr_undb = svc.add_item(
            name="Transcrições - UNDB",
            parent_id=log_undb,
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1TranscBaseUNDBReal00000",
        )
        svc.add_item(
            name="Resumos_Prontos - UNDB",
            parent_id=tr_undb,
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1QnAfngespsRRQfEHouqcXq1x2MTxgPa6",
        )
        # Âncora de Flashcards NÃO tem nome "saida" e está em outro ramo do Drive
        svc.add_item(
            name="Tutoria Flashcards Entrada",
            parent_id="1FlashcardsRoot000000000",
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1woWImU-UQFDEEFPUBrOu9S1s7LJU16TB",
        )
        # Pasta real de Tutoria em Logística - UNDB
        tut_real = svc.add_item(
            name="Tutoria - UNDB",
            parent_id=log_undb,
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1TutoriaRealUNDB00000000",
        )
        sess_real = svc.add_item(
            name="Módulo de Dor",
            parent_id=tut_real,
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1ModuloDorReal0000000000",
        )
        prob_real = svc.add_item(
            name="Problema 04",
            parent_id=sess_real,
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1Problema04Real000000000",
        )

        legacy_json = json.dumps(
            {
                "UNDB": {
                    "monitor": "João Gabriel R. Trovão",
                    "resumos_prontos_id": "1QnAfngespsRRQfEHouqcXq1x2MTxgPa6",
                    "transcricoes_base_id": tr_undb,
                }
            }
        )
        client = dc_mod.DriveClient(svc, base_delay=0.0, sleep_fn=lambda _: None)
        cfg = tw.resolve_turma_tutoria_config(legacy_json, "UNDB", client)
        self.assertEqual(cfg.tutoria_livros_id, tut_real)

        # Resolve `Modulo de Dor/Problema 04` mesmo sem acento em `Módulo`
        resolved_sess = tw.resolve_drive_folder_spec(
            client,
            "Modulo de Dor/Problema 04",
            default_folder_id=cfg.tutoria_base_id,
            root_candidates=[cfg.tutoria_base_id],
        )
        self.assertEqual(resolved_sess, prob_real)


if __name__ == "__main__":
    unittest.main()
