#!/usr/bin/env python3
"""
common/gemini_client.py — Cliente Google Gemini Flash compartilhado (DRY — Passo 44.6).

Fonte única de verdade para os workers Python (`transcribe_worker.py`, `tutoria/`):
  - Cascata oficial de modelos Flash alinhada com os dois `Config.js` do Apps Script
    (`gemini-2.5-flash` -> `gemini-3-flash-preview` -> `gemini-2.5-flash-lite`);
  - Timeout HTTP explícito (`GEMINI_HTTP_TIMEOUT_MS = 300_000`);
  - `SafetySetting` `BLOCK_NONE` para conteúdo médico acadêmico;
  - Exponential Backoff com Full Jitter em erros transientes, circuit-breaker em HTTP 404
    e cancelamento imediato em HTTP 401/403 (`API_KEY_INVALID` / `PERMISSION_DENIED`);
  - Validação estruturada genérica via `pydantic.TypeAdapter(response_schema)`;
  - Blindagem de credenciais e exceções conforme Decisão D9 (`log_guard`).
"""

from __future__ import annotations

import logging
import os
import random
import re
import time
from typing import Any, Callable, Sequence

from google import genai
from google.genai import types as genai_types
from pydantic import TypeAdapter

from .log_guard import SafeDiagnosticError, register_mask, sanitize_exception

# ==============================================================================
# CONSTANTES CENTRALIZADAS (ALINHADAS COM GAS Config.js — PASSO 44.5)
# ==============================================================================

DEFAULT_GEMINI_FLASH_MODELS: tuple[str, ...] = (
    "gemini-2.5-flash",
    "gemini-3-flash-preview",
    "gemini-2.5-flash-lite",
)

GEMINI_HTTP_TIMEOUT_MS: int = 300_000  # 5 min por chamada HTTP ao Gemini


class GeminiApiFatalError(SafeDiagnosticError):
    """Credencial inválida (401/403), payload irrecuperável ou esgotamento total da cascata Gemini."""


def build_medical_safety_settings() -> list[genai_types.SafetySetting]:
    """Desativa bloqueios falsos em terminologia médica (toxicologia, trauma, ginecologia, psiquiatria)."""
    return [
        genai_types.SafetySetting(
            category="HARM_CATEGORY_HARASSMENT",
            threshold="BLOCK_NONE",
        ),
        genai_types.SafetySetting(
            category="HARM_CATEGORY_HATE_SPEECH",
            threshold="BLOCK_NONE",
        ),
        genai_types.SafetySetting(
            category="HARM_CATEGORY_SEXUALLY_EXPLICIT",
            threshold="BLOCK_NONE",
        ),
        genai_types.SafetySetting(
            category="HARM_CATEGORY_DANGEROUS_CONTENT",
            threshold="BLOCK_NONE",
        ),
    ]


def extract_gemini_status_code(exc: BaseException) -> int | None:
    """Extrai o código HTTP (100–599) de exceções do SDK `google-genai` ou HTTP subjacentes."""
    for attr in ("code", "status_code", "http_status"):
        val = getattr(exc, attr, None)
        if isinstance(val, int) and 100 <= val <= 599:
            return val
    msg = str(exc)
    m = re.search(r"\b(400|401|403|404|408|429|500|502|503|504)\b", msg)
    return int(m.group(1)) if m else None


