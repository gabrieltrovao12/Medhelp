#!/usr/bin/env python3
"""
common/folders_config.py — Configuração de turmas, âncoras Drive e utilitários DRY (Passo 44.6).

Centraliza metadados de turmas (`UNDB`, `CEUMA`), parsing seguro de `MEDHELP_FOLDERS_JSON`,
resolução de turmas-alvo (`--turma` / `INPUT_TURMA` / `DISPATCH_TURMAS_JSON`), helpers de
normalização Unicode/booleanos/timestamps RFC 3339 e descoberta de pastas-irmãs no Google Drive.
"""

from __future__ import annotations

import json
import os
import unicodedata
from datetime import datetime, timezone
from typing import Any, Callable, Sequence

from .drive_client import FOLDER_MIME_TYPE, DriveClient
from .log_guard import register_json_masks, register_mask

# ==============================================================================
# FONTE ÚNICA DE VERDADE DE TURMAS E ÂNCORAS CONHECIDAS (TurmaRouter.js)
# ==============================================================================

KNOWN_TURMA_DEFAULTS: dict[str, dict[str, str]] = {
    "UNDB": {
        "monitor": "João Gabriel R. Trovão",
        "sufixo": " - UNDB",
        "resumos_prontos_id": "1QnAfngespsRRQfEHouqcXq1x2MTxgPa6",
        "transcricoes_txt_id": "1qRBLRtpsNRUDiOn99mg2wA5qhwLvRJIh",
        "tutoria_saida_anchor_id": "1woWImU-UQFDEEFPUBrOu9S1s7LJU16TB",
    },
    "CEUMA": {
        "monitor": "Gabriel Torquato",
        "sufixo": " - CEUMA",
        "resumos_prontos_id": "1mU2kiF4kLiascykOTXL0Ul0L4qrDY6mT",
        "transcricoes_txt_id": "1M8aiwpKDCvdsf5Sfo-QqiQ_XfmqbjJBF",
        "tutoria_saida_anchor_id": "1f6yaGoYPaBVgUsw5db08H79yu3ptPJkj",
    },
}


def build_default_router(*, include_tutoria_anchor: bool = False) -> dict[str, dict[str, str]]:
    """Retorna visão enxuta de `KNOWN_TURMA_DEFAULTS` para os workers de Fase 1, 2 ou 3."""
    keys = ("monitor", "sufixo", "tutoria_saida_anchor_id") if include_tutoria_anchor else ("monitor", "sufixo")
    return {
        sigla: {k: info[k] for k in keys}
        for sigla, info in KNOWN_TURMA_DEFAULTS.items()
    }


def normalize_nfc(text: Any) -> str:
    """Normaliza strings para Unicode NFC preservando integridade entre macOS/iPadOS (NFD) e Linux/Drive."""
    return unicodedata.normalize("NFC", str(text or ""))


def parse_bool_flag(raw: Any, default: bool = False) -> bool:
    """Converte strings/booleanos de env, CLI, frontmatter ou `sessao.json` de forma determinística."""
    if raw is None:
        return default
    if isinstance(raw, bool):
        return raw
    s = str(raw).strip().lower()
    if s in ("1", "true", "yes", "y", "sim", "s", "on"):
        return True
    if s in ("0", "false", "no", "n", "nao", "não", "off"):
        return False
    return default


def parse_drive_rfc3339(ts_str: str | None) -> float | None:
    """Converte timestamps RFC 3339 do Google Drive (`...Z` ou `+00:00`, com ou sem fração) em epoch UTC."""
    if not ts_str:
        return None
    cleaned = str(ts_str).strip()
    if not cleaned:
        return None
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except ValueError:
        return None


def pick_first_id(
    mapping: dict[str, Any],
    candidate_keys: Sequence[str],
    *,
    mask: bool = True,
) -> str:
    """Extrai o primeiro ID de pasta Drive válido (não vazio, sem placeholder `PREENCHER_` / `[PENDENTE]`)."""
    for key in candidate_keys:
        val = mapping.get(key)
        if isinstance(val, str):
            cleaned = val.strip()
            if (
                cleaned
                and not cleaned.startswith("PREENCHER_")
                and "[PENDENTE]" not in cleaned
            ):
                if mask:
                    register_mask(cleaned)
                return cleaned
    return ""


