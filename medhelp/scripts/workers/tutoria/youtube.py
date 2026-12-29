#!/usr/bin/env python3
"""
tutoria/youtube.py — Curadoria de videoaulas do YouTube em 2 camadas (Tier 1 Whitelist + Tier 2).
"""

from __future__ import annotations

import copy
import html
import logging
import random
import re
import time
import unicodedata
import urllib.parse
from typing import Any, Callable, Sequence

import httpx

from common.log_guard import register_mask, sanitize_exception
from tutoria.schemas import (
    CuradoriaVideo,
    GeminiApiFatalError,
    PlanejamentoVideos,
    SYSTEM_PROMPT_CURADORIA_VIDEO,
    SYSTEM_PROMPT_PLANEJAR_VIDEOS,
    TutoriaGeminiClient,
    YouTubeQuotaError,
    is_valid_youtube_id,
)

# ── YouTube: Busca em 2 Camadas (Whitelist Tier 1 + Fallback Tier 2) ──
DURACAO_MIN_SEG: int = 480        # 8 minutos (exclui cortes/shorts)
DURACAO_PREF_MAX_SEG: int = 5400  # 90 minutos (teto preferencial contra lives extensas)
MAX_CANDIDATOS_TIER1: int = 5
MAX_CANDIDATOS_TIER2: int = 3
MAX_CANDIDATOS_FALLBACK_PURO: int = 5

WHITELIST_CANAL_REGEX: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bestrategia\s*med\b"),
    re.compile(r"\bmedway\b"),
    re.compile(r"\bsanar(?:\s*flix|\s*med|\s*residencia|\s*saude)?\b"),
    re.compile(r"\bmedcel\b"),
    re.compile(r"\bjaleko\b"),
    re.compile(r"\bmedcof\b"),
    re.compile(r"\beu\s*medico\s*residente\b|\beumedicoresidente\b"),
    re.compile(r"\bafya\b"),
    re.compile(r"\bmedcurso\b"),
    re.compile(r"\bmedgrupo\b"),
    re.compile(r"\baristo\b"),
    re.compile(r"\brevisamed\b"),
    re.compile(r"\b(?:fm)?usp\b|\bunivesp\b|\buniversidade\s+de\s+sao\s+paulo\b|\bhcfmusp\b"),
    re.compile(r"\bunifesp\b|\bepm\b|\bescola\s+paulista\s+de\s+medicina\b"),
    re.compile(r"\bufmg\b"),
    re.compile(r"\bufrj\b|\bhucff\b"),
    re.compile(
        r"\b(?:hospital\s+israelita\s+)?albert\s+einstein\b"
        r"|\b(?:ensino|faculdade|saude|instituto)\s+einstein\b"
        r"|\beinstein\s+(?:ensino|saude|medicina)\b"
    ),
    re.compile(r"\bsirio[\s-]*libanes\b"),
)

QUERY_REFORCO_CANAIS: str = (
    '("Estratégia MED"|"Medway"|"SanarFlix"|"Medcel"|"Jaleko"|"MedCof"|"Afya")'
)

TERMOS_PROIBIDOS_YT: tuple[str, ...] = (
    "música",
    "musica",
    "clipe",
    "official video",
    "video oficial",
    "karaoke",
    "paródia",
    "parodia",
    "rick astley",
)

ENGLISH_TERMS: tuple[str, ...] = (
    "pathology",
    "pathophysiology",
    "surgery",
    "lecture",
    "overview",
    "treatment of",
    "management of",
    "diagnosis of",
    "journal",
    "usmle",
    "role in",
    "review of",
    "case report",
    "clinical trial",
    "definition",
    "understanding",
    "mechanism of",
    "syndrome",
    "explained",
    "clinical features",
    "symptoms and",
    "causes of",
    "pharmacology",
    "anatomy of",
    "physiology of",
    "disease",
    "disorder",
    "guidelines",
)

PT_INDICATORS: tuple[str, ...] = (
    "aula",
    "medicina",
    "resumo",
    "fisiopatologia",
    "tratamento",
    "diagnostico",
    "diagnóstico",
    "doença",
    "doenca",
    "síndrome",
    "sindrome",
    "sanar",
    "jaleko",
    "estrategia",
    "estratégia",
    "medway",
    "afya",
    "medcel",
    "clínica",
    "clinica",
    "farmacologia",
    "anatomia",
    "fisiologia",
    "patologia",
    "revisão",
    "revisao",
)


def _normalizar_texto_yt(texto: Any) -> str:
    nfd = unicodedata.normalize("NFD", str(texto or ""))
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn").lower().strip()


