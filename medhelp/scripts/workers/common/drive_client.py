"""
drive_client.py — Cliente Google Drive API v3 com OAuth2 pessoal (D8),
Exponential Backoff + Full Jitter e escrita/movimentação atômica.

Por que OAuth2 com `GDRIVE_REFRESH_TOKEN` (Decisão D8):
  Contas de serviço (Service Accounts) possuem cota `0 bytes` em Google Drive pessoal
  e falham com `storageQuotaExceeded` ao criar novos PDFs. O Refresh Token OAuth2 do
  próprio titular (com app GCP em status Production) opera na cota real do Drive
  e acessa perfeitamente pastas próprias (`UNDB`) e compartilhadas (`CEUMA`).
"""

from __future__ import annotations

import errno
import hashlib
import http.client
import io
import json
import logging
import os
import random
import ssl
import tempfile
import time
from typing import Any, Callable

from google.auth.exceptions import RefreshError, TransportError
from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

from .log_guard import SafeDiagnosticError, register_filename_masks, register_mask, sanitize_exception

DRIVE_SCOPES: list[str] = ["https://www.googleapis.com/auth/drive"]
TOKEN_URI: str = "https://oauth2.googleapis.com/token"
FOLDER_MIME_TYPE: str = "application/vnd.google-apps.folder"
GOOGLE_DOC_MIME_TYPE: str = "application/vnd.google-apps.document"
RESUMABLE_THRESHOLD_BYTES: int = 5 * 1024 * 1024  # 5 MB

_RETRYABLE_HTTP_STATUSES: frozenset[int] = frozenset({429, 500, 502, 503, 504})
_RETRYABLE_403_REASONS: frozenset[str] = frozenset(
    {
        "rateLimitExceeded",
        "userRateLimitExceeded",
        "quotaExceeded",
        "sharingRateLimitExceeded",
    }
)
_DETACH_FALLBACK_403_REASONS: frozenset[str] = frozenset(
    {
        "insufficientFilePermissions",
        "cannotTrashFile",
    }
)
_LOCAL_FS_ERRORS = (
    FileNotFoundError,
    PermissionError,
    IsADirectoryError,
    NotADirectoryError,
)
_NON_RETRYABLE_OS_ERRNOS: frozenset[int] = frozenset(
    code
    for code in (
        errno.ENOSPC,
        getattr(errno, "EDQUOT", None),
        errno.EROFS,
        errno.ENAMETOOLONG,
        errno.EACCES,
        errno.EPERM,
        errno.ENOENT,
        errno.EISDIR,
        errno.ENOTDIR,
        errno.EMFILE,
        errno.ENFILE,
        errno.EBADF,
    )
    if code is not None
)


class DriveError(SafeDiagnosticError):
    """Erro base de operações no Google Drive (mensagem controlada sem nomes/conteúdos)."""


class DriveAuthConfigError(DriveError):
    """Variáveis de ambiente OAuth2 obrigatórias ausentes."""


class DriveAuthError(DriveError):
    """Falha na renovação ou validação do token OAuth2 (`invalid_grant`, etc.)."""


class DriveIntegrityError(DriveError):
    """Falha na verificação de tamanho ou checksum MD5 após download/upload."""


def _escape_drive_query_literal(value: str) -> str:
    """Escapa barras invertidas e aspas simples para cláusulas `q` da Drive API v3."""
    return value.replace("\\", "\\\\").replace("'", "\\'")


def _extract_http_error_reasons(err: HttpError) -> set[str]:
    reasons: set[str] = set()
    details = getattr(err, "error_details", None)
    if isinstance(details, list):
        for item in details:
            if isinstance(item, dict) and item.get("reason"):
                reasons.add(str(item["reason"]))

    content = getattr(err, "content", b"")
    if isinstance(content, (bytes, bytearray)) and content:
        try:
            payload = json.loads(content.decode("utf-8", errors="replace"))
            for item in payload.get("error", {}).get("errors", []):
                if isinstance(item, dict) and item.get("reason"):
                    reasons.add(str(item["reason"]))
        except Exception:
            pass
    return reasons