def parse_folders_json_dict(
    raw_json: str,
    *,
    error_cls: type[Exception] = ValueError,
) -> dict[str, Any]:
    """Registra máscaras D9, faz parsing de `MEDHELP_FOLDERS_JSON` e valida objeto raiz dict."""
    cleaned = (raw_json or "").strip()
    if not cleaned:
        raise error_cls("Variavel MEDHELP_FOLDERS_JSON ausente ou vazia.")

    register_json_masks(cleaned)
    try:
        parsed = json.loads(cleaned)
    except ValueError as err:
        raise error_cls("MEDHELP_FOLDERS_JSON nao contem JSON valido.") from err

    if not isinstance(parsed, dict):
        raise error_cls("MEDHELP_FOLDERS_JSON deve ser um objeto JSON por sigla de turma.")
    return parsed


def resolve_target_turmas(
    cli_turma: str | None = None,
    *,
    env: dict[str, str] | None = None,
    known_turmas: Sequence[str] | None = None,
    error_cls: type[Exception] = ValueError,
) -> list[str]:
    """
    Determina quais turmas devem ser varridas:
      1. Argumento CLI `--turma` (se `UNDB` ou `CEUMA`)
      2. `INPUT_TURMA` do `workflow_dispatch`
      3. `DISPATCH_TURMAS_JSON` do `repository_dispatch` (`client_payload.turmas`)
      4. Padrão: todas as turmas conhecidas (`['UNDB', 'CEUMA']`)
    """
    source = env if env is not None else os.environ
    known = tuple(known_turmas) if known_turmas else tuple(KNOWN_TURMA_DEFAULTS.keys())

    for candidate in (cli_turma, source.get("INPUT_TURMA")):
        val = (candidate or "").strip().upper()
        if val and val != "TODAS":
            if val not in known:
                raise error_cls(f"Turma '{val}' invalida. Use TODAS ou uma de: {list(known)}")
            return [val]

    dispatch_raw = (source.get("DISPATCH_TURMAS_JSON") or "").strip()
    if dispatch_raw and dispatch_raw.lower() != "null":
        try:
            parsed = json.loads(dispatch_raw)
            if isinstance(parsed, list):
                valid = [str(t).strip().upper() for t in parsed if str(t).strip().upper() in known]
                if valid:
                    return list(dict.fromkeys(valid))
        except ValueError:
            pass

    return list(known)


def find_child_folder_case_insensitive(
    drive_client: DriveClient,
    parent_id: str,
    target_name: str,
    *,
    clean_fn: Callable[[Any], str] | None = None,
) -> str | None:
    """Localiza subpasta filha por nome exato NFC, case-insensitive ou normalizado (sem acentos/pontuação)."""
    target_nfc = normalize_nfc(target_name).strip()
    exact = drive_client.find_files_by_name(parent_id, target_nfc, mime_type=FOLDER_MIME_TYPE)
    if exact:
        found_id = str(exact[0]["id"])
        register_mask(found_id)
        return found_id

    subfolders = drive_client.list_files(parent_id, mime_type=FOLDER_MIME_TYPE)
    target_fold = target_nfc.casefold()
    for folder in subfolders:
        f_name = normalize_nfc(folder.get("name")).strip()
        if f_name.casefold() == target_fold:
            found_id = str(folder["id"])
            register_mask(found_id)
            return found_id

    if clean_fn is not None:
        target_clean = clean_fn(target_nfc)
        if target_clean:
            for folder in subfolders:
                f_name = normalize_nfc(folder.get("name")).strip()
                if clean_fn(f_name) == target_clean:
                    found_id = str(folder["id"])
                    register_mask(found_id)
                    return found_id
    return None


def discover_tutoria_sibling_folder(
    drive_client: DriveClient,
    transcricoes_base_id: str,
    *,
    sigla: str,
    sufixo: str,
    clean_fn: Callable[[Any], str] | None = None,
) -> str:
    """
    Sobe de `transcricoes_base_id` (`Transcrições - {TURMA}`) até o pai (`Logística - {TURMA}`)
    e localiza a pasta-irmã `Tutoria - {TURMA}` / `Tutoria`.
    """
    if not transcricoes_base_id:
        return ""
    try:
        tr_meta = drive_client.get_file_metadata(
            transcricoes_base_id,
            fields="id, name, parents",
        )
        log_parents = [str(p) for p in (tr_meta.get("parents") or []) if p]
        if not log_parents:
            return ""
        logistica_id = log_parents[0]
        for cand in (f"Tutoria{sufixo}", f"Tutoria - {sigla}", "Tutoria"):
            found = find_child_folder_case_insensitive(
                drive_client,
                logistica_id,
                cand,
                clean_fn=clean_fn,
            )
            if found:
                return found
    except Exception:
        pass
    return ""
