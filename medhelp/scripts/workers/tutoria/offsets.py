#!/usr/bin/env python3
"""
tutoria/offsets.py — Resolução de PDFs, offsets determinísticos, consolidação, fusões e validação.
"""

from __future__ import annotations

import copy
import os
import re
import unicodedata
from difflib import get_close_matches
from typing import Any, Sequence

from pypdf import PdfReader

from tutoria.pdf_inspector import (
    PdfPaginationProfile,
    build_pdf_pagination_profile,
    detect_printed_number_on_page,
    extract_page_edge_preview,
    match_toc_section,
    score_heading_on_page,
    snap_pages_to_section_heading,
)
from tutoria.schemas import (
    _LATER_PART_BOOK_RE,
    _PART_BOOK_RE,
    _limpar_para_busca,
    _normalizar_id_objetivo,
    formatar_paginas,
    is_later_book_part,
    nome_legivel,
    normalizar_nfc,
    parse_book_part_info,
    parse_fusoes_spec,
    sanitize_local_book_filename,
)

try:
    import fitz as _fitz_mod
except Exception:  # pragma: no cover
    _fitz_mod = None  # type: ignore[assignment]


def _obter_total_paginas(caminho: str, cache_totais: dict[str, int]) -> int:
    if caminho not in cache_totais:
        if _fitz_mod is not None:
            with _fitz_mod.open(caminho) as doc:
                cache_totais[caminho] = int(doc.page_count)
        else:
            cache_totais[caminho] = len(PdfReader(caminho).pages)
    return cache_totais[caminho]


def resolver_arquivo_pdf(
    arquivo_citado: str,
    pasta_livros: str | None = None,
    arquivos_reais: Sequence[str] | None = None,
) -> str:
    """Resolve o arquivo citado para o nome real existente no catálogo/pasta de livros."""
    if not arquivo_citado:
        return arquivo_citado
    arquivo_citado_nfc = unicodedata.normalize("NFC", arquivo_citado.strip())

    if arquivos_reais is None:
        if pasta_livros and os.path.isdir(pasta_livros):
            arquivos_reais = [f for f in os.listdir(pasta_livros) if f.lower().endswith(".pdf")]
        else:
            arquivos_reais = []
    if not arquivos_reais:
        return arquivo_citado

    # 1. Match exato NFC
    for real in arquivos_reais:
        if unicodedata.normalize("NFC", real) == arquivo_citado_nfc:
            return real

    # 2. Match sem extensão .pdf
    sem_ext_citado = (
        arquivo_citado_nfc[:-4]
        if arquivo_citado_nfc.lower().endswith(".pdf")
        else arquivo_citado_nfc
    )
    for real in arquivos_reais:
        real_sem_ext = real[:-4] if real.lower().endswith(".pdf") else real
        if unicodedata.normalize("NFC", real_sem_ext).lower() == sem_ext_citado.lower():
            return real

    # 3. Match limpo (sem acentos e pontuações)
    clean_citado = _limpar_para_busca(sem_ext_citado)
    for real in arquivos_reais:
        clean_real = _limpar_para_busca(real[:-4] if real.lower().endswith(".pdf") else real)
        if clean_real == clean_citado:
            return real

    # 4. Fuzzy match com difflib
    candidatos = {
        _limpar_para_busca(real[:-4] if real.lower().endswith(".pdf") else real): real
        for real in arquivos_reais
    }
    matches = get_close_matches(clean_citado, list(candidatos.keys()), n=1, cutoff=0.55)
    if matches:
        return candidatos[matches[0]]

    return arquivo_citado


def _listar_familia_partes_locais(
    nome_real: str,
    arquivos_pasta: Sequence[str],
    pasta_livros: str,
    profiles_cache: dict[str, PdfPaginationProfile],
) -> tuple[list[tuple[int, str, PdfPaginationProfile]], dict[str, int]]:
    """
    Mapeia todas as partes irmãs disponíveis localmente para a mesma obra fatiada
    (`parte 01`, `parte 02`, `pt 02`, `vol 02`) e calcula offsets cumulativos de páginas físicas.
    """
    info = parse_book_part_info(nome_real)
    if info is None:
        return [], {}
    family_key, _ = info
    partes: list[tuple[int, str, PdfPaginationProfile]] = []
    for arq in arquivos_pasta:
        arq_info = parse_book_part_info(arq)
        if arq_info is None or arq_info[0] != family_key:
            continue
        caminho_arq = os.path.join(pasta_livros, arq)
        if not os.path.isfile(caminho_arq):
            continue
        prof = build_pdf_pagination_profile(caminho_arq, profiles_cache)
        if prof is not None and prof.total_pages > 0:
            partes.append((arq_info[1], arq, prof))

    partes.sort(key=lambda item: (item[0], item[1]))
    cum_offsets: dict[str, int] = {}
    paginas_anteriores = 0
    vistos_indices: set[int] = set()
    for p_idx, arq, prof in partes:
        if p_idx >= 2 and paginas_anteriores > 0 and all(i in vistos_indices for i in range(1, p_idx)):
            cum_offsets[arq] = -paginas_anteriores
        if p_idx not in vistos_indices:
            paginas_anteriores += prof.total_pages
            vistos_indices.add(p_idx)
    return partes, cum_offsets