def is_retryable_drive_exception(exc: BaseException) -> bool:
    """Classifica se uma exceção da Drive API / transporte de rede deve sofrer retry."""
    if isinstance(exc, _LOCAL_FS_ERRORS):
        return False

    if isinstance(exc, HttpError):
        status = getattr(getattr(exc, "resp", None), "status", None)
        if status in _RETRYABLE_HTTP_STATUSES:
            return True
        if status == 403:
            reasons = _extract_http_error_reasons(exc)
            return bool(reasons & _RETRYABLE_403_REASONS)
        return False

    if isinstance(
        exc,
        (
            TimeoutError,
            ConnectionError,
            ssl.SSLError,
            http.client.IncompleteRead,
            http.client.HTTPException,
            TransportError,
        ),
    ):
        return True

    if isinstance(exc, OSError):
        if exc.errno in _NON_RETRYABLE_OS_ERRNOS:
            return False
        return True

    return False


def compute_file_md5(filepath: str, chunk_size: int = 65536) -> str:
    digest = hashlib.md5()
    with open(filepath, "rb") as f:
        while True:
            block = f.read(chunk_size)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest().lower()


def build_oauth_credentials_from_env(
    *,
    env: dict[str, str] | None = None,
    auth_request: Any | None = None,
    max_retries: int = 3,
    base_delay: float = 1.0,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> Credentials:
    """
    Constrói e renova `google.oauth2.credentials.Credentials` a partir de:
      - `GDRIVE_CLIENT_ID`
      - `GDRIVE_CLIENT_SECRET`
      - `GDRIVE_REFRESH_TOKEN`
    """
    source = env if env is not None else os.environ
    missing = [
        key
        for key in ("GDRIVE_CLIENT_ID", "GDRIVE_CLIENT_SECRET", "GDRIVE_REFRESH_TOKEN")
        if not (source.get(key) or "").strip()
    ]
    if missing:
        raise DriveAuthConfigError(
            f"Credenciais OAuth2 ausentes no ambiente: {', '.join(missing)}."
        )

    client_id = source["GDRIVE_CLIENT_ID"].strip()
    client_secret = source["GDRIVE_CLIENT_SECRET"].strip()
    refresh_token = source["GDRIVE_REFRESH_TOKEN"].strip()

    register_mask(client_id)
    register_mask(client_secret)
    register_mask(refresh_token)

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri=TOKEN_URI,
        client_id=client_id,
        client_secret=client_secret,
        scopes=DRIVE_SCOPES,
    )

    req = auth_request if auth_request is not None else GoogleAuthRequest()
    last_err: BaseException | None = None

    for attempt in range(max_retries):
        try:
            creds.refresh(req)
            if creds.token:
                register_mask(creds.token)
            return creds
        except RefreshError as err:
            # `invalid_grant` / token revogado ou expirado (app em modo Testing > 7 dias)
            raise DriveAuthError(
                "Falha ao renovar GDRIVE_REFRESH_TOKEN (token revogado ou expirado). "
                "Regenere via scripts/workers/common/setup_oauth_refresh_token.py e "
                "confirme que a tela OAuth no GCP está em modo 'In Production'."
            ) from err
        except Exception as err:
            last_err = err
            if attempt + 1 >= max_retries or not is_retryable_drive_exception(err):
                break
            ceiling = base_delay * (2**attempt)
            sleep_fn(random.uniform(ceiling * 0.25, ceiling))

    raise DriveAuthError(
        f"Falha de transporte ao renovar token OAuth2 ({sanitize_exception(last_err or RuntimeError('auth_failed'))})."
    ) from last_err


