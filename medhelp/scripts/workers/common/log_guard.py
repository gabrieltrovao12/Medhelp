"""
log_guard.py — Blindagem de stdout/logging para execução em repositório público (Decisão D9).

Garante que execuções no GitHub Actions de `gabrieltrovao12/Medhelp` jamais exponham:
  - Tokens OAuth2 (`ya29.*`, `1//*`), chaves de API (`AIza*`, `gsk_*`, `ghp_*`, `github_pat_*`)
  - Segredos registrados em variáveis de ambiente (`GDRIVE_*`, `MEDHELP_FOLDERS_JSON`, etc.)
  - URLs completas do Google Drive / GoogleAPIs contendo IDs de pastas ou arquivos
  - Nomes sensíveis de aulas/pacientes ou conteúdo textual (uso de `anonymize_item`)
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import sys
from typing import Any, Iterable, TextIO

DEFAULT_SECRET_ENV_KEYS: tuple[str, ...] = (
    "GDRIVE_CLIENT_ID",
    "GDRIVE_CLIENT_SECRET",
    "GDRIVE_REFRESH_TOKEN",
    "GEMINI_API_KEY",
    "GROQ_API_KEY",
    "YOUTUBE_API_KEY",
    "WEBHOOK_SECRET",
    "WEBHOOK_FLASHCARDS_SECRET",
    "GAS_WEBHOOK_TRANSCRICOES_URL",
    "GAS_WEBHOOK_FLASHCARDS_URL",
    "MEDHELP_FOLDERS_JSON",
    "GITHUB_TOKEN",
)

# Palavras públicas curtas que nunca devem ser mascaradas por engano
_PUBLIC_SAFE_TOKENS: frozenset[str] = frozenset(
    {
        "UNDB",
        "CEUMA",
        "TODAS",
        "MEDHELP",
        "TRUE",
        "FALSE",
        "PREVIEW",
        "GERAR",
        "APPLICATION/PDF",
        "APPLICATION/JSON",
        "TEXT/MARKDOWN",
        "TEXT/PLAIN",
    }
)

_DRIVE_ID_LIKE_RE = re.compile(r"^[A-Za-z0-9_-]{16,}$")

# Padrões defensivos de higienização textual (aplicados após substituição exata)
_REDACTION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"(?i)(Authorization[\"']?\s*[:=]\s*[\"']?Bearer\s+)[^\s\"',;]+"),
        r"\1[REDACTED]",
    ),
    (re.compile(r"\bya29\.[A-Za-z0-9._-]{12,}"), "[OAUTH_TOKEN_REDACTED]"),
    (re.compile(r"\b1//[A-Za-z0-9._-]{15,}"), "[REFRESH_TOKEN_REDACTED]"),
    (re.compile(r"\bGOCSPX-[A-Za-z0-9_-]{12,}"), "[CLIENT_SECRET_REDACTED]"),
    (re.compile(r"\bAIza[A-Za-z0-9_-]{20,}"), "[API_KEY_REDACTED]"),
    (re.compile(r"\bgsk_[A-Za-z0-9]{20,}"), "[API_KEY_REDACTED]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"), "[GITHUB_TOKEN_REDACTED]"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"), "[GITHUB_TOKEN_REDACTED]"),
    (
        re.compile(r"https?://(?:drive|docs)\.google\.com/[^\s\"'<>)\]]+"),
        "[DRIVE_URL_REDACTED]",
    ),
    (
        re.compile(r"https?://www\.googleapis\.com/(?:upload/)?drive/v3/[^\s\"'<>)\]]+"),
        "[DRIVE_API_URL_REDACTED]",
    ),
    (
        re.compile(r"https?://www\.googleapis\.com/youtube/v3/[^\s\"'<>)\]]+"),
        "[YOUTUBE_API_URL_REDACTED]",
    ),
    (
        re.compile(r"https?://generativelanguage\.googleapis\.com/[^\s\"'<>)\]]+"),
        "[GEMINI_API_URL_REDACTED]",
    ),
    (
        re.compile(r"https?://files\.googleapis\.com/[^\s\"'<>)\]]+"),
        "[FILES_API_URL_REDACTED]",
    ),
    (
        re.compile(r"https?://api\.groq\.com/[^\s\"'<>)\]]+"),
        "[GROQ_API_URL_REDACTED]",
    ),
    (
        re.compile(r"(?i)(x-goog-api-key[\"']?\s*[:=]\s*[\"']?)[^\s\"',;]+"),
        r"\1[API_KEY_REDACTED]",
    ),
    (
        re.compile(r"([?&]key=)[^&\s\"'<>)\]]+"),
        r"\1[API_KEY_REDACTED]",
    ),
    (
        re.compile(r"https?://oauth2\.googleapis\.com/token[^\s\"'<>)\]]*"),
        "[OAUTH_URL_REDACTED]",
    ),
    (
        re.compile(r"https?://script\.google(?:usercontent)?\.com/[^\s\"'<>)\]]+"),
        "[GAS_WEBHOOK_URL_REDACTED]",
    ),
    (
        re.compile(r"'([A-Za-z0-9_-]{16,})'\s+in\s+parents"),
        "'[FOLDER_ID_REDACTED]' in parents",
    ),
)

_NOISY_THIRD_PARTY_LOGGERS: tuple[str, ...] = (
    "googleapiclient",
    "googleapiclient.discovery",
    "googleapiclient.http",
    "google.auth",
    "urllib3",
    "httpx",
    "httpcore",
    "weasyprint",
    "fontTools",
)


class SafeDiagnosticError(RuntimeError):
    """
    Classe base para erros operacionais controlados do Medhelp cuja mensagem
    contém apenas métricas/códigos técnicos (zero conteúdo de documento ou nomes).
    """


def is_public_log_safe_mode() -> bool:
    """Retorna True (padrão) quando logs devem ocultar mensagens livres de terceiros."""
    raw = os.environ.get("PUBLIC_LOG_SAFE")
    if raw is None or not raw.strip():
        return True
    return raw.strip().lower() not in ("0", "false", "no", "off")

_registered_secrets: set[str] = set()
_sorted_secrets_cache: tuple[str, ...] = ()
_emitted_gh_masks: set[str] = set()


def _rebuild_cache() -> None:
    global _sorted_secrets_cache
    _sorted_secrets_cache = tuple(sorted(_registered_secrets, key=len, reverse=True))


def clear_registered_masks() -> None:
    """Limpa máscaras registradas em memória (uso exclusivo em testes unitários)."""
    global _sorted_secrets_cache
    _registered_secrets.clear()
    _emitted_gh_masks.clear()
    _sorted_secrets_cache = ()


def _is_github_actions() -> bool:
    return os.environ.get("GITHUB_ACTIONS", "").strip().lower() == "true"


def register_mask(
    value: str | None,
    *,
    emit_github_mask: bool | None = None,
    mask_stream: TextIO | None = None,
) -> None:
    """
    Registra um valor sensível para redação em todos os logs e emite `::add-mask::`
    no GitHub Actions (linha por linha, evitando quebra em segredos multilinhas).
    """
    if not value or not isinstance(value, str):
        return

    should_emit = _is_github_actions() if emit_github_mask is None else emit_github_mask
    out_stream = mask_stream if mask_stream is not None else sys.stdout

    added_any = False
    for raw_line in value.splitlines():
        candidate = raw_line.strip()
        if len(candidate) < 6 or candidate.upper() in _PUBLIC_SAFE_TOKENS:
            continue
        if candidate not in _registered_secrets:
            _registered_secrets.add(candidate)
            added_any = True
        if should_emit and candidate not in _emitted_gh_masks:
            _emitted_gh_masks.add(candidate)
            out_stream.write(f"::add-mask::{candidate}\n")
            out_stream.flush()

    if added_any:
        _rebuild_cache()


def _extract_sensitive_json_values(node: Any, parent_key: str = "") -> Iterable[str]:
    if isinstance(node, dict):
        for k, v in node.items():
            yield from _extract_sensitive_json_values(v, str(k))
    elif isinstance(node, list):
        for item in node:
            yield from _extract_sensitive_json_values(item, parent_key)
    elif isinstance(node, str):
        val = node.strip()
        key_lower = parent_key.lower()
        # Mascara IDs de pastas/arquivos, URLs de webhooks, segredos ou tokens
        is_sensitive_key = (
            key_lower.endswith("_id")
            or "id" == key_lower
            or "folder" in key_lower
            or "pasta" in key_lower
            or "token" in key_lower
            or "secret" in key_lower
            or "key" in key_lower
            or "url" in key_lower
        )
        if is_sensitive_key or _DRIVE_ID_LIKE_RE.match(val):
            if len(val) >= 8 and val.upper() not in _PUBLIC_SAFE_TOKENS:
                yield val


def register_json_masks(
    raw_json: str | None,
    *,
    emit_github_mask: bool | None = None,
    mask_stream: TextIO | None = None,
) -> None:
    """
    Registra para mascaramento o payload JSON completo em memória e emite `::add-mask::`
    exclusivamente para os valores sensíveis extraídos (IDs/tokens/URLs/segredos),
    evitando spam de linhas estruturais de JSON indentado (ex.: `"UNDB": {`) no runner.
    """
    if not raw_json or not isinstance(raw_json, str):
        return

    try:
        parsed = json.loads(raw_json)
    except ValueError:
        register_mask(raw_json, emit_github_mask=emit_github_mask, mask_stream=mask_stream)
        return

    whole = raw_json.strip()
    if len(whole) >= 6 and whole.upper() not in _PUBLIC_SAFE_TOKENS:
        if whole not in _registered_secrets:
            _registered_secrets.add(whole)
            _rebuild_cache()

    for extracted in _extract_sensitive_json_values(parsed):
        register_mask(extracted, emit_github_mask=emit_github_mask, mask_stream=mask_stream)


def mask_env_secrets(
    env_keys: Iterable[str] = DEFAULT_SECRET_ENV_KEYS,
    *,
    emit_github_mask: bool | None = None,
    mask_stream: TextIO | None = None,
) -> None:
    """Varre variáveis de ambiente sensíveis e ativa mascaramento em memória + GitHub Actions."""
    for key in env_keys:
        val = os.environ.get(key)
        if not val:
            continue
        if key.endswith("_JSON") or val.lstrip().startswith("{"):
            register_json_masks(val, emit_github_mask=emit_github_mask, mask_stream=mask_stream)
        else:
            register_mask(val, emit_github_mask=emit_github_mask, mask_stream=mask_stream)


def sanitize_text(text: Any) -> str:
    """Remove segredos registrados, tokens OAuth/API e URLs/IDs do Google Drive de qualquer string."""
    if text is None:
        return ""
    out = text if isinstance(text, str) else str(text)
    if not out:
        return ""

    for secret in _sorted_secrets_cache:
        if secret in out:
            out = out.replace(secret, "[REDACTED]")

    for pattern, replacement in _REDACTION_PATTERNS:
        out = pattern.sub(replacement, out)

    return out


def register_filename_masks(filename: str | None) -> None:
    """
    Registra em memória (sem poluir `::add-mask::` do runner) o nome de arquivo
    do Drive e seus tokens longos para evitar vazamento em logs locais ou exceções.
    """
    if not filename or not isinstance(filename, str):
        return
    register_mask(filename, emit_github_mask=False)
    stem = re.sub(r"(\.[A-Za-z0-9]{1,5})+$", "", filename).strip()
    if stem:
        register_mask(stem, emit_github_mask=False)
        for token in re.split(r"[\s_()\[\]\-]+", stem):
            if len(token) >= 6 and token.upper() not in _PUBLIC_SAFE_TOKENS:
                register_mask(token, emit_github_mask=False)


def sanitize_exception(
    exc: BaseException,
    *,
    max_len: int = 240,
    public_safe: bool | None = None,
) -> str:
    """
    Converte uma exceção em resumo diagnóstico seguro sem expor URLs do Drive,
    nomes de arquivos privados, trechos de documentos ou payloads HTTP brutos.
    """
    exc_type = type(exc).__name__
    strict_public = is_public_log_safe_mode() if public_safe is None else public_safe

    # 1. googleapiclient.errors.HttpError -> apenas código HTTP + reason estruturado
    resp = getattr(exc, "resp", None)
    status = getattr(resp, "status", None)
    if status is not None:
        reason = ""
        error_details = getattr(exc, "error_details", None)
        if isinstance(error_details, list) and error_details:
            first = error_details[0]
            if isinstance(first, dict):
                reason = str(first.get("reason") or first.get("message") or "")
        if not reason:
            content = getattr(exc, "content", b"")
            if isinstance(content, (bytes, bytearray)) and content:
                try:
                    payload = json.loads(content.decode("utf-8", errors="replace"))
                    errors = payload.get("error", {}).get("errors", [])
                    if errors and isinstance(errors[0], dict):
                        reason = str(errors[0].get("reason") or "")
                    elif isinstance(payload.get("error"), str):
                        reason = payload["error"]
                except Exception:
                    reason = ""
        clean_reason = sanitize_text(reason)[:120] if reason else "http_error"
        return f"{exc_type}(status={status}, reason={clean_reason})"

    # 2. Exceções operacionais controladas do Medhelp (seguras por construção)
    if isinstance(exc, SafeDiagnosticError):
        clean_msg = sanitize_text(str(exc)).replace("\n", " ").strip()
        if len(clean_msg) > max_len:
            clean_msg = clean_msg[: max_len - 3] + "..."
        return f"{exc_type}: {clean_msg}" if clean_msg else exc_type

    # 3. Em modo público estrito (D9), exceções livres de bibliotecas externas não expõem str(exc)
    if strict_public:
        errno_val = getattr(exc, "errno", None)
        if errno_val is not None:
            return f"{exc_type}(errno={errno_val})"
        return f"{exc_type}(detalhe_omitido_repo_publico_D9)"

    clean_msg = sanitize_text(str(exc)).replace("\n", " ").strip()
    if len(clean_msg) > max_len:
        clean_msg = clean_msg[: max_len - 3] + "..."
    return f"{exc_type}: {clean_msg}" if clean_msg else exc_type


def anonymize_item(identifier: str) -> str:
    """Gera identificador curto determinístico (`item#a1b2c3`) para correlação sem expor nomes."""
    digest = hashlib.sha256((identifier or "").encode("utf-8")).hexdigest()[:6]
    return f"item#{digest}"


class SanitizingFormatter(logging.Formatter):
    """Formatter que higieniza a mensagem final (incluindo stacktraces) antes de escrever no stdout."""

    def format(self, record: logging.LogRecord) -> str:
        rendered = super().format(record)
        return sanitize_text(rendered)


def configure_safe_logging(
    level: int = logging.INFO,
    *,
    stream: TextIO | None = None,
    logger_name: str = "medhelp.worker",
) -> logging.Logger:
    """
    Configura logger higienizado para workers em repositório público e silencia
    bibliotecas HTTP verbosas que poderiam vazar URLs de API em nível INFO/WARNING.
    """
    mask_env_secrets()

    for noisy_name in _NOISY_THIRD_PARTY_LOGGERS:
        logging.getLogger(noisy_name).setLevel(logging.ERROR)

    logger = logging.getLogger(logger_name)
    logger.setLevel(level)
    logger.propagate = False

    # Substitui handlers existentes para evitar duplicação em reconfigurações/testes
    logger.handlers.clear()
    handler = logging.StreamHandler(stream if stream is not None else sys.stdout)
    handler.setLevel(level)
    handler.setFormatter(
        SanitizingFormatter(
            fmt="%(asctime)sZ [%(levelname)s] %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S",
        )
    )
    logger.addHandler(handler)
    return logger
