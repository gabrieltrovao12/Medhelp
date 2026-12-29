from __future__ import annotations

import errno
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
        self.assertNotIn('::add-mask::"UNDB": {', mask_out)
        self.assertNotIn('::add-mask::"resumos_prontos_id":', mask_out)
        self.assertNotIn('::add-mask::"monitor":', mask_out)
        self.assertEqual(len([ln for ln in mask_out.splitlines() if ln.startswith("::add-mask::")]), 3)

        sample = (
            "[UNDB] Listando pasta 1QnAfngespsRRQfEHouqcXq1x2MTxgPa6 e "
            "gravando em 1PdfFolderSecretIdUNDB9999999"
        )
        cleaned = lg_mod.sanitize_text(sample)
        self.assertIn("[UNDB]", cleaned)
        self.assertNotIn("1QnAfngespsRRQfEHouqcXq1x2MTxgPa6", cleaned)
        self.assertNotIn("1PdfFolderSecretIdUNDB9999999", cleaned)

    def test_register_json_masks_invalid_json_falls_back_safely(self) -> None:
        buf = io.StringIO()
        lg_mod.register_json_masks("not_json_secret_value_123", emit_github_mask=True, mask_stream=buf)
        self.assertIn("::add-mask::not_json_secret_value_123", buf.getvalue())
        self.assertEqual(lg_mod.sanitize_text("leak not_json_secret_value_123"), "leak [REDACTED]")

    def test_redacts_tokens_api_keys_and_drive_urls(self) -> None:
        raw = (
            "Header Authorization: Bearer ya29.a0AfB_byC1234567890abcdef "
            "x-goog-api-key: FakeHeaderKey1234567890 "
            "refresh=1//0gSecretRefreshTokenValue123456789 "
            "gemini=AIzaSyD-FakeKey12345678901234567890 "
            "groq=gsk_abcdefghijklmnopqrstuvwxyz123456 "
            "pat=github_pat_11ABCDEFG01234567890123456789 "
            "url1=https://drive.google.com/drive/folders/1QnAfngespsRRQfEHouqcXq1x2MTxgPa6 "
            "url2=https://www.googleapis.com/upload/drive/v3/files/1AbCdEfGhIjKlMnOpQrStUv?uploadType=multipart "
            "url3=https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key=ABC123 "
            "url4=https://files.googleapis.com/v1/files/secret_file_ref_987654 "
            "url5=https://api.groq.com/openai/v1/audio/transcriptions "
            "q=\"'1QnAfngespsRRQfEHouqcXq1x2MTxgPa6' in parents\""
        )
        cleaned = lg_mod.sanitize_text(raw)
        for forbidden in (
            "ya29.",
            "FakeHeaderKey1234567890",
            "1//0gSecret",
            "AIzaSyD",
            "gsk_abcdef",
            "github_pat_",
            "drive.google.com",
            "googleapis.com/upload/drive",
            "generativelanguage.googleapis.com",
            "files.googleapis.com",
            "api.groq.com",
            "ABC123",
            "secret_file_ref_987654",
            "1QnAfngespsRRQfEHouqcXq1x2MTxgPa6",
        ):
            self.assertNotIn(forbidden, cleaned)
        self.assertIn("[GEMINI_API_URL_REDACTED]", cleaned)
        self.assertIn("[FILES_API_URL_REDACTED]", cleaned)
        self.assertIn("[GROQ_API_URL_REDACTED]", cleaned)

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
        self.assertFalse(dc_mod.is_retryable_drive_exception(_make_http_error(403, "insufficientFilePermissions")))
        self.assertFalse(dc_mod.is_retryable_drive_exception(_make_http_error(404, "notFound")))
        self.assertFalse(dc_mod.is_retryable_drive_exception(FileNotFoundError("missing.pdf")))
        self.assertFalse(dc_mod.is_retryable_drive_exception(OSError(errno.ENOSPC, "No space left on device")))
        self.assertFalse(dc_mod.is_retryable_drive_exception(OSError(errno.EROFS, "Read-only file system")))
        self.assertFalse(dc_mod.is_retryable_drive_exception(OSError(errno.ENAMETOOLONG, "File name too long")))
        self.assertTrue(dc_mod.is_retryable_drive_exception(OSError(errno.ECONNRESET, "Connection reset by peer")))
        self.assertTrue(dc_mod.is_retryable_drive_exception(TimeoutError("timed out")))

    def test_find_files_by_name_paginates_all_pages(self) -> None:
        folder_id = "1DupFolderId_1234567890"
        all_ids: list[str] = []
        for idx in range(25):
            all_ids.append(
                self.fake_service.add_seeded_file(
                    name="Duplicado.pdf",
                    parent_id=folder_id,
                    content=f"v{idx}".encode("utf-8"),
                    mime_type="application/pdf",
                )
            )
        # Força páginas pequenas (7 itens por página) via wrapper fino
        orig_files = self.fake_service.files
        call_count = 0

        def _paged_files():
            nonlocal call_count
            inner = orig_files()

            class _PagedWrapper:
                def list(self, **kwargs):
                    nonlocal call_count
                    call_count += 1
                    kwargs["pageSize"] = 7
                    return inner.list(**kwargs)

            return _PagedWrapper()

        self.fake_service.files = _paged_files  # type: ignore[method-assign]
        try:
            found = self.client.find_files_by_name(folder_id, "Duplicado.pdf")
        finally:
            self.fake_service.files = orig_files  # type: ignore[method-assign]

        self.assertEqual(len(found), 25)
        self.assertEqual({f["id"] for f in found}, set(all_ids))
        self.assertEqual(call_count, 4)

    def test_trash_file_handles_shared_folder_403_with_remove_parents_fallback(self) -> None:
        shared_folder = "1SharedCEUMA_Entrada_0001"
        owner_other_folder = "1MonitorOwnerFolder_0002"
        file_shared_id = self.fake_service.add_seeded_file(
            name="AulaMonitor.m4a",
            parent_id=shared_folder,
            content=b"audio-data",
            mime_type="audio/mp4",
        )
        self.fake_service.store[file_shared_id]["parents"].append(owner_other_folder)

        file_no_src_id = self.fake_service.add_seeded_file(
            name="AulaMonitor2.m4a",
            parent_id=shared_folder,
            content=b"audio-data-2",
            mime_type="audio/mp4",
        )
        file_owned_id = self.fake_service.add_seeded_file(
            name="MeuAudio.m4a",
            parent_id=shared_folder,
            content=b"audio-own",
            mime_type="audio/mp4",
        )

        # Wrapper simula 403 insufficientFilePermissions ao tentar `trashed=True` em arquivos de outro monitor
        orig_files = self.fake_service.files
        protected_ids = {file_shared_id, file_no_src_id}

        def _shared_files():
            inner = orig_files()

            class _SharedWrapper:
                def get(self, **kwargs):
                    return inner.get(**kwargs)

                def list(self, **kwargs):
                    return inner.list(**kwargs)

                def update(self, fileId: str, body=None, **kwargs):
                    if body and body.get("trashed") and fileId in protected_ids:
                        def _deny():
                            raise _make_http_error(403, "insufficientFilePermissions")
                        return FakeRequest(_deny)
                    return inner.update(fileId=fileId, body=body, **kwargs)

            return _SharedWrapper()

        self.fake_service.files = _shared_files  # type: ignore[method-assign]
        try:
            # 1. Com source_folder_id: desanexa APENAS da pasta compartilhada, preservando pasta do dono
            res1 = self.client.trash_file(file_shared_id, source_folder_id=shared_folder)
            self.assertEqual(res1, "detached")
            self.assertFalse(self.fake_service.store[file_shared_id]["trashed"])
            self.assertEqual(self.fake_service.store[file_shared_id]["parents"], [owner_other_folder])

            # 2. Sem source_folder_id: lê parents e desanexa automaticamente
            res2 = self.client.trash_file(file_no_src_id)
            self.assertEqual(res2, "detached")
            self.assertEqual(self.fake_service.store[file_no_src_id]["parents"], [])

            # 3. Arquivo próprio: vai normalmente para a lixeira
            res3 = self.client.trash_file(file_owned_id, source_folder_id=shared_folder)
            self.assertEqual(res3, "trashed")
            self.assertTrue(self.fake_service.store[file_owned_id]["trashed"])

            # 4. Arquivo inexistente: retorna not_found
            self.assertEqual(self.client.trash_file("1MissingFileId_000000"), "not_found")

            # 5. allow_detach_fallback=False: propaga 403
            with self.assertRaises(HttpError):
                self.client.trash_file(file_no_src_id, allow_detach_fallback=False)
        finally:
            self.fake_service.files = orig_files  # type: ignore[method-assign]

    def test_trash_file_raises_on_non_detachable_403_and_when_detach_fails(self) -> None:
        folder_id = "1SharedCEUMA_Folder_0003"
        fid = self.fake_service.add_seeded_file(
            name="LockedFile.pdf",
            parent_id=folder_id,
            content=b"%PDF-1.7",
            mime_type="application/pdf",
        )
        orig_files = self.fake_service.files

        # 403 de escopo OAuth (`insufficientPermissions`) não pode acionar removeParents
        def _scope_error_files():
            inner = orig_files()

            class _ScopeWrapper:
                def update(self, **kwargs):
                    return FakeRequest(lambda: (_ for _ in ()).throw(_make_http_error(403, "insufficientPermissions")))

            return _ScopeWrapper()

        self.fake_service.files = _scope_error_files  # type: ignore[method-assign]
        try:
            with self.assertRaises(HttpError):
                self.client.trash_file(fid, source_folder_id=folder_id)
        finally:
            self.fake_service.files = orig_files  # type: ignore[method-assign]

        # Se removeParents devolver o item ainda preso em source_folder_id -> DriveIntegrityError
        def _stuck_parent_files():
            inner = orig_files()

            class _StuckWrapper:
                def update(self, fileId: str, body=None, **kwargs):
                    if body and body.get("trashed"):
                        return FakeRequest(lambda: (_ for _ in ()).throw(_make_http_error(403, "insufficientFilePermissions")))
                    return FakeRequest(lambda: {"id": fileId, "parents": [folder_id]})

            return _StuckWrapper()

        self.fake_service.files = _stuck_parent_files  # type: ignore[method-assign]
        try:
            with self.assertRaises(dc_mod.DriveIntegrityError):
                self.client.trash_file(fid, source_folder_id=folder_id)
        finally:
            self.fake_service.files = orig_files  # type: ignore[method-assign]

    def test_upload_file_atomic_replaces_shared_old_file_via_detach_fallback(self) -> None:
        folder_id = "1SharedPdfDestFolder_1234"
        old_id = self.fake_service.add_seeded_file(
            name="CEUMA - Asma (resumo).pdf",
            parent_id=folder_id,
            content=b"%PDF-1.4 old shared file" + b"X" * 1500,
            mime_type="application/pdf",
        )
        orig_files = self.fake_service.files

        def _shared_upload_files():
            inner = orig_files()

            class _SharedUploadWrapper:
                def list(self, **kwargs):
                    return inner.list(**kwargs)

                def create(self, **kwargs):
                    return inner.create(**kwargs)

                def update(self, fileId: str, body=None, **kwargs):
                    if body and body.get("trashed") and fileId == old_id:
                        return FakeRequest(lambda: (_ for _ in ()).throw(_make_http_error(403, "insufficientFilePermissions")))
                    return inner.update(fileId=fileId, body=body, **kwargs)

            return _SharedUploadWrapper()

        self.fake_service.files = _shared_upload_files  # type: ignore[method-assign]
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                valid_pdf = os.path.join(tmpdir, "valid.pdf")
                Path(valid_pdf).write_bytes(b"%PDF-1.7 replacement\n" + (b"B" * 2048))
                created = self.client.upload_file_atomic(valid_pdf, folder_id, "CEUMA - Asma (resumo).pdf")
        finally:
            self.fake_service.files = orig_files  # type: ignore[method-assign]

        self.assertEqual(self.fake_service.store[old_id]["parents"], [])
        self.assertFalse(self.fake_service.store[created["id"]]["trashed"])
        self.assertEqual(self.fake_service.store[created["id"]]["parents"], [folder_id])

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
        svc.add_seeded_file(
            name="Audios_Arquivados - UNDB",
            parent_id="1ParentTranscricoesUNDB0000",
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1AudArqUNDBFound0000000000",
        )
        svc.store["1mU2kiF4kLiascykOTXL0Ul0L4qrDY6mT"] = {
            "id": "1mU2kiF4kLiascykOTXL0Ul0L4qrDY6mT",
            "name": "Resumos_Prontos - CEUMA",
            "mimeType": dc_mod.FOLDER_MIME_TYPE,
            "parents": ["1ParentTranscricoesCEUMA000"],
            "trashed": False,
        }

        client = dc_mod.DriveClient(svc, base_delay=0.0, sleep_fn=lambda _: None)
        discovered_readonly = oauth_setup.discover_turma_folders(client, svc, create_missing=False)
        self.assertEqual(discovered_readonly["UNDB"]["audios_arquivados_id"], "1AudArqUNDBFound0000000000")
        self.assertEqual(discovered_readonly["CEUMA"]["audios_arquivados_id"], "")

        discovered = oauth_setup.discover_turma_folders(client, svc, create_missing=True)
        self.assertEqual(discovered["UNDB"]["pdfs_premium_id"], "1PdfsUNDBFound000000000000")
        self.assertEqual(discovered["UNDB"]["resumos_arquivados_id"], "1ArqUNDBFound0000000000000")
        self.assertEqual(discovered["UNDB"]["audios_arquivados_id"], "1AudArqUNDBFound0000000000")
        self.assertTrue(discovered["CEUMA"]["pdfs_premium_id"].startswith("1FakeDriveId_"))
        self.assertTrue(discovered["CEUMA"]["audios_arquivados_id"].startswith("1FakeDriveId_"))


