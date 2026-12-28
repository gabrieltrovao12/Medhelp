from __future__ import annotations

import hashlib
import io
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

WORKERS_DIR = Path(__file__).resolve().parents[1]
MEDHELP_ROOT = WORKERS_DIR.parents[1]
GIT_ROOT = MEDHELP_ROOT.parent
if str(WORKERS_DIR) not in sys.path:
    sys.path.insert(0, str(WORKERS_DIR))

from google.auth.exceptions import RefreshError  # noqa: E402
from googleapiclient.errors import HttpError  # noqa: E402

import pdf_worker  # noqa: E402
from common import drive_client as dc_mod  # noqa: E402
from common import log_guard as lg_mod  # noqa: E402
from common import setup_oauth_refresh_token as oauth_setup  # noqa: E402


def _make_http_error(status: int, reason: str = "backendError", url: str = "") -> HttpError:
    resp = SimpleNamespace(status=status, reason=reason)
    payload = {
        "error": {
            "code": status,
            "message": f"Error {status}: {reason} on {url}",
            "errors": [{"reason": reason, "message": reason}],
        }
    }
    return HttpError(resp, json.dumps(payload).encode("utf-8"), uri=url or "https://www.googleapis.com/drive/v3/files/1SecretFileId123456789")


class LogGuardTests(unittest.TestCase):
    def setUp(self) -> None:
        lg_mod.clear_registered_masks()

    def tearDown(self) -> None:
        lg_mod.clear_registered_masks()

    def test_register_json_masks_emits_github_masks_and_preserves_public_siglas(self) -> None:
        buf = io.StringIO()
        folders_json = json.dumps(
            {
                "UNDB": {
                    "monitor": "João Gabriel R. Trovão",
                    "resumos_prontos_id": "1QnAfngespsRRQfEHouqcXq1x2MTxgPa6",
                    "pdfs_premium_id": "1PdfFolderSecretIdUNDB9999999",
                    "resumos_arquivados_id": "1ArqFolderSecretIdUNDB8888888",
                }
            },
            indent=2,
        )
        lg_mod.register_json_masks(folders_json, emit_github_mask=True, mask_stream=buf)

        mask_out = buf.getvalue()
        self.assertIn("::add-mask::1QnAfngespsRRQfEHouqcXq1x2MTxgPa6", mask_out)
        self.assertIn("::add-mask::1PdfFolderSecretIdUNDB9999999", mask_out)
        self.assertNotIn("::add-mask::UNDB\n", mask_out)

        sample = (
            "[UNDB] Listando pasta 1QnAfngespsRRQfEHouqcXq1x2MTxgPa6 e "
            "gravando em 1PdfFolderSecretIdUNDB9999999"
        )
        cleaned = lg_mod.sanitize_text(sample)
        self.assertIn("[UNDB]", cleaned)
        self.assertNotIn("1QnAfngespsRRQfEHouqcXq1x2MTxgPa6", cleaned)
        self.assertNotIn("1PdfFolderSecretIdUNDB9999999", cleaned)

    def test_redacts_tokens_api_keys_and_drive_urls(self) -> None:
        raw = (
            "Header Authorization: Bearer ya29.a0AfB_byC1234567890abcdef "
            "refresh=1//0gSecretRefreshTokenValue123456789 "
            "gemini=AIzaSyD-FakeKey12345678901234567890 "
            "groq=gsk_abcdefghijklmnopqrstuvwxyz123456 "
            "pat=github_pat_11ABCDEFG01234567890123456789 "
            "url1=https://drive.google.com/drive/folders/1QnAfngespsRRQfEHouqcXq1x2MTxgPa6 "
            "url2=https://www.googleapis.com/upload/drive/v3/files/1AbCdEfGhIjKlMnOpQrStUv?uploadType=multipart "
            "q=\"'1QnAfngespsRRQfEHouqcXq1x2MTxgPa6' in parents\""
        )
        cleaned = lg_mod.sanitize_text(raw)
        for forbidden in (
            "ya29.",
            "1//0gSecret",
            "AIzaSyD",
            "gsk_abcdef",
            "github_pat_",
            "drive.google.com",
            "googleapis.com/upload/drive",
            "1QnAfngespsRRQfEHouqcXq1x2MTxgPa6",
        ):
            self.assertNotIn(forbidden, cleaned)

    def test_sanitize_http_error_strips_uri_and_file_ids(self) -> None:
        err = _make_http_error(
            403,
            reason="userRateLimitExceeded",
            url="https://www.googleapis.com/drive/v3/files/1SuperSecretDriveId987654321",
        )
        summary = lg_mod.sanitize_exception(err)
        self.assertEqual(summary, "HttpError(status=403, reason=userRateLimitExceeded)")
        self.assertNotIn("1SuperSecretDriveId987654321", summary)

    def test_logger_formatter_scrubs_stack_traces(self) -> None:
        stream = io.StringIO()
        lg_mod.register_mask("SUPER_SECRET_VALUE_999", emit_github_mask=False)
        logger = lg_mod.configure_safe_logging(stream=stream, logger_name="medhelp.test_logger")
        try:
            raise RuntimeError("Falha com token SUPER_SECRET_VALUE_999 e https://drive.google.com/file/d/1234567890abcdef")
        except RuntimeError:
            logger.exception("Exceção capturada")

        logged = stream.getvalue()
        self.assertNotIn("SUPER_SECRET_VALUE_999", logged)
        self.assertNotIn("drive.google.com", logged)
        self.assertIn("[REDACTED]", logged)


