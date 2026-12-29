from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import httpx
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

WORKERS_DIR = Path(__file__).resolve().parents[1]
MEDHELP_ROOT = WORKERS_DIR.parents[1]
GIT_ROOT = MEDHELP_ROOT.parent
if str(WORKERS_DIR) not in sys.path:
    sys.path.insert(0, str(WORKERS_DIR))

import transcribe_worker as tw  # noqa: E402
from common import drive_client as dc_mod  # noqa: E402
from common import log_guard as lg_mod  # noqa: E402


def _synthesize_test_audio_bytes(duration_sec: float = 2.5, ext: str = ".m4a") -> bytes:
    """Gera um arquivo de áudio sintético real via ffmpeg (senoide 440Hz) para testes reais de fatiamento."""
    with tempfile.TemporaryDirectory() as td:
        out_path = os.path.join(td, f"sample{ext}")
        codec_args = ["-c:a", "aac", "-b:a", "64k"] if ext == ".m4a" else ["-c:a", "libmp3lame", "-b:a", "64k"]
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency=440:duration={duration_sec}",
                *codec_args,
                out_path,
            ],
            check=True,
            timeout=30,
        )
        return Path(out_path).read_bytes()


def _build_mixed_slides_pdf_bytes() -> bytes:
    """
    Cria um PDF real de 4 páginas:
      - Página 1: texto digital longo (>= 50 chars, extraído direto via pypdf)
      - Página 2: título curto (< 50 chars, aciona Gemini Flash Vision)
      - Página 3: em branco/decorativa (< 50 chars, Vision retorna SLIDE_SEM_TEXTO -> omitida)
      - Página 4: texto digital longo (>= 50 chars, deve manter numeração física '--- Slide 4 ---')
    """
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)

    # Página 1 (digital >= 50 chars)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, 760, "Slide 1 - Fisiopatologia da Asma Bronquica Grave e Remodelamento")
    c.setFont("Helvetica", 12)
    c.drawString(50, 730, "Inflamacao Th2 mediada por IL-4, IL-5 e IL-13 com eosinofilia persistente.")
    c.showPage()

    # Página 2 (curta < 50 chars -> simula slide cujo corpo era imagem escaneada)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(50, 760, "Fluxograma Crise")
    c.showPage()

    # Página 3 (em branco / puramente ilustrativa)
    c.rect(50, 400, 200, 120)
    c.showPage()

    # Página 4 (digital >= 50 chars)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, 760, "Slide 4 - Manejo da Exacerbacao Aguda na Emergencia Medica")
    c.setFont("Helvetica", 12)
    c.drawString(50, 730, "SABA inalatorio + Brometo de Ipratropio + Corticoide sistemico precoce.")
    c.showPage()

    c.save()
    return buf.getvalue()


class FakeRequest:
    def __init__(self, fn):
        self._fn = fn

    def execute(self):
        return self._fn()