def _avaliar_candidatos_em_pdf(
    prof: PdfPaginationProfile,
    pags_int: Sequence[int],
    *,
    capitulo: str,
    secao: str,
    offsets_dict: dict[str, Any],
    cum_offset: int | None = None,
    allow_sign_inversion: bool = False,
) -> tuple[list[int] | None, float, str, str]:
    """
    Gera e pontua objetivamente todas as hipóteses de mapeamento físico para `pags_int` dentro de `prof`:
      - `toc_nativo` (Sumário Digital embutido);
      - `page_labels` / `auto_offset` / `piecewise_rodape` (numeração impressa auto-calibrada);
      - `offsets_json` (override manual);
      - `cumulativo_partes` (soma das páginas físicas das partes anteriores);
      - `pagina_do_leitor_detectada` (páginas já físicas, ex.: `Sumario_Digital.md`);
      - `inversao_sinal` (fallback exclusivo para volume único quando nada mais cabe).
    Retorna `(melhores_paginas_ou_None, melhor_score, origem_metodo, nota_diagnostico)`.
    """
    total = prof.total_pages
    if total <= 0 or not pags_int:
        return None, -1e9, "invalido", ""

    off_manual, _, mapped_manual = _extrair_offset_e_total_salvo(offsets_dict, prof.filename)
    toc_item, toc_score, toc_is_sec = match_toc_section(prof, capitulo, secao)

    cap_end_toc = total
    if toc_item is not None and prof.toc_items:
        found_self = False
        for it in prof.toc_items:
            if it is toc_item:
                found_self = True
                continue
            if found_self and it.level <= toc_item.level and it.start_page > toc_item.start_page:
                cap_end_toc = it.start_page - 1
                break

    def _pontuar_intervalo(cand_pags: list[int], base_bonus: float, tag: str) -> float:
        sc = base_bonus
        p0, p_last = cand_pags[0], cand_pags[-1]

        if toc_item is not None and toc_score >= 0.78:
            if toc_is_sec:
                if abs(p0 - toc_item.start_page) <= 2:
                    sc += 48.0 * toc_score
                elif (toc_item.start_page - 1) <= p0 <= (toc_item.end_page + 1):
                    sc += 20.0 * toc_score
                else:
                    sc -= 28.0
            else:
                if (toc_item.start_page - 1) <= p0 <= (cap_end_toc + 1):
                    sc += 26.0 * toc_score
                else:
                    sc -= 25.0

        h_sc = 0.0
        if capitulo or secao:
            h_sc = max(
                (
                    score_heading_on_page(prof.path, p0 + d, capitulo=capitulo, secao=secao)
                    for d in (0, -1, 1)
                    if 1 <= (p0 + d) <= total
                ),
                default=0.0,
            )
            if h_sc >= 0.82:
                sc += 36.0 * h_sc
            elif h_sc >= 0.65:
                sc += 18.0 * h_sc

        prn0 = detect_printed_number_on_page(prof.path, p0, profile=prof)
        prn_end = (
            detect_printed_number_on_page(prof.path, p_last, profile=prof)
            if p_last != p0
            else prn0
        )
        start_ok = prn0 is not None and abs(prn0 - pags_int[0]) <= 1
        end_ok = prn_end is not None and abs(prn_end - pags_int[-1]) <= 1
        if start_ok and end_ok:
            sc += 28.0
        elif start_ok or end_ok:
            sc += 22.0
        elif prn0 is not None and abs(prn0 - pags_int[0]) > 3:
            toc_aligned = bool(
                toc_item is not None and toc_is_sec and abs(p0 - toc_item.start_page) <= 2
            )
            if tag == "pagina_do_leitor_detectada" and h_sc < 0.75 and not toc_aligned:
                sc -= 22.0
        return round(sc, 3)

    candidates: list[tuple[float, str, list[int], str]] = []

    # 1. Candidato direto via Sumário Digital nativo (quando a seção específica bate no TOC)
    cited_span = pags_int[-1] - pags_int[0] + 1
    is_contiguous_input = list(pags_int) == list(range(pags_int[0], pags_int[-1] + 1))
    if toc_item is not None and toc_is_sec and toc_score >= 0.84 and is_contiguous_input:
        toc_span = toc_item.end_page - toc_item.start_page + 1
        if abs(toc_span - cited_span) <= max(3, int(0.35 * max(toc_span, cited_span))):
            end_target = (
                toc_item.end_page
                if abs(toc_span - cited_span) <= 2
                else min(total, toc_item.start_page + cited_span - 1)
            )
            pags_toc = list(range(toc_item.start_page, max(toc_item.start_page, end_target) + 1))
            candidates.append(
                (
                    round(92.0 + 5.0 * toc_score, 3),
                    "toc_nativo",
                    pags_toc,
                    f"sumário digital nativo (`{toc_item.title}`)",
                )
            )
        elif cited_span < toc_span:
            implied_off = toc_item.start_page - pags_int[0]
            auto_agrees = (
                prof.dominant_offset is not None and abs(prof.dominant_offset - implied_off) <= 2
            )
            manual_agrees = mapped_manual and off_manual == implied_off
            if implied_off == 0 or auto_agrees or manual_agrees:
                pags_sub = [p + implied_off for p in pags_int]
                if all(1 <= x <= total for x in pags_sub):
                    candidates.append(
                        (
                            round(86.0 + 4.0 * toc_score, 3),
                            "toc_nativo",
                            pags_sub,
                            f"sub-intervalo ancorado no sumário digital (`{toc_item.title}`)",
                        )
                    )

    # 2. Candidato via `offsets.json` explícito
    if mapped_manual:
        pags_man = [p + off_manual for p in pags_int]
        if all(1 <= x <= total for x in pags_man):
            sc_man = _pontuar_intervalo(pags_man, 32.0, "offsets_json")
            candidates.append((sc_man, "offsets_json", pags_man, f"offsets.json ({off_manual:+d})"))

    # 3. Candidato via Auto-Calibração (`PageLabels`, `auto_offset` constante ou `piecewise_rodape`)
    phys_ini, auto_kind = prof.map_printed_to_physical(pags_int[0])
    phys_fim, _ = prof.map_printed_to_physical(pags_int[-1])
    if (
        phys_ini is not None
        and phys_fim is not None
        and 1 <= phys_ini <= phys_fim <= total
    ):
        if is_contiguous_input:
            pags_auto = list(range(phys_ini, phys_fim + 1))
        else:
            mapped_each = [prof.map_printed_to_physical(p)[0] for p in pags_int]
            pags_auto = (
                [int(x) for x in mapped_each if x is not None]
                if all(x is not None and 1 <= int(x) <= total for x in mapped_each)
                else []
            )
        if pags_auto:
            base_auto = 22.0 if auto_kind == "page_labels" else (20.0 * max(0.6, prof.offset_confidence))
            sc_auto = _pontuar_intervalo(pags_auto, base_auto, auto_kind)
            eff_delta = pags_auto[0] - pags_int[0]
            nota_auto = (
                "PageLabels nativo"
                if auto_kind == "page_labels"
                else (
                    f"busca piecewise de rodapé ({eff_delta:+d})"
                    if "piecewise" in auto_kind
                    else f"auto-offset de margem ({eff_delta:+d})"
                )
            )
            candidates.append((sc_auto, auto_kind, pags_auto, nota_auto))

    # 4. Candidato via offset cumulativo de partes anteriores (para PDFs fatiados sem rodapé nem TOC)
    if cum_offset is not None and cum_offset < 0:
        pags_cum = [p + cum_offset for p in pags_int]
        if all(1 <= x <= total for x in pags_cum):
            cum_bonus = 16.0 if pags_int[0] > abs(cum_offset) else 11.0
            sc_cum = _pontuar_intervalo(pags_cum, cum_bonus, "cumulativo_partes")
            candidates.append(
                (sc_cum, "cumulativo_partes", pags_cum, f"offset cumulativo de partes ({cum_offset:+d})")
            )

    # 5. Candidato direto (páginas já físicas do leitor / `Sumario_Digital.md`)
    if all(1 <= x <= total for x in pags_int):
        sc_raw = _pontuar_intervalo(list(pags_int), 8.0, "pagina_do_leitor_detectada")
        candidates.append(
            (sc_raw, "pagina_do_leitor_detectada", list(pags_int), "páginas físicas do leitor")
        )

    if candidates:
        # Desempate determinístico: maior score; em empate, prioriza `toc_nativo` > `offsets_json` > `auto` > `raw`
        prio = {
            "toc_nativo": 5,
            "offsets_json": 4,
            "page_labels": 3,
            "auto_offset": 3,
            "piecewise_rodape": 3,
            "piecewise_interpolado": 2,
            "auto_offset_baixa_conf": 1,
            "cumulativo_partes": 1,
            "pagina_do_leitor_detectada": 0,
        }
        best_sc, best_tag, best_pags, best_note = max(
            candidates,
            key=lambda item: (item[0], prio.get(item[1], 0)),
        )
        return best_pags, best_sc, best_tag, best_note

    # 6. Fallback exclusivo: inversão acidental de sinal em `offsets.json` (somente volume único)
    if allow_sign_inversion and mapped_manual and off_manual != 0 and prof.part_info is None:
        pags_inv = [p - off_manual for p in pags_int]
        if all(1 <= x <= total for x in pags_inv):
            return pags_inv, 5.0, "inversao_sinal", f"inversão de sinal ({(-off_manual):+d})"

    return None, -1e9, "fora_intervalo", ""