class FakeRequest:
    def __init__(self, fn):
        self._fn = fn

    def execute(self):
        return self._fn()


class InMemoryDriveService:
    """Simulador fiel da Google Drive API v3 para testes unitários determinísticos."""

    def __init__(self) -> None:
        self.store: dict[str, dict] = {}
        self._seq = 1
        self.transient_failures_remaining = 0
        self.transient_error_factory = lambda: _make_http_error(503, "backendError")
        self.corrupt_next_upload_md5 = False

    def add_seeded_file(
        self,
        *,
        name: str,
        parent_id: str,
        content: bytes = b"",
        mime_type: str = "text/markdown",
        file_id: str | None = None,
    ) -> str:
        fid = file_id or f"1FakeDriveId_{self._seq:016d}"
        self._seq += 1
        self.store[fid] = {
            "id": fid,
            "name": name,
            "mimeType": mime_type,
            "parents": [parent_id],
            "trashed": False,
            "content": content,
            "size": str(len(content)),
            "md5Checksum": hashlib.md5(content).hexdigest(),
            "modifiedTime": f"2026-12-28T12:00:{self._seq % 60:02d}Z",
        }
        return fid

    def _maybe_fail(self) -> None:
        if self.transient_failures_remaining > 0:
            self.transient_failures_remaining -= 1
            raise self.transient_error_factory()

    def about(self):
        svc = self

        class _About:
            def get(self, fields: str = ""):
                def _exec():
                    svc._maybe_fail()
                    return {"user": {"displayName": "Medhelp Tester", "emailAddress": "tester@example.com"}}

                return FakeRequest(_exec)

        return _About()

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
                    svc._maybe_fail()
                    # Parser simples das cláusulas usadas pelo DriveClient
                    items = []
                    for f in svc.store.values():
                        if "trashed = false" in q and f["trashed"]:
                            continue
                        # parent check
                        parent_ok = True
                        for pid in f["parents"]:
                            if f"'{pid}' in parents" in q:
                                parent_ok = True
                                break
                        else:
                            parent_ok = False
                        if "' in parents" in q and not parent_ok:
                            continue

                        if "name = '" in q:
                            # Extrai literal de name = '...'
                            start = q.index("name = '") + len("name = '")
                            buf = []
                            i = start
                            while i < len(q):
                                if q[i] == "\\" and i + 1 < len(q):
                                    buf.append(q[i + 1])
                                    i += 2
                                    continue
                                if q[i] == "'":
                                    break
                                buf.append(q[i])
                                i += 1
                            expected_name = "".join(buf)
                            if f["name"] != expected_name:
                                continue

                        if "mimeType = '" in q:
                            start = q.index("mimeType = '") + len("mimeType = '")
                            end = q.index("'", start)
                            if f["mimeType"] != q[start:end]:
                                continue

                        items.append(dict(f))

                    # Simula paginação com pageSize=2 se pageToken for testado
                    start_idx = int(pageToken) if pageToken else 0
                    slice_items = items[start_idx : start_idx + pageSize]
                    next_tok = str(start_idx + pageSize) if (start_idx + pageSize) < len(items) else None
                    out = {"files": slice_items}
                    if next_tok:
                        out["nextPageToken"] = next_tok
                    return out

                return FakeRequest(_exec)

            def get(self, fileId: str, fields: str = "", supportsAllDrives: bool = False):
                assert supportsAllDrives is True

                def _exec():
                    svc._maybe_fail()
                    if fileId not in svc.store:
                        raise _make_http_error(404, "notFound")
                    return dict(svc.store[fileId])

                return FakeRequest(_exec)

            def get_media(self, fileId: str, supportsAllDrives: bool = False):
                assert supportsAllDrives is True
                return SimpleNamespace(file_id=fileId)

            def create(self, body: dict, media_body=None, fields: str = "", supportsAllDrives: bool = False):
                assert supportsAllDrives is True

                def _exec():
                    svc._maybe_fail()
                    raw = b""
                    mime = body.get("mimeType", "application/octet-stream")
                    if media_body is not None:
                        with open(media_body._filename, "rb") as fh:
                            raw = fh.read()
                        mime = media_body.mimetype()
                    fid = svc.add_seeded_file(
                        name=body["name"],
                        parent_id=(body.get("parents") or ["root"])[0],
                        content=raw,
                        mime_type=mime,
                    )
                    created = dict(svc.store[fid])
                    if svc.corrupt_next_upload_md5:
                        svc.corrupt_next_upload_md5 = False
                        created["md5Checksum"] = "00000000000000000000000000000000"
                    return created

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
                assert supportsAllDrives is True

                def _exec():
                    svc._maybe_fail()
                    if fileId not in svc.store:
                        raise _make_http_error(404, "notFound")
                    rec = svc.store[fileId]
                    if body and "trashed" in body:
                        rec["trashed"] = bool(body["trashed"])
                    if removeParents:
                        for rp in removeParents.split(","):
                            if rp in rec["parents"]:
                                rec["parents"].remove(rp)
                    if addParents and addParents not in rec["parents"]:
                        rec["parents"].append(addParents)
                    return dict(rec)

                return FakeRequest(_exec)

        return _Files()