class FakeDriveServicePhase2:
    """Simulador em memória da Google Drive API v3 com suporte a pastas, createdTime/modifiedTime e upload/trash."""

    def __init__(self) -> None:
        self.store: dict[str, dict] = {}
        self._seq = 1

    def add_item(
        self,
        *,
        name: str,
        parent_id: str,
        mime_type: str = "audio/mp4",
        content: bytes = b"",
        modified_time: str = "2026-12-28T12:00:00Z",
        created_time: str | None = None,
        item_id: str | None = None,
        override_size: int | None = None,
    ) -> str:
        fid = item_id or f"1FakeDriveP2_{self._seq:014d}"
        self._seq += 1
        effective_size = len(content) if override_size is None else override_size
        self.store[fid] = {
            "id": fid,
            "name": name,
            "mimeType": mime_type,
            "parents": [parent_id],
            "trashed": False,
            "content": content,
            "size": str(effective_size),
            "md5Checksum": hashlib.md5(content).hexdigest() if mime_type != dc_mod.FOLDER_MIME_TYPE else "",
            "createdTime": created_time or modified_time,
            "modifiedTime": modified_time,
        }
        return fid

    def files(self):
        svc = self

        class _Files:
            def list(
                self,
                q: str = "",
                pageSize: int = 100,
                pageToken: str | None = None,
                orderBy: str = "",
                fields: str = "",
                supportsAllDrives: bool = False,
                includeItemsFromAllDrives: bool = False,
            ):
                assert supportsAllDrives is True
                assert includeItemsFromAllDrives is True

                def _exec():
                    out = []
                    for f in svc.store.values():
                        if "trashed = false" in q and f["trashed"]:
                            continue
                        if "' in parents" in q:
                            if not any(f"'{pid}' in parents" in q for pid in f["parents"]):
                                continue
                        if "mimeType = '" in q:
                            m_idx = q.index("mimeType = '") + len("mimeType = '")
                            m_end = q.index("'", m_idx)
                            if f["mimeType"] != q[m_idx:m_end]:
                                continue
                        if "name = '" in q:
                            n_idx = q.index("name = '") + len("name = '")
                            n_end = q.index("'", n_idx)
                            wanted_name = q[n_idx:n_end].replace("\\'", "'")
                            if f["name"] != wanted_name:
                                continue
                        out.append(dict(f))
                    return {"files": out}

                return FakeRequest(_exec)

            def get(self, fileId: str, fields: str = "", supportsAllDrives: bool = False):
                def _exec():
                    return dict(svc.store[fileId])

                return FakeRequest(_exec)

            def get_media(self, fileId: str, supportsAllDrives: bool = False):
                payload = svc.store[fileId]["content"]

                class _MediaReq:
                    def __init__(self, raw_bytes: bytes):
                        self._bytes = raw_bytes

                return _MediaReq(payload)

            def create(self, body: dict, media_body=None, fields: str = "", supportsAllDrives: bool = False):
                def _exec():
                    mime = body.get("mimeType") or (media_body.mimetype() if media_body else "application/octet-stream")
                    raw = b""
                    if media_body is not None:
                        # Lê os bytes do MediaFileUpload
                        raw = Path(media_body._filename).read_bytes()
                    fid = svc.add_item(
                        name=body["name"],
                        parent_id=body["parents"][0],
                        mime_type=mime,
                        content=raw,
                    )
                    return dict(svc.store[fid])

                return FakeRequest(_exec)

            def update(
                self,
                fileId: str,
                body: dict | None = None,
                addParents: str | None = None,
                removeParents: str | None = None,
                fields: str = "",
                supportsAllDrives: bool = False,
            ):
                def _exec():
                    item = svc.store[fileId]
                    if body and "trashed" in body:
                        item["trashed"] = bool(body["trashed"])
                    if removeParents:
                        for rp in removeParents.split(","):
                            if rp in item["parents"]:
                                item["parents"].remove(rp)
                    if addParents and addParents not in item["parents"]:
                        item["parents"].append(addParents)
                    return dict(item)

                return FakeRequest(_exec)

        return _Files()


class PatchedDriveClient(dc_mod.DriveClient):
    """Subclasse leve de teste que lê diretamente de `FakeDriveServicePhase2.store` nos downloads streaming."""

    def download_file_bytes(self, file_id: str) -> bytes:
        lg_mod.register_mask(file_id)
        return bytes(self._service.store[file_id]["content"])

    def download_file_to_path(self, file_id: str, dest_path: str) -> int:
        raw = self.download_file_bytes(file_id)
        os.makedirs(os.path.dirname(os.path.abspath(dest_path)) or ".", exist_ok=True)
        Path(dest_path).write_bytes(raw)
        return len(raw)


class FakeGenAIModels:
    """Mock determinístico do SDK `google-genai` cobrindo Vision, Priming, Audio Fallback e cascata 404."""

    def __init__(self, *, fail_first_model_404: bool = False) -> None:
        self.calls: list[dict] = []
        self._fail_first_404 = fail_first_model_404
        self._failed_404_once = False

    def generate_content(self, *, model: str, contents: list, config):
        self.calls.append({"model": model, "contents": contents, "config": config})

        if self._fail_first_404 and not self._failed_404_once:
            self._failed_404_once = True
            err = RuntimeError("404 NOT_FOUND: Model not available")
            err.code = 404  # type: ignore[attr-defined]
            raise err

        sys_inst = getattr(config, "system_instruction", "") or ""
        schema = getattr(config, "response_schema", None)

        # 1. Vision OCR estruturado de slides
        if schema is not None:
            items = []
            for entry in contents:
                if isinstance(entry, str) and entry.startswith("PÁGINA "):
                    pnum = int(entry.replace("PÁGINA ", "").rstrip(":"))
                    if pnum == 2:
                        items.append(
                            tw.SlideVisionItem(
                                numero_pagina=2,
                                texto_extraido="Crise Asmatica Grave -> PFE < 50% -> Sulfato de Magnesio IV",
                            )
                        )
                    else:
                        items.append(
                            tw.SlideVisionItem(
                                numero_pagina=pnum,
                                texto_extraido="SLIDE_SEM_TEXTO",
                            )
                        )
            return SimpleNamespace(parsed=items, text="")

        # 2. Priming automático (~35 termos)
        if "priming lexical" in sys_inst:
            terms = [f"termo_medico_{i}" for i in range(1, 36)]
            return SimpleNamespace(text="Aula de Medicina: " + ", ".join(terms))

        # 3. Fallback Gemini Audio
        return SimpleNamespace(
            text="dispneia paroxistica noturna e ortopneia alem de turgencia jugular patologica na prova."
        )


class TranscribeWorkerUnitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.sample_m4a_short = _synthesize_test_audio_bytes(duration_sec=2.0, ext=".m4a")
        cls.sample_m4a_long = _synthesize_test_audio_bytes(duration_sec=9.0, ext=".m4a")
        cls.sample_slides_pdf = _build_mixed_slides_pdf_bytes()

    def setUp(self) -> None:
        lg_mod.clear_registered_masks()

    def tearDown(self) -> None:
        lg_mod.clear_registered_masks()

    def test_pure_helpers_naming_priming_payload_and_natural_sort(self) -> None:
        self.assertEqual(tw.formatar_nome_saida("TFC Clínico - Asma"), "TFC Clínico - Asma (Resumo)")
        self.assertEqual(tw.formatar_nome_saida("TFC Clínico - Asma (resumo) "), "TFC Clínico - Asma (Resumo)")

        files = ["aula parte 10.m4a", "aula parte 2.m4a", "aula parte 1.m4a"]
        self.assertEqual(
            sorted(files, key=tw.natural_sort_key),
            ["aula parte 1.m4a", "aula parte 2.m4a", "aula parte 10.m4a"],
        )

        # Priming com cerca markdown e estouro de tamanho -> trunca na última vírgula <= max_chars
        huge_raw = "```text\n" + ", ".join(f"farmaco_especifico_{i}" for i in range(1, 80)) + "\n```"
        priming = tw.normalizar_prompt_whisper(huge_raw, "UNDB - LHM - Toxicologia", max_chars=220)
        self.assertTrue(priming.startswith("Aula de Medicina: farmaco_especifico_1"))
        self.assertLessEqual(len(priming), 220)
        self.assertFalse(priming.endswith(","))

        # Payload sanitiza vírgula em nomes de áudio originais
        payload = tw.montar_payload(
            "Texto transcrito.",
            "--- Slide 1 ---\nSlide A\n\n",
            ["parte 1, revisada.m4a", "parte 2.m4a"],
            3725.0,
        )
        self.assertIn("**AUDIOS_ORIGEM:**parte 1; revisada.m4a,parte 2.m4a", payload)
        self.assertIn("**DURACAO_TOTAL_DA_AULA:**1h 2m 5s", payload)

    def test_overlap_boundary_deduplication(self) -> None:
        c1 = "O paciente evolui com dispneia paroxística noturna e ortopneia."
        c2 = "Dispneia paroxística noturna e ortopneia, além de terceira bulha."
        merged = tw.mesclar_transcricoes_com_overlap([c1, c2])
        self.assertEqual(
            merged,
            "O paciente evolui com dispneia paroxística noturna e ortopneia. além de terceira bulha.",
        )

        # Quando não há repetição >= 3 palavras, nada é perdido
        c3 = "Primeira metade da frase"
        c4 = "segunda metade complementar."
        self.assertEqual(tw.mesclar_transcricoes_com_overlap([c3, c4]), f"{c3} {c4}")

    def test_ffmpeg_window_math_and_real_audio_slicing(self) -> None:
        # <= 20 min -> 1 fatia única
        self.assertEqual(tw.calcular_janelas_fatiamento(900.0), [(0.0, None)])

        # 1205s -> recua corte do bloco 0 para não deixar micro-fatia < 15s e manter ambos <= 1200s
        win_1205 = tw.calcular_janelas_fatiamento(1205.0, max_chunk_sec=1200.0, overlap_sec=5.0, min_tail_sec=15.0)
        self.assertEqual(len(win_1205), 2)
        s0, d0 = win_1205[0]
        s1, d1 = win_1205[1]
        assert d0 is not None
        self.assertLessEqual(d0, 1200.0)
        self.assertAlmostEqual((s0 + d0) - s1, 5.0, places=3)  # overlap exato de 5s
        self.assertGreaterEqual(1205.0 - s1, 15.0)
        self.assertIsNone(d1)

        # 2500s -> 3 fatias com passo 1195s e overlap 5s
        win_2500 = tw.calcular_janelas_fatiamento(2500.0, max_chunk_sec=1200.0, overlap_sec=5.0, min_tail_sec=15.0)
        self.assertEqual(win_2500, [(0.0, 1200.0), (1195.0, 1200.0), (2390.0, None)])

        # Fatiamento real com ffmpeg sobre áudio .m4a de 9s (max_chunk_sec=4.0, overlap=1.0, min_tail=1.5)
        with tempfile.TemporaryDirectory() as td:
            in_m4a = os.path.join(td, "aula.m4a")
            Path(in_m4a).write_bytes(self.sample_m4a_long)
            dur, slices = tw.preparar_fatias_audio_ffmpeg(
                in_m4a,
                os.path.join(td, "slices"),
                max_chunk_sec=4.0,
                overlap_sec=1.0,
            )
            self.assertGreater(dur, 8.5)
            self.assertEqual(len(slices), 3)
            for mp3_file in slices:
                self.assertTrue(os.path.isfile(mp3_file))
                self.assertGreater(os.path.getsize(mp3_file), 1000)

    def test_slides_extraction_pypdf_plus_selective_gemini_vision(self) -> None:
        fake_models = FakeGenAIModels(fail_first_model_404=True)
        gemini = tw.GeminiFlashClient(
            "AIzaSyFakeKeyForUnitTest1234567890",
            models=("gemini-404-unavailable", "gemini-2.5-flash"),
            genai_client=SimpleNamespace(models=fake_models),
            sleep_fn=lambda _: None,
        )

        with tempfile.TemporaryDirectory() as td:
            pdf_path = os.path.join(td, "slides.pdf")
            Path(pdf_path).write_bytes(self.sample_slides_pdf)
            extracted = tw.extrair_texto_slides_pdfs([pdf_path], gemini)

        # Páginas 1 e 4 extraídas via pypdf; Página 2 via Vision; Página 3 vazia omitida sem deslocar Slide 4!
        self.assertIn("--- Slide 1 ---", extracted)
        self.assertIn("--- Slide 2 ---", extracted)
        self.assertIn("Sulfato de Magnesio IV", extracted)
        self.assertNotIn("--- Slide 3 ---", extracted)
        self.assertIn("--- Slide 4 ---", extracted)
        self.assertIn("Brometo de Ipratropio", extracted)
        # Confirma que apenas páginas < 50 chars (2 e 3) foram enviadas ao Vision (1 lote após o 404 inicial)
        self.assertIn("gemini-404-unavailable", gemini._unavailable_models)

    def test_groq_whisper_and_automatic_gemini_audio_fallback_on_429(self) -> None:
        groq_attempts = 0

        def groq_handler(request: httpx.Request) -> httpx.Response:
            nonlocal groq_attempts
            groq_attempts += 1
            self.assertEqual(request.headers.get("authorization"), "Bearer gsk_FakeGroqSecretKey123456789012345")
            if groq_attempts == 1:
                return httpx.Response(
                    200,
                    json={"text": "Paciente com quadro classico de dispneia paroxistica noturna e ortopneia"},
                )
            # No 2º bloco simula exaustão horária da Groq (Retry-After alto -> abre circuit breaker imediato)
            return httpx.Response(
                429,
                headers={"retry-after": "180"},
                json={"error": {"message": "Rate limit reached for whisper-large-v3-turbo"}},
            )

        http_client = httpx.Client(transport=httpx.MockTransport(groq_handler))
        groq = tw.GroqWhisperClient(
            "gsk_FakeGroqSecretKey123456789012345",
            http_client=http_client,
            chunk_throttle_sec=0.0,
            sleep_fn=lambda _: None,
        )
        fake_models = FakeGenAIModels()
        gemini = tw.GeminiFlashClient(
            "AIzaSyFakeKeyForUnitTest1234567890",
            genai_client=SimpleNamespace(models=fake_models),
            sleep_fn=lambda _: None,
        )

        stats = tw.TranscribeBatchStats(turma="UNDB")
        with tempfile.TemporaryDirectory() as td:
            c1 = os.path.join(td, "c1.mp3")
            c2 = os.path.join(td, "c2.mp3")
            c3 = os.path.join(td, "c3.mp3")
            for p in (c1, c2, c3):
                Path(p).write_bytes(b"FAKE_MP3_BYTES_FOR_API_TEST")

            t1 = tw.transcrever_fatia_com_fallback(
                c1, prompt_whisper="Aula de Medicina: cardiologia", groq_client=groq, gemini_client=gemini, stats=stats
            )
            t2 = tw.transcrever_fatia_com_fallback(
                c2, prompt_whisper="Aula de Medicina: cardiologia", groq_client=groq, gemini_client=gemini, stats=stats
            )
            t3 = tw.transcrever_fatia_com_fallback(
                c3, prompt_whisper="Aula de Medicina: cardiologia", groq_client=groq, gemini_client=gemini, stats=stats
            )

        http_client.close()
        self.assertEqual(stats.fatias_groq, 1)
        self.assertEqual(stats.fatias_gemini_fallback, 2)
        # Circuit breaker impediu que o chunk 3 batesse novamente na Groq esgotada
        self.assertEqual(groq_attempts, 2)
        merged = tw.mesclar_transcricoes_com_overlap([t1, t2])
        self.assertIn("turgencia jugular patologica", merged)
        self.assertTrue(bool(t3))

    def test_hybrid_drive_orchestration_stabilization_webhook_and_d9_public_log_safety(self) -> None:
        log_stream = io.StringIO()
        os.environ["PUBLIC_LOG_SAFE"] = "true"
        logger = lg_mod.configure_safe_logging(stream=log_stream, logger_name="medhelp.test_p2_e2e")

        svc = FakeDriveServicePhase2()
        drive = PatchedDriveClient(svc, base_delay=0.0, sleep_fn=lambda _: None, logger=logger)

        # Simula JSON retrocompatível da Fase 1 (apenas transcricoes_base_id, sem entrada_audios_id explícito)
        base_undb = svc.add_item(
            name="Transcrições - UNDB",
            parent_id="root",
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            item_id="1BaseSecretFolderIdUNDB00001",
        )
        entrada_undb = svc.add_item(
            name="Entrada - UNDB",
            parent_id=base_undb,
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            item_id="1EntradaSecretFolderIdUNDB02",
        )
        txt_undb = svc.add_item(
            name="Transcricoes_Medicina - UNDB",
            parent_id=base_undb,
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            item_id="1TxtOutSecretFolderIdUNDB003",
        )

        folders_json = json.dumps(
            {
                "UNDB": {
                    "monitor": "João Gabriel R. Trovão",
                    "transcricoes_base_id": base_undb,
                    "resumos_prontos_id": "1ResumosSecretFolderIdUNDB04",
                }
            }
        )
        configs = tw.parse_turmas_from_folders_json(folders_json, drive_client=drive, target_turmas=["UNDB"])
        self.assertEqual(len(configs), 1)
        cfg = configs[0]
        self.assertEqual(cfg.entrada_audios_id, entrada_undb)
        self.assertEqual(cfg.transcricoes_txt_id, txt_undb)

        # Referência temporal: 2026-12-28T15:00:00Z
        now_epoch = tw.parse_drive_rfc3339("2026-12-28T15:00:00Z")
        assert now_epoch is not None

        # 1) Áudio solto recém-enviado há 2 min (< 5 min) -> DEVE aguardar estabilização
        recent_id = svc.add_item(
            name="TFC - UploadEmAndamento4G.m4a",
            parent_id=entrada_undb,
            content=self.sample_m4a_short,
            modified_time="2026-12-28T14:58:00Z",
        )

        # 2) Subpasta antiga (20 min), MAS com 2ª parte enviada há 1 min -> DEVE aguardar estabilização
        sub_uploading = svc.add_item(
            name="LHM - SubpastaAindaSubindo",
            parent_id=entrada_undb,
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            modified_time="2026-12-28T14:40:00Z",
        )
        svc.add_item(
            name="parte 1.m4a",
            parent_id=sub_uploading,
            content=self.sample_m4a_short,
            modified_time="2026-12-28T14:41:00Z",
        )
        svc.add_item(
            name="parte 2.m4a",
            parent_id=sub_uploading,
            content=self.sample_m4a_short,
            modified_time="2026-12-28T14:59:00Z",
        )

        # 3) Subpasta estabilizada apenas com PDF (0 áudios) -> ignorada e mantida intacta
        sub_only_pdf = svc.add_item(
            name="Tutoria - ApenasSlidesSemAudio",
            parent_id=entrada_undb,
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            modified_time="2026-12-28T14:00:00Z",
        )
        svc.add_item(
            name="slides.pdf",
            parent_id=sub_only_pdf,
            mime_type="application/pdf",
            content=self.sample_slides_pdf,
            modified_time="2026-12-28T14:00:00Z",
        )

        # 4) Áudio solto estabilizado (>= 5 min)
        loose_ok_id = svc.add_item(
            name="TFC Clínico - AsmaNomeSecretoAula.m4a",
            parent_id=entrada_undb,
            content=self.sample_m4a_short,
            modified_time="2026-12-28T14:45:00Z",
        )

        # 5) Subpasta composta estabilizada (2 partes fora de ordem natural + PDF com página escaneada)
        sub_ok_id = svc.add_item(
            name="LHM - DrogasSecretoPaciente",
            parent_id=entrada_undb,
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            modified_time="2026-12-28T14:30:00Z",
        )
        svc.add_item(
            name="gravacao parte 10.m4a",
            parent_id=sub_ok_id,
            content=self.sample_m4a_short,
            modified_time="2026-12-28T14:32:00Z",
        )
        svc.add_item(
            name="gravacao parte 2.m4a",
            parent_id=sub_ok_id,
            content=self.sample_m4a_short,
            modified_time="2026-12-28T14:31:00Z",
        )
        svc.add_item(
            name="Aula Slides.pdf",
            parent_id=sub_ok_id,
            mime_type="application/pdf",
            content=self.sample_slides_pdf,
            modified_time="2026-12-28T14:31:30Z",
        )

        def groq_ok_handler(req: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"text": "ConteudoSecretoTranscritoDoProfessor em sala de aula."})

        groq_http = httpx.Client(transport=httpx.MockTransport(groq_ok_handler))
        groq = tw.GroqWhisperClient(
            "gsk_SuperSecretGroqKey987654321012345",
            http_client=groq_http,
            chunk_throttle_sec=0.0,
            sleep_fn=lambda _: None,
            logger=logger,
        )
        gemini = tw.GeminiFlashClient(
            "AIzaSySuperSecretGeminiKey9876543210",
            genai_client=SimpleNamespace(models=FakeGenAIModels()),
            sleep_fn=lambda _: None,
            logger=logger,
        )

        stats = tw.processar_turma_drive(
            cfg,
            drive,
            groq,
            gemini,
            now_epoch=now_epoch,
            min_age_seconds=300,
            logger=logger,
        )
        groq_http.close()

        self.assertEqual(stats.processados, 2)
        self.assertEqual(stats.aguardando_estabilizacao, 2)
        self.assertEqual(stats.ignorados, 1)
        self.assertEqual(stats.falhas, 0)
        self.assertEqual(stats.fatias_groq, 3)  # 1 áudio solto + 2 partes na subpasta

        # Verifica itens retidos vs itens enviados à Lixeira após upload atômico
        self.assertFalse(svc.store[recent_id]["trashed"])
        self.assertFalse(svc.store[sub_uploading]["trashed"])
        self.assertFalse(svc.store[sub_only_pdf]["trashed"])
        self.assertTrue(svc.store[loose_ok_id]["trashed"])
        self.assertTrue(svc.store[sub_ok_id]["trashed"])

        # Verifica os 2 arquivos .txt gerados na pasta Transcricoes_Medicina
        generated_txts = [
            f
            for f in svc.store.values()
            if txt_undb in f["parents"] and not f["trashed"] and f["name"].endswith(".txt")
        ]
        self.assertEqual(len(generated_txts), 2)
        by_name = {f["name"]: f["content"].decode("utf-8") for f in generated_txts}

        self.assertIn("TFC Clínico - AsmaNomeSecretoAula (Resumo).txt", by_name)
        self.assertIn("Nenhum slide fornecido para esta aula.", by_name["TFC Clínico - AsmaNomeSecretoAula (Resumo).txt"])

        composite_txt = by_name["LHM - DrogasSecretoPaciente (Resumo).txt"]
        # Ordenação natural garantida: parte 2 antes de parte 10!
        self.assertIn("**AUDIOS_ORIGEM:**gravacao parte 2.m4a,gravacao parte 10.m4a", composite_txt)
        self.assertIn("[--- PAUSA NA GRAVAÇÃO / CONTINUAÇÃO DA AULA ---]", composite_txt)
        self.assertIn("--- Slide 1 ---", composite_txt)
        self.assertIn("--- Slide 2 ---", composite_txt)
        self.assertIn("--- Slide 4 ---", composite_txt)

        # Teste do Webhook GAS com redirect 302 (POST -> GET)
        webhook_url = "https://script.google.com/macros/s/AKfycbSecretDeploymentId123456/exec"
        echo_url = "https://script.googleusercontent.com/macros/echo?user_content_key=SecretEchoKey999"

        def gas_redirect_handler(req: httpx.Request) -> httpx.Response:
            if str(req.url) == webhook_url:
                self.assertEqual(req.method, "POST")
                body = json.loads(req.content.decode("utf-8"))
                self.assertEqual(body["token"], "WhSecretToken_999888")
                self.assertEqual(body["turmas"], ["UNDB"])
                return httpx.Response(302, headers={"Location": echo_url})
            if str(req.url) == echo_url:
                self.assertEqual(req.method, "GET")
                return httpx.Response(200, json={"status": "agendado", "mensagem": "Agendado"})
            return httpx.Response(404)

        with httpx.Client(transport=httpx.MockTransport(gas_redirect_handler), follow_redirects=True) as wh_http:
            ok = tw.acionar_webhook_transcricoes(
                webhook_url,
                webhook_secret="WhSecretToken_999888",
                turmas_processadas=["UNDB"],
                http_client=wh_http,
                logger=logger,
            )
        self.assertTrue(ok)

        # Auditoria rigorosa D9: NENHUM nome de aula, transcrição, chave, token, pasta ou URL pode constar no log público!
        public_logs = log_stream.getvalue()
        for forbidden in (
            "AsmaNomeSecretoAula",
            "DrogasSecretoPaciente",
            "ConteudoSecretoTranscritoDoProfessor",
            "1BaseSecretFolderIdUNDB00001",
            "1EntradaSecretFolderIdUNDB02",
            "1TxtOutSecretFolderIdUNDB003",
            "gsk_SuperSecretGroqKey",
            "AIzaSySuperSecretGeminiKey",
            "AKfycbSecretDeploymentId123456",
            "SecretEchoKey999",
            "WhSecretToken_999888",
            "script.google.com",
            "script.googleusercontent.com",
        ):
            self.assertNotIn(forbidden, public_logs)

    def test_workflow_yaml_integrity_and_symlink_mirror(self) -> None:
        wf_root = GIT_ROOT / ".github" / "workflows" / "transcribe_aulas.yml"
        wf_mirror = MEDHELP_ROOT / ".github" / "workflows" / "transcribe_aulas.yml"
        self.assertTrue(wf_root.is_file())
        self.assertTrue(wf_mirror.is_file())
        self.assertEqual(wf_root.resolve(), wf_mirror.resolve())

        content = wf_root.read_text(encoding="utf-8")
        for expected in (
            "transcribe_aulas",
            "workflow_dispatch:",
            "group: medhelp-transcribe-aulas-${{ matrix.turma }}",
            "image: ${{ needs.prepare.outputs.worker_image }}",
            "PUBLIC_LOG_SAFE: 'true'",
            "GROQ_API_KEY:",
            "GEMINI_API_KEY:",
            "GAS_WEBHOOK_TRANSCRICOES_URL:",
            "python3 -m transcribe_worker",
        ):
            self.assertIn(expected, content)

    def test_collision_with_pending_txt_preserves_new_audio_in_entrada(self) -> None:
        svc = FakeDriveServicePhase2()
        drive = PatchedDriveClient(svc, base_delay=0.0, sleep_fn=lambda _: None)

        entrada_id = svc.add_item(
            name="Entrada - UNDB",
            parent_id="root",
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            item_id="1EntradaColisao444000001",
        )
        txt_id = svc.add_item(
            name="Transcricoes_Medicina - UNDB",
            parent_id="root",
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            item_id="1TxtColisao4440000000002",
        )
        # .txt homonimo ja pendente na fila de resumos
        pending_txt_id = svc.add_item(
            name="TFC - Asma Aguda (Resumo).txt",
            parent_id=txt_id,
            mime_type="text/plain",
            content=("Transcricao anterior pendente ainda nao lida pelo GAS. " * 3).encode("utf-8"),
        )
        # Audio novo recem-estabilizado com o mesmo nome base
        audio_id = svc.add_item(
            name="TFC - Asma Aguda.m4a",
            parent_id=entrada_id,
            content=self.sample_m4a_short,
            modified_time="2026-12-28T14:00:00Z",
        )
        now_epoch = tw.parse_drive_rfc3339("2026-12-28T15:00:00Z")
        assert now_epoch is not None

        cfg = tw.TurmaTranscribeConfig(
            sigla="UNDB",
            monitor="João Gabriel R. Trovão",
            entrada_audios_id=entrada_id,
            transcricoes_txt_id=txt_id,
        )

        groq_calls = 0

        def groq_handler(_req: httpx.Request) -> httpx.Response:
            nonlocal groq_calls
            groq_calls += 1
            return httpx.Response(200, json={"text": "Nova gravacao transcrita com force."})

        groq_http = httpx.Client(transport=httpx.MockTransport(groq_handler))
        groq = tw.GroqWhisperClient(
            "gsk_FakeColisao444Key123456789012345",
            http_client=groq_http,
            chunk_throttle_sec=0.0,
            sleep_fn=lambda _: None,
        )
        gemini = tw.GeminiFlashClient(
            "AIzaSyFakeColisao444Key12345678901",
            genai_client=SimpleNamespace(models=FakeGenAIModels()),
            sleep_fn=lambda _: None,
        )

        try:
            # 1. Sem --force: colisao detectada -> audio NOVO mantido intacto na pasta de entrada!
            st_no_force = tw.processar_turma_drive(
                cfg,
                drive,
                groq,
                gemini,
                force=False,
                now_epoch=now_epoch,
                min_age_seconds=300,
            )
            self.assertEqual(st_no_force.processados, 0)
            self.assertEqual(st_no_force.ignorados, 1)
            self.assertEqual(st_no_force.falhas, 0)
            self.assertEqual(groq_calls, 0)
            self.assertFalse(
                svc.store[audio_id]["trashed"],
                "Audio novo NUNCA pode ser enviado a Lixeira em colisao de .txt!",
            )
            self.assertEqual(svc.store[audio_id]["parents"], [entrada_id])
            self.assertFalse(svc.store[pending_txt_id]["trashed"])

            # 2. Com --force: transcreve, substitui .txt atomicamente e so entao limpa entrada
            st_force = tw.processar_turma_drive(
                cfg,
                drive,
                groq,
                gemini,
                force=True,
                now_epoch=now_epoch,
                min_age_seconds=300,
            )
            self.assertEqual(st_force.processados, 1)
            self.assertEqual(st_force.falhas, 0)
            self.assertEqual(groq_calls, 1)
            self.assertTrue(svc.store[audio_id]["trashed"])
            self.assertTrue(svc.store[pending_txt_id]["trashed"])
        finally:
            groq_http.close()

    def test_gemini_flash_client_uses_type_adapter_and_http_timeout(self) -> None:
        from unittest import mock
        from pydantic import BaseModel

        # 1. Verifica http_options={"timeout": ...} ao instanciar genai.Client real
        with mock.patch.object(tw.genai, "Client") as mock_client_cls:
            tw.GeminiFlashClient("AIzaSyFakeTimeoutKey12345678901234")
            mock_client_cls.assert_called_once_with(
                api_key="AIzaSyFakeTimeoutKey12345678901234",
                http_options={"timeout": tw.GEMINI_HTTP_TIMEOUT_MS},
            )

        with mock.patch.object(tw.genai, "Client") as mock_client_cls:
            tw.GeminiFlashClient("AIzaSyFakeTimeoutKey12345678901234", http_timeout_ms=90_000)
            mock_client_cls.assert_called_once_with(
                api_key="AIzaSyFakeTimeoutKey12345678901234",
                http_options={"timeout": 90_000},
            )

        # 2. Verifica TypeAdapter(response_schema) com schema arbitrario (nao-SlideVisionItem) quando resp.parsed=None
        class CustomTopic(BaseModel):
            tema: str
            prioridade: int

        class _RawJsonModels:
            def __init__(self, raw_text: str) -> None:
                self._raw_text = raw_text

            def generate_content(self, *, model: str, contents: list, config):
                return SimpleNamespace(parsed=None, text=self._raw_text)

        gem_single = tw.GeminiFlashClient(
            "AIzaSyFakeAdapterKey12345678901234",
            genai_client=SimpleNamespace(
                models=_RawJsonModels('```json\n{"tema": "Choque Septico", "prioridade": 1}\n```')
            ),
            sleep_fn=lambda _: None,
        )
        res_single = gem_single._generate_with_cascade(
            ["teste"],
            system_instruction="sys",
            op_label="custom_single",
            response_schema=CustomTopic,
        )
        self.assertIsInstance(res_single, CustomTopic)
        self.assertEqual(res_single.tema, "Choque Septico")
        self.assertEqual(res_single.prioridade, 1)

        gem_list = tw.GeminiFlashClient(
            "AIzaSyFakeAdapterKey12345678901234",
            genai_client=SimpleNamespace(
                models=_RawJsonModels('[{"tema": "Asma", "prioridade": 2}, {"tema": "DPOC", "prioridade": 3}]')
            ),
            sleep_fn=lambda _: None,
        )
        res_list = gem_list._generate_with_cascade(
            ["teste"],
            system_instruction="sys",
            op_label="custom_list",
            response_schema=list[CustomTopic],
        )
        self.assertEqual(len(res_list), 2)
        self.assertEqual([x.tema for x in res_list], ["Asma", "DPOC"])

    def test_ffmpeg_seek_after_input_prevents_vbr_drift(self) -> None:
        from unittest import mock

        captured_cmds: list[list[str]] = []

        def _fake_run(cmd, **kwargs):
            captured_cmds.append(list(cmd))
            Path(cmd[-1]).write_bytes(b"ID3_FAKE_MP3_BYTES")
            return SimpleNamespace(returncode=0, stdout="", stderr="")

        with tempfile.TemporaryDirectory() as td:
            out_mp3 = os.path.join(td, "chunk.mp3")
            with mock.patch.object(tw.subprocess, "run", side_effect=_fake_run):
                tw._executar_ffmpeg_conversao(
                    "/tmp/vbr_recording.m4a",
                    out_mp3,
                    start_sec=1195.0,
                    duration_sec=1200.0,
                )

        self.assertEqual(len(captured_cmds), 1)
        cmd = captured_cmds[0]
        self.assertIn("-i", cmd)
        self.assertIn("-ss", cmd)
        self.assertLess(
            cmd.index("-i"),
            cmd.index("-ss"),
            "`-ss` DEVE vir apos `-i` para seek preciso sem drift em audios VBR!",
        )
        self.assertEqual(cmd[cmd.index("-ss") + 1], "1195.000")
        self.assertEqual(cmd[cmd.index("-t") + 1], "1200.000")

        # Validacao real com FFmpeg sobre um MP3 VBR (-q:a 4) de 9s fatiado em blocos de 4s com overlap de 1s
        with tempfile.TemporaryDirectory() as td:
            vbr_mp3 = os.path.join(td, "vbr_source.mp3")
            subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=frequency=440:duration=9.0",
                    "-c:a",
                    "libmp3lame",
                    "-q:a",
                    "4",
                    vbr_mp3,
                ],
                check=True,
                timeout=30,
            )
            dur, slices = tw.preparar_fatias_audio_ffmpeg(
                vbr_mp3,
                os.path.join(td, "vbr_slices"),
                max_chunk_sec=4.0,
                overlap_sec=1.0,
            )
            self.assertAlmostEqual(dur, 9.0, delta=0.25)
            self.assertEqual(len(slices), 3)
            # Bloco 0: ~4.0s, Bloco 1: ~4.0s, Bloco 2 (inicio 6.0s ate 9.0s): ~3.0s
            d0 = tw.obter_duracao_audio_segundos(slices[0])
            d1 = tw.obter_duracao_audio_segundos(slices[1])
            d2 = tw.obter_duracao_audio_segundos(slices[2])
            self.assertAlmostEqual(d0, 4.0, delta=0.25)
            self.assertAlmostEqual(d1, 4.0, delta=0.25)
            self.assertAlmostEqual(d2, 3.0, delta=0.25)


if __name__ == "__main__":
    unittest.main()