def _tentar_roteamento_partes(
    nome_real: str,
    pags_raw: Sequence[int],
    arquivos_pasta: Sequence[str],
    offsets_dict: dict[str, Any],
    pasta_livros: str,
    cache_totais: dict[str, int],
    *,
    capitulo: str = "",
    secao: str = "",
    profiles_cache: dict[str, PdfPaginationProfile] | None = None,
) -> tuple[str, list[int] | None]:
    """
    Verifica se as páginas citadas pertencem a outra parte do mesmo livro fatiado (`parte 01`, `parte 02`...),
    combinando `offsets.json`, auto-calibração de cabeçalho/rodapé, TOC nativo e soma cumulativa de partes.
    """
    info = parse_book_part_info(nome_real)
    if info is None:
        return nome_real, None
    family_key, _ = info

    local_profiles = profiles_cache if profiles_cache is not None else {}
    partes, cum_offsets = _listar_familia_partes_locais(
        nome_real,
        arquivos_pasta,
        pasta_livros,
        local_profiles,
    )

    melhor_arq = nome_real
    melhor_pags: list[int] | None = None
    melhor_score = -1e9

    for _, arq, prof in partes:
        if arq == nome_real:
            continue
        cache_totais[os.path.join(pasta_livros, arq)] = prof.total_pages
        cand_pags, cand_sc, _, _ = _avaliar_candidatos_em_pdf(
            prof,
            pags_raw,
            capitulo=capitulo,
            secao=secao,
            offsets_dict=offsets_dict,
            cum_offset=cum_offsets.get(arq),
            allow_sign_inversion=False,
        )
        if cand_pags is not None and cand_sc > melhor_score:
            melhor_score = cand_sc
            melhor_arq = arq
            melhor_pags = cand_pags

    if melhor_pags is not None and melhor_arq != nome_real:
        return melhor_arq, melhor_pags

    # Fallback legado puro (caso algum arquivo irmão não pudesse gerar profile completo)
    for arq in arquivos_pasta:
        if arq == nome_real:
            continue
        arq_info = parse_book_part_info(arq)
        if arq_info and arq_info[0] == family_key:
            outro_offset, outro_total_opt, _ = _extrair_offset_e_total_salvo(offsets_dict, arq)
            outro_total = outro_total_opt or 0
            if outro_total <= 0:
                try:
                    caminho_outro = os.path.join(pasta_livros, arq)
                    if os.path.exists(caminho_outro):
                        outro_total = _obter_total_paginas(caminho_outro, cache_totais)
                except Exception:
                    continue
            pags_cand = [p + outro_offset for p in pags_raw]
            if outro_total > 0 and all(1 <= p <= outro_total for p in pags_cand):
                return arq, pags_cand
    return nome_real, None


def _extrair_offset_e_total_salvo(
    offsets_dict: dict[str, Any],
    nome_real: str,
) -> tuple[int, int | None, bool]:
    """Retorna `(offset_int, total_salvo_ou_None, estava_mapeado)`."""
    nfc_key = unicodedata.normalize("NFC", nome_real)
    entrada: Any = None
    found = False
    if nfc_key in offsets_dict:
        entrada = offsets_dict[nfc_key]
        found = True
    elif nome_real in offsets_dict:
        entrada = offsets_dict[nome_real]
        found = True
    else:
        for k, v in offsets_dict.items():
            if sanitize_local_book_filename(str(k)) == nfc_key:
                entrada = v
                found = True
                break

    if not found:
        return 0, None, False

    if isinstance(entrada, dict):
        off = int(entrada.get("offset", 0) or 0)
        tot_raw = entrada.get("total_paginas")
        tot = int(tot_raw) if isinstance(tot_raw, int) and tot_raw > 0 else None
        return off, tot, True
    return int(entrada or 0), None, True