class PdfWorkerEngineAndOrchestrationTests(unittest.TestCase):
    def setUp(self) -> None:
        lg_mod.clear_registered_masks()

    def test_css_template_editorial_invariants(self) -> None:
        css = pdf_worker.CSS_PREMIUM_TEMPLATE
        for required_token in (
            "@page",
            "Playfair Display",
            "Inter",
            "#556B2F",
            "blockquote",
            "table-header-group",
            ".fluxo",
            ".checklist",
            "orphans: 3",
            "widows: 3",
            "{MONITOR_NOME}",
        ):
            self.assertIn(
                required_token,
                css,
                f"Token editorial obrigatorio '{required_token}' ausente em CSS_PREMIUM_TEMPLATE!",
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

    def test_unicode_nfc_normalization_and_modified_time_desc_dedup(self) -> None:
        import unicodedata

        # 1. normalizar_nome_pdf converte NFD -> NFC de forma deterministica
        raw_nfd = unicodedata.normalize("NFD", "Conferência - Dor Aguda (resumo).md")
        expected_nfc = unicodedata.normalize("NFC", "Conferência - Dor Aguda (resumo).pdf")
        self.assertNotEqual(raw_nfd, unicodedata.normalize("NFC", raw_nfd))
        self.assertEqual(pdf_worker.normalizar_nome_pdf(raw_nfd), expected_nfc)

        # 2. Duplicata homonima (NFD antigo vs NFC novo com fracao de segundo) -> escolhe revisao mais recente!
        svc = InMemoryDriveService()
        cfg = pdf_worker.TurmaPdfConfig(
            sigla="UNDB",
            monitor="João Gabriel R. Trovão",
            resumos_prontos_id="1ResumosNFC444UNDB000001",
            pdfs_premium_id="1PdfsNFC444UNDB000000002",
            resumos_arquivados_id="1ArqNFC444UNDB0000000003",
        )

        # Revisao antiga (NFD)
        id_old = svc.add_seeded_file(
            name=unicodedata.normalize("NFD", "TFC - Hipertensão Arterial.md"),
            parent_id=cfg.resumos_prontos_id,
            content=b"# VERSAO_ANTIGA_NFD",
        )
        svc.store[id_old]["modifiedTime"] = "2026-12-28T12:00:05Z"

        # Revisao nova (NFC, 500ms mais recente!)
        id_new = svc.add_seeded_file(
            name=unicodedata.normalize("NFC", "TFC - Hipertensão Arterial.md"),
            parent_id=cfg.resumos_prontos_id,
            content=b"# VERSAO_NOVA_NFC",
        )
        svc.store[id_new]["modifiedTime"] = "2026-12-28T12:00:05.500Z"

        # Resumo NFD cujo PDF ja existe integro em NFC -> deve ser reconhecido e pulado!
        id_nfd_existing = svc.add_seeded_file(
            name=unicodedata.normalize("NFD", "LHM - Revisão Clínica.md"),
            parent_id=cfg.resumos_prontos_id,
            content=b"# Revisao ja processada",
        )
        svc.store[id_nfd_existing]["modifiedTime"] = "2026-12-28T11:00:00Z"
        svc.add_seeded_file(
            name=unicodedata.normalize("NFC", "LHM - Revisão Clínica (resumo).pdf"),
            parent_id=cfg.pdfs_premium_id,
            content=b"%PDF-1.7 existing nfc pdf" + (b"Q" * 1500),
            mime_type="application/pdf",
        )

        client = dc_mod.DriveClient(svc, base_delay=0.0, sleep_fn=lambda _: None)
        client.download_file_bytes = lambda fid: svc.store[fid]["content"]  # type: ignore[method-assign]

        rendered_texts: list[str] = []

        def fake_renderer(md_text: str, out_path: str, _monitor: str) -> int:
            rendered_texts.append(md_text)
            payload = b"%PDF-1.7 nfc test\n" + (b"N" * 2048)
            Path(out_path).write_bytes(payload)
            return len(payload)

        stats = pdf_worker.processar_turma_drive(cfg, client, fake_renderer)
        self.assertEqual((stats.processados, stats.ignorados, stats.falhas), (1, 1, 0))
        self.assertEqual(rendered_texts, ["# VERSAO_NOVA_NFC"])
        self.assertEqual(svc.store[id_new]["parents"], [cfg.resumos_arquivados_id])
        self.assertEqual(svc.store[id_nfd_existing]["parents"], [cfg.resumos_arquivados_id])

        # PDF gerado deve estar salvo em Unicode NFC
        pdfs_saved = [
            f["name"]
            for f in svc.store.values()
            if cfg.pdfs_premium_id in f["parents"] and not f["trashed"]
        ]
        self.assertIn(unicodedata.normalize("NFC", "TFC - Hipertensão Arterial (resumo).pdf"), pdfs_saved)


class InfrastructureFilesTests(unittest.TestCase):
    @staticmethod
    def _run_prepare_step_script(wf_text: str, env_overrides: dict[str, str]) -> dict[str, str]:
        import subprocess

        marker = "python3 - <<'PY'\n"
        start = wf_text.index(marker) + len(marker)
        end = wf_text.index("\n          PY", start)
        raw_lines = wf_text[start:end].splitlines()
        dedented = "\n".join(ln[10:] if ln.startswith(" " * 10) else ln for ln in raw_lines)

        with tempfile.TemporaryDirectory() as td:
            out_file = Path(td) / "gh_out.txt"
            out_file.write_text("", encoding="utf-8")
            env = {
                "PATH": os.environ.get("PATH", ""),
                "GITHUB_OUTPUT": str(out_file),
                "GITHUB_REPOSITORY_OWNER": "GabrielTrovao12",
            }
            env.update(env_overrides)
            subprocess.run([sys.executable, "-c", dedented], env=env, check=True)
            parsed: dict[str, str] = {}
            for line in out_file.read_text(encoding="utf-8").splitlines():
                if "=" in line:
                    k, v = line.split("=", 1)
                    parsed[k.strip()] = v.strip()
            return parsed

    def test_workflows_and_dockerfile_exist_and_reference_correct_repo_paths(self) -> None:
        wf_dir = GIT_ROOT / ".github" / "workflows"
        build_yml = (wf_dir / "build_worker_image.yml").read_text(encoding="utf-8")
        pdf_yml = (wf_dir / "pdf_premium.yml").read_text(encoding="utf-8")
        transcribe_yml = (wf_dir / "transcribe_aulas.yml").read_text(encoding="utf-8")
        tutoria_yml = (wf_dir / "tutoria_pbl.yml").read_text(encoding="utf-8")
        dockerfile = (WORKERS_DIR / "Dockerfile").read_text(encoding="utf-8")
        reqs = (WORKERS_DIR / "requirements.txt").read_text(encoding="utf-8")

        self.assertIn("context: ./medhelp/scripts/workers", build_yml)
        self.assertIn("file: ./medhelp/scripts/workers/Dockerfile", build_yml)
        self.assertIn("packages: write", build_yml)
        self.assertIn("org.opencontainers.image.source=https://github.com/${{ github.repository }}", build_yml)
        self.assertIn("GITHUB_STEP_SUMMARY", build_yml)

        # Padronizacao GHCR sem owner hardcoded nos 3 workflows consumidores
        for consumer_yml in (pdf_yml, transcribe_yml, tutoria_yml):
            self.assertNotIn("ghcr.io/gabrieltrovao12/medhelp-worker:latest", consumer_yml)
            self.assertIn("VAR_WORKER_IMAGE: ${{ vars.MEDHELP_WORKER_IMAGE }}", consumer_yml)
            self.assertIn("VAR_WORKER_IMAGE_TAG: ${{ vars.MEDHELP_WORKER_IMAGE_TAG }}", consumer_yml)
            self.assertIn("image: ${{ needs.prepare.outputs.worker_image }}", consumer_yml)
            self.assertIn("cancel-in-progress: false", consumer_yml)

        # Concurrency isolado por turma (evita cancelamento entre turmas distintas na fila pendente)
        self.assertIn("gerar_pdf_premium", pdf_yml)
        self.assertIn("workflow_dispatch:", pdf_yml)
        self.assertIn("working-directory: medhelp/scripts/workers", pdf_yml)
        self.assertIn("group: medhelp-pdf-premium-${{ matrix.turma }}", pdf_yml)
        self.assertIn("group: medhelp-transcribe-aulas-${{ matrix.turma }}", transcribe_yml)
        self.assertIn(
            "group: medhelp-tutoria-pbl-${{ inputs.turma || 'UNDB' }}-${{ needs.prepare.outputs.sessao_key }}",
            tutoria_yml,
        )

        # Dockerfile & requirements.txt (Passo 44.2)
        self.assertIn('org.opencontainers.image.source="https://github.com/gabrieltrovao12/Medhelp"', dockerfile)
        self.assertIn("PlayfairDisplay", dockerfile)
        self.assertIn("Inter", dockerfile)
        self.assertIn("ffmpeg -version", dockerfile)
        self.assertIn("ffprobe -version", dockerfile)
        self.assertIn("pydantic", dockerfile)
        self.assertIn("TypeAdapter", dockerfile)
        self.assertIn("weasyprint", reqs)
        self.assertIn("pydantic>=2.7,<3.0", reqs)

    def test_workflows_prepare_scripts_and_yaml_syntax(self) -> None:
        wf_dir = GIT_ROOT / ".github" / "workflows"
        pdf_yml = (wf_dir / "pdf_premium.yml").read_text(encoding="utf-8")
        transcribe_yml = (wf_dir / "transcribe_aulas.yml").read_text(encoding="utf-8")
        tutoria_yml = (wf_dir / "tutoria_pbl.yml").read_text(encoding="utf-8")
        build_yml = (wf_dir / "build_worker_image.yml").read_text(encoding="utf-8")

        try:
            import yaml  # type: ignore

            for name, raw in (
                ("build_worker_image.yml", build_yml),
                ("pdf_premium.yml", pdf_yml),
                ("transcribe_aulas.yml", transcribe_yml),
                ("tutoria_pbl.yml", tutoria_yml),
            ):
                parsed = yaml.safe_load(raw)
                self.assertIsInstance(parsed, dict, f"YAML invalido em {name}")
                self.assertIn("jobs", parsed, f"Sem jobs em {name}")
        except ImportError:
            pass

        # 1. pdf_premium.yml prepare: dispatch unitario preserva D7 e padroniza GHCR lowercase
        out_single = self._run_prepare_step_script(
            pdf_yml,
            {
                "EVENT_NAME": "repository_dispatch",
                "INPUT_TURMA": "",
                "DISPATCH_TURMAS_JSON": '["CEUMA"]',
            },
        )
        self.assertEqual(json.loads(out_single["turmas"]), ["CEUMA"])
        self.assertEqual(out_single["has_turmas"], "true")
        self.assertEqual(out_single["worker_image"], "ghcr.io/gabrieltrovao12/medhelp-worker:latest")

        # 2. transcribe_aulas.yml prepare: workflow_dispatch TODAS + pinagem por tag/imagem
        out_tag = self._run_prepare_step_script(
            transcribe_yml,
            {
                "EVENT_NAME": "workflow_dispatch",
                "INPUT_TURMA": "TODAS",
                "DISPATCH_TURMAS_JSON": "null",
                "VAR_WORKER_IMAGE_TAG": "sha-1234567",
            },
        )
        self.assertEqual(json.loads(out_tag["turmas"]), ["UNDB", "CEUMA"])
        self.assertEqual(out_tag["worker_image"], "ghcr.io/gabrieltrovao12/medhelp-worker:sha-1234567")

        out_digest = self._run_prepare_step_script(
            transcribe_yml,
            {
                "EVENT_NAME": "repository_dispatch",
                "DISPATCH_TURMAS_JSON": '["UNDB"]',
                "VAR_WORKER_IMAGE": "ghcr.io/gabrieltrovao12/medhelp-worker@sha256:deadbeef",
            },
        )
        self.assertEqual(out_digest["worker_image"], "ghcr.io/gabrieltrovao12/medhelp-worker@sha256:deadbeef")

        # 3. tutoria_pbl.yml prepare: normalizacao/hash D9 de pasta_sessao
        out_raiz = self._run_prepare_step_script(tutoria_yml, {"INPUT_PASTA_SESSAO": "   "})
        self.assertEqual(out_raiz["sessao_key"], "raiz")

        out_p4_a = self._run_prepare_step_script(tutoria_yml, {"INPUT_PASTA_SESSAO": "Problema 04/"})
        out_p4_b = self._run_prepare_step_script(tutoria_yml, {"INPUT_PASTA_SESSAO": "  problema   04 "})
        out_p5 = self._run_prepare_step_script(tutoria_yml, {"INPUT_PASTA_SESSAO": "Problema 05"})
        self.assertTrue(out_p4_a["sessao_key"].startswith("sessao-"))
        self.assertEqual(out_p4_a["sessao_key"], out_p4_b["sessao_key"])
        self.assertNotEqual(out_p4_a["sessao_key"], out_p5["sessao_key"])
        self.assertNotIn("Problema", out_p4_a["sessao_key"])


if __name__ == "__main__":
    unittest.main()
