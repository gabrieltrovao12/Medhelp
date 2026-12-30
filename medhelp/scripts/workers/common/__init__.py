"""Shared infrastructure utilities for Medhelp cloud workers (Drive, Gemini, Folders & Log Guard)."""

from .drive_client import (
    DriveAuthConfigError,
    DriveAuthError,
    DriveClient,
    DriveError,
    DriveIntegrityError,
)
from .folders_config import (
    KNOWN_TURMA_DEFAULTS,
    build_default_router,
    discover_tutoria_sibling_folder,
    find_child_folder_case_insensitive,
    normalize_nfc,
    parse_bool_flag,
    parse_drive_rfc3339,
    parse_folders_json_dict,
    pick_first_id,
    resolve_target_turmas,
)
from .gas_webhook import (
    ACCEPTED_GAS_WEBHOOK_STATUSES,
    RETRYABLE_GAS_HTTP_CODES,
    trigger_gas_webhook,
)
from .gemini_client import (
    DEFAULT_GEMINI_FLASH_MODELS,
    GEMINI_HTTP_TIMEOUT_MS,
    BaseGeminiFlashClient,
    GeminiApiFatalError,
    build_medical_safety_settings,
    extract_gemini_status_code,
)
from .log_guard import (
    anonymize_item,
    configure_safe_logging,
    mask_env_secrets,
    register_json_masks,
    register_mask,
    sanitize_exception,
    sanitize_text,
)

__all__ = [
    "ACCEPTED_GAS_WEBHOOK_STATUSES",
    "BaseGeminiFlashClient",
    "DEFAULT_GEMINI_FLASH_MODELS",
    "DriveAuthConfigError",
    "DriveAuthError",
    "DriveClient",
    "DriveError",
    "DriveIntegrityError",
    "GEMINI_HTTP_TIMEOUT_MS",
    "GeminiApiFatalError",
    "KNOWN_TURMA_DEFAULTS",
    "RETRYABLE_GAS_HTTP_CODES",
    "anonymize_item",
    "build_default_router",
    "build_medical_safety_settings",
    "configure_safe_logging",
    "discover_tutoria_sibling_folder",
    "extract_gemini_status_code",
    "find_child_folder_case_insensitive",
    "mask_env_secrets",
    "normalize_nfc",
    "parse_bool_flag",
    "parse_drive_rfc3339",
    "parse_folders_json_dict",
    "pick_first_id",
    "register_json_masks",
    "register_mask",
    "resolve_target_turmas",
    "sanitize_exception",
    "sanitize_text",
    "trigger_gas_webhook",
]