def aplicar_offsets_deterministicos(
    config: Sequence[dict[str, Any]],
    pasta_livros: str,
    offsets_dict: dict[str, Any],
    *,
    arquivos_catalogo: Sequence[str] | None = None,
    diagnostics: list[str] | None = None,
    profiles_cache: dict[str, PdfPaginationProfile] | None = None,
) -> list[dict[str, Any]]:
    """
    Resolve paginação e partes fatiadas em cascata determinística (0 tokens LLM) com idempotência:
      1. Preserva `paginas_originais` para recalibragens sem dupla soma e expande `[COMPLETO]`;
      2. Constrói `PdfPaginationProfile` (Sumário Digital higienizado, `/PageLabels`, auto-calibração
         geométrica de cabeçalho/rodapé com consenso monotônico e busca piecewise);
      3. Roteia famílias fatiadas (`parte 01`, `parte 02`, `pt 02`, `vol 02`) mesmo sem `offsets.json`,
         evitando falsos positivos de páginas impressas que cabem numericamente na `parte 02`;
      4. Desambigua `página do leitor` vs `página impressa` (ex.: `Sumario_Digital.md` vs `offsets.json`)
         e aplica *Snap-to-Heading* (`±3` págs.) quando o título da seção está deslocado;
      5. Emite alertas claros em `diagnostics` para `PREVIEW.md` (sem poluir logs públicos D9).
    """
    cfg_out = copy.deepcopy(list(config))
    arquivos_pasta = (
        list(arquivos_catalogo)
        if arquivos_catalogo is not None
        else (
            [f for f in os.listdir(pasta_livros) if f.lower().endswith(".pdf")]
            if os.path.isdir(pasta_livros)
            else []
        )
    )
    cache_totais: dict[str, int] = {}
    local_profiles: dict[str, PdfPaginationProfile] = (
        profiles_cache if profiles_cache is not None else {}
    )
    livros_alertados_offset: set[str] = set()

    for obj in cfg_out:
        rotulo = f"Objetivo {obj.get('objetivo', '?')}"
        for corte in obj.get("cortes", []):
            arquivo_original = corte.get("arquivo", "")
            nome_real = resolver_arquivo_pdf(
                arquivo_original,
                pasta_livros,
                arquivos_reais=arquivos_pasta,
            )
            corte["arquivo"] = nome_real

            caminho = os.path.join(pasta_livros, nome_real)
            if not os.path.exists(caminho):
                continue

            prof = build_pdf_pagination_profile(caminho, local_profiles)
            if prof is None:
                try:
                    total_paginas = _obter_total_paginas(caminho, cache_totais)
                except Exception:
                    continue
            else:
                total_paginas = prof.total_pages
                cache_totais[caminho] = total_paginas

            if corte.get("documento_completo"):
                corte["paginas"] = list(range(1, total_paginas + 1))
                corte["paginas_originais"] = list(corte["paginas"])
                corte["pagina_do_leitor"] = True
                if diagnostics is not None:
                    diagnostics.append(
                        f"📄 **[{rotulo}]** `{nome_real}`: documento completo expandido (`1–{total_paginas}`)."
                    )
                continue

            capitulo = str(corte.get("capitulo") or "").strip()
            secao = str(corte.get("secao") or "").strip()
            offset, total_salvo, estava_mapeado = _extrair_offset_e_total_salvo(offsets_dict, nome_real)

            if diagnostics is not None and nome_real not in livros_alertados_offset:
                if not estava_mapeado:
                    livros_alertados_offset.add(nome_real)
                    if prof is not None and prof.is_scanned_no_text:
                        diagnostics.append(
                            f"⚠️ **PDF escaneado sem texto/OCR e sem `offsets.json`:** `{nome_real}` ({total_paginas} págs.) "
                            f"não possui camada de texto selecionável para auto-calibração. Cadastre o offset manual se necessário."
                        )
                    elif prof is not None and prof.is_piecewise_offset:
                        diagnostics.append(
                            f"📐 **Paginação variável detectada automaticamente:** `{nome_real}` ({total_paginas} págs.) "
                            f"possui mudança de offset ao longo do livro; usando busca local por âncoras de rodapé."
                        )
                    elif prof is not None and prof.dominant_offset is not None and prof.offset_confidence >= 0.45:
                        diagnostics.append(
                            f"📐 **Offset auto-calibrado do PDF:** `{nome_real}` ({total_paginas} págs.) "
                            f"→ detectado `offset = {prof.dominant_offset:+d}` "
                            f"(faixa impressa `~{prof.printed_min}–{prof.printed_max}`)."
                        )
                    elif prof is not None and prof.has_valid_toc:
                        diagnostics.append(
                            f"🔖 **Sumário Digital nativo ativo:** `{nome_real}` ({total_paginas} págs., "
                            f"`{len(prof.toc_items)}` marcadores válidos)."
                        )
                    elif is_later_book_part(nome_real):
                        diagnostics.append(
                            f"⚠️ **Offset não cadastrado em `offsets.json`:** `{nome_real}` é Parte/Volume ≥ 2 "
                            f"sem numeração impressa ou sumário detectável; confira o preview abaixo!"
                        )
                    elif not corte.get("pagina_do_leitor"):
                        diagnostics.append(
                            f"ℹ️ **Livro sem entrada em `offsets.json`:** `{nome_real}` ({total_paginas} págs.) "
                            f"assumiu `offset = 0` (padrão digital/artigo). Confira o preview de início e fim do corte."
                        )
                else:
                    if total_salvo is not None and total_salvo != total_paginas:
                        livros_alertados_offset.add(nome_real)
                        diagnostics.append(
                            f"⚠️ **Offset possivelmente desatualizado:** `{nome_real}` tinha `{total_salvo}` páginas em "
                            f"`offsets.json`, mas o PDF atual tem `{total_paginas}` páginas (offset salvo `{offset:+d}`)."
                        )
                    elif (
                        prof is not None
                        and not prof.is_piecewise_offset
                        and prof.dominant_offset is not None
                        and prof.offset_confidence >= 0.65
                        and prof.dominant_offset != offset
                    ):
                        livros_alertados_offset.add(nome_real)
                        diagnostics.append(
                            f"⚠️ **Divergência entre `offsets.json` e numeração impressa:** `{nome_real}` tem "
                            f"`offset = {offset:+d}` em `offsets.json`, mas os cabeçalhos/rodapés indicam `{prof.dominant_offset:+d}`."
                        )

            pags_base = corte.get("paginas_originais")
            if not isinstance(pags_base, list) or not pags_base:
                pags_base = corte.get("paginas", [])
            if not isinstance(pags_base, list) or not pags_base:
                continue

            pags_int: list[int] = []
            for p in pags_base:
                try:
                    pags_int.append(int(p))
                except (ValueError, TypeError):
                    pass
            if not pags_int:
                continue

            corte["paginas_originais"] = list(pags_int)
            partes_familia, cum_offsets = _listar_familia_partes_locais(
                nome_real,
                arquivos_pasta,
                pasta_livros,
                local_profiles,
            )

            # Ramo explícito: `pagina_do_leitor = True`
            if corte.get("pagina_do_leitor"):
                if all(1 <= p <= total_paginas for p in pags_int):
                    pags_finais = list(pags_int)
                    if prof is not None and not prof.is_scanned_no_text:
                        pags_finais, snap_delta = snap_pages_to_section_heading(
                            caminho,
                            pags_finais,
                            total_pages=total_paginas,
                            capitulo=capitulo,
                            secao=secao,
                        )
                        if snap_delta != 0 and diagnostics is not None:
                            diagnostics.append(
                                f"🎯 **[{rotulo}]** `{nome_real}`: *Snap-to-Heading* ajustou início em `{snap_delta:+d}` pág. "
                                f"para alinhar com `{secao}` (`{pags_finais[0]}–{pags_finais[-1]}`)."
                            )
                    if offset != 0 and diagnostics is not None:
                        diagnostics.append(
                            f"ℹ️ **[{rotulo}]** `{nome_real}`: páginas marcadas como do leitor (`{pags_int[0]}–{pags_int[-1]}`). "
                            f"Offset `{offset:+d}` ignorado."
                        )
                    corte["paginas"] = pags_finais
                    continue

                outro_arq, pags_outro = _tentar_roteamento_partes(
                    nome_real,
                    pags_int,
                    arquivos_pasta,
                    offsets_dict,
                    pasta_livros,
                    cache_totais,
                    capitulo=capitulo,
                    secao=secao,
                    profiles_cache=local_profiles,
                )
                if outro_arq and outro_arq != nome_real and pags_outro is not None:
                    if diagnostics is not None:
                        diagnostics.append(
                            f"🔄 **[{rotulo}]** Re-roteado `{nome_real}` → `{outro_arq}` para páginas `{pags_int[0]}–{pags_int[-1]}`."
                        )
                    corte["arquivo"] = outro_arq
                    corte["paginas"] = pags_outro
                    corte["pagina_do_leitor"] = False
                    continue

                eff_off_leitor = offset
                if eff_off_leitor == 0 and prof is not None and prof.dominant_offset is not None:
                    eff_off_leitor = prof.dominant_offset
                if eff_off_leitor == 0 and nome_real in cum_offsets:
                    eff_off_leitor = cum_offsets[nome_real]
                pags_off_leitor = [p + eff_off_leitor for p in pags_int]
                if eff_off_leitor != 0 and all(1 <= p <= total_paginas for p in pags_off_leitor):
                    if diagnostics is not None:
                        diagnostics.append(
                            f"🔄 **[{rotulo}]** `{nome_real}`: páginas `{pags_int[0]}–{pags_int[-1]}` excedem a parte "
                            f"({total_paginas} págs.); aplicado offset da parte (`{eff_off_leitor:+d}`)."
                        )
                    corte["paginas"] = pags_off_leitor
                    continue

                if diagnostics is not None:
                    diagnostics.append(
                        f"⚠️ **[{rotulo}]** `{nome_real}`: páginas do leitor `{pags_int[0]}–{pags_int[-1]}` fora do total ({total_paginas} págs.)."
                    )
                corte["paginas"] = pags_int
                continue

            # Ramo geral (`pagina_do_leitor = False`): avaliação multi-camada no arquivo citado + partes irmãs
            melhor_pags: list[int] | None = None
            melhor_sc = -1e9
            melhor_tag = "fora_intervalo"
            melhor_nota = ""
            if prof is not None:
                melhor_pags, melhor_sc, melhor_tag, melhor_nota = _avaliar_candidatos_em_pdf(
                    prof,
                    pags_int,
                    capitulo=capitulo,
                    secao=secao,
                    offsets_dict=offsets_dict,
                    cum_offset=cum_offsets.get(nome_real),
                    allow_sign_inversion=False,
                )

            # Avalia roteamento para partes irmãs se:
            # (a) não coube em `nome_real`, ou
            # (b) `nome_real` é livro fatiado e o melhor candidato local teve score fraco/contradito (< 20)
            if partes_familia and (melhor_pags is None or melhor_sc < 20.0):
                melhor_irmao_arq: str | None = None
                melhor_irmao_pags: list[int] | None = None
                melhor_irmao_sc = -1e9
                melhor_irmao_tag = ""
                for _, arq_sib, prof_sib in partes_familia:
                    if arq_sib == nome_real:
                        continue
                    c_pags, c_sc, c_tag, _ = _avaliar_candidatos_em_pdf(
                        prof_sib,
                        pags_int,
                        capitulo=capitulo,
                        secao=secao,
                        offsets_dict=offsets_dict,
                        cum_offset=cum_offsets.get(arq_sib),
                        allow_sign_inversion=False,
                    )
                    if c_pags is not None and c_sc > melhor_irmao_sc:
                        melhor_irmao_sc = c_sc
                        melhor_irmao_arq = arq_sib
                        melhor_irmao_pags = c_pags
                        melhor_irmao_tag = c_tag

                should_reroute = (
                    melhor_irmao_arq is not None
                    and melhor_irmao_pags is not None
                    and (
                        melhor_pags is None
                        or (melhor_irmao_sc >= 22.0 and melhor_irmao_sc >= (melhor_sc + 18.0))
                    )
                )
                if should_reroute and melhor_irmao_arq is not None and melhor_irmao_pags is not None:
                    caminho_sib = os.path.join(pasta_livros, melhor_irmao_arq)
                    prof_sib_win = local_profiles.get(os.path.abspath(caminho_sib))
                    if (
                        prof_sib_win is not None
                        and not prof_sib_win.is_scanned_no_text
                        and melhor_irmao_tag != "toc_nativo"
                    ):
                        melhor_irmao_pags, _ = snap_pages_to_section_heading(
                            caminho_sib,
                            melhor_irmao_pags,
                            total_pages=prof_sib_win.total_pages,
                            capitulo=capitulo,
                            secao=secao,
                        )
                    if diagnostics is not None:
                        diagnostics.append(
                            f"🔄 **[{rotulo}]** Re-roteado `{nome_real}` → `{melhor_irmao_arq}` para páginas `{pags_int[0]}–{pags_int[-1]}`."
                        )
                    corte["arquivo"] = melhor_irmao_arq
                    corte["paginas"] = melhor_irmao_pags
                    continue

            # Se ainda não achou em partes irmãs e é volume único, testa inversão acidental de sinal em `offsets.json`
            if melhor_pags is None and prof is not None:
                melhor_pags, melhor_sc, melhor_tag, melhor_nota = _avaliar_candidatos_em_pdf(
                    prof,
                    pags_int,
                    capitulo=capitulo,
                    secao=secao,
                    offsets_dict=offsets_dict,
                    cum_offset=cum_offsets.get(nome_real),
                    allow_sign_inversion=True,
                )

            if melhor_pags is not None:
                if (
                    prof is not None
                    and not prof.is_scanned_no_text
                    and melhor_tag != "toc_nativo"
                ):
                    melhor_pags_snapped, snap_delta = snap_pages_to_section_heading(
                        caminho,
                        melhor_pags,
                        total_pages=total_paginas,
                        capitulo=capitulo,
                        secao=secao,
                    )
                    if snap_delta != 0:
                        melhor_pags = melhor_pags_snapped
                        if diagnostics is not None:
                            diagnostics.append(
                                f"🎯 **[{rotulo}]** `{nome_real}`: *Snap-to-Heading* ajustou corte em `{snap_delta:+d}` pág. "
                                f"ancorado em `{secao}` (`{melhor_pags[0]}–{melhor_pags[-1]}`)."
                            )

                if diagnostics is not None:
                    if melhor_tag == "inversao_sinal":
                        diagnostics.append(
                            f"⚠️ **[{rotulo}]** `{nome_real}`: detectada inversão de sinal no offset. Aplicando `{(-offset):+d}`."
                        )
                    elif melhor_tag == "pagina_do_leitor_detectada" and estava_mapeado and offset != 0:
                        diagnostics.append(
                            f"ℹ️ **[{rotulo}]** `{nome_real}`: páginas `{pags_int[0]}–{pags_int[-1]}` já são do leitor físico. "
                            f"Offset `{offset:+d}` não duplicado."
                        )
                    elif melhor_tag == "toc_nativo" and melhor_pags != [p + offset for p in pags_int]:
                        diagnostics.append(
                            f"🔖 **[{rotulo}]** `{nome_real}`: corte ancorado via {melhor_nota} → físico `{melhor_pags[0]}–{melhor_pags[-1]}`."
                        )
                    elif melhor_tag in ("page_labels", "auto_offset", "piecewise_rodape", "cumulativo_partes") and not estava_mapeado:
                        diagnostics.append(
                            f"📐 **[{rotulo}]** `{nome_real}`: páginas `{pags_int[0]}–{pags_int[-1]}` calibradas via {melhor_nota} "
                            f"→ físico `{melhor_pags[0]}–{melhor_pags[-1]}`."
                        )

                corte["paginas"] = melhor_pags
                continue

            # Fallback final: preserva página somada ao offset efetivo para mensagem clara em `validar_config`
            eff_fallback_off = (
                offset
                if estava_mapeado
                else (prof.dominant_offset if (prof and prof.dominant_offset is not None) else 0)
            )
            corte["paginas"] = [p + eff_fallback_off for p in pags_int]

    return cfg_out


