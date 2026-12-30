"""
gas_webhook.py — Cliente HTTP DRY e resiliente para Web Apps do Google Apps Script (`doPost`).

Gerencia:
  - Mascaramento D9 automático de `webhook_url` e `webhook_secret` (`register_mask`).
  - Redirecionamento `HTTP 302 -> GET` nativo do Apps Script (`follow_redirects=True`).
  - *Exponential Backoff + Full Jitter* em `HTTP 429/5xx` e falhas transitórias de transporte.
  - Validação determinística do payload JSON (`status in ("agendado", "sucesso")`).
"""

from __future__ import annotations

import logging
import random
import time
from typing import Any, Callable, Mapping

import httpx

from .log_guard import register_mask, sanitize_exception

ACCEPTED_GAS_WEBHOOK_STATUSES: tuple[str, ...] = ("agendado", "sucesso")
RETRYABLE_GAS_HTTP_CODES: frozenset[int] = frozenset({429, 500, 502, 503, 504})


def trigger_gas_webhook(
    webhook_url: str,
    *,
    target_label: str,
    env_var_hint: str,
    origem: str,
    webhook_secret: str | None = None,
    extra_payload: Mapping[str, Any] | None = None,
    http_client: httpx.Client | None = None,
    timeout_sec: float = 30.0,
    max_retries: int = 3,
    base_delay: float = 1.5,
    sleep_fn: Callable[[float], None] = time.sleep,
    logger: logging.Logger | None = None,
) -> bool:
    """
    Aciona um endpoint `doPost` do Google Apps Script de forma resiliente e blindada por D9.

    Retorna `True` quando o Web App responde `HTTP 200` com JSON válido contendo
    `status in ("agendado", "sucesso")`, ou `False` caso não esteja configurado ou falhe
    após as tentativas (sem levantar exceção, permitindo operação fail-safe nos workers).
    """
    log = logger or logging.getLogger("medhelp.worker")
    url = (webhook_url or "").strip()
    if not url:
        log.warning("[WEBHOOK] %s nao configurada; disparo para %s pulado.", env_var_hint, target_label)
        return False

    register_mask(url)
    secret = (webhook_secret or "").strip()
    if secret:
        register_mask(secret)

    payload: dict[str, Any] = {"origem": origem}
    if extra_payload:
        for key, value in extra_payload.items():
            if value is not None:
                payload[str(key)] = value
    if secret:
        payload["token"] = secret

    owns_client = http_client is None
    client = http_client or httpx.Client(
        follow_redirects=True,
        timeout=httpx.Timeout(timeout_sec, connect=15.0),
    )

    attempts = max(1, int(max_retries))
    try:
        for attempt in range(attempts):
            try:
                resp = client.post(url, json=payload)
                code = resp.status_code

                if code == 200:
                    try:
                        body = resp.json()
                    except ValueError:
                        final_host = (resp.url.host or "").lower() if getattr(resp, "url", None) else ""
                        if "accounts.google.com" in final_host:
                            log.error(
                                "[WEBHOOK] %s redirecionou para login Google (verifique webapp.access=ANYONE_ANONYMOUS no appsscript.json).",
                                target_label,
                            )
                        else:
                            log.error(
                                "[WEBHOOK] HTTP 200 sem JSON valido ao acionar %s (verifique implantacao Web App do GAS).",
                                target_label,
                            )
                        return False

                    if not isinstance(body, dict):
                        log.error("[WEBHOOK] Resposta JSON inesperada ao acionar %s.", target_label)
                        return False

                    status = str(body.get("status") or "").strip().lower()
                    if status in ACCEPTED_GAS_WEBHOOK_STATUSES:
                        pipeline_info = str(body.get("pipeline") or "").strip().lower()
                        extra_info = f", pipeline={pipeline_info}" if pipeline_info else ""
                        log.info(
                            "[WEBHOOK] %s acionado com sucesso (status=%s%s).",
                            target_label,
                            status,
                            extra_info,
                        )
                        return True

                    log.error(
                        "[WEBHOOK] %s rejeitou o disparo (status=%s).",
                        target_label,
                        status or "desconhecido",
                    )
                    return False

                if code in RETRYABLE_GAS_HTTP_CODES and attempt + 1 < attempts:
                    delay = random.uniform(0.5, max(0.8, base_delay * (2**attempt)))
                    log.warning(
                        "[WEBHOOK RETRY] HTTP %d em %s na tentativa %d/%d -> aguardando %.2fs.",
                        code,
                        target_label,
                        attempt + 1,
                        attempts,
                        delay,
                    )
                    sleep_fn(delay)
                    continue

                if code == 404:
                    log.error(
                        "[WEBHOOK] HTTP 404 ao acionar %s (verifique URL /exec e bloco 'webapp' em appsscript.json).",
                        target_label,
                    )
                else:
                    log.error("[WEBHOOK] Falha HTTP %d ao acionar %s.", code, target_label)
                return False

            except httpx.HTTPError as err:
                if attempt + 1 < attempts:
                    delay = random.uniform(0.5, max(0.8, base_delay * (2**attempt)))
                    log.warning(
                        "[WEBHOOK RETRY] Excecao de rede em %s na tentativa %d/%d (%s) -> aguardando %.2fs.",
                        target_label,
                        attempt + 1,
                        attempts,
                        sanitize_exception(err),
                        delay,
                    )
                    sleep_fn(delay)
                    continue
                log.error(
                    "[WEBHOOK] Falha definitiva de rede ao acionar %s: %s",
                    target_label,
                    sanitize_exception(err),
                )
                return False
    finally:
        if owns_client:
            client.close()

    return False
