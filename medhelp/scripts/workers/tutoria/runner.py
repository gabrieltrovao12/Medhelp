#!/usr/bin/env python3
"""
tutoria/runner.py — Orquestração modular da sessão PBL na nuvem (`preview` | `gerar`) + CLI.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import logging
import os
import re
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Sequence

import httpx
from pypdf import PdfReader

from common.drive_client import DriveClient, DriveError
from common.gas_webhook import trigger_gas_webhook
from common.log_guard import (
    anonymize_item,
    configure_safe_logging,
    register_filename_masks,
    register_mask,
    sanitize_exception,
)
from tutoria.drive_topology import (
    build_combined_book_catalog,
    discover_roteiro_in_session_folder,
    ensure_referenced_books_downloaded,
    load_json_file_from_items,
    load_merged_offsets,
    render_preview_markdown,
    resolve_drive_folder_spec,
    resolve_turma_tutoria_config,
    resolve_tutoria_output_folder_id,
)
from tutoria.offsets import (
    aplicar_fusoes,
    aplicar_offsets_deterministicos,
    consolidar_cortes_contiguos,
    sincronizar_videos_config_base,
    validar_config,
)
from tutoria.pdf_engine import gerar_pdf_completo, gerar_pdf_objetivo
from tutoria.schemas import (
    CONFIG_FILENAME,
    DRIVE_LIST_FIELDS,
    PREVIEW_FILENAME,
    SESSAO_FILENAME,
    SYSTEM_PROMPT_CONVERSAO,
    DriveBookEntry,
    GeminiApiFatalError,
    ObjetivoJSON,
    SessionParameters,
    TAMANHO_MINIMO_PDF_BYTES,
    TurmaTutoriaConfig,
    TutoriaConfigError,
    TutoriaExecutionResult,
    TutoriaGeminiClient,
    TutoriaValidationError,
    TutoriaWorkerError,
    _GENERATED_COMPLETO_PDF_RE,
    _parse_bool_flag,
    extract_roteiro_frontmatter,
    is_explicit_clear_fusoes,
    normalizar_nfc,
    normalizar_objetivos_extraidos,
    parse_fusoes_spec,
)
from tutoria.youtube import adicionar_videos

# ==============================================================================
# MESCLAGEM DE PARÂMETROS & CONVERSÃO OCANES DO ROTEIRO
# ==============================================================================


def _merge_session_parameters(
    cli_params: SessionParameters,
    sessao_json: dict[str, Any] | None,
    frontmatter: dict[str, Any] | None,
    *,
    explicit_overrides: dict[str, bool] | None = None,
    cli_direct_overrides: dict[str, bool] | None = None,
) -> SessionParameters:
    """
    Combina parâmetros com precedência determinística:
      `CLI direto` > `workflow_dispatch diferente do default` > `frontmatter explícito` > `sessao.json` > `defaults`.
    """
    ov = explicit_overrides or {}
    cli_ov = cli_direct_overrides or {}
    sj = sessao_json if isinstance(sessao_json, dict) else {}
    fm = frontmatter if isinstance(frontmatter, dict) else {}

    modulo = (
        cli_params.modulo_nome
        if ov.get("modulo_nome") or cli_params.modulo_nome
        else str(sj.get("modulo_nome") or fm.get("modulo_nome") or "")
    )
    problema = (
        cli_params.problema_nome
        if ov.get("problema_nome") or cli_params.problema_nome
        else str(sj.get("problema_nome") or fm.get("problema_nome") or "")
    )

    if ov.get("fusoes"):
        fusoes = cli_params.fusoes
    elif cli_params.fusoes:
        fusoes = cli_params.fusoes
    elif "fusoes" in sj:
        fusoes = parse_fusoes_spec(sj.get("fusoes"))
    elif "fusoes" in fm:
        fusoes = parse_fusoes_spec(fm.get("fusoes"))
    else:
        fusoes = []

    def _resolve_bool(key: str, current_val: bool, default_val: bool) -> bool:
        if cli_ov.get(key) or ov.get(f"_cli_{key}"):
            return current_val
        if (ov.get(key) or explicit_overrides is None) and current_val != default_val:
            return current_val
        if key in fm:
            return _parse_bool_flag(fm.get(key), default_val)
        if key in sj:
            return _parse_bool_flag(sj.get(key), default_val)
        return current_val

    pasta_saida = (
        cli_params.pasta_saida
        if cli_params.pasta_saida
        else str(fm.get("pasta_saida") or sj.get("pasta_saida") or "")
    )

    return SessionParameters(
        turma=cli_params.turma,
        modo=cli_params.modo,
        pasta_sessao=cli_params.pasta_sessao,
        pasta_saida=pasta_saida.strip(),
        modulo_nome=modulo.strip(),
        problema_nome=problema.strip(),
        fusoes=fusoes,
        curar_videos=_resolve_bool("curar_videos", cli_params.curar_videos, True),
        gerar_pdf_completo=_resolve_bool("gerar_pdf_completo", cli_params.gerar_pdf_completo, False),
        incluir_indice_fontes=_resolve_bool(
            "incluir_indice_fontes", cli_params.incluir_indice_fontes, True
        ),
        incluir_rodape_paginas=_resolve_bool(
            "incluir_rodape_paginas", cli_params.incluir_rodape_paginas, True
        ),
        disparar_flashcards=_resolve_bool(
            "disparar_flashcards", cli_params.disparar_flashcards, True
        ),
        forcar_reconversao=cli_params.forcar_reconversao,
        recurar_videos=cli_params.recurar_videos,
        dry_run=cli_params.dry_run,
    )


def converter_roteiro_para_config_raw(
    texto_roteiro: str,
    catalogo_nomes: Sequence[str],
    gemini_client: TutoriaGeminiClient,
    *,
    diagnostics: list[str] | None = None,
) -> list[dict[str, Any]]:
    cleaned = (texto_roteiro or "").strip()
    if len(cleaned) < 20:
        raise TutoriaConfigError("Roteiro do NotebookLM vazio ou muito curto (< 20 caracteres).")

    lista_arquivos = (
        "\n".join(f"  • {nome}" for nome in sorted(catalogo_nomes))
        if catalogo_nomes
        else "  • (Nenhum PDF listado na biblioteca)"
    )
    sys_prompt = SYSTEM_PROMPT_CONVERSAO.replace("{lista_arquivos}", lista_arquivos)
    prompt = f"ROTEIRO PARA CONVERTER:\n\n{cleaned}"

    resposta = gemini_client.generate_structured(
        prompt,
        system_instruction=sys_prompt,
        response_schema=list[ObjetivoJSON],
        op_label="converter_roteiro_notebooklm",
    )
    if not resposta:
        raise TutoriaConfigError("Conversao do roteiro retornou 0 objetivos estruturados.")

    config_norm = normalizar_objetivos_extraidos(resposta, diagnostics=diagnostics)
    if not config_norm:
        raise TutoriaConfigError("Nenhum objetivo com cobertura bibliografica encontrado no roteiro.")
    return config_norm


# ==============================================================================
# ESTÁGIOS COESOS DE ORQUESTRAÇÃO DA SESSÃO NA NUVEM (REFATORAÇÃO PASSO 44.6)
# ==============================================================================


@dataclass
class _SessionRuntimeContext:
    turma_cfg: TurmaTutoriaConfig
    session_folder_id: str
    sess_tag: str
    session_items: list[dict[str, Any]]
    sessao_saved: dict[str, Any]
    roteiro_body: str
    roteiro_sha256: str
    roteiro_arquivo: str
    effective_params: SessionParameters
    catalog: dict[str, DriveBookEntry]
    offsets_dict: dict[str, Any]


def _load_session_context(
    params: SessionParameters,
    *,
    drive_client: DriveClient,
    raw_folders_json: str,
    explicit_overrides: dict[str, bool] | None,
    cli_direct_overrides: dict[str, bool] | None,
    log: logging.Logger,
) -> _SessionRuntimeContext:
    turma_cfg = resolve_turma_tutoria_config(raw_folders_json, params.turma, drive_client)

    session_roots = [
        r
        for r in (turma_cfg.tutoria_sessoes_id, turma_cfg.tutoria_base_id, turma_cfg.tutoria_livros_id)
        if r
    ]
    session_folder_id = resolve_drive_folder_spec(
        drive_client,
        params.pasta_sessao,
        default_folder_id=turma_cfg.tutoria_base_id,
        root_candidates=session_roots,
        create_if_missing=False,
    )
    same_as_library = session_folder_id == turma_cfg.tutoria_livros_id
    sess_tag = anonymize_item(f"{turma_cfg.sigla}:{session_folder_id}")

    library_items = drive_client.list_files(turma_cfg.tutoria_livros_id, fields=DRIVE_LIST_FIELDS)
    session_items = (
        library_items
        if same_as_library
        else drive_client.list_files(session_folder_id, fields=DRIVE_LIST_FIELDS)
    )

    sessao_saved: dict[str, Any] = {}
    try:
        loaded_sj = load_json_file_from_items(drive_client, session_items, SESSAO_FILENAME)
        if isinstance(loaded_sj, dict):
            sessao_saved = loaded_sj
    except Exception:
        sessao_saved = {}

    roteiro_preferred = str(sessao_saved.get("roteiro_arquivo") or "")
    roteiro_found = discover_roteiro_in_session_folder(
        drive_client,
        session_items,
        preferred_name=roteiro_preferred,
    )

    frontmatter: dict[str, Any] = {}
    roteiro_body = ""
    roteiro_sha256 = ""
    roteiro_arquivo = roteiro_preferred
    if roteiro_found is not None:
        roteiro_item, raw_roteiro = roteiro_found
        found_name = normalizar_nfc(str(roteiro_item.get("name") or "").strip())
        if found_name:
            roteiro_arquivo = found_name
            register_filename_masks(found_name)
        frontmatter, roteiro_body = extract_roteiro_frontmatter(raw_roteiro)
        if roteiro_body.strip():
            roteiro_sha256 = hashlib.sha256(roteiro_body.strip().encode("utf-8")).hexdigest()

    effective_params = _merge_session_parameters(
        params,
        sessao_saved,
        frontmatter,
        explicit_overrides=explicit_overrides,
        cli_direct_overrides=cli_direct_overrides,
    )
    if effective_params.modulo_nome:
        register_filename_masks(effective_params.modulo_nome)
    if effective_params.problema_nome:
        register_filename_masks(effective_params.problema_nome)

    catalog = build_combined_book_catalog(
        library_items,
        session_items,
        same_folder=same_as_library,
    )
    offsets_dict = load_merged_offsets(
        drive_client,
        library_items,
        session_items,
        same_folder=same_as_library,
    )
    for drive_name, entry in catalog.items():
        if entry.local_name != drive_name and entry.local_name not in offsets_dict:
            if drive_name in offsets_dict:
                offsets_dict[entry.local_name] = offsets_dict[drive_name]

    log.info(
        "[%s] Sessao %s iniciada (modo=%s, catalogo_pdfs=%d, offsets_mapeados=%d, dry_run=%s).",
        turma_cfg.sigla,
        sess_tag,
        effective_params.modo,
        len(catalog),
        len(offsets_dict),
        effective_params.dry_run,
    )

    return _SessionRuntimeContext(
        turma_cfg=turma_cfg,
        session_folder_id=session_folder_id,
        sess_tag=sess_tag,
        session_items=session_items,
        sessao_saved=sessao_saved,
        roteiro_body=roteiro_body,
        roteiro_sha256=roteiro_sha256,
        roteiro_arquivo=roteiro_arquivo,
        effective_params=effective_params,
        catalog=catalog,
        offsets_dict=offsets_dict,
    )


def _resolve_or_convert_config_base(
    ctx: _SessionRuntimeContext,
    *,
    drive_client: DriveClient,
    gemini_client: TutoriaGeminiClient | None,
    diagnostics: list[str],
    sleep_fn: Callable[[float], None],
    log: logging.Logger,
) -> tuple[list[dict[str, Any]], bool]:
    existing_config: list[dict[str, Any]] | None = None
    try:
        loaded_cfg = load_json_file_from_items(drive_client, ctx.session_items, CONFIG_FILENAME)
        if isinstance(loaded_cfg, list):
            existing_config = loaded_cfg
    except Exception:
        existing_config = None

    saved_sha = str(ctx.sessao_saved.get("roteiro_sha256") or "")
    roteiro_changed = bool(ctx.roteiro_sha256 and ctx.roteiro_sha256 != saved_sha)

    must_convert = (
        ctx.effective_params.forcar_reconversao
        or existing_config is None
        or roteiro_changed
    )
    if not must_convert:
        assert existing_config is not None
        return copy.deepcopy(existing_config), False

    if not ctx.roteiro_body.strip():
        raise TutoriaConfigError(
            "Nenhum roteiro do NotebookLM (roteiro.md / roteiro.txt / Google Doc) nem config.json encontrado na pasta da sessao."
        )
    gem = gemini_client or TutoriaGeminiClient.from_env(sleep_fn=sleep_fn, logger=log)
    config_base = converter_roteiro_para_config_raw(
        ctx.roteiro_body,
        list(ctx.catalog.keys()),
        gem,
        diagnostics=diagnostics,
    )
    return config_base, True


def _curate_session_videos_if_needed(
    ctx: _SessionRuntimeContext,
    config_base: list[dict[str, Any]],
    config_efetivo: list[dict[str, Any]],
    *,
    roteiro_convertido: bool,
    gemini_client: TutoriaGeminiClient | None,
    youtube_api_key: str | None,
    http_client: httpx.Client | None,
    diagnostics: list[str],
    sleep_fn: Callable[[float], None],
    log: logging.Logger,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], bool]:
    videos_ja_tentados = bool(ctx.sessao_saved.get("videos_curados_ok")) and not roteiro_convertido
    faltam_videos = any(not obj.get("videos") for obj in config_efetivo)
    should_curate = bool(
        ctx.effective_params.curar_videos
        and (
            ctx.effective_params.recurar_videos
            or roteiro_convertido
            or (faltam_videos and not videos_ja_tentados)
        )
    )
    videos_curados_flag = bool(ctx.sessao_saved.get("videos_curados_ok"))
    if not should_curate:
        return config_base, config_efetivo, videos_curados_flag

    yt_key_eff = (
        youtube_api_key
        if youtube_api_key is not None
        else os.environ.get("YOUTUBE_API_KEY", "")
    )
    if not (yt_key_eff or "").strip():
        diagnostics.append(
            "ℹ️ `YOUTUBE_API_KEY` não configurada — videoaulas complementares omitidas."
        )
        return config_base, config_efetivo, videos_curados_flag

    gem = gemini_client or TutoriaGeminiClient.from_env(sleep_fn=sleep_fn, logger=log)
    config_efetivo, t1_cnt, t2_cnt = adicionar_videos(
        config_efetivo,
        gemini_client=gem,
        youtube_api_key=yt_key_eff,
        http_client=http_client,
        diagnostics=diagnostics,
        sleep_fn=sleep_fn,
        logger=log,
    )
    config_base = sincronizar_videos_config_base(config_base, config_efetivo)
    log.info(
        "[%s] Curadoria YouTube concluida: selecionados=%d (tier1=%d, tier2=%d).",
        ctx.turma_cfg.sigla,
        t1_cnt + t2_cnt,
        t1_cnt,
        t2_cnt,
    )
    return config_base, config_efetivo, True


def _build_session_payload(
    ctx: _SessionRuntimeContext,
    *,
    roteiro_convertido: bool,
    videos_curados_flag: bool,
) -> dict[str, Any]:
    saved_sha = str(ctx.sessao_saved.get("roteiro_sha256") or "")
    ep = ctx.effective_params
    payload: dict[str, Any] = {
        "turma": ctx.turma_cfg.sigla,
        "modulo_nome": ep.modulo_nome,
        "problema_nome": ep.problema_nome,
        "fusoes": [list(g) for g in ep.fusoes],
        "curar_videos": ep.curar_videos,
        "gerar_pdf_completo": ep.gerar_pdf_completo,
        "incluir_indice_fontes": ep.incluir_indice_fontes,
        "incluir_rodape_paginas": ep.incluir_rodape_paginas,
        "roteiro_sha256": ctx.roteiro_sha256 if roteiro_convertido else saved_sha,
        "videos_curados_ok": videos_curados_flag,
        "updated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if ctx.roteiro_arquivo:
        payload["roteiro_arquivo"] = ctx.roteiro_arquivo
    if ep.pasta_saida:
        payload["pasta_saida"] = ep.pasta_saida
    return payload


def _persist_session_metadata(
    drive_client: DriveClient,
    session_folder_id: str,
    config_base: list[dict[str, Any]],
    sessao_payload: dict[str, Any] | None = None,
    preview_md: str | None = None,
) -> None:
    drive_client.upload_text_atomic(
        json.dumps(config_base, ensure_ascii=False, indent=2) + "\n",
        session_folder_id,
        CONFIG_FILENAME,
        mime_type="application/json",
        min_bytes=2,
    )
    if sessao_payload is not None:
        drive_client.upload_text_atomic(
            json.dumps(sessao_payload, ensure_ascii=False, indent=2) + "\n",
            session_folder_id,
            SESSAO_FILENAME,
            mime_type="application/json",
            min_bytes=2,
        )
    if preview_md is not None:
        drive_client.upload_text_atomic(
            preview_md,
            session_folder_id,
            PREVIEW_FILENAME,
            mime_type="text/markdown; charset=utf-8",
            min_bytes=32,
        )


def _execute_preview_mode(
    ctx: _SessionRuntimeContext,
    *,
    drive_client: DriveClient,
    config_base: list[dict[str, Any]],
    config_efetivo: list[dict[str, Any]],
    sessao_payload: dict[str, Any],
    local_books_dir: str,
    erros_validacao: list[str],
    diagnostics: list[str],
    roteiro_convertido: bool,
    livros_baixados: int,
    total_videos: int,
    log: logging.Logger,
) -> TutoriaExecutionResult:
    preview_md = render_preview_markdown(
        turma_cfg=ctx.turma_cfg,
        params=ctx.effective_params,
        config_efetivo=config_efetivo,
        offsets_dict=ctx.offsets_dict,
        pasta_livros_local=local_books_dir,
        erros_validacao=erros_validacao,
        diagnostics=diagnostics,
    )
    if not ctx.effective_params.dry_run:
        _persist_session_metadata(
            drive_client,
            ctx.session_folder_id,
            config_base,
            sessao_payload=sessao_payload,
            preview_md=preview_md,
        )

    log.info(
        "[%s] Preview concluido para %s: objetivos_base=%d, objetivos_efetivos=%d, "
        "livros_baixados=%d, videos=%d, alertas=%d, erros_validacao=%d.",
        ctx.turma_cfg.sigla,
        ctx.sess_tag,
        len(config_base),
        len(config_efetivo),
        livros_baixados,
        total_videos,
        len(diagnostics),
        len(erros_validacao),
    )
    return TutoriaExecutionResult(
        turma=ctx.turma_cfg.sigla,
        modo="preview",
        roteiro_convertido=roteiro_convertido,
        objetivos_base=len(config_base),
        objetivos_efetivos=len(config_efetivo),
        livros_catalogo=len(ctx.catalog),
        livros_baixados=livros_baixados,
        videos_selecionados=total_videos,
        erros_validacao=len(erros_validacao),
        alertas_count=len(diagnostics),
        preview_markdown=preview_md,
    )


def acionar_webhook_flashcards_tutoria(
    webhook_url: str,
    *,
    turma: str,
    webhook_secret: str | None = None,
    http_client: httpx.Client | None = None,
    timeout_sec: float = 30.0,
    max_retries: int = 3,
    base_delay: float = 1.5,
    sleep_fn: Callable[[float], None] = time.sleep,
    logger: logging.Logger | None = None,
) -> bool:
    """
    Aciona o endpoint `doPost` do `medhelp-flashcards` com `modo="tutoria"` e `turma`,
    agendando imediatamente a geração dos flashcards dos objetivos recém-enviados.
    """
    extra: dict[str, Any] = {"modo": "tutoria"}
    sigla = (turma or "").strip().upper()
    if sigla:
        extra["turma"] = sigla

    return trigger_gas_webhook(
        webhook_url,
        target_label="medhelp-flashcards (tutoria)",
        env_var_hint="GAS_WEBHOOK_FLASHCARDS_URL",
        origem="github-actions-tutoria",
        webhook_secret=webhook_secret,
        extra_payload=extra,
        http_client=http_client,
        timeout_sec=timeout_sec,
        max_retries=max_retries,
        base_delay=base_delay,
        sleep_fn=sleep_fn,
        logger=logger,
    )


def _dispatch_tutoria_flashcards_webhook(
    ctx: _SessionRuntimeContext,
    *,
    output_folder_id: str,
    pdfs_gerados: Sequence[str],
    flashcards_webhook_url: str | None = None,
    flashcards_webhook_secret: str | None = None,
    webhook_http_client: httpx.Client | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    log: logging.Logger,
) -> tuple[bool, str]:
    """
    Avalia as guardas operacionais e dispara o webhook do `medhelp-flashcards` (fail-safe)
    ao término de `modo=gerar`, retornando `(disparado_ok, status_code)`.
    """
    ep = ctx.effective_params
    if ep.dry_run:
        return False, "pulado_dry_run"

    if not ep.disparar_flashcards:
        log.info(
            "[%s] Disparo imediato de flashcards desativado nesta sessao (disparar_flashcards=false).",
            ctx.turma_cfg.sigla,
        )
        return False, "pulado_desativado"

    if not ctx.turma_cfg.tutoria_saida_id or output_folder_id != ctx.turma_cfg.tutoria_saida_id:
        log.info(
            "[%s] Disparo imediato de flashcards omitido (pasta_saida isolada fora da pasta oficial monitorada).",
            ctx.turma_cfg.sigla,
        )
        return False, "pulado_saida_local"

    pdfs_objetivos_validos = [
        nm for nm in pdfs_gerados if not _GENERATED_COMPLETO_PDF_RE.search(normalizar_nfc(nm))
    ]
    if not pdfs_objetivos_validos:
        return False, ""

    eff_wh_url = (
        flashcards_webhook_url
        if flashcards_webhook_url is not None
        else os.environ.get("GAS_WEBHOOK_FLASHCARDS_URL", "")
    ).strip()
    if not eff_wh_url:
        log.info(
            "[%s] GAS_WEBHOOK_FLASHCARDS_URL nao configurada; flashcards ficarao para o trigger periodico de 6h.",
            ctx.turma_cfg.sigla,
        )
        return False, "nao_configurado"

    if flashcards_webhook_secret is not None:
        eff_wh_secret = flashcards_webhook_secret.strip()
    else:
        eff_wh_secret = (
            (os.environ.get("WEBHOOK_FLASHCARDS_SECRET") or "").strip()
            or (os.environ.get("WEBHOOK_SECRET") or "").strip()
        )

    wh_disparado = acionar_webhook_flashcards_tutoria(
        eff_wh_url,
        turma=ctx.turma_cfg.sigla,
        webhook_secret=eff_wh_secret,
        http_client=webhook_http_client,
        sleep_fn=sleep_fn,
        logger=log,
    )
    if not wh_disparado:
        log.warning(
            "[%s] Disparo imediato de flashcards falhou; os PDFs permanecem salvos no Drive para o trigger periodico de 6h do GAS.",
            ctx.turma_cfg.sigla,
        )
        return False, "falha_fallback_6h"

    return True, "agendado"


def _render_and_upload_pdfs(
    ctx: _SessionRuntimeContext,
    *,
    drive_client: DriveClient,
    config_base: list[dict[str, Any]],
    config_efetivo: list[dict[str, Any]],
    sessao_payload: dict[str, Any],
    local_books_dir: str,
    local_out_dir: str,
    diagnostics: list[str],
    roteiro_convertido: bool,
    livros_baixados: int,
    total_videos: int,
    flashcards_webhook_url: str | None = None,
    flashcards_webhook_secret: str | None = None,
    webhook_http_client: httpx.Client | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    log: logging.Logger,
) -> TutoriaExecutionResult:
    ep = ctx.effective_params
    output_folder_id = resolve_tutoria_output_folder_id(
        drive_client=drive_client,
        turma_cfg=ctx.turma_cfg,
        session_folder_id=ctx.session_folder_id,
        pasta_saida_spec=ep.pasta_saida,
        dry_run=ep.dry_run,
    )

    pdfs_gerados: list[str] = []
    sobras_saida: list[str] = []
    local_generated_paths: list[str] = []
    readers_cache: dict[str, PdfReader] = {}

    try:
        for obj in config_efetivo:
            pdf_path, stats = gerar_pdf_objetivo(
                obj,
                local_books_dir,
                local_out_dir,
                readers_cache=readers_cache,
                incluir_fontes=ep.incluir_indice_fontes,
                incluir_rodape=ep.incluir_rodape_paginas,
                faculdade=ctx.turma_cfg.sigla,
                modulo_nome=ep.modulo_nome,
                problema_nome=ep.problema_nome,
                monitor_nome=ctx.turma_cfg.monitor,
            )
            local_generated_paths.append(pdf_path)
            pdfs_gerados.append(os.path.basename(pdf_path))
            raw_oid = str(obj.get("objetivo") or "?")
            safe_oid = raw_oid if re.fullmatch(r"[0-9+\-]+", raw_oid) else anonymize_item(raw_oid)
            log.info(
                "[%s] PDF renderizado: Obj %s (%d pags: %d capa, %d seps, %d leitura).",
                ctx.turma_cfg.sigla,
                safe_oid,
                stats["total_paginas_obj"],
                stats["n_capa"],
                stats["total_seps"],
                stats["n_conteudo"],
            )

        if ep.gerar_pdf_completo:
            comp_path, comp_stats = gerar_pdf_completo(
                config_efetivo,
                local_books_dir,
                local_out_dir,
                problema_nome=ep.problema_nome,
                readers_cache=readers_cache,
                incluir_fontes=ep.incluir_indice_fontes,
                incluir_rodape=ep.incluir_rodape_paginas,
                faculdade=ctx.turma_cfg.sigla,
                modulo_nome=ep.modulo_nome,
                monitor_nome=ctx.turma_cfg.monitor,
            )
            local_generated_paths.append(comp_path)
            pdfs_gerados.append(os.path.basename(comp_path))
            log.info(
                "[%s] PDF unico consolidado renderizado (%d pags totais).",
                ctx.turma_cfg.sigla,
                comp_stats["total_paginas_obj"],
            )
    finally:
        readers_cache.clear()

    if not ep.dry_run:
        _persist_session_metadata(
            drive_client,
            ctx.session_folder_id,
            config_base,
            sessao_payload=sessao_payload,
        )
        for local_pdf in local_generated_paths:
            target_name = os.path.basename(local_pdf)
            register_filename_masks(target_name)
            drive_client.upload_file_atomic(
                local_pdf,
                output_folder_id,
                target_name,
                mime_type="application/pdf",
                min_bytes=TAMANHO_MINIMO_PDF_BYTES,
                replace_existing=True,
            )

        existing_out = drive_client.list_files(output_folder_id, name_suffix=".pdf")
        gerados_set = {normalizar_nfc(nm) for nm in pdfs_gerados}
        sobras_saida = sorted(
            normalizar_nfc(str(f.get("name") or ""))
            for f in existing_out
            if normalizar_nfc(str(f.get("name") or "")) not in gerados_set
        )

    wh_disparado, wh_status = _dispatch_tutoria_flashcards_webhook(
        ctx,
        output_folder_id=output_folder_id,
        pdfs_gerados=pdfs_gerados,
        flashcards_webhook_url=flashcards_webhook_url,
        flashcards_webhook_secret=flashcards_webhook_secret,
        webhook_http_client=webhook_http_client,
        sleep_fn=sleep_fn,
        log=log,
    )

    preview_final_md = render_preview_markdown(
        turma_cfg=ctx.turma_cfg,
        params=ep,
        config_efetivo=config_efetivo,
        offsets_dict=ctx.offsets_dict,
        pasta_livros_local=local_books_dir,
        erros_validacao=[],
        diagnostics=diagnostics,
        pdfs_gerados=pdfs_gerados,
        sobras_saida=sobras_saida,
        flashcards_webhook_status=wh_status,
    )
    if not ep.dry_run:
        drive_client.upload_text_atomic(
            preview_final_md,
            ctx.session_folder_id,
            PREVIEW_FILENAME,
            mime_type="text/markdown; charset=utf-8",
            min_bytes=32,
        )

    log.info(
        "[%s] Geracao concluida para %s: pdfs_enviados=%d, sobras_antigas=%d, livros_baixados=%d, flashcards_webhook=%s.",
        ctx.turma_cfg.sigla,
        ctx.sess_tag,
        len(pdfs_gerados),
        len(sobras_saida),
        livros_baixados,
        wh_status or "n/a",
    )
    return TutoriaExecutionResult(
        turma=ctx.turma_cfg.sigla,
        modo="gerar",
        roteiro_convertido=roteiro_convertido,
        objetivos_base=len(config_base),
        objetivos_efetivos=len(config_efetivo),
        livros_catalogo=len(ctx.catalog),
        livros_baixados=livros_baixados,
        videos_selecionados=total_videos,
        erros_validacao=0,
        alertas_count=len(diagnostics),
        pdfs_gerados=pdfs_gerados,
        sobras_saida=sobras_saida,
        flashcards_webhook_disparado=wh_disparado,
        flashcards_webhook_status=wh_status,
        preview_markdown=preview_final_md,
    )


def run_tutoria_session(
    params: SessionParameters,
    *,
    drive_client: DriveClient,
    raw_folders_json: str,
    gemini_client: TutoriaGeminiClient | None = None,
    youtube_api_key: str | None = None,
    http_client: httpx.Client | None = None,
    flashcards_webhook_url: str | None = None,
    flashcards_webhook_secret: str | None = None,
    webhook_http_client: httpx.Client | None = None,
    explicit_overrides: dict[str, bool] | None = None,
    cli_direct_overrides: dict[str, bool] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    logger: logging.Logger | None = None,
) -> TutoriaExecutionResult:
    """Executa o pipeline completo da Fase 3 (`modo=preview` ou `modo=gerar`) para 1 sessão no Drive."""
    log = logger or logging.getLogger("medhelp.worker")
    modo_norm = (params.modo or "").strip().lower()
    if modo_norm not in ("preview", "gerar"):
        raise TutoriaConfigError(f"Modo '{params.modo}' invalido. Use 'preview' ou 'gerar'.")

    ctx = _load_session_context(
        params,
        drive_client=drive_client,
        raw_folders_json=raw_folders_json,
        explicit_overrides=explicit_overrides,
        cli_direct_overrides=cli_direct_overrides,
        log=log,
    )

    diagnostics: list[str] = []
    config_base, roteiro_convertido = _resolve_or_convert_config_base(
        ctx,
        drive_client=drive_client,
        gemini_client=gemini_client,
        diagnostics=diagnostics,
        sleep_fn=sleep_fn,
        log=log,
    )

    with tempfile.TemporaryDirectory(prefix="medhelp_tutoria_") as tmp_root:
        local_books_dir = os.path.join(tmp_root, "livros")
        local_out_dir = os.path.join(tmp_root, "saida")
        os.makedirs(local_books_dir, exist_ok=True)
        os.makedirs(local_out_dir, exist_ok=True)

        livros_baixados = ensure_referenced_books_downloaded(
            config_base,
            ctx.catalog,
            drive_client,
            local_books_dir,
            ctx.offsets_dict,
        )

        config_base = aplicar_offsets_deterministicos(
            config_base,
            local_books_dir,
            ctx.offsets_dict,
            diagnostics=diagnostics,
        )
        config_base = consolidar_cortes_contiguos(config_base, diagnostics=diagnostics)
        config_efetivo = aplicar_fusoes(
            config_base,
            ctx.effective_params.fusoes,
            diagnostics=diagnostics,
        )

        config_base, config_efetivo, videos_curados_flag = _curate_session_videos_if_needed(
            ctx,
            config_base,
            config_efetivo,
            roteiro_convertido=roteiro_convertido,
            gemini_client=gemini_client,
            youtube_api_key=youtube_api_key,
            http_client=http_client,
            diagnostics=diagnostics,
            sleep_fn=sleep_fn,
            log=log,
        )

        total_videos = sum(len(obj.get("videos") or []) for obj in config_efetivo)
        catalogo_nomes_validacao = list(
            dict.fromkeys([e.local_name for e in ctx.catalog.values()] + list(ctx.catalog.keys()))
        )
        erros_validacao = validar_config(
            config_efetivo,
            local_books_dir,
            catalogo_nomes_remoto=catalogo_nomes_validacao,
        )
        sessao_payload = _build_session_payload(
            ctx,
            roteiro_convertido=roteiro_convertido,
            videos_curados_flag=videos_curados_flag,
        )

        if modo_norm == "preview":
            return _execute_preview_mode(
                ctx,
                drive_client=drive_client,
                config_base=config_base,
                config_efetivo=config_efetivo,
                sessao_payload=sessao_payload,
                local_books_dir=local_books_dir,
                erros_validacao=erros_validacao,
                diagnostics=diagnostics,
                roteiro_convertido=roteiro_convertido,
                livros_baixados=livros_baixados,
                total_videos=total_videos,
                log=log,
            )

        if erros_validacao:
            preview_err_md = render_preview_markdown(
                turma_cfg=ctx.turma_cfg,
                params=ctx.effective_params,
                config_efetivo=config_efetivo,
                offsets_dict=ctx.offsets_dict,
                pasta_livros_local=local_books_dir,
                erros_validacao=erros_validacao,
                diagnostics=diagnostics,
            )
            if not ctx.effective_params.dry_run:
                _persist_session_metadata(
                    drive_client,
                    ctx.session_folder_id,
                    config_base,
                    preview_md=preview_err_md,
                )
            raise TutoriaValidationError(
                f"Validacao bloqueou modo=gerar com {len(erros_validacao)} erro(s). "
                "Consulte PREVIEW.md na pasta privada da sessao no Google Drive."
            )

        return _render_and_upload_pdfs(
            ctx,
            drive_client=drive_client,
            config_base=config_base,
            config_efetivo=config_efetivo,
            sessao_payload=sessao_payload,
            local_books_dir=local_books_dir,
            local_out_dir=local_out_dir,
            diagnostics=diagnostics,
            roteiro_convertido=roteiro_convertido,
            livros_baixados=livros_baixados,
            total_videos=total_videos,
            flashcards_webhook_url=flashcards_webhook_url,
            flashcards_webhook_secret=flashcards_webhook_secret,
            webhook_http_client=webhook_http_client,
            sleep_fn=sleep_fn,
            log=log,
        )


# ==============================================================================
# CLI & ENTRYPOINT GITHUB ACTIONS (`INPUT_*` + FLAGS)
# ==============================================================================


def build_session_params_from_cli_and_env(
    argv: Sequence[str] | None = None,
    *,
    env: dict[str, str] | None = None,
) -> tuple[SessionParameters, dict[str, bool]]:
    source = env if env is not None else os.environ
    parser = argparse.ArgumentParser(
        description="Worker Cloud do Orquestrador Híbrido de Tutoria PBL Variação C (Fase 3)."
    )
    parser.add_argument("--turma", default=None, help="Turma alvo: UNDB ou CEUMA")
    parser.add_argument("--modo", default=None, help="Modo de operação: preview ou gerar")
    parser.add_argument("--pasta-sessao", default=None, help="Subpasta, caminho, ID ou URL da sessão no Drive")
    parser.add_argument("--pasta-saida", default=None, help="Subpasta, ID, URL, 'global' ou 'local'")
    parser.add_argument("--modulo-nome", default=None, help="Nome do módulo exibido na capa/separadores")
    parser.add_argument("--problema-nome", default=None, help="Nome do problema exibido na capa/PDF consolidado")
    parser.add_argument("--fusoes", default=None, help="Fusões em memória (ex.: '03+04' ou '01+02, 05+06')")
    parser.add_argument("--curar-videos", default=None, help="true/false para curadoria YouTube em 2 camadas")
    parser.add_argument("--gerar-pdf-completo", default=None, help="true/false para gerar PDF único consolidado")
    parser.add_argument("--incluir-indice-fontes", default=None, help="true/false para Fontes Incluídas na capa")
    parser.add_argument("--incluir-rodape-paginas", default=None, help="true/false para carimbo discreto nas páginas")
    parser.add_argument(
        "--disparar-flashcards",
        default=None,
        help="true/false para acionar webhook imediato do medhelp-flashcards apos modo=gerar",
    )
    parser.add_argument(
        "--sem-webhook-flashcards",
        action="store_true",
        help="Desativar disparo imediato do webhook medhelp-flashcards nesta execucao",
    )
    parser.add_argument(
        "--forcar-reconversao",
        action="store_true",
        help="Forçar nova conversão Gemini do roteiro mesmo se config.json já estiver atualizado",
    )
    parser.add_argument(
        "--recurar-videos",
        action="store_true",
        help="Forçar nova curadoria de vídeos do YouTube mesmo se config.json já contiver vídeos",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simular execução sem gravar arquivos no Google Drive",
    )

    args = parser.parse_args(list(argv) if argv is not None else None)

    def _pick_raw(cli_val: str | None, env_key: str) -> tuple[str | None, bool]:
        if cli_val is not None:
            return cli_val, True
        if env_key in source and str(source[env_key]).strip() != "":
            return str(source[env_key]), True
        return None, False

    turma_raw, _ = _pick_raw(args.turma, "INPUT_TURMA")
    modo_raw, _ = _pick_raw(args.modo, "INPUT_MODO")
    sessao_raw, _ = _pick_raw(args.pasta_sessao, "INPUT_PASTA_SESSAO")
    saida_raw, _ = _pick_raw(args.pasta_saida, "INPUT_PASTA_SAIDA")
    modulo_raw, ov_mod = _pick_raw(args.modulo_nome, "INPUT_MODULO_NOME")
    problema_raw, ov_prob = _pick_raw(args.problema_nome, "INPUT_PROBLEMA_NOME")
    fusoes_raw, ov_fus = _pick_raw(args.fusoes, "INPUT_FUSOES")
    curar_raw, ov_cur = _pick_raw(args.curar_videos, "INPUT_CURAR_VIDEOS")
    comp_raw, ov_cmp = _pick_raw(args.gerar_pdf_completo, "INPUT_GERAR_PDF_COMPLETO")
    fontes_raw, ov_fnt = _pick_raw(args.incluir_indice_fontes, "INPUT_INCLUIR_INDICE_FONTES")
    rodape_raw, ov_rod = _pick_raw(args.incluir_rodape_paginas, "INPUT_INCLUIR_RODAPE_PAGINAS")
    flash_raw, ov_fls = _pick_raw(args.disparar_flashcards, "INPUT_DISPARAR_FLASHCARDS")
    if args.sem_webhook_flashcards:
        flash_raw = "false"
        ov_fls = True

    dry_run_flag = bool(args.dry_run) or _parse_bool_flag(source.get("INPUT_DRY_RUN"), False)
    forcar_flag = bool(args.forcar_reconversao) or _parse_bool_flag(
        source.get("INPUT_FORCAR_RECONVERSAO"), False
    )
    recurar_flag = bool(args.recurar_videos) or _parse_bool_flag(
        source.get("INPUT_RECURAR_VIDEOS"), False
    )

    for sensitive in (sessao_raw, saida_raw, modulo_raw, problema_raw):
        if sensitive:
            register_mask(sensitive)

    explicit_overrides = {
        "modulo_nome": ov_mod and bool((modulo_raw or "").strip()),
        "problema_nome": ov_prob and bool((problema_raw or "").strip()),
        "fusoes": ov_fus and (
            bool(parse_fusoes_spec(fusoes_raw)) or is_explicit_clear_fusoes(fusoes_raw)
        ),
        "curar_videos": ov_cur,
        "gerar_pdf_completo": ov_cmp,
        "incluir_indice_fontes": ov_fnt,
        "incluir_rodape_paginas": ov_rod,
        "disparar_flashcards": ov_fls,
        "_cli_curar_videos": args.curar_videos is not None,
        "_cli_gerar_pdf_completo": args.gerar_pdf_completo is not None,
        "_cli_incluir_indice_fontes": args.incluir_indice_fontes is not None,
        "_cli_incluir_rodape_paginas": args.incluir_rodape_paginas is not None,
        "_cli_disparar_flashcards": (
            args.disparar_flashcards is not None or bool(args.sem_webhook_flashcards)
        ),
    }

    params = SessionParameters(
        turma=(turma_raw or "UNDB").strip().upper(),
        modo=(modo_raw or "preview").strip().lower(),
        pasta_sessao=(sessao_raw or "").strip(),
        pasta_saida=(saida_raw or "").strip(),
        modulo_nome=(modulo_raw or "").strip(),
        problema_nome=(problema_raw or "").strip(),
        fusoes=parse_fusoes_spec(fusoes_raw),
        curar_videos=_parse_bool_flag(curar_raw, True),
        gerar_pdf_completo=_parse_bool_flag(comp_raw, False),
        incluir_indice_fontes=_parse_bool_flag(fontes_raw, True),
        incluir_rodape_paginas=_parse_bool_flag(rodape_raw, True),
        disparar_flashcards=_parse_bool_flag(flash_raw, True),
        forcar_reconversao=forcar_flag,
        recurar_videos=recurar_flag,
        dry_run=dry_run_flag,
    )
    return params, explicit_overrides


def main(argv: Sequence[str] | None = None) -> int:
    logger = configure_safe_logging()
    started = time.monotonic()

    try:
        params, overrides = build_session_params_from_cli_and_env(argv)
        raw_folders_json = os.environ.get("MEDHELP_FOLDERS_JSON", "")
        drive_client = DriveClient.from_env(logger=logger)

        result = run_tutoria_session(
            params,
            drive_client=drive_client,
            raw_folders_json=raw_folders_json,
            explicit_overrides=overrides,
            logger=logger,
        )
        elapsed = time.monotonic() - started
        logger.info(
            "[%s] tutoria_worker finalizado com sucesso em %.1fs (modo=%s, objetivos=%d, pdfs=%d, erros_preview=%d).",
            result.turma,
            elapsed,
            result.modo,
            result.objetivos_efetivos,
            len(result.pdfs_gerados),
            result.erros_validacao,
        )
        return 0
    except (TutoriaWorkerError, GeminiApiFatalError, DriveError) as err:
        logger.error("[FATAL] Execucao interrompida: %s", sanitize_exception(err))
        return 1
    except Exception as err:
        logger.error("[FATAL] Erro inesperado no tutoria_worker: %s", sanitize_exception(err))
        return 1