def consolidar_cortes_contiguos(
    config: Sequence[dict[str, Any]],
    *,
    diagnostics: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Merge determinístico de cortes contíguos/sobrepostos e desduplicação de páginas de fronteira."""
    cfg_out = copy.deepcopy(list(config))
    for obj in cfg_out:
        cortes = obj.get("cortes", [])
        if len(cortes) <= 1:
            continue
        merged = [dict(cortes[0])]
        for corte in cortes[1:]:
            ultimo = merged[-1]
            mesmo_arquivo = (
                unicodedata.normalize("NFC", ultimo["arquivo"])
                == unicodedata.normalize("NFC", corte["arquivo"])
            )
            mesmo_cap = ultimo.get("capitulo", "") == corte.get("capitulo", "")
            pags_ant = sorted(ultimo["paginas"]) if isinstance(ultimo.get("paginas"), list) else []
            pags_atu = sorted(corte["paginas"]) if isinstance(corte.get("paginas"), list) else []
            contiguas = bool(
                pags_ant
                and pags_atu
                and (pags_ant[0] - 1 <= pags_atu[-1])
                and (pags_atu[0] <= pags_ant[-1] + 1)
            )
            if mesmo_arquivo and mesmo_cap and contiguas:
                ultimo["paginas"] = sorted(set(pags_ant + pags_atu))
                mesmo_modo_leitor = bool(ultimo.get("pagina_do_leitor")) == bool(
                    corte.get("pagina_do_leitor")
                )
                if (
                    mesmo_modo_leitor
                    and "paginas_originais" in ultimo
                    and "paginas_originais" in corte
                ):
                    ultimo["paginas_originais"] = sorted(
                        set(ultimo["paginas_originais"] + corte["paginas_originais"])
                    )
                elif not mesmo_modo_leitor:
                    ultimo["pagina_do_leitor"] = True
                    ultimo["paginas_originais"] = list(ultimo["paginas"])
                sec_ant = ultimo.get("secao", "")
                sec_atu = corte.get("secao", "")
                if sec_atu and sec_atu != sec_ant:
                    ultimo["secao"] = f"{sec_ant} / {sec_atu}" if sec_ant else sec_atu
            else:
                merged.append(dict(corte))

        vistas_por_arq: dict[str, set[int]] = {}
        deduped: list[dict[str, Any]] = []
        rotulo = f"Objetivo {obj.get('objetivo', '?')}"
        for corte in merged:
            if corte.get("_erro_intervalo"):
                deduped.append(corte)
                continue
            arq_key = unicodedata.normalize("NFC", corte.get("arquivo", ""))
            vistas = vistas_por_arq.setdefault(arq_key, set())
            pags_atuais = corte.get("paginas", [])
            pags_orig = corte.get("paginas_originais")
            tem_orig_alinhado = isinstance(pags_orig, list) and len(pags_orig) == len(pags_atuais)

            novas_pags: list[int] = []
            novas_orig: list[int] = []
            removidas: list[int] = []
            for idx_p, pg in enumerate(pags_atuais):
                if pg in vistas:
                    removidas.append(pg)
                else:
                    vistas.add(pg)
                    novas_pags.append(pg)
                    if tem_orig_alinhado:
                        novas_orig.append(pags_orig[idx_p])

            if removidas:
                if not novas_pags:
                    if diagnostics is not None:
                        diagnostics.append(
                            f"ℹ️ **[{rotulo}]** Corte redundante em `{arq_key}` (págs. `{removidas[0]}–{removidas[-1]}` já incluídas) — removido."
                        )
                    continue
                if diagnostics is not None:
                    diagnostics.append(
                        f"ℹ️ **[{rotulo}]** Página(s) de fronteira `{removidas}` em `{arq_key}` já incluída(s) no corte anterior — desduplicada(s)."
                    )
                corte["paginas"] = novas_pags
                if tem_orig_alinhado:
                    corte["paginas_originais"] = novas_orig
            deduped.append(corte)
        obj["cortes"] = deduped
    return cfg_out


def _encurtar_em_palavra(texto: Any, limite: int) -> str:
    t = " ".join(str(texto or "").split()).strip()
    if len(t) <= limite:
        return t
    corte = limite - 1
    esp = t.rfind(" ", int(corte * 0.6), corte + 1)
    if esp > 0:
        corte = esp
    return t[:corte].rstrip(" ,;:-—•/") + "…"


def _combinar_titulos_fusao(titulos: Sequence[str], max_total: int = 115) -> str:
    unicos: list[str] = []
    vistos: set[str] = set()
    for t in titulos:
        limpo = " ".join(str(t or "").split()).strip().rstrip(".")
        if not limpo:
            continue
        chave = _limpar_para_busca(limpo)
        if chave and chave not in vistos:
            vistos.add(chave)
            unicos.append(limpo)
    if not unicos:
        return "Objetivos Integrados"
    if len(unicos) == 1:
        return unicos[0]

    tem_conjuncao_e = any(re.search(r"\be\b", u, flags=re.IGNORECASE) for u in unicos)

    def _juntar(partes: Sequence[str]) -> str:
        if not tem_conjuncao_e and len(partes) == 2:
            return f"{partes[0]} e {partes[1]}"
        if not tem_conjuncao_e and len(partes) == 3:
            return f"{partes[0]}, {partes[1]} e {partes[2]}"
        return "; ".join(partes)

    combinado = _juntar(unicos)
    if len(combinado) <= max_total:
        return combinado

    cota = max(28, (max_total - (len(unicos) - 1) * 3) // len(unicos))
    partes_curtas = [_encurtar_em_palavra(u, cota) for u in unicos]
    return _juntar(partes_curtas)


def _combinar_subtopicos_fusao(
    lista_objs: Sequence[dict[str, Any]],
    max_itens: int = 6,
) -> list[str]:
    grupos_limpos: list[list[str]] = []
    vistos: set[str] = set()
    for o in lista_objs:
        brutos = o.get("subtopicos") or []
        if isinstance(brutos, str):
            brutos = [brutos]
        itens_obj: list[str] = []
        for st in brutos:
            s = re.sub(r"^[\s•☐☑✓\-–—*]+", "", str(st or "")).strip()
            if not s:
                continue
            chave = _limpar_para_busca(s)
            if chave and chave not in vistos:
                vistos.add(chave)
                itens_obj.append(s)
        grupos_limpos.append(itens_obj)

    if sum(len(g) for g in grupos_limpos) <= max_itens:
        return [st for g in grupos_limpos for st in g]

    n_grupos = len(grupos_limpos)
    escolhidos_por_grupo: list[list[str]] = [[] for _ in range(n_grupos)]
    cursores = [0] * n_grupos
    total_escolhidos = 0
    while total_escolhidos < max_itens:
        avancou = False
        for gi in range(n_grupos):
            if cursores[gi] < len(grupos_limpos[gi]):
                escolhidos_por_grupo[gi].append(grupos_limpos[gi][cursores[gi]])
                cursores[gi] += 1
                total_escolhidos += 1
                avancou = True
                if total_escolhidos >= max_itens:
                    break
        if not avancou:
            break
    return [st for g in escolhidos_por_grupo for st in g]


def aplicar_fusoes(
    config: Sequence[dict[str, Any]] | None,
    fusoes: Any,
    *,
    diagnostics: list[str] | None = None,
) -> list[dict[str, Any]]:
    """
    Funde grupos de objetivos deterministicamente em memória (idempotente, sem mutar `config`),
    normalizando IDs (`'3'` -> `'03'` -> `'03+04'`), preenchendo `fusao` para `FusionBannerFlowable`,
    combinando títulos e até 6 subtópicos limpos, mesclando cortes e desduplicando páginas repetidas.
    """
    cfg_copia = copy.deepcopy(list(config or []))
    if not fusoes or not cfg_copia:
        return cfg_copia

    grupos_entrada: list[Any]
    if isinstance(fusoes, str):
        grupos_entrada = parse_fusoes_spec(fusoes)
    else:
        grupos_entrada = list(fusoes)
        if grupos_entrada and all(isinstance(x, (str, int)) for x in grupos_entrada):
            grupos_entrada = parse_fusoes_spec(grupos_entrada)

    mapa_objs: dict[str, dict[str, Any]] = {}
    ordem_ids: list[str] = []
    for idx, obj in enumerate(cfg_copia, start=1):
        oid = _normalizar_id_objetivo(obj.get("objetivo"), idx_fallback=idx)
        obj["objetivo"] = oid
        mapa_objs[oid] = obj
        ordem_ids.append(oid)

    consumidos: set[str] = set()
    substituicoes: dict[str, dict[str, Any]] = {}

    for grupo_raw in grupos_entrada:
        if not isinstance(grupo_raw, (list, tuple, set)):
            if diagnostics is not None:
                diagnostics.append(
                    f"⚠️ **Aviso em `FUSOES`:** grupo inválido `{grupo_raw!r}` ignorado."
                )
            continue

        ids_norm: list[str] = []
        for item_id in grupo_raw:
            nid = _normalizar_id_objetivo(item_id)
            if nid and nid not in ids_norm:
                ids_norm.append(nid)

        if len(ids_norm) < 2:
            continue

        id_composto_esperado = "+".join(ids_norm)
        if id_composto_esperado in mapa_objs and not any(i in mapa_objs for i in ids_norm):
            continue

        inexistentes = [i for i in ids_norm if i not in mapa_objs]
        ja_usados = [i for i in ids_norm if i in mapa_objs and i in consumidos]
        validos = [i for i in ids_norm if i in mapa_objs and i not in consumidos]

        if inexistentes and diagnostics is not None:
            diagnostics.append(
                f"⚠️ **Aviso em `FUSOES`:** Objetivo(s) `{', '.join(inexistentes)}` não encontrado(s) no `config.json`."
            )
        if ja_usados and diagnostics is not None:
            diagnostics.append(
                f"⚠️ **Aviso em `FUSOES`:** Objetivo(s) `{', '.join(ja_usados)}` já incluído(s) em outra fusão."
            )

        if len(validos) < 2:
            continue

        objs_grupo = [mapa_objs[i] for i in validos]
        novo_id = "+".join(validos)

        linhas_fusao: list[str] = []
        for oid, o in zip(validos, objs_grupo):
            if isinstance(o.get("fusao"), list) and o["fusao"]:
                for lf in o["fusao"]:
                    if lf and str(lf).strip() and str(lf).strip() not in linhas_fusao:
                        linhas_fusao.append(str(lf).strip())
            else:
                perg = (o.get("pergunta_completa") or o.get("titulo") or "").strip()
                if re.match(
                    rf"^(?:objetivo|obj\.?)\s*0*{re.escape(oid.lstrip('0') or '0')}\b",
                    perg,
                    flags=re.IGNORECASE,
                ):
                    linha = perg
                else:
                    linha = f"Objetivo {oid}: {perg}" if perg else f"Objetivo {oid}"
                if linha not in linhas_fusao:
                    linhas_fusao.append(linha)

        titulo_combinado = _combinar_titulos_fusao([o.get("titulo", "") for o in objs_grupo])
        subtopicos_combinados = _combinar_subtopicos_fusao(objs_grupo, max_itens=6)

        cortes_mesclados: list[dict[str, Any]] = []
        for o in objs_grupo:
            cortes_mesclados.extend(copy.deepcopy(o.get("cortes", [])))

        videos_grupos = [list(o.get("videos") or []) for o in objs_grupo]
        videos_mesclados: list[dict[str, Any]] = []
        vids_vistos: set[Any] = set()
        max_vlen = max((len(vg) for vg in videos_grupos), default=0)
        for vi in range(max_vlen):
            for vg in videos_grupos:
                if vi < len(vg):
                    v_item = copy.deepcopy(vg[vi])
                    vid_key = v_item.get("video_id") or id(v_item)
                    if vid_key not in vids_vistos:
                        vids_vistos.add(vid_key)
                        videos_mesclados.append(v_item)

        obj_fundido: dict[str, Any] = {
            "objetivo": novo_id,
            "titulo": titulo_combinado,
            "pergunta_completa": "",
            "fusao": linhas_fusao,
            "subtopicos": subtopicos_combinados,
            "cortes": cortes_mesclados,
        }
        if videos_mesclados:
            obj_fundido["videos"] = videos_mesclados

        obj_fundido = consolidar_cortes_contiguos([obj_fundido], diagnostics=diagnostics)[0]

        primeiro_id = validos[0]
        substituicoes[primeiro_id] = obj_fundido
        consumidos.update(validos)

    if not substituicoes:
        return cfg_copia

    resultado: list[dict[str, Any]] = []
    for oid in ordem_ids:
        if oid in substituicoes:
            resultado.append(substituicoes[oid])
        elif oid not in consumidos:
            resultado.append(mapa_objs[oid])
    return resultado


def sincronizar_videos_config_base(
    config_base: Sequence[dict[str, Any]] | None,
    config_curado: Sequence[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Sincroniza vídeos curados em memória de volta para `config_base` sem destruir objetivos separados."""
    base_out = copy.deepcopy(list(config_base or []))
    mapa_videos: dict[str, list[dict[str, Any]]] = {}
    for idx, obj_c in enumerate(config_curado or [], start=1):
        oid = _normalizar_id_objetivo(obj_c.get("objetivo"), idx_fallback=idx)
        vids = copy.deepcopy(obj_c.get("videos", []))
        mapa_videos[oid] = vids
        if "+" in oid:
            for parte in oid.split("+"):
                p_norm = _normalizar_id_objetivo(parte)
                if p_norm:
                    mapa_videos[p_norm] = copy.deepcopy(vids)
    for idx, obj_b in enumerate(base_out, start=1):
        bid = _normalizar_id_objetivo(obj_b.get("objetivo"), idx_fallback=idx)
        if bid in mapa_videos:
            obj_b["videos"] = mapa_videos[bid]
    return base_out


def validar_config(
    config: Sequence[dict[str, Any]],
    pasta_livros: str,
    *,
    catalogo_nomes_remoto: Sequence[str] | None = None,
) -> list[str]:
    erros: list[str] = []
    if not config:
        return ["Nenhum objetivo com cobertura encontrado em config.json."]

    arquivos_locais = (
        [f for f in os.listdir(pasta_livros) if f.lower().endswith(".pdf")]
        if os.path.isdir(pasta_livros)
        else []
    )
    universo_nomes = list(dict.fromkeys(list(catalogo_nomes_remoto or []) + arquivos_locais))
    mapa_clean_para_real = {_limpar_para_busca(f): f for f in universo_nomes}
    cache_totais: dict[str, int] = {}

    for obj in config:
        rotulo = f'Objetivo {obj["objetivo"]}'
        if not obj.get("cortes"):
            erros.append(f"[{rotulo}] Lista de cortes vazia.")
            continue
        paginas_vistas: dict[tuple[str, int], int] = {}
        for i, corte in enumerate(obj["cortes"]):
            if corte.get("_erro_intervalo"):
                erros.append(
                    f'[{rotulo}] {corte.get("arquivo", "?")}: intervalo de páginas invertido '
                    f'({corte["_erro_intervalo"]}). Confira o número inicial e final no roteiro.'
                )
                continue
            arquivo_resolvido = resolver_arquivo_pdf(
                corte["arquivo"],
                pasta_livros,
                arquivos_reais=arquivos_locais or universo_nomes,
            )
            corte["arquivo"] = arquivo_resolvido
            nome_real = arquivo_resolvido
            caminho = os.path.join(pasta_livros, nome_real)

            if not os.path.exists(caminho):
                sugestao_clean = get_close_matches(
                    _limpar_para_busca(corte["arquivo"]),
                    list(mapa_clean_para_real.keys()),
                    n=1,
                    cutoff=0.55,
                )
                hint = (
                    f' (💡 Sugestão mais próxima: "{mapa_clean_para_real[sugestao_clean[0]]}")'
                    if sugestao_clean
                    else ""
                )
                erros.append(f'[{rotulo}] Arquivo não encontrado no Drive: "{corte["arquivo"]}"{hint}')
                continue

            if not isinstance(corte.get("paginas"), list) or len(corte["paginas"]) == 0:
                erros.append(f'[{rotulo}] {nome_real}: campo "paginas" vazio ou inválido.')
                continue

            total = _obter_total_paginas(caminho, cache_totais)
            for pg in corte["paginas"]:
                if not isinstance(pg, int) or isinstance(pg, bool):
                    erros.append(f'[{rotulo}] {nome_real}: página "{pg}" não é um número inteiro.')
                    continue
                if pg < 1:
                    erros.append(
                        f"[{rotulo}] {nome_real}: página física {pg} inválida (≤ 0). "
                        "O offset configurado gerou um número negativo. Verifique se as páginas no roteiro já eram do leitor."
                    )
                elif pg > total:
                    erros.append(
                        f"[{rotulo}] {nome_real}: página física {pg} inválida (arquivo possui {total} páginas). "
                        "Se o livro foi fatiado em partes, verifique o offset da parte em offsets.json."
                    )
                chave = (nome_real, pg)
                if chave in paginas_vistas:
                    erros.append(
                        f'[{rotulo}] Página {pg} de "{nome_real}" duplicada nos cortes {paginas_vistas[chave]+1} e {i+1}.'
                    )
                else:
                    paginas_vistas[chave] = i
    return erros


def extrair_preview_primeira_pagina(
    caminho_pdf: str,
    pagina_fisica: int,
    readers_cache: dict[str, PdfReader] | None = None,
    max_chars: int = 100,
) -> str:
    """
    Lê a 1ª página física de um corte (reaproveitando cache de PdfReader) e extrai
    as 2 primeiras linhas não-vazias de texto (~100 caracteres) para auditoria visual de offset.
    """
    if readers_cache is None:
        readers_cache = {}
    try:
        if caminho_pdf not in readers_cache:
            readers_cache[caminho_pdf] = PdfReader(caminho_pdf)
        reader = readers_cache[caminho_pdf]
        idx = int(pagina_fisica) - 1
        if not (0 <= idx < len(reader.pages)):
            return "[página fora do intervalo do PDF]"
        bruto = reader.pages[idx].extract_text() or ""
    except Exception as exc:
        return f"[não foi possível ler texto da página: {type(exc).__name__}]"

    limpo = (
        bruto.replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\u00a0", " ")
        .replace("\u00ad", "")
    )
    limpo = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]+", " ", limpo)
    todas_linhas: list[str] = []
    for ln in limpo.split("\n"):
        compacta = " ".join(ln.split()).strip()
        if compacta and any(ch.isalnum() for ch in compacta):
            todas_linhas.append(compacta)

    if not todas_linhas:
        return "[página escaneada / sem texto selecionável]"

    substantivas = [
        ln for ln in todas_linhas if not re.fullmatch(r"[\d\s./\-–—]+", ln)
    ]
    duas_linhas = substantivas[:2] if substantivas else todas_linhas[:2]
    trecho = " ".join(duas_linhas)
    if len(trecho) > max_chars:
        corte_idx = max_chars - 4
        espaco = trecho.rfind(" ", int(corte_idx * 0.65), corte_idx + 1)
        if espaco > 0:
            corte_idx = espaco
        trecho = trecho[:corte_idx].rstrip(" ,;:-—·") + " ..."
    return f'"{trecho}"'