def eh_canal_whitelist(nome_canal: Any) -> bool:
    norm = _normalizar_texto_yt(nome_canal)
    if not norm:
        return False
    return any(rx.search(norm) for rx in WHITELIST_CANAL_REGEX)


def eh_titulo_em_ingles(titulo: Any) -> bool:
    t_lower = str(titulo or "").lower()
    if any(pt in t_lower for pt in PT_INDICATORS):
        return False
    return any(eng in t_lower for eng in ENGLISH_TERMS)


def _selecionar_pool_curadoria(
    tier1: Sequence[dict[str, Any]],
    tier2: Sequence[dict[str, Any]],
) -> list[dict[str, Any]]:
    def _ordenar_por_teto(lista: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        dentro = [v for v in lista if not v.get("acima_teto_pref")]
        acima = [v for v in lista if v.get("acima_teto_pref")]
        return dentro + acima

    t1_ord = _ordenar_por_teto(tier1)
    t2_ord = _ordenar_por_teto(tier2)
    if t1_ord:
        return t1_ord[:MAX_CANDIDATOS_TIER1] + t2_ord[:MAX_CANDIDATOS_TIER2]
    return t2_ord[:MAX_CANDIDATOS_FALLBACK_PURO]


def _youtube_get_with_retry(
    http_client: httpx.Client,
    url: str,
    *,
    op_label: str,
    max_retries: int = 3,
    base_delay: float = 1.0,
    sleep_fn: Callable[[float], None] = time.sleep,
    logger: logging.Logger | None = None,
) -> httpx.Response:
    log = logger or logging.getLogger("medhelp.worker")
    last_exc: BaseException | None = None

    for attempt in range(max(1, max_retries)):
        try:
            resp = http_client.get(url)
            if resp.status_code in (400, 403):
                raise YouTubeQuotaError(f"YouTube API recusou requisicao em {op_label} (HTTP {resp.status_code}).")
            if resp.status_code in (429, 500, 502, 503, 504) and attempt + 1 < max_retries:
                log.warning(
                    "[YOUTUBE RETRY] %s retornou HTTP %d (tentativa %d/%d).",
                    op_label,
                    resp.status_code,
                    attempt + 1,
                    max_retries,
                )
                ceiling = min(20.0, base_delay * (2**attempt))
                sleep_fn(random.uniform(ceiling * 0.25, ceiling) if base_delay > 0 else 0.0)
                continue
            return resp
        except YouTubeQuotaError:
            raise
        except httpx.HTTPError as exc:
            last_exc = exc
            if attempt + 1 >= max_retries:
                break
            log.warning(
                "[YOUTUBE RETRY] Falha de transporte em %s (tentativa %d/%d): %s",
                op_label,
                attempt + 1,
                max_retries,
                sanitize_exception(exc),
            )
            ceiling = min(20.0, base_delay * (2**attempt))
            sleep_fn(random.uniform(ceiling * 0.25, ceiling) if base_delay > 0 else 0.0)

    assert last_exc is not None
    raise last_exc


def _executar_busca_youtube(
    http_client: httpx.Client,
    query_str: str,
    max_results: int,
    api_key: str,
    ids_usados: set[str],
    ids_vistos: set[str],
    *,
    sleep_fn: Callable[[float], None] = time.sleep,
    logger: logging.Logger | None = None,
) -> list[dict[str, Any]]:
    register_mask(api_key)
    query = urllib.parse.quote(query_str)
    url = (
        f"https://www.googleapis.com/youtube/v3/search"
        f"?part=snippet&q={query}&type=video&maxResults={max_results}"
        f"&key={api_key}&relevanceLanguage=pt&regionCode=BR"
    )
    r = _youtube_get_with_retry(
        http_client,
        url,
        op_label="youtube.search",
        sleep_fn=sleep_fn,
        logger=logger,
    )
    if r.status_code != 200:
        return []

    data = r.json()
    resultados_brutos: list[dict[str, Any]] = []
    for item in data.get("items", []):
        vid_id = item.get("id", {}).get("videoId")
        if not vid_id or vid_id in ids_usados or vid_id in ids_vistos:
            continue
        ids_vistos.add(vid_id)
        snippet = item.get("snippet", {})
        title = html.unescape(snippet.get("title", ""))
        t_lower = title.lower()
        if any(p in t_lower for p in TERMOS_PROIBIDOS_YT) or eh_titulo_em_ingles(title):
            continue
        resultados_brutos.append(
            {
                "id": vid_id,
                "title": title,
                "channel": html.unescape(snippet.get("channelTitle", "")),
                "description": html.unescape(snippet.get("description", ""))[:600],
            }
        )

    if not resultados_brutos:
        return []

    ids_str = ",".join(v["id"] for v in resultados_brutos)
    url_details = (
        f"https://www.googleapis.com/youtube/v3/videos"
        f"?part=contentDetails&id={ids_str}&key={api_key}"
    )
    r_det = _youtube_get_with_retry(
        http_client,
        url_details,
        op_label="youtube.videos",
        sleep_fn=sleep_fn,
        logger=logger,
    )

    durations: dict[str, int] = {}
    if r_det.status_code == 200:
        for item in r_det.json().get("items", []):
            dur = item.get("contentDetails", {}).get("duration", "")
            match = re.match(r"P(?:(\d+)D)?T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", dur)
            if match:
                d, h, m, s = (int(x) if x else 0 for x in match.groups())
                durations[item["id"]] = d * 86400 + h * 3600 + m * 60 + s

    resultados_finais: list[dict[str, Any]] = []
    for v in resultados_brutos:
        segundos = durations.get(v["id"], 0)
        if segundos < DURACAO_MIN_SEG:
            continue
        v["duration_mins"] = segundos // 60
        v["duration_secs"] = segundos
        v["tier"] = 1 if eh_canal_whitelist(v["channel"]) else 2
        v["acima_teto_pref"] = segundos > DURACAO_PREF_MAX_SEG
        resultados_finais.append(v)

    return resultados_finais


def buscar_youtube(
    termo: str,
    api_key: str,
    ids_usados: set[str] | None = None,
    *,
    http_client: httpx.Client | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    logger: logging.Logger | None = None,
) -> list[dict[str, Any]]:
    log = logger or logging.getLogger("medhelp.worker")
    used = ids_usados if ids_usados is not None else set()

    def _run(client: httpx.Client) -> list[dict[str, Any]]:
        ids_vistos: set[str] = set()
        lote1 = _executar_busca_youtube(
            client,
            f"{termo} medicina aula",
            25,
            api_key,
            used,
            ids_vistos,
            sleep_fn=sleep_fn,
            logger=log,
        )
        tier1 = [v for v in lote1 if v["tier"] == 1]
        tier2 = [v for v in lote1 if v["tier"] == 2]

        if not tier1:
            lote2 = _executar_busca_youtube(
                client,
                f"{termo} {QUERY_REFORCO_CANAIS}",
                10,
                api_key,
                used,
                ids_vistos,
                sleep_fn=sleep_fn,
                logger=log,
            )
            for v in lote2:
                if v["tier"] == 1:
                    tier1.append(v)
                else:
                    tier2.append(v)

        return _selecionar_pool_curadoria(tier1, tier2)

    try:
        if http_client is not None:
            return _run(http_client)
        with httpx.Client(timeout=httpx.Timeout(15.0)) as client:
            return _run(client)
    except YouTubeQuotaError:
        raise
    except Exception as exc:
        log.warning("[YOUTUBE] Falha nao-fatal na busca de candidatos: %s", sanitize_exception(exc))
        return []


def planejar_videos(
    gemini_client: TutoriaGeminiClient,
    objetivo_contexto: str,
) -> PlanejamentoVideos | None:
    try:
        return gemini_client.generate_structured(
            f"OBJETIVO:\n{objetivo_contexto}",
            system_instruction=SYSTEM_PROMPT_PLANEJAR_VIDEOS,
            response_schema=PlanejamentoVideos,
            op_label="planejar_videos",
        )
    except GeminiApiFatalError:
        raise
    except Exception:
        return None


def avaliar_com_llm(
    gemini_client: TutoriaGeminiClient,
    termo: str,
    resultados: Sequence[dict[str, Any]],
) -> CuradoriaVideo | None:
    if not resultados:
        return None
    resultados_txt = ""
    for i, vid in enumerate(resultados):
        tier_label = (
            "TIER 1 - CANAL PRIORITÁRIO"
            if vid.get("tier") == 1
            else "TIER 2 - CANAL FALLBACK"
        )
        dur = f"{vid.get('duration_mins', '?')} min"
        if vid.get("acima_teto_pref"):
            dur += " (acima do teto preferencial de 90 min — live/aula longa)"
        resultados_txt += (
            f"\nOpção {i+1} [{tier_label}]:\n"
            f'- ID: {vid["id"]}\n'
            f'- Título: {vid["title"]}\n'
            f'- Canal: {vid["channel"]}\n'
            f"- Duração: {dur}\n"
            f'- Descrição: {vid["description"]}\n'
        )
    prompt = f"Tema/Termo: {termo}\n\nOpções:\n{resultados_txt}"
    try:
        return gemini_client.generate_structured(
            prompt,
            system_instruction=SYSTEM_PROMPT_CURADORIA_VIDEO,
            response_schema=CuradoriaVideo,
            op_label="curadoria_video",
        )
    except GeminiApiFatalError:
        raise
    except Exception:
        return None


def adicionar_videos(
    config: list[dict[str, Any]],
    *,
    gemini_client: TutoriaGeminiClient,
    youtube_api_key: str | None,
    http_client: httpx.Client | None = None,
    diagnostics: list[str] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    logger: logging.Logger | None = None,
) -> tuple[list[dict[str, Any]], int, int]:
    """
    Executa curadoria YouTube em 2 camadas para cada objetivo de `config`,
    retornando `(config_curado, count_tier1, count_tier2)`.
    """
    log = logger or logging.getLogger("medhelp.worker")
    yt_key = (youtube_api_key or "").strip()
    if not yt_key:
        log.info("[YOUTUBE] YOUTUBE_API_KEY ausente -> curadoria de videoaulas ignorada.")
        if diagnostics is not None:
            diagnostics.append("ℹ️ `YOUTUBE_API_KEY` não configurada — curadoria de videoaulas omitida.")
        return config, 0, 0

    register_mask(yt_key)
    cfg_out = copy.deepcopy(config)
    ids_usados: set[str] = set()
    tier1_total = 0
    tier2_total = 0

    def _curar_com_client(client: httpx.Client) -> None:
        nonlocal tier1_total, tier2_total
        for obj in cfg_out:
            obj["videos"] = []
            contexto_obj = str(obj.get("titulo") or "")
            perg = str(obj.get("pergunta_completa") or "")
            if perg and perg != contexto_obj:
                contexto_obj = f"{contexto_obj} — {perg}"
            elif obj.get("fusao"):
                fusao_ctx = " | ".join(str(x) for x in obj["fusao"] if x)
                if fusao_ctx:
                    contexto_obj = f"{contexto_obj} — {fusao_ctx}"

            plan = planejar_videos(gemini_client, contexto_obj)
            if not (plan and plan.termos_busca):
                continue

            for termo in plan.termos_busca[:2]:
                try:
                    resultados = buscar_youtube(
                        termo,
                        yt_key,
                        ids_usados,
                        http_client=client,
                        sleep_fn=sleep_fn,
                        logger=log,
                    )
                except YouTubeQuotaError as qe:
                    log.warning("[YOUTUBE] Curadoria interrompida por limite de cota/chave: %s", sanitize_exception(qe))
                    if diagnostics is not None:
                        diagnostics.append(
                            "⚠️ **YouTube API:** cota diária esgotada ou chave recusada — curadoria interrompida parcialmente."
                        )
                    return

                valid_map = {vid["id"]: vid for vid in resultados}
                curadoria = avaliar_com_llm(gemini_client, termo, resultados)
                if (
                    curadoria
                    and curadoria.video_escolhido_id in valid_map
                    and is_valid_youtube_id(curadoria.video_escolhido_id)
                ):
                    vid_escolhido = valid_map[curadoria.video_escolhido_id]
                    final_title = curadoria.titulo_formatado or vid_escolhido["title"]
                    canal_nome = (vid_escolhido.get("channel") or "").strip()
                    dur_raw = vid_escolhido.get("duration_mins")
                    duracao_min = (
                        int(dur_raw)
                        if isinstance(dur_raw, (int, float))
                        and not isinstance(dur_raw, bool)
                        and int(dur_raw) > 0
                        else None
                    )
                    ids_usados.add(curadoria.video_escolhido_id)
                    video_entry: dict[str, Any] = {
                        "termo_busca": termo,
                        "video_id": curadoria.video_escolhido_id,
                        "titulo_formatado": final_title,
                    }
                    if canal_nome:
                        video_entry["canal"] = canal_nome
                    if duracao_min is not None:
                        video_entry["duracao_min"] = duracao_min
                    obj["videos"].append(video_entry)
                    if vid_escolhido.get("tier") == 1:
                        tier1_total += 1
                    else:
                        tier2_total += 1

    if http_client is not None:
        _curar_com_client(http_client)
    else:
        with httpx.Client(timeout=httpx.Timeout(15.0)) as owned_client:
            _curar_com_client(owned_client)

    return cfg_out, tier1_total, tier2_total