class DriveClient:
    """
    Wrapper resiliente sobre Google Drive API v3 com:
      - Suporte nativo a pastas compartilhadas (`supportsAllDrives=True`)
      - Exponential Backoff com Full Jitter
      - Upload atômico *Create-Verify-Then-Swap* (`size` + `md5Checksum`)
      - Movimentação atômica entre pastas (`move_file_atomic`)
    """

    def __init__(
        self,
        service: Any,
        *,
        max_retries: int = 4,
        base_delay: float = 1.0,
        sleep_fn: Callable[[float], None] = time.sleep,
        logger: logging.Logger | None = None,
    ) -> None:
        self._service = service
        self._max_retries = max(1, int(max_retries))
        self._base_delay = max(0.0, float(base_delay))
        self._sleep = sleep_fn
        self._logger = logger or logging.getLogger("medhelp.worker")

    @classmethod
    def from_env(
        cls,
        *,
        env: dict[str, str] | None = None,
        max_retries: int = 4,
        base_delay: float = 1.0,
        sleep_fn: Callable[[float], None] = time.sleep,
        logger: logging.Logger | None = None,
    ) -> "DriveClient":
        creds = build_oauth_credentials_from_env(
            env=env,
            max_retries=max(2, max_retries),
            base_delay=base_delay,
            sleep_fn=sleep_fn,
        )
        service = build("drive", "v3", credentials=creds, cache_discovery=False)
        return cls(
            service,
            max_retries=max_retries,
            base_delay=base_delay,
            sleep_fn=sleep_fn,
            logger=logger,
        )

    def _backoff_sleep(self, attempt: int) -> None:
        if self._base_delay <= 0:
            self._sleep(0.0)
            return
        ceiling = self._base_delay * (2**attempt)
        delay = random.uniform(ceiling * 0.25, ceiling)
        self._sleep(delay)

    def execute_with_retry(self, fn: Callable[[], Any], op_label: str = "drive_op") -> Any:
        """Executa `fn()` com Exponential Backoff + Full Jitter em falhas transitórias."""
        last_exc: BaseException | None = None
        for attempt in range(self._max_retries):
            try:
                return fn()
            except Exception as exc:
                last_exc = exc
                can_retry = (attempt + 1 < self._max_retries) and is_retryable_drive_exception(exc)
                if not can_retry:
                    raise
                self._logger.warning(
                    "[DRIVE RETRY] %s falhou (tentativa %d/%d): %s",
                    op_label,
                    attempt + 1,
                    self._max_retries,
                    sanitize_exception(exc),
                )
                self._backoff_sleep(attempt)

        assert last_exc is not None
        raise last_exc

    def get_about_user(self) -> dict[str, Any]:
        """Retorna informações básicas da conta autenticada (para smoke test local)."""
        req = self._service.about().get(fields="user(displayName,emailAddress),storageQuota")
        return self.execute_with_retry(req.execute, "about.get")

    def get_file_metadata(
        self,
        file_id: str,
        *,
        fields: str = "id, name, mimeType, size, md5Checksum, modifiedTime, parents, trashed",
    ) -> dict[str, Any]:
        """Obtém metadados de um arquivo ou pasta específica por `file_id`."""
        register_mask(file_id)
        req = self._service.files().get(
            fileId=file_id,
            fields=fields,
            supportsAllDrives=True,
        )
        meta = self.execute_with_retry(req.execute, "files.get_metadata")
        if isinstance(meta, dict):
            if meta.get("id"):
                register_mask(str(meta["id"]))
            if meta.get("name"):
                register_filename_masks(str(meta["name"]))
            for p in meta.get("parents") or []:
                if p:
                    register_mask(str(p))
        return meta

    def list_files(
        self,
        folder_id: str,
        *,
        mime_type: str | None = None,
        name_suffix: str | None = None,
        fields: str = "id, name, mimeType, size, md5Checksum, modifiedTime, parents",
    ) -> list[dict[str, Any]]:
        """Lista todos os arquivos não excluídos de `folder_id` com paginação completa."""
        register_mask(folder_id)
        escaped_folder = _escape_drive_query_literal(folder_id)
        clauses = [f"'{escaped_folder}' in parents", "trashed = false"]
        if mime_type:
            clauses.append(f"mimeType = '{_escape_drive_query_literal(mime_type)}'")
        query = " and ".join(clauses)

        collected: list[dict[str, Any]] = []
        page_token: str | None = None

        while True:
            req = self._service.files().list(
                q=query,
                pageSize=100,
                pageToken=page_token,
                fields=f"nextPageToken, files({fields})",
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
            )
            resp = self.execute_with_retry(req.execute, "files.list")
            files = resp.get("files", [])
            for f in files:
                if f.get("id"):
                    register_mask(str(f["id"]))
                if f.get("name"):
                    register_filename_masks(str(f["name"]))
                if name_suffix and not str(f.get("name", "")).lower().endswith(name_suffix.lower()):
                    continue
                collected.append(f)

            page_token = resp.get("nextPageToken")
            if not page_token:
                break

        collected.sort(key=lambda item: str(item.get("name", "")))
        return collected

    def find_files_by_name(
        self,
        folder_id: str,
        filename: str,
        *,
        mime_type: str | None = None,
    ) -> list[dict[str, Any]]:
        """Busca todos os arquivos com nome exato em `folder_id` com paginação completa."""
        register_mask(folder_id)
        escaped_folder = _escape_drive_query_literal(folder_id)
        escaped_name = _escape_drive_query_literal(filename)
        clauses = [
            f"'{escaped_folder}' in parents",
            f"name = '{escaped_name}'",
            "trashed = false",
        ]
        if mime_type:
            clauses.append(f"mimeType = '{_escape_drive_query_literal(mime_type)}'")
        query = " and ".join(clauses)

        items: list[dict[str, Any]] = []
        page_token: str | None = None

        while True:
            req = self._service.files().list(
                q=query,
                pageSize=100,
                pageToken=page_token,
                orderBy="modifiedTime desc",
                fields="nextPageToken, files(id, name, mimeType, size, md5Checksum, modifiedTime, parents)",
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
            )
            resp = self.execute_with_retry(req.execute, "files.find_by_name")
            for f in resp.get("files", []):
                if f.get("id"):
                    register_mask(str(f["id"]))
                if f.get("name"):
                    register_filename_masks(str(f["name"]))
                items.append(f)

            page_token = resp.get("nextPageToken")
            if not page_token:
                break

        return items

    def ensure_subfolder(
        self,
        parent_folder_id: str,
        subfolder_name: str,
        *,
        create_if_missing: bool = True,
    ) -> str | None:
        """Localiza subpasta por nome exato ou a cria sob demanda."""
        register_mask(parent_folder_id)
        matches = self.find_files_by_name(
            parent_folder_id,
            subfolder_name,
            mime_type=FOLDER_MIME_TYPE,
        )
        if matches:
            folder_id = str(matches[0]["id"])
            register_mask(folder_id)
            return folder_id

        if not create_if_missing:
            return None

        body = {
            "name": subfolder_name,
            "mimeType": FOLDER_MIME_TYPE,
            "parents": [parent_folder_id],
        }
        req = self._service.files().create(
            body=body,
            fields="id, name",
            supportsAllDrives=True,
        )
        created = self.execute_with_retry(req.execute, "files.create_folder")
        folder_id = str(created["id"])
        register_mask(folder_id)
        return folder_id

    def download_file_bytes(self, file_id: str) -> bytes:
        """Baixa o conteúdo binário integral de `file_id` em memória com retry."""
        register_mask(file_id)

        def _download_once() -> bytes:
            req = self._service.files().get_media(fileId=file_id, supportsAllDrives=True)
            buf = io.BytesIO()
            downloader = MediaIoBaseDownload(buf, req, chunksize=2 * 1024 * 1024)
            done = False
            while not done:
                _, done = downloader.next_chunk()
            return buf.getvalue()

        return self.execute_with_retry(_download_once, "files.get_media")

    def download_file_text(self, file_id: str, *, encoding: str = "utf-8") -> str:
        """Baixa arquivo textual (ex.: `.md` ou `.txt`) removendo BOM UTF-8 se presente."""
        raw = self.download_file_bytes(file_id)
        text = raw.decode(encoding)
        if text.startswith("\ufeff"):
            text = text[1:]
        return text

    def export_google_doc_text(self, file_id: str, *, encoding: str = "utf-8") -> str:
        """Exporta um Google Doc nativo (`application/vnd.google-apps.document`) como `text/plain`."""
        register_mask(file_id)

        def _export_once() -> bytes:
            files_res = self._service.files()
            if hasattr(files_res, "export_media"):
                try:
                    req_media = files_res.export_media(fileId=file_id, mimeType="text/plain")
                    buf = io.BytesIO()
                    downloader = MediaIoBaseDownload(buf, req_media, chunksize=2 * 1024 * 1024)
                    done = False
                    while not done:
                        _, done = downloader.next_chunk()
                    return buf.getvalue()
                except AttributeError:
                    pass
            req = files_res.export(fileId=file_id, mimeType="text/plain")
            raw_out = req.execute()
            if isinstance(raw_out, bytes):
                return raw_out
            if isinstance(raw_out, bytearray):
                return bytes(raw_out)
            return str(raw_out or "").encode(encoding)

        raw = self.execute_with_retry(_export_once, "files.export_doc")
        text = raw.decode(encoding, errors="replace")
        if text.startswith("\ufeff"):
            text = text[1:]
        return text

    def read_text_file(
        self,
        file_id: str,
        *,
        mime_type: str | None = None,
        encoding: str = "utf-8",
    ) -> str:
        """
        Lê conteúdo textual de um item do Drive de forma transparente tanto para arquivos
        binários (`.md`, `.txt`, `.json`) quanto para Google Docs nativos (D5).
        """
        if mime_type == GOOGLE_DOC_MIME_TYPE:
            return self.export_google_doc_text(file_id, encoding=encoding)
        try:
            return self.download_file_text(file_id, encoding=encoding)
        except HttpError as err:
            status = getattr(getattr(err, "resp", None), "status", None)
            reasons = _extract_http_error_reasons(err)
            if status == 403 and "fileNotDownloadable" in reasons:
                return self.export_google_doc_text(file_id, encoding=encoding)
            raise

    def upload_text_atomic(
        self,
        content: str,
        folder_id: str,
        target_name: str,
        *,
        mime_type: str = "text/plain; charset=utf-8",
        min_bytes: int = 1,
        replace_existing: bool = True,
        encoding: str = "utf-8",
    ) -> dict[str, Any]:
        """Grava texto em arquivo temporário com `fsync` e executa `upload_file_atomic`."""
        raw_bytes = (content or "").encode(encoding)
        tmp_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(delete=False) as tf:
                tmp_path = tf.name
                tf.write(raw_bytes)
                tf.flush()
                os.fsync(tf.fileno())
            return self.upload_file_atomic(
                tmp_path,
                folder_id,
                target_name,
                mime_type=mime_type,
                min_bytes=min_bytes,
                replace_existing=replace_existing,
            )
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    def download_file_to_path(self, file_id: str, dest_path: str) -> int:
        """Baixa `file_id` de forma atômica via arquivo temporário no mesmo diretório."""
        register_mask(file_id)
        dest_dir = os.path.dirname(os.path.abspath(dest_path)) or "."
        os.makedirs(dest_dir, exist_ok=True)

        def _download_to_disk_once() -> int:
            tmp_path: str | None = None
            try:
                with tempfile.NamedTemporaryFile(dir=dest_dir, delete=False) as tf:
                    tmp_path = tf.name
                    req = self._service.files().get_media(fileId=file_id, supportsAllDrives=True)
                    downloader = MediaIoBaseDownload(tf, req, chunksize=4 * 1024 * 1024)
                    done = False
                    while not done:
                        _, done = downloader.next_chunk()
                    tf.flush()
                    os.fsync(tf.fileno())
                size = os.path.getsize(tmp_path)
                os.replace(tmp_path, dest_path)
                tmp_path = None
                return size
            finally:
                if tmp_path and os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass

        return self.execute_with_retry(_download_to_disk_once, "files.download_to_path")

    def trash_file(
        self,
        file_id: str,
        *,
        source_folder_id: str | None = None,
        allow_detach_fallback: bool = True,
    ) -> str:
        """
        Move um arquivo para a lixeira do Drive (ignorando HTTP 404 se já removido).

        Em pastas compartilhadas (ex.: `CEUMA`), o editor (`writer`) frequentemente não
        possui permissão `canTrash` sobre arquivos criados por outro monitor e recebe
        `HTTP 403 insufficientFilePermissions`. Nesses casos, realiza fallback seguro
        desanexando o item via `removeParents` (restrito a `source_folder_id` quando
        informado, ou aos `parents` atuais lidos via `files().get`).

        Retorna: `"trashed"`, `"detached"` ou `"not_found"`.
        """
        register_mask(file_id)
        if source_folder_id:
            register_mask(source_folder_id)

        try:
            req = self._service.files().update(
                fileId=file_id,
                body={"trashed": True},
                fields="id, trashed",
                supportsAllDrives=True,
            )
            self.execute_with_retry(req.execute, "files.trash")
            return "trashed"
        except HttpError as err:
            status = getattr(getattr(err, "resp", None), "status", None)
            if status == 404:
                return "not_found"

            reasons = _extract_http_error_reasons(err)
            can_detach = (
                status == 403
                and allow_detach_fallback
                and bool(reasons & _DETACH_FALLBACK_403_REASONS)
            )
            if not can_detach:
                raise

            parents_to_remove: list[str]
            if source_folder_id:
                parents_to_remove = [source_folder_id]
            else:
                try:
                    meta = self.get_file_metadata(file_id, fields="id, parents")
                except HttpError as meta_err:
                    if getattr(getattr(meta_err, "resp", None), "status", None) == 404:
                        return "not_found"
                    raise
                parents_to_remove = [str(p) for p in (meta.get("parents") or []) if p]

            if not parents_to_remove:
                raise

            try:
                detach_req = self._service.files().update(
                    fileId=file_id,
                    removeParents=",".join(parents_to_remove),
                    fields="id, parents",
                    supportsAllDrives=True,
                )
                updated = self.execute_with_retry(detach_req.execute, "files.detach_parent")
            except HttpError as detach_err:
                if getattr(getattr(detach_err, "resp", None), "status", None) == 404:
                    return "not_found"
                raise

            remaining_parents = [
                str(p)
                for p in (updated.get("parents") or [])
                if p and str(p) in parents_to_remove
            ]
            if remaining_parents:
                raise DriveIntegrityError(
                    "Falha ao desanexar item da pasta apos HTTP 403 na lixeira."
                )

            self._logger.warning(
                "[DRIVE] Sem permissao de lixeira (403 %s); item desanexado da pasta via removeParents.",
                ",".join(sorted(reasons & _DETACH_FALLBACK_403_REASONS)),
            )
            return "detached"

    def upload_file_atomic(
        self,
        local_path: str,
        folder_id: str,
        target_name: str,
        *,
        mime_type: str = "application/pdf",
        min_bytes: int = 1024,
        replace_existing: bool = True,
    ) -> dict[str, Any]:
        """
        Upload atômico *Create-Verify-Then-Swap*:
          1. Valida arquivo local (`>= min_bytes`) e calcula MD5 antes da rede.
          2. Mapeia eventuais cópias pré-existentes em `folder_id`.
          3. Envia nova versão completa para o Drive.
          4. Verifica integridade remota (`size` exato + `md5Checksum`). Se divergir,
             descarta o arquivo recém-enviado e preserva o estado anterior intacto.
          5. Só após confirmação de integridade, move cópias antigas para a lixeira.
        """
        register_mask(folder_id)
        if not os.path.isfile(local_path):
            raise FileNotFoundError(f"Arquivo local inexistente para upload: {local_path}")

        local_size = os.path.getsize(local_path)
        if local_size < min_bytes:
            raise DriveIntegrityError(
                f"Upload bloqueado: tamanho local ({local_size} B) inferior ao mínimo ({min_bytes} B)."
            )

        local_md5 = compute_file_md5(local_path)
        existing_ids: list[str] = []
        if replace_existing:
            existing_files = self.find_files_by_name(folder_id, target_name)
            existing_ids = [str(f["id"]) for f in existing_files if f.get("id")]

        use_resumable = local_size >= RESUMABLE_THRESHOLD_BYTES

        def _perform_create() -> dict[str, Any]:
            media = MediaFileUpload(
                local_path,
                mimetype=mime_type,
                resumable=use_resumable,
                chunksize=4 * 1024 * 1024 if use_resumable else -1,
            )
            req = self._service.files().create(
                body={"name": target_name, "parents": [folder_id]},
                media_body=media,
                fields="id, name, size, md5Checksum",
                supportsAllDrives=True,
            )
            if not use_resumable:
                return req.execute()

            response = None
            while response is None:
                _, response = req.next_chunk()
            return response

        created = self.execute_with_retry(_perform_create, "files.create_upload")
        new_id = str(created.get("id") or "")
        if not new_id:
            raise DriveIntegrityError("Drive API não retornou ID do arquivo criado.")
        register_mask(new_id)

        remote_size_raw = created.get("size")
        remote_md5 = str(created.get("md5Checksum") or "").lower()

        size_mismatch = (remote_size_raw is not None) and (int(remote_size_raw) != local_size)
        md5_mismatch = bool(remote_md5) and (remote_md5 != local_md5)

        if size_mismatch or md5_mismatch:
            try:
                self.trash_file(new_id, source_folder_id=folder_id)
            except Exception:
                pass
            raise DriveIntegrityError(
                f"Falha de integridade pós-upload (local={local_size}B/{local_md5[:8]}, "
                f"remoto={remote_size_raw}B/{remote_md5[:8] or 'n/a'})."
            )

        for old_id in existing_ids:
            if old_id != new_id:
                self.trash_file(old_id, source_folder_id=folder_id)

        return created

    def move_file_atomic(
        self,
        file_id: str,
        dest_folder_id: str,
        *,
        filename: str | None = None,
        source_folder_id: str | None = None,
        replace_existing_in_dest: bool = True,
    ) -> dict[str, Any]:
        """
        Move `file_id` para `dest_folder_id` com desduplicação opcional no destino e
        verificação pós-movimentação de `parents`.
        """
        register_mask(file_id)
        register_mask(dest_folder_id)
        if source_folder_id:
            register_mask(source_folder_id)

        meta_req = self._service.files().get(
            fileId=file_id,
            fields="id, name, parents",
            supportsAllDrives=True,
        )
        meta = self.execute_with_retry(meta_req.execute, "files.get_parents")
        effective_name = filename or str(meta.get("name") or "")
        current_parents = [str(p) for p in meta.get("parents", []) if p]

        for p in current_parents:
            register_mask(p)

        if replace_existing_in_dest and effective_name:
            duplicates = self.find_files_by_name(dest_folder_id, effective_name)
            for dup in duplicates:
                dup_id = str(dup.get("id") or "")
                if dup_id and dup_id != file_id:
                    self.trash_file(dup_id, source_folder_id=dest_folder_id)

        parents_to_remove = [p for p in current_parents if p != dest_folder_id]
        if not parents_to_remove and source_folder_id and source_folder_id != dest_folder_id:
            parents_to_remove = [source_folder_id]

        update_kwargs: dict[str, Any] = {
            "fileId": file_id,
            "addParents": dest_folder_id,
            "fields": "id, parents",
            "supportsAllDrives": True,
        }
        if parents_to_remove:
            update_kwargs["removeParents"] = ",".join(parents_to_remove)

        upd_req = self._service.files().update(**update_kwargs)
        updated = self.execute_with_retry(upd_req.execute, "files.move")

        new_parents = [str(p) for p in updated.get("parents", []) if p]
        if new_parents and dest_folder_id not in new_parents:
            raise DriveIntegrityError("Movimentação no Drive não confirmou a pasta de destino em parents.")

        return updated