class BaseGeminiFlashClient:
    """
    Cliente base resiliente para Google Gemini Flash com cascata de modelos,
    Exponential Backoff + Full Jitter, circuit-breaker de modelos 404 e validação Pydantic v2.
    """

    def __init__(
        self,
        api_key: str,
        *,
        models: Sequence[str] | None = None,
        genai_client: Any | None = None,
        http_timeout_ms: int = GEMINI_HTTP_TIMEOUT_MS,
        max_retries_per_model: int = 3,
        base_delay: float = 1.2,
        sleep_fn: Callable[[float], None] = time.sleep,
        logger: logging.Logger | None = None,
    ) -> None:
        cleaned_key = (api_key or "").strip()
        if not cleaned_key and genai_client is None:
            raise GeminiApiFatalError("GEMINI_API_KEY ausente no ambiente.")
        if cleaned_key:
            register_mask(cleaned_key)

        self._http_timeout_ms = max(1_000, int(http_timeout_ms))
        self._client = (
            genai_client
            if genai_client is not None
            else genai.Client(
                api_key=cleaned_key,
                http_options={"timeout": self._http_timeout_ms},
            )
        )
        self._models = tuple(models) if models else DEFAULT_GEMINI_FLASH_MODELS
        self._max_retries = max(1, int(max_retries_per_model))
        self._base_delay = max(0.0, float(base_delay))
        self._sleep = sleep_fn
        self._logger = logger or logging.getLogger("medhelp.worker")
        self._unavailable_models: set[str] = set()
        self._safety_settings = build_medical_safety_settings()

    @classmethod
    def from_env(
        cls,
        *,
        env: dict[str, str] | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        logger: logging.Logger | None = None,
    ) -> Any:
        source = env if env is not None else os.environ
        raw_models = (source.get("GEMINI_FLASH_MODELS") or "").strip()
        models = (
            [m.strip() for m in raw_models.split(",") if m.strip()]
            if raw_models
            else list(DEFAULT_GEMINI_FLASH_MODELS)
        )
        return cls(
            source.get("GEMINI_API_KEY", ""),
            models=models,
            sleep_fn=sleep_fn,
            logger=logger,
        )

    def _backoff(self, attempt: int) -> None:
        if self._base_delay <= 0:
            self._sleep(0.0)
            return
        ceiling = min(30.0, self._base_delay * (2**attempt))
        self._sleep(random.uniform(ceiling * 0.25, ceiling))

    def generate_with_cascade(
        self,
        contents: Any,
        *,
        system_instruction: str,
        op_label: str = "gemini_call",
        temperature: float = 0.0,
        response_schema: Any | None = None,
    ) -> Any:
        active_models = [m for m in self._models if m not in self._unavailable_models]
        if not active_models:
            active_models = list(self._models)

        adapter = TypeAdapter(response_schema) if response_schema is not None else None
        last_status: int | None = None

        for model_name in active_models:
            for attempt in range(self._max_retries):
                try:
                    cfg_kwargs: dict[str, Any] = {
                        "system_instruction": system_instruction,
                        "temperature": temperature,
                        "safety_settings": self._safety_settings,
                    }
                    if response_schema is not None:
                        cfg_kwargs["response_mime_type"] = "application/json"
                        cfg_kwargs["response_schema"] = response_schema

                    resp = self._client.models.generate_content(
                        model=model_name,
                        contents=contents,
                        config=genai_types.GenerateContentConfig(**cfg_kwargs),
                    )

                    if response_schema is not None:
                        parsed = getattr(resp, "parsed", None)
                        if parsed is not None:
                            return parsed
                        raw_txt = (getattr(resp, "text", None) or "").strip()
                        if not raw_txt:
                            raise ValueError("Resposta JSON vazia do Gemini.")
                        raw_txt = re.sub(r"^```(?:json)?\s*", "", raw_txt)
                        raw_txt = re.sub(r"\s*```$", "", raw_txt)
                        assert adapter is not None
                        return adapter.validate_json(raw_txt)

                    text_out = (getattr(resp, "text", None) or "").strip()
                    if not text_out:
                        raise ValueError("Resposta textual vazia do Gemini.")
                    return text_out

                except Exception as exc:
                    status = extract_gemini_status_code(exc)
                    last_status = status
                    msg_upper = str(exc).upper()

                    if (
                        status in (401, 403)
                        or "API_KEY_INVALID" in msg_upper
                        or "PERMISSION_DENIED" in msg_upper
                    ):
                        raise GeminiApiFatalError(
                            f"Credencial GEMINI_API_KEY recusada em {op_label} (HTTP {status or 'AUTH'})."
                        ) from exc

                    if status == 404 or "NOT_FOUND" in msg_upper:
                        self._unavailable_models.add(model_name)
                        self._logger.info(
                            "[GEMINI] Modelo %s indisponivel (404) em %s -> escalando cascata.",
                            model_name,
                            op_label,
                        )
                        break

                    if status == 400 and "INVALID_ARGUMENT" in msg_upper and response_schema is None:
                        raise GeminiApiFatalError(
                            f"Requisicao recusada pelo Gemini em {op_label} (HTTP 400)."
                        ) from exc

                    if attempt + 1 < self._max_retries:
                        self._logger.warning(
                            "[GEMINI RETRY] %s falhou em %s (tentativa %d/%d, status=%s): %s",
                            op_label,
                            model_name,
                            attempt + 1,
                            self._max_retries,
                            status or "net",
                            sanitize_exception(exc),
                        )
                        self._backoff(attempt)
                    else:
                        self._logger.warning(
                            "[GEMINI FALLBACK] Esgotadas %d tentativas em %s (%s) -> proximo modelo.",
                            self._max_retries,
                            model_name,
                            op_label,
                        )

        raise GeminiApiFatalError(
            f"Todos os modelos Gemini Flash falharam em {op_label} (ultimo_status={last_status or 'n/a'})."
        )

    # Alias retrocompatível para chamadores internos herdados
    _generate_with_cascade = generate_with_cascade

    def generate_structured(
        self,
        contents: Any,
        *,
        system_instruction: str,
        response_schema: Any,
        op_label: str = "gemini_call",
        temperature: float = 0.0,
    ) -> Any:
        """Executa geração JSON estruturada validada por `response_schema` (Pydantic v2)."""
        return self.generate_with_cascade(
            contents,
            system_instruction=system_instruction,
            op_label=op_label,
            temperature=temperature,
            response_schema=response_schema,
        )
