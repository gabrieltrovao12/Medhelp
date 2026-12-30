#!/usr/bin/env python3
"""
tutoria/drive_topology.py — Topologia Cloud no Drive, Lazy Book Cache e renderizador de PREVIEW.md.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from typing import Any, Sequence

from pypdf import PdfReader

from common.drive_client import FOLDER_MIME_TYPE, GOOGLE_DOC_MIME_TYPE, DriveClient
from common.folders_config import (
    discover_tutoria_sibling_folder,
    find_child_folder_case_insensitive,
    parse_folders_json_dict,
    pick_first_id as _pick_first_id,
)
from common.log_guard import register_filename_masks, register_mask
from tutoria.offsets import (
    _extrair_offset_e_total_salvo,
    _obter_total_paginas,
    extrair_preview_primeira_pagina,
    resolver_arquivo_pdf,
)
from tutoria.pdf_engine import (
    _cortes_precisam_separador,
    _formatar_selo_video,
)
from tutoria.pdf_inspector import (
    PdfPaginationProfile,
    build_pdf_pagination_profile,
    detect_printed_number_on_page,
    extract_page_edge_preview,
    match_toc_section,
)
from tutoria.schemas import (
    CONFIG_FILENAME,
    DEFAULT_ROUTER,
    OFFSETS_FILENAME,
    PREVIEW_FILENAME,
    SAIDA_FOLDER_NAME,
    SESSAO_FILENAME,
    _DRIVE_FOLDER_URL_RE,
    _DRIVE_ID_DIRECT_RE,
    _PART_BOOK_RE,
    DriveBookEntry,
    SessionParameters,
    TurmaTutoriaConfig,
    TutoriaConfigError,
    _is_generated_output_pdf_name,
    _limpar_para_busca,
    formatar_paginas,
    is_valid_youtube_id,
    nome_legivel,
    normalizar_nfc,
    parse_book_part_info,
    sanitize_local_book_filename,
)

def resolve_turma_tutoria_config(
    raw_folders_json: str,
    sigla_alvo: str,
    drive_client: DriveClient,
) -> TurmaTutoriaConfig:
    """
    Resolve `(tutoria_base_id, tutoria_livros_id, tutoria_saida_id, tutoria_sessoes_id)`
    para a turma escolhida, com retrocompatibilidade automática para `MEDHELP_FOLDERS_JSON`
    gerados nas Fases 1 e 2 (descobrindo via âncora de `TurmaRouter.js` ou pasta-irmã de `Transcrições`).
    """
    sigla = (sigla_alvo or "").strip().upper()
    if sigla not in DEFAULT_ROUTER:
        raise TutoriaConfigError(f"Turma '{sigla}' invalida. Use UNDB ou CEUMA.")

    parsed = parse_folders_json_dict(raw_folders_json, error_cls=TutoriaConfigError)

    entry = parsed.get(sigla)
    if not isinstance(entry, dict):
        entry = {}

    defaults = DEFAULT_ROUTER[sigla]
    monitor = str(entry.get("monitor") or defaults["monitor"]).strip()
    sufixo = str(entry.get("sufixo") or defaults["sufixo"])

    livros_id = _pick_first_id(
        entry,
        (
            "tutoria_livros_id",
            "tutoria_base_id",
            "pasta_livros_id",
            "livros_id",
        ),
    )
    base_id = _pick_first_id(
        entry,
        (
            "tutoria_base_id",
            "tutoria_livros_id",
            "pasta_tutoria_id",
        ),
    )
    saida_id = _pick_first_id(
        entry,
        (
            "tutoria_saida_id",
            "ID_PASTA_ENTRADA_TUTORIA",
            "pasta_saida_tutoria_id",
        ),
    )
    sessoes_id = _pick_first_id(
        entry,
        (
            "tutoria_sessoes_id",
            "pasta_sessoes_tutoria_id",
        ),
    )

    # Auto-descoberta 1 (Prioridade Máxima — topologia real do Orquestrador_Hibrido):
    # Sobe de `transcricoes_base_id` (ou do pai de `resumos_prontos_id`) até `Logística - {TURMA}`
    # e localiza a pasta irmã `Tutoria - {TURMA}` / `Tutoria`.
    transc_base_id = _pick_first_id(entry, ("transcricoes_base_id", "base_folder_id"))
    if not livros_id and not transc_base_id:
        resumos_id = _pick_first_id(entry, ("resumos_prontos_id", "ID_PASTA_ENTRADA_RESUMOS"))
        if resumos_id:
            try:
                r_meta = drive_client.get_file_metadata(resumos_id, fields="id, name, parents")
                r_parents = [str(p) for p in (r_meta.get("parents") or []) if p]
                if r_parents:
                    transc_base_id = r_parents[0]
            except Exception:
                pass

    if not livros_id and transc_base_id:
        found_tut = discover_tutoria_sibling_folder(
            drive_client,
            transc_base_id,
            sigla=sigla,
            sufixo=sufixo,
            clean_fn=_limpar_para_busca,
        )
        if found_tut:
            livros_id = found_tut
            base_id = base_id or livros_id

    # Auto-descoberta 2 (Fallback via âncora `ID_PASTA_ENTRADA_TUTORIA`, apenas se for `saida/`)
    anchor_id = saida_id or defaults.get("tutoria_saida_anchor_id", "")
    if not livros_id and anchor_id:
        try:
            meta = drive_client.get_file_metadata(
                anchor_id,
                fields="id, name, mimeType, parents, trashed",
            )
            if not meta.get("trashed"):
                a_name = str(meta.get("name") or "").strip().lower()
                a_parents = [str(p) for p in (meta.get("parents") or []) if p]
                if a_name.startswith(("saida", "saída")) and a_parents:
                    saida_id = saida_id or anchor_id
                    livros_id = livros_id or a_parents[0]
                    base_id = base_id or livros_id
                else:
                    livros_id = livros_id or anchor_id
                    base_id = base_id or livros_id
        except Exception:
            pass

    if not livros_id:
        raise TutoriaConfigError(
            f"Pasta de Tutoria/Livros da turma {sigla} nao mapeada em MEDHELP_FOLDERS_JSON "
            "(adicione 'tutoria_livros_id' ou execute setup_oauth_refresh_token.py)."
        )

    effective_base_id = base_id or livros_id
    if not saida_id:
        saida_id = (
            drive_client.ensure_subfolder(
                effective_base_id,
                SAIDA_FOLDER_NAME,
                create_if_missing=True,
            )
            or ""
        )

    register_mask(effective_base_id)
    register_mask(livros_id)
    if saida_id:
        register_mask(saida_id)
    if sessoes_id:
        register_mask(sessoes_id)

    return TurmaTutoriaConfig(
        sigla=sigla,
        monitor=monitor,
        tutoria_base_id=effective_base_id,
        tutoria_livros_id=livros_id,
        tutoria_saida_id=saida_id,
        tutoria_sessoes_id=sessoes_id or None,
    )


def _find_child_folder_case_insensitive(
    drive_client: DriveClient,
    parent_id: str,
    target_name: str,
) -> str | None:
    return find_child_folder_case_insensitive(
        drive_client,
        parent_id,
        target_name,
        clean_fn=_limpar_para_busca,
    )


def resolve_drive_folder_spec(
    drive_client: DriveClient,
    raw_spec: str,
    *,
    default_folder_id: str,
    root_candidates: Sequence[str],
    create_if_missing: bool = False,
) -> str:
    """
    Resolve especificação flexível de pasta do Drive:
      1. Vazio / `"raiz"` / `"."` -> `default_folder_id`
      2. URL de pasta do Google Drive (`.../folders/<ID>`) -> `<ID>` validado
      3. ID direto de pasta do Drive (`>= 20` chars alfanuméricos) -> validado via `get_file_metadata`
      4. Nome ou caminho relativo (`Problema 04` ou `Módulo IV/Problema 04`) a partir de `root_candidates`
    """
    spec = (raw_spec or "").strip()
    if not spec or spec.lower() in ("raiz", "root", ".", "/"):
        return default_folder_id

    register_mask(spec)

    m_url = _DRIVE_FOLDER_URL_RE.search(spec)
    if m_url:
        extracted_id = m_url.group(1)
        register_mask(extracted_id)
        meta = drive_client.get_file_metadata(extracted_id, fields="id, name, mimeType, trashed")
        if meta.get("trashed") or meta.get("mimeType") != FOLDER_MIME_TYPE:
            raise TutoriaConfigError("URL informada em pasta_sessao nao aponta para uma pasta ativa do Drive.")
        return extracted_id

    if "/" not in spec and " " not in spec and _DRIVE_ID_DIRECT_RE.match(spec):
        try:
            meta = drive_client.get_file_metadata(spec, fields="id, name, mimeType, trashed")
            if not meta.get("trashed") and meta.get("mimeType") == FOLDER_MIME_TYPE:
                return str(meta["id"])
        except Exception:
            pass

    segments = [seg.strip() for seg in spec.replace("\\", "/").split("/") if seg.strip()]
    roots = [r for r in dict.fromkeys(root_candidates) if r]

    for root_id in roots:
        cur_id: str | None = root_id
        for seg in segments:
            assert cur_id is not None
            register_filename_masks(seg)
            nxt = _find_child_folder_case_insensitive(drive_client, cur_id, seg)
            if nxt is None:
                cur_id = None
                break
            cur_id = nxt
        if cur_id is not None:
            return cur_id

    if create_if_missing and roots:
        cur_create = roots[0]
        for seg in segments:
            created = drive_client.ensure_subfolder(cur_create, seg, create_if_missing=True)
            if not created:
                raise TutoriaConfigError("Falha ao criar subpasta solicitada no Drive.")
            cur_create = created
        return cur_create

    raise TutoriaConfigError(
        "Subpasta da sessao nao encontrada no Google Drive (verifique o nome informado em pasta_sessao)."
    )


def resolve_tutoria_output_folder_id(
    *,
    drive_client: DriveClient,
    turma_cfg: TurmaTutoriaConfig,
    session_folder_id: str,
    pasta_saida_spec: str = "",
    dry_run: bool = False,
) -> str:
    """
    Resolve a pasta de saída dos PDFs gerados no Google Drive (Passo 44.5):
      - Padrão automático (`pasta_saida` vazio): grava diretamente em `turma_cfg.tutoria_saida_id`
        (`ID_PASTA_ENTRADA_TUTORIA` monitorada por `Trigger_Tutoria.js`), mantendo `config.json`,
        `sessao.json` e `PREVIEW.md` organizados na `pasta_sessao`.
      - Opt-in local (`pasta_saida: local` / `sessao` / `sessão` via frontmatter, `sessao.json` ou CLI):
        grava isoladamente em `<pasta_sessao>/saida/`.
      - Opt-in global (`pasta_saida: global` / `raiz` / `root`): força `turma_cfg.tutoria_saida_id`.
      - Caminho/ID/URL explícito: delega a `resolve_drive_folder_spec`.
    """
    def _resolve_local_session_saida() -> str:
        if dry_run:
            return (
                _find_child_folder_case_insensitive(
                    drive_client,
                    session_folder_id,
                    SAIDA_FOLDER_NAME,
                )
                or session_folder_id
            )
        return (
            drive_client.ensure_subfolder(
                session_folder_id,
                SAIDA_FOLDER_NAME,
                create_if_missing=True,
            )
            or session_folder_id
        )

    spec = (pasta_saida_spec or "").strip()
    spec_norm = spec.casefold()

    if spec:
        if spec_norm in ("local", "sessao", "sessão"):
            resolved = _resolve_local_session_saida()
        elif spec_norm in ("global", "raiz", "root"):
            resolved = turma_cfg.tutoria_saida_id or _resolve_local_session_saida()
        else:
            resolved = resolve_drive_folder_spec(
                drive_client,
                spec,
                default_folder_id=turma_cfg.tutoria_saida_id,
                root_candidates=[session_folder_id, turma_cfg.tutoria_base_id],
                create_if_missing=not dry_run,
            )
    elif turma_cfg.tutoria_saida_id:
        resolved = turma_cfg.tutoria_saida_id
    else:
        resolved = _resolve_local_session_saida()

    if resolved:
        register_mask(resolved)
    return resolved


def discover_roteiro_in_session_folder(
    drive_client: DriveClient,
    session_items: Sequence[dict[str, Any]],
    *,
    preferred_name: str = "",
) -> tuple[dict[str, Any], str] | None:
    """
    Localiza e lê o roteiro do NotebookLM na pasta da sessão (suportando `.md`, `.txt`
    e Google Docs nativos `application/vnd.google-apps.document` — Decisão D5).
    """
    excluded_exact = {
        PREVIEW_FILENAME.casefold(),
        "readme.md",
        CONFIG_FILENAME.casefold(),
        OFFSETS_FILENAME.casefold(),
        SESSAO_FILENAME.casefold(),
    }

    text_candidates: list[dict[str, Any]] = []
    for item in session_items:
        mime = str(item.get("mimeType") or "")
        if mime == FOLDER_MIME_TYPE:
            continue
        name = normalizar_nfc(str(item.get("name") or "").strip())
        if not name or name.startswith((".", "_", "~$")):
            continue
        lower_name = name.casefold()
        if lower_name in excluded_exact or "sumario_digital" in lower_name or "sumário_digital" in lower_name:
            continue
        is_gdoc = mime == GOOGLE_DOC_MIME_TYPE
        is_txt_md = lower_name.endswith((".md", ".txt"))
        if is_gdoc or is_txt_md:
            text_candidates.append(item)

    if not text_candidates:
        return None

    # Ordena mais recentes primeiro para desempate determinístico
    text_candidates.sort(
        key=lambda f: str(f.get("modifiedTime") or ""),
        reverse=True,
    )

    if preferred_name.strip():
        pref_fold = normalizar_nfc(preferred_name.strip()).casefold()
        for item in text_candidates:
            nm = normalizar_nfc(str(item.get("name") or "")).casefold()
            stem = os.path.splitext(nm)[0]
            if nm == pref_fold or stem == pref_fold:
                txt = drive_client.read_text_file(str(item["id"]), mime_type=str(item.get("mimeType") or ""))
                return item, txt

    canonical_stems = {
        "roteiro",
        "roteiro_notebooklm",
        "roteiro-notebooklm",
        "roteiro notebooklm",
        "notebooklm",
        "corte",
        "cortes",
        "objetivos",
    }
    for item in text_candidates:
        nm = normalizar_nfc(str(item.get("name") or "")).casefold()
        stem = os.path.splitext(nm)[0].strip()
        if stem in canonical_stems:
            txt = drive_client.read_text_file(str(item["id"]), mime_type=str(item.get("mimeType") or ""))
            return item, txt

    for item in text_candidates:
        nm = _limpar_para_busca(os.path.splitext(str(item.get("name") or ""))[0])
        if any(kw in nm for kw in ("roteiro", "notebooklm", "corte")):
            txt = drive_client.read_text_file(str(item["id"]), mime_type=str(item.get("mimeType") or ""))
            return item, txt

    # Fallback: se houver apenas 1 documento textual na pasta e contiver marcadores de objetivo PBL
    if len(text_candidates) == 1:
        only = text_candidates[0]
        txt = drive_client.read_text_file(str(only["id"]), mime_type=str(only.get("mimeType") or ""))
        if "🎯" in txt or re.search(r"\bOBJETIVO\b", txt, flags=re.IGNORECASE):
            return only, txt

    return None


def load_json_file_from_items(
    drive_client: DriveClient,
    items: Sequence[dict[str, Any]],
    target_filename: str,
) -> Any | None:
    target_fold = target_filename.casefold()
    matches = [
        it
        for it in items
        if str(it.get("mimeType") or "") != FOLDER_MIME_TYPE
        and normalizar_nfc(str(it.get("name") or "")).casefold() == target_fold
    ]
    if not matches:
        return None
    matches.sort(key=lambda f: str(f.get("modifiedTime") or ""), reverse=True)
    raw = drive_client.read_text_file(
        str(matches[0]["id"]),
        mime_type=str(matches[0].get("mimeType") or ""),
    )
    return json.loads(raw)


def load_merged_offsets(
    drive_client: DriveClient,
    library_items: Sequence[dict[str, Any]],
    session_items: Sequence[dict[str, Any]],
    *,
    same_folder: bool,
) -> dict[str, Any]:
    """Carrega `offsets.json` da biblioteca e mescla eventual `offsets.json` específico da sessão."""
    merged: dict[str, Any] = {}
    try:
        lib_off = load_json_file_from_items(drive_client, library_items, OFFSETS_FILENAME)
        if isinstance(lib_off, dict):
            for k, v in lib_off.items():
                merged[normalizar_nfc(str(k))] = v
    except Exception:
        pass

    if not same_folder:
        try:
            sess_off = load_json_file_from_items(drive_client, session_items, OFFSETS_FILENAME)
            if isinstance(sess_off, dict):
                for k, v in sess_off.items():
                    merged[normalizar_nfc(str(k))] = v
        except Exception:
            pass

    return merged


def build_combined_book_catalog(
    library_items: Sequence[dict[str, Any]],
    session_items: Sequence[dict[str, Any]],
    *,
    same_folder: bool,
) -> dict[str, DriveBookEntry]:
    """
    Indexa todos os PDFs de referência disponíveis na biblioteca (`tutoria_livros_id`)
    e eventuais PDFs externos avulsos depositados na pasta da sessão (`USAR PDF:` / `ADICIONAR PDF:`),
    excluindo PDFs de saída gerados (`Objetivo XX.pdf`, `* — Completo.pdf`).
    """
    raw_entries: dict[str, tuple[str, str, int]] = {}

    def _ingest(items: Sequence[dict[str, Any]], source_tag: str) -> None:
        for it in items:
            if str(it.get("mimeType") or "") == FOLDER_MIME_TYPE:
                continue
            name = normalizar_nfc(str(it.get("name") or "").strip())
            if not name.lower().endswith(".pdf") or name.startswith((".", "_", "~$")):
                continue
            if _is_generated_output_pdf_name(name):
                continue
            fid = str(it.get("id") or "").strip()
            if not fid:
                continue
            raw_entries[name] = (fid, source_tag, int(it.get("size") or 0))

    _ingest(library_items, "library")
    if not same_folder:
        # PDFs colocados diretamente na pasta da sessão têm precedência (ex.: diretriz/artigo daquela sessão)
        _ingest(session_items, "session")

    sorted_names = sorted(raw_entries.keys())
    used_local_names: set[str] = set()
    assigned_local: dict[str, str] = {}

    # 1ª passada: preserva nomes já seguros e planos no FS local
    for name in sorted_names:
        fid, _, _ = raw_entries[name]
        base_safe = sanitize_local_book_filename(name, file_id=fid)
        if base_safe == name and base_safe.casefold() not in used_local_names:
            assigned_local[name] = base_safe
            used_local_names.add(base_safe.casefold())

    # 2ª passada: sanitiza nomes com `/`, `\`, `..` ou colisões preservando unicidade
    for name in sorted_names:
        if name in assigned_local:
            continue
        fid, _, _ = raw_entries[name]
        assigned_local[name] = sanitize_local_book_filename(
            name,
            used_names=used_local_names,
            file_id=fid,
        )

    catalog: dict[str, DriveBookEntry] = {}
    for name in sorted_names:
        fid, source_tag, size = raw_entries[name]
        catalog[name] = DriveBookEntry(
            file_id=fid,
            name=name,
            source=source_tag,
            size=size,
            local_name=assigned_local[name],
        )

    return catalog


def ensure_referenced_books_downloaded(
    config: Sequence[dict[str, Any]],
    catalog: dict[str, DriveBookEntry],
    drive_client: DriveClient,
    local_books_dir: str,
    offsets_dict: dict[str, Any],
) -> int:
    """
    Baixa sob demanda (*Lazy Book Cache*) apenas os PDFs efetivamente citados nos cortes
    (e partes irmãs `_parteN` somente quando um corte exceder os limites da parte citada,
    viabilizando `_tentar_roteamento_partes` sem baixar a biblioteca inteira).
    """
    os.makedirs(local_books_dir, exist_ok=True)
    catalog_names = list(catalog.keys())
    local_to_catalog = {
        (e.local_name or sanitize_local_book_filename(e.name, file_id=e.file_id)): k
        for k, e in catalog.items()
    }
    local_books_root = os.path.abspath(local_books_dir)
    downloaded_count = 0
    cache_totais: dict[str, int] = {}
    profiles_cache: dict[str, PdfPaginationProfile] = {}

    def _download_if_needed(book_name: str) -> tuple[str, str] | None:
        nonlocal downloaded_count
        entry = catalog.get(book_name)
        if entry is None:
            return None
        local_name = entry.local_name or sanitize_local_book_filename(
            entry.name, file_id=entry.file_id
        )
        dest_path = os.path.join(local_books_dir, local_name)
        if os.path.dirname(os.path.abspath(dest_path)) != local_books_root:
            raise TutoriaConfigError(
                "Nome local de PDF sanitizado escapou do diretorio temporario de livros."
            )
        register_filename_masks(entry.name)
        register_filename_masks(local_name)
        if not os.path.isfile(dest_path):
            drive_client.download_file_to_path(entry.file_id, dest_path)
            downloaded_count += 1
        return dest_path, local_name

    for obj in config:
        for corte in obj.get("cortes", []):
            cited = str(corte.get("arquivo") or "").strip()
            if not cited:
                continue
            cited_nfc = normalizar_nfc(cited)
            if cited_nfc in local_to_catalog:
                resolved = local_to_catalog[cited_nfc]
            else:
                resolved = resolver_arquivo_pdf(cited, local_books_dir, arquivos_reais=catalog_names)
            dl = _download_if_needed(resolved)
            if not dl:
                continue
            local_path, local_name = dl
            corte["arquivo"] = local_name
            if corte.get("documento_completo"):
                continue

            # Verifica se o corte é de livro fatiado e pode precisar de roteamento para outra parte
            part_info = parse_book_part_info(resolved) or parse_book_part_info(local_name)
            if part_info is None:
                continue
            family_key, part_idx = part_info

            pags_base = corte.get("paginas_originais") or corte.get("paginas") or []
            pags_int = [int(p) for p in pags_base if isinstance(p, (int, str)) and str(p).lstrip("-").isdigit()]
            if not pags_int:
                continue

            try:
                total_atual = _obter_total_paginas(local_path, cache_totais)
            except Exception:
                continue

            off, _, off_found = _extrair_offset_e_total_salvo(offsets_dict, resolved)
            if not off_found:
                off, _, off_found = _extrair_offset_e_total_salvo(offsets_dict, local_name)

            need_siblings = False
            if corte.get("pagina_do_leitor"):
                need_siblings = any(p < 1 or p > total_atual for p in pags_int)
            elif off_found:
                candidate_pags = [p + off for p in pags_int]
                need_siblings = any(p < 1 or p > total_atual for p in candidate_pags)
            else:
                prof = build_pdf_pagination_profile(local_path, profiles_cache)
                if prof is None:
                    need_siblings = any(p < 1 or p > total_atual for p in pags_int) or (part_idx >= 2)
                else:
                    cap_txt = str(corte.get("capitulo") or "").strip()
                    sec_txt = str(corte.get("secao") or "").strip()
                    _, toc_sc, _ = match_toc_section(prof, cap_txt, sec_txt)
                    phys_ini, _ = prof.map_printed_to_physical(pags_int[0])
                    phys_fim, _ = prof.map_printed_to_physical(pags_int[-1])
                    auto_in_range = (
                        phys_ini is not None
                        and phys_fim is not None
                        and 1 <= phys_ini <= phys_fim <= total_atual
                    )
                    if toc_sc >= 0.78 or auto_in_range:
                        need_siblings = False
                    elif (
                        prof.dominant_offset is not None
                        and prof.offset_confidence >= 0.45
                        and not auto_in_range
                    ):
                        # Páginas impressas citadas escapam da faixa impressa desta parte!
                        need_siblings = True
                    elif part_idx >= 2 and prof.dominant_offset is None and not prof.has_valid_toc:
                        # Parte >= 2 sem rodapé nem TOC: precisa das partes anteriores para offset cumulativo
                        need_siblings = True
                    elif any(p < 1 or p > total_atual for p in pags_int):
                        need_siblings = True

            if not need_siblings:
                continue

            # Fora da cobertura confirmada desta parte: baixa partes irmãs para habilitar roteamento cruzado
            for cand_name in catalog_names:
                if cand_name == resolved:
                    continue
                sib_info = parse_book_part_info(cand_name)
                if sib_info is not None and sib_info[0] == family_key:
                    _download_if_needed(cand_name)

    return downloaded_count


# ==============================================================================
# RENDERIZADOR DE `PREVIEW.md` PRIVADO NO GOOGLE DRIVE (D5 & D9)
# ==============================================================================


def render_preview_markdown(
    *,
    turma_cfg: TurmaTutoriaConfig,
    params: SessionParameters,
    config_efetivo: Sequence[dict[str, Any]],
    offsets_dict: dict[str, Any],
    pasta_livros_local: str,
    erros_validacao: Sequence[str],
    diagnostics: Sequence[str],
    pdfs_gerados: Sequence[str] = (),
    sobras_saida: Sequence[str] = (),
    flashcards_webhook_status: str = "",
    timestamp_utc: str | None = None,
) -> str:
    """
    Gera o relatório editorial `PREVIEW.md` gravado exclusivamente na pasta privada da sessão no Drive,
    contendo status, alertas de offset/fusão, vídeos curados e as 2 primeiras linhas reais da 1ª página
    de cada corte (`extrair_preview_primeira_pagina`).
    """
    ts_str = timestamp_utc or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines: list[str] = []

    if erros_validacao:
        status_badge = "❌ ERROS DE VALIDAÇÃO ENCONTRADOS — CORRIJA ANTES DE GERAR"
    elif params.modo == "gerar" and pdfs_gerados:
        status_badge = f"🎉 PDFs GERADOS COM SUCESSO ({len(pdfs_gerados)} arquivo(s))"
    elif params.modo == "gerar" and params.dry_run:
        status_badge = "✅ SIMULAÇÃO (DRY-RUN) VALIDADA COM SUCESSO"
    else:
        status_badge = "✅ PRONTO PARA GERAR (`modo: gerar`)"

    sessao_partes = [p.strip() for p in (params.modulo_nome, params.problema_nome) if p and p.strip()]
    sessao_str = " • ".join(sessao_partes) if sessao_partes else "*(Não informada — cabeçalho enxuto)*"
    fusoes_str = (
        ", ".join("+".join(g) for g in params.fusoes)
        if params.fusoes
        else "Nenhuma (objetivos separados)"
    )

    lines.append(f"# 📋 Preview de Tutoria PBL — {turma_cfg.sigla}")
    lines.append("")
    lines.append(f"> **Status:** {status_badge}  ")
    lines.append(f"> **Última atualização:** `{ts_str}` • **Modo:** `{params.modo}` • **Monitor:** {turma_cfg.monitor}")
    lines.append("")
    lines.append("## ⚙️ Parâmetros Ativos da Sessão")
    lines.append("")
    lines.append(f"- **Sessão (Módulo • Problema):** {sessao_str}")
    lines.append(f"- **Fusões em memória (`FUSOES`):** `{fusoes_str}`")
    lines.append(f"- **Fontes Incluídas na capa:** `{'Sim (clicável)' if params.incluir_indice_fontes else 'Não'}`")
    lines.append(f"- **Rodapé discreto nas páginas (`Obj. XX · k/N`):** `{'Sim' if params.incluir_rodape_paginas else 'Não'}`")
    lines.append(f"- **PDF único consolidado:** `{'Sim' if params.gerar_pdf_completo else 'Não'}`")
    lines.append("")

    if erros_validacao:
        lines.append("## ❌ Erros Bloqueantes de Validação")
        lines.append("")
        for err in erros_validacao:
            lines.append(f"- {err}")
        lines.append("")

    if diagnostics:
        lines.append("## 🔔 Alertas de Offset, Roteamento e Curadoria")
        lines.append("")
        for diag in dict.fromkeys(diagnostics):
            lines.append(f"- {diag}")
        lines.append("")

    if pdfs_gerados:
        lines.append("## 📦 Arquivos PDF Gerados nesta Execução")
        lines.append("")
        for pdf_name in pdfs_gerados:
            lines.append(f"- ✅ `{pdf_name}`")
        wh_status_messages = {
            "agendado": "- ⚡ **Flashcards de Tutoria:** `Acionado imediatamente via webhook (cards prontos em poucos minutos)`",
            "pulado_saida_local": "- ℹ️ **Flashcards de Tutoria:** `Pulado (pasta_saida isolada fora da pasta oficial monitorada)`",
            "pulado_desativado": "- ℹ️ **Flashcards de Tutoria:** `Desativado nesta sessão (disparar_flashcards: false)`",
            "pulado_dry_run": "- ℹ️ **Flashcards de Tutoria:** `Pulado em simulação (dry-run)`",
            "nao_configurado": "- ℹ️ **Flashcards de Tutoria:** `GAS_WEBHOOK_FLASHCARDS_URL não configurada (fallback automático no relógio de 6h)`",
            "falha_fallback_6h": "- ⚠️ **Flashcards de Tutoria:** `Falha transitória no webhook imediato — PDFs salvos; o relógio de 6h processará os cards`",
        }
        if flashcards_webhook_status in wh_status_messages:
            lines.append("")
            lines.append(wh_status_messages[flashcards_webhook_status])
        if sobras_saida:
            lines.append("")
            lines.append(
                f"> ⚠️ **Atenção (`saida/`):** há `{len(sobras_saida)}` PDF(s) antigo(s) de execuções anteriores na pasta de saída:"
            )
            for sobra in sobras_saida:
                lines.append(f"> - `{sobra}`")
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## 📚 Mapa Detalhado por Objetivo (Auditoria de Cortes & Offsets)")
    lines.append("")

    total_geral_paginas = 0
    readers_preview_cache: dict[str, PdfReader] = {}
    profiles_preview_cache: dict[str, PdfPaginationProfile] = {}
    try:
        for obj in config_efetivo:
            cortes = obj.get("cortes") or []
            n_pags = sum(len(c.get("paginas") or []) for c in cortes if isinstance(c.get("paginas"), list))
            n_seps = sum(
                1
                for i, c in enumerate(cortes)
                if _cortes_precisam_separador(cortes[i - 1] if i > 0 else None, c)
            )
            total_pdf = 1 + n_seps + n_pags
            total_geral_paginas += total_pdf
            fusao_tag = " `[FUSÃO]`" if obj.get("fusao") else ""

            lines.append(
                f"### 🎯 Objetivo {obj.get('objetivo', '?')} — {obj.get('titulo', '')}{fusao_tag} *(~{total_pdf} págs. no PDF final)*"
            )
            lines.append("")

            if obj.get("fusao"):
                for lf in obj["fusao"]:
                    lines.append(f"- ↳ {lf}")
                lines.append("")
            elif obj.get("pergunta_completa"):
                lines.append(f"> *{obj['pergunta_completa']}*")
                lines.append("")

            if obj.get("subtopicos"):
                lines.append("**📋 Tópicos Importantes:**")
                for st in obj["subtopicos"]:
                    lines.append(f"- [ ] {st}")
                lines.append("")

            if obj.get("videos"):
                lines.append("**🎥 Videoaulas Complementares:**")
                for v in obj["videos"]:
                    vid_id = str(v.get("video_id") or "").strip()
                    v_title = str(v.get("titulo_formatado") or "").strip()
                    selo = _formatar_selo_video(v)
                    selo_str = f" — `{selo}`" if selo else ""
                    if is_valid_youtube_id(vid_id):
                        lines.append(f"- ▶ [{v_title}](https://youtube.com/watch?v={vid_id}){selo_str}")
                    else:
                        lines.append(f"- ▶ {v_title}{selo_str}")
                lines.append("")

            lines.append("**📖 Cortes Bibliográficos:**")
            pagina_atual = 2
            for i, corte in enumerate(cortes):
                arq = str(corte.get("arquivo") or "")
                nome = nome_legivel(arq)
                cap = str(corte.get("capitulo") or "").strip()
                sec = str(corte.get("secao") or "").strip()
                pags = corte.get("paginas") if isinstance(corte.get("paginas"), list) else []
                pags_orig = (
                    corte.get("paginas_originais")
                    if isinstance(corte.get("paginas_originais"), list)
                    else pags
                )
                n = len(pags)
                pags_str = formatar_paginas(pags) if pags else "*(vazio)*"
                orig_str = formatar_paginas(pags_orig) if pags_orig else pags_str

                need_sep = _cortes_precisam_separador(cortes[i - 1] if i > 0 else None, corte)
                pg_ini = pagina_atual + 1 if need_sep else pagina_atual
                pg_fim = max(pg_ini, pg_ini + n - 1)

                caminho_corte = os.path.join(pasta_livros_local, arq)
                has_local_pdf = os.path.isfile(caminho_corte)
                prof_prev = (
                    build_pdf_pagination_profile(caminho_corte, profiles_preview_cache)
                    if has_local_pdf
                    else None
                )

                off_val, _, off_mapped = _extrair_offset_e_total_salvo(offsets_dict, arq)
                eff_delta = (pags[0] - pags_orig[0]) if (pags and pags_orig) else 0
                if corte.get("documento_completo"):
                    modo_off = "documento completo"
                elif corte.get("pagina_do_leitor"):
                    modo_off = "página do leitor"
                else:
                    toc_it = None
                    toc_sc = 0.0
                    toc_sec = False
                    if prof_prev is not None and pags:
                        toc_it, toc_sc, toc_sec = match_toc_section(prof_prev, cap, sec)
                    toc_hit = bool(
                        toc_it is not None
                        and toc_sec
                        and toc_sc >= 0.84
                        and pags
                        and abs(pags[0] - toc_it.start_page) <= 2
                    )
                    if off_mapped:
                        if pags and pags_orig and pags == [p + off_val for p in pags_orig]:
                            modo_off = (
                                f"offset {off_val:+d} (offsets.json • sumário digital OK)"
                                if toc_hit
                                else f"offset {off_val:+d}"
                            )
                        elif pags and pags_orig and pags == pags_orig and off_val != 0:
                            modo_off = f"página física do leitor (offset {off_val:+d} não duplicado)"
                        else:
                            modo_off = f"offset ajustado {eff_delta:+d} (base offsets.json {off_val:+d})"
                    elif toc_hit:
                        modo_off = f"sumário digital nativo ({eff_delta:+d})"
                    elif prof_prev is not None and prof_prev.is_scanned_no_text:
                        modo_off = "⚠️ PDF escaneado sem OCR (offset +0)"
                    elif prof_prev is not None and prof_prev.has_informative_page_labels and eff_delta != 0:
                        modo_off = f"PageLabels nativo ({eff_delta:+d})"
                    elif prof_prev is not None and prof_prev.is_piecewise_offset:
                        modo_off = f"auto-offset piecewise ({eff_delta:+d})"
                    elif (
                        prof_prev is not None
                        and prof_prev.dominant_offset is not None
                        and prof_prev.offset_confidence >= 0.45
                    ):
                        modo_off = f"auto-offset {eff_delta:+d}"
                    elif eff_delta != 0:
                        modo_off = f"offset inferido {eff_delta:+d}"
                    else:
                        modo_off = "offset +0 (não mapeado)"

                impresso_info = ""
                if pags and has_local_pdf:
                    prn_ini = detect_printed_number_on_page(
                        caminho_corte,
                        pags[0],
                        profile=prof_prev,
                    )
                    prn_fim = (
                        detect_printed_number_on_page(
                            caminho_corte,
                            pags[-1],
                            profile=prof_prev,
                        )
                        if len(pags) > 1
                        else prn_ini
                    )
                    if prn_ini is not None and prn_fim is not None:
                        impresso_info = (
                            f" • impresso lido: `p. {prn_ini}`"
                            if prn_ini == prn_fim
                            else f" • impresso lido: `p. {prn_ini}–{prn_fim}`"
                        )
                    elif prn_ini is not None:
                        impresso_info = f" • impresso lido (1ª): `p. {prn_ini}`"

                meta_cap = " › ".join(x for x in (cap, sec) if x)
                lines.append(f"1. **{nome}** (`{arq}`)")
                if meta_cap:
                    lines.append(f"   - *Seção:* {meta_cap}")
                lines.append(
                    f"   - *Paginação:* físico `{pags_str}` (citado `{orig_str}` • `{modo_off}`{impresso_info}) → **PDF final: p. {pg_ini}–{pg_fim}**"
                )

                if pags and has_local_pdf:
                    amostra_txt = extrair_preview_primeira_pagina(
                        caminho_corte,
                        pags[0],
                        readers_cache=readers_preview_cache,
                    )
                else:
                    amostra_txt = "[arquivo não disponível localmente para preview]"
                lines.append(f"   - 🔎 *1ª pág. inicia com:* {amostra_txt}")
                if len(pags) >= 2 and has_local_pdf:
                    amostra_fim = extract_page_edge_preview(
                        caminho_corte,
                        pags[-1],
                        from_end=True,
                        readers_cache=readers_preview_cache,
                    )
                    lines.append(f"   - 🏁 *Última pág. fecha com:* {amostra_fim}")
                if n > 80:
                    lines.append(
                        f"   - ⚠️ *Aviso:* corte extenso (`{n}` páginas) — confira se o intervalo no roteiro está cirúrgico."
                    )

                pagina_atual = pg_fim + 1
            lines.append("")
    finally:
        readers_preview_cache.clear()

    extra_cmp = " + `1` PDF único consolidado" if params.gerar_pdf_completo else ""
    lines.append("---")
    lines.append("")
    lines.append(
        f"**📦 Total estimado:** `{total_geral_paginas}` páginas distribuídas em `{len(config_efetivo)}` PDF(s) por objetivo{extra_cmp}."
    )
    if params.modo == "preview" and not erros_validacao:
        lines.append("")
        lines.append(
            "> 💡 **Próximo passo:** Se as linhas iniciais (`🔎 1ª pág. inicia com`) estiverem corretas, dispare o workflow **Tutoria PBL** com `modo = gerar`."
        )
    lines.append("")
    return "\n".join(lines)