class DriveClientTests(unittest.TestCase):
    def setUp(self) -> None:
        lg_mod.clear_registered_masks()
        self.fake_service = InMemoryDriveService()
        self.client = dc_mod.DriveClient(
            self.fake_service,
            max_retries=4,
            base_delay=0.0,
            sleep_fn=lambda _: None,
        )

    def test_oauth_credentials_validation_and_refresh_error(self) -> None:
        with self.assertRaises(dc_mod.DriveAuthConfigError):
            dc_mod.build_oauth_credentials_from_env(env={})

        env = {
            "GDRIVE_CLIENT_ID": "123456789-abc.apps.googleusercontent.com",
            "GDRIVE_CLIENT_SECRET": "GOCSPX-TestClientSecret12345",
            "GDRIVE_REFRESH_TOKEN": "1//0gTestRefreshTokenValue123456789",
        }
        with mock.patch.object(
            dc_mod.Credentials,
            "refresh",
            side_effect=RefreshError("invalid_grant: Token has been expired or revoked."),
        ):
            with self.assertRaises(dc_mod.DriveAuthError) as ctx:
                dc_mod.build_oauth_credentials_from_env(env=env, auth_request=object(), base_delay=0.0)
            self.assertIn("In Production", str(ctx.exception))

    def test_retry_classifier_distinguishes_rate_limit_from_quota_and_local_fs(self) -> None:
        self.assertTrue(dc_mod.is_retryable_drive_exception(_make_http_error(429, "rateLimitExceeded")))
        self.assertTrue(dc_mod.is_retryable_drive_exception(_make_http_error(503, "backendError")))
        self.assertTrue(dc_mod.is_retryable_drive_exception(_make_http_error(403, "userRateLimitExceeded")))
        self.assertFalse(dc_mod.is_retryable_drive_exception(_make_http_error(403, "storageQuotaExceeded")))
        self.assertFalse(dc_mod.is_retryable_drive_exception(_make_http_error(404, "notFound")))
        self.assertFalse(dc_mod.is_retryable_drive_exception(FileNotFoundError("missing.pdf")))

    def test_execute_with_retry_recovers_from_transient_503(self) -> None:
        self.fake_service.add_seeded_file(name="Aula 1.md", parent_id="FOLDER_RESUMOS_123456")
        self.fake_service.transient_failures_remaining = 2
        files = self.client.list_files("FOLDER_RESUMOS_123456", name_suffix=".md")
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0]["name"], "Aula 1.md")

    def test_upload_file_atomic_swaps_old_version_and_aborts_on_corruption(self) -> None:
        folder_id = "1PdfDestFolder_1234567890"
        old_id = self.fake_service.add_seeded_file(
            name="TFC - Asma (resumo).pdf",
            parent_id=folder_id,
            content=b"%PDF-1.4 old valid content" + b"X" * 1500,
            mime_type="application/pdf",
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            tiny_pdf = os.path.join(tmpdir, "tiny.pdf")
            Path(tiny_pdf).write_bytes(b"%PDF-too-small")
            with self.assertRaises(dc_mod.DriveIntegrityError):
                self.client.upload_file_atomic(tiny_pdf, folder_id, "TFC - Asma (resumo).pdf")

            valid_pdf = os.path.join(tmpdir, "valid.pdf")
            payload = b"%PDF-1.7 new premium content\n" + (b"A" * 2048)
            Path(valid_pdf).write_bytes(payload)

            # Simula corrupção de MD5 no trânsito: deve descartar o novo e preservar o antigo!
            self.fake_service.corrupt_next_upload_md5 = True
            with self.assertRaises(dc_mod.DriveIntegrityError):
                self.client.upload_file_atomic(valid_pdf, folder_id, "TFC - Asma (resumo).pdf")
            self.assertFalse(self.fake_service.store[old_id]["trashed"], "PDF antigo íntegro não pode ser apagado se o novo corrompeu!")

            # Upload íntegro: cria novo, valida MD5 e move o antigo para lixeira
            created = self.client.upload_file_atomic(valid_pdf, folder_id, "TFC - Asma (resumo).pdf")
            self.assertTrue(self.fake_service.store[old_id]["trashed"])
            self.assertFalse(self.fake_service.store[created["id"]]["trashed"])


class SetupOAuthUtilityTests(unittest.TestCase):
    def test_load_oauth_client_credentials_and_0600_env_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            json_path = Path(tmpdir) / "oauth.json"
            json_path.write_text(
                json.dumps(
                    {
                        "installed": {
                            "client_id": "cid-123.apps.googleusercontent.com",
                            "client_secret": "GOCSPX-secret-xyz",
                        }
                    }
                ),
                encoding="utf-8",
            )
            cfg, cid, csec = oauth_setup.load_oauth_client_credentials(json_path)
            self.assertEqual(cid, "cid-123.apps.googleusercontent.com")
            self.assertEqual(csec, "GOCSPX-secret-xyz")
            self.assertIn("installed", cfg)

            env_out = Path(tmpdir) / "secrets.env"
            oauth_setup.write_private_env_file(
                env_out,
                client_id=cid,
                client_secret=csec,
                refresh_token="1//refresh_xyz",
                folders_map={"UNDB": {"resumos_prontos_id": "123"}},
            )
            mode = stat.S_IMODE(os.stat(env_out).st_mode)
            self.assertEqual(mode, 0o600)

    def test_discover_turma_folders_resolves_siblings(self) -> None:
        svc = InMemoryDriveService()
        # Semeia pastas UNDB e CEUMA
        svc.store["1QnAfngespsRRQfEHouqcXq1x2MTxgPa6"] = {
            "id": "1QnAfngespsRRQfEHouqcXq1x2MTxgPa6",
            "name": "Resumos_Prontos - UNDB",
            "mimeType": dc_mod.FOLDER_MIME_TYPE,
            "parents": ["1ParentTranscricoesUNDB0000"],
            "trashed": False,
        }
        svc.add_seeded_file(
            name="PDFs_Premium - UNDB",
            parent_id="1ParentTranscricoesUNDB0000",
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1PdfsUNDBFound000000000000",
        )
        svc.add_seeded_file(
            name="Arquivados - UNDB",
            parent_id="1ParentTranscricoesUNDB0000",
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1ArqUNDBFound0000000000000",
        )
        svc.store["1mU2kiF4kLiascykOTXL0Ul0L4qrDY6mT"] = {
            "id": "1mU2kiF4kLiascykOTXL0Ul0L4qrDY6mT",
            "name": "Resumos_Prontos - CEUMA",
            "mimeType": dc_mod.FOLDER_MIME_TYPE,
            "parents": ["1ParentTranscricoesCEUMA000"],
            "trashed": False,
        }

        client = dc_mod.DriveClient(svc, base_delay=0.0, sleep_fn=lambda _: None)
        discovered = oauth_setup.discover_turma_folders(client, svc, create_missing=True)
        self.assertEqual(discovered["UNDB"]["pdfs_premium_id"], "1PdfsUNDBFound000000000000")
        self.assertEqual(discovered["UNDB"]["resumos_arquivados_id"], "1ArqUNDBFound0000000000000")
        self.assertTrue(discovered["CEUMA"]["pdfs_premium_id"].startswith("1FakeDriveId_"))


class PdfWorkerEngineAndOrchestrationTests(unittest.TestCase):
    def setUp(self) -> None:
        lg_mod.clear_registered_masks()

    def test_css_template_matches_colab_notebook_byte_for_byte(self) -> None:
        nb_path = MEDHELP_ROOT / "scripts" / "colab" / "colab_gerador_pdf_premium.ipynb"
        nb = json.loads(nb_path.read_text(encoding="utf-8"))
        cell4_src = "".join(nb["cells"][4]["source"])
        namespace: dict = {}
        # Extrai apenas a atribuição literal de CSS_PREMIUM_TEMPLATE da Célula 4
        marker = 'CSS_PREMIUM_TEMPLATE = """'
        start = cell4_src.index(marker)
        end = cell4_src.index('"""\n\nTAMANHO_MINIMO_PDF_BYTES', start) + 3
        exec(cell4_src[start:end], namespace)
        self.assertEqual(
            pdf_worker.CSS_PREMIUM_TEMPLATE,
            namespace["CSS_PREMIUM_TEMPLATE"],
            "CSS_PREMIUM_TEMPLATE em pdf_worker.py divergiu do colab_gerador_pdf_premium.ipynb!",
        )

    def test_normalizar_nome_pdf_idempotency(self) -> None:
        cases = {
            "TFC - Asma.md": "TFC - Asma (resumo).pdf",
            "TFC - Asma (resumo).md": "TFC - Asma (resumo).pdf",
            "LHM - Sutura (Resumo).PDF.MD": "LHM - Sutura (resumo).pdf",
            "Conferência - Dor Aguda (RESUMO).md": "Conferência - Dor Aguda (resumo).pdf",
        }
        for raw, expected in cases.items():
            self.assertEqual(pdf_worker.normalizar_nome_pdf(raw), expected)

    def test_markdown_to_html_preserves_fluxo_blockquote_checklist_tables_and_code(self) -> None:
        sample_md = """# TFC - Insuficiência Cardíaca

> **Aula Sugerida:** [IC Aguda — Estratégia MED](https://www.youtube.com/watch?v=abc123def45)

## 1. Assuntos que vão cair na prova
Parágrafo colado antes de lista:
- Critérios de Framingham (Slide 3)
  - Dispneia paroxística noturna (subitem com 2 espaços)
- Classificação hemodinâmica (Slide 5)

## 2. Resumo Teórico
- **Conceito-chave:** Queda do débito cardíaco ativa sistema neuro-humoral.

Baixo Débito -> Ativação SRAA -> Vasoconstrição -> Remodelamento Ventricular

Tabela colada logo abaixo de parágrafo:
| Perfil | Congestão | Baixa Perfusão |
| :--- | :---: | :---: |
| Quente e Úmido (B) | Sim | Não |
| Frio e Úmido (C) | Sim | Sim |

```python
# Código fenced não deve virar lista nem fluxo
a -> b -> c
  - manter_recuo_2_espacos
```

## 3. Conduta
> **Conduta Geral:** Perfil B exige vasodilatador + diurético de alça EV.

## 4. Checklist de Domínio (Autoavaliação)
- [ ] Sei diferenciar perfil B de perfil C na emergência.
- [x] Domino indicação de inotrópico no choque cardiogênico.
"""
        html = pdf_worker.converter_markdown_para_html_completo(sample_md)

        # 1. Fluxo visual
        self.assertIn('<div class="fluxo">', html)
        self.assertEqual(html.count('<span class="passo">'), 4)
        self.assertEqual(html.count('<span class="seta">→</span>'), 3)

        # 2. Tabela colada corrigida e renderizada
        self.assertIn("<table>", html)
        self.assertIn("<thead>", html)
        self.assertIn("Quente e Úmido (B)", html)

        # 3. Sublista com 2 espaços convertida em <ul> aninhado real
        self.assertIn("<ul>\n<li>Dispneia paroxística noturna", html)

        # 4. Blockquote de conduta preservado
        self.assertIn("<blockquote>", html)
        self.assertIn("<strong>Conduta Geral:</strong>", html)

        # 5. Checklist vetorial sem afetar listas normais
        self.assertIn('<ul class="checklist">', html)
        self.assertIn('<span class="checkbox-box"></span>Sei diferenciar', html)
        self.assertIn('<span class="checkbox-box checkbox-box-checked"></span>Domino indicação', html)

        # 6. Fenced code block intacto
        self.assertIn("a -&gt; b -&gt; c", html)
        self.assertIn("  - manter_recuo_2_espacos", html)

    def test_bi_turma_orchestration_atomic_archive_and_public_log_safety(self) -> None:
        svc = InMemoryDriveService()
        undb_cfg = pdf_worker.TurmaPdfConfig(
            sigla="UNDB",
            monitor="João Gabriel R. Trovão",
            resumos_prontos_id="1ResumosSecretUNDB00000001",
            pdfs_premium_id="1PdfsSecretUNDB00000000002",
            resumos_arquivados_id="1ArqSecretUNDB000000000003",
        )
        ceuma_cfg = pdf_worker.TurmaPdfConfig(
            sigla="CEUMA",
            monitor="Gabriel Torquato",
            resumos_prontos_id="1ResumosSecretCEUMA0000011",
            pdfs_premium_id="1PdfsSecretCEUMA0000000012",
            resumos_arquivados_id="1ArqSecretCEUMA0000000013",
        )

        # UNDB: 1 novo .md válido, 1 .md cujo PDF já existe íntegro, 1 .md que falhará na renderização
        id_novo = svc.add_seeded_file(
            name="NomeSensivelPaciente_Aula1 (resumo).md",
            parent_id=undb_cfg.resumos_prontos_id,
            content="# Aula 1\n\nConteúdo confidencial do resumo médico.".encode("utf-8"),
        )
        id_ja_existe = svc.add_seeded_file(
            name="TFC - Ja Processado (resumo).md",
            parent_id=undb_cfg.resumos_prontos_id,
            content="# Ja existe".encode("utf-8"),
        )
        svc.add_seeded_file(
            name="TFC - Ja Processado (resumo).pdf",
            parent_id=undb_cfg.pdfs_premium_id,
            content=b"%PDF-1.7 existing valid pdf" + (b"Z" * 2000),
            mime_type="application/pdf",
        )
        id_falha = svc.add_seeded_file(
            name="TFC - Falha Render (resumo).md",
            parent_id=undb_cfg.resumos_prontos_id,
            content="# VAI_FALHAR".encode("utf-8"),
        )

        # CEUMA: 1 resumo com PDF antigo corrompido (0 bytes -> deve regerar e substituir!)
        id_ceuma = svc.add_seeded_file(
            name="CEUMA - LHM - Exame Fisico (resumo).md",
            parent_id=ceuma_cfg.resumos_prontos_id,
            content="# Exame Físico\n\nA -> B -> C".encode("utf-8"),
        )
        id_pdf_zero_bytes = svc.add_seeded_file(
            name="CEUMA - LHM - Exame Fisico (resumo).pdf",
            parent_id=ceuma_cfg.pdfs_premium_id,
            content=b"",  # 0 bytes corrompido!
            mime_type="application/pdf",
        )

        # Mock do download_file_bytes na camada DriveClient usando o store em memória
        client = dc_mod.DriveClient(svc, base_delay=0.0, sleep_fn=lambda _: None)
        client.download_file_bytes = lambda fid: svc.store[fid]["content"]  # type: ignore[method-assign]

        rendered_monitors: list[str] = []

        def fake_renderer(md_text: str, out_path: str, monitor_nome: str) -> int:
            if "VAI_FALHAR" in md_text:
                raise RuntimeError("Erro simulado WeasyPrint para NomeSensivelPaciente")
            rendered_monitors.append(monitor_nome)
            html_check = pdf_worker.converter_markdown_para_html_completo(md_text)
            assert "<html" in html_check
            data = b"%PDF-1.7 simulated weasyprint output\n" + (b"P" * 2048)
            Path(out_path).write_bytes(data)
            return len(data)

        log_stream = io.StringIO()
        for fid_mask in (
            undb_cfg.resumos_prontos_id,
            undb_cfg.pdfs_premium_id,
            undb_cfg.resumos_arquivados_id,
            ceuma_cfg.resumos_prontos_id,
            ceuma_cfg.pdfs_premium_id,
            ceuma_cfg.resumos_arquivados_id,
        ):
            lg_mod.register_mask(fid_mask, emit_github_mask=False)
        logger = lg_mod.configure_safe_logging(stream=log_stream, logger_name="medhelp.test_pdf_worker")

        st_undb = pdf_worker.processar_turma_drive(undb_cfg, client, fake_renderer, logger=logger)
        st_ceuma = pdf_worker.processar_turma_drive(ceuma_cfg, client, fake_renderer, logger=logger)

        self.assertEqual((st_undb.processados, st_undb.ignorados, st_undb.falhas), (1, 1, 1))
        self.assertEqual((st_ceuma.processados, st_ceuma.ignorados, st_ceuma.falhas), (1, 0, 0))
        self.assertEqual(rendered_monitors, ["João Gabriel R. Trovão", "Gabriel Torquato"])

        # Verifica movimentação atômica (D7):
        self.assertEqual(svc.store[id_novo]["parents"], [undb_cfg.resumos_arquivados_id])
        self.assertEqual(svc.store[id_ja_existe]["parents"], [undb_cfg.resumos_arquivados_id])
        self.assertEqual(
            svc.store[id_falha]["parents"],
            [undb_cfg.resumos_prontos_id],
            "Resumo que falhou jamais pode ser movido para Arquivados!",
        )
        self.assertEqual(svc.store[id_ceuma]["parents"], [ceuma_cfg.resumos_arquivados_id])
        self.assertTrue(svc.store[id_pdf_zero_bytes]["trashed"], "PDF antigo de 0 bytes deveria ser substituído!")

        # Auditoria de blindagem de logs públicos (D9):
        logs_publicos = log_stream.getvalue()
        for segredo_ou_nome in (
            "NomeSensivelPaciente",
            "Conteúdo confidencial",
            "1ResumosSecretUNDB00000001",
            "1PdfsSecretUNDB00000000002",
            "1ArqSecretUNDB000000000003",
            "1ResumosSecretCEUMA0000011",
        ):
            self.assertNotIn(segredo_ou_nome, logs_publicos)

    def test_resolve_target_turmas_priority(self) -> None:
        self.assertEqual(pdf_worker.resolve_target_turmas("CEUMA", env={}), ["CEUMA"])
        self.assertEqual(
            pdf_worker.resolve_target_turmas(None, env={"INPUT_TURMA": "TODAS", "DISPATCH_TURMAS_JSON": '["UNDB"]'}),
            ["UNDB"],
        )
        self.assertEqual(
            pdf_worker.resolve_target_turmas(None, env={"INPUT_TURMA": "TODAS", "DISPATCH_TURMAS_JSON": "null"}),
            ["UNDB", "CEUMA"],
        )


class InfrastructureFilesTests(unittest.TestCase):
    def test_workflows_and_dockerfile_exist_and_reference_correct_repo_paths(self) -> None:
        wf_dir = GIT_ROOT / ".github" / "workflows"
        build_yml = (wf_dir / "build_worker_image.yml").read_text(encoding="utf-8")
        pdf_yml = (wf_dir / "pdf_premium.yml").read_text(encoding="utf-8")
        dockerfile = (WORKERS_DIR / "Dockerfile").read_text(encoding="utf-8")

        self.assertIn("context: ./medhelp/scripts/workers", build_yml)
        self.assertIn("file: ./medhelp/scripts/workers/Dockerfile", build_yml)
        self.assertIn("packages: write", build_yml)

        self.assertIn("gerar_pdf_premium", pdf_yml)
        self.assertIn("workflow_dispatch:", pdf_yml)
        self.assertIn("working-directory: medhelp/scripts/workers", pdf_yml)
        self.assertIn("cancel-in-progress: false", pdf_yml)
        self.assertIn("ghcr.io/gabrieltrovao12/medhelp-worker:latest", pdf_yml)

        self.assertIn('org.opencontainers.image.source="https://github.com/gabrieltrovao12/Medhelp"', dockerfile)
        self.assertIn("PlayfairDisplay", dockerfile)
        self.assertIn("Inter", dockerfile)
        self.assertIn("weasyprint", (WORKERS_DIR / "requirements.txt").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
