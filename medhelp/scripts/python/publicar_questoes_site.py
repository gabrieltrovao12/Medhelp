#!/usr/bin/env python3
"""
publicar_questoes_site.py — Compilador & Publicador de Questões / Simulados Medhelp
====================================================================================
Converte arquivos Markdown (.md) de questões objetivas no contrato inline OCANES
(gerados no Google AI Studio) organizados em grupos (ex: Modular, TFC, LHM) nos
arquivos estáticos `questoes-data.json` e `questoes-data.js` consumidos pelo leitor
nativo do Portal Medhelp (`questoes.html`).
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

from _site_publish_utils import (
    HTML_COMMENT_RE,
    SEPARATOR_RE,
    TAG_ONLY_RE,
    atomic_write_text,
    build_default_group_meta,
    clean_section_title,
    compute_content_version,
    expand_source_paths,
    parse_group_cli_spec,
    resolve_site_data_dir,
    slugify,
    stamp_html_asset_version,
)


# ==============================================================================
# CONFIGURAÇÕES E EXPRESSÕES REGULARES
# ==============================================================================

OUTER_FENCE_START_RE = re.compile(r"^\s*```(?:markdown|md|text)?\s*\n", re.IGNORECASE)
OUTER_FENCE_END_RE = re.compile(r"\n\s*```\s*$")

HEADING_RE = re.compile(r"^(#{1,4})\s+(.+?)\s*$")
QUESTION_HEADING_RE = re.compile(
    r"^Quest[aã]o\s+(Discursiva\s+)?0*(\d+)\b",
    re.IGNORECASE,
)
GABARITO_SECTION_RE = re.compile(r"^Gabarito\b", re.IGNORECASE)
GENERIC_DOC_TITLE_RE = re.compile(
    r"^(?:Caderno\s+de\s+Quest[oõ]es|Quest[oõ]es|Simulado|Avalia[cç][aã]o)\b",
    re.IGNORECASE,
)

OPTION_LINE_RE = re.compile(
    r"^\s*\*{0,2}([A-E])\*{0,2}[\)\.\-:]\*{0,2}\s+(.+?)\s*$"
)
INLINE_GABARITO_RE = re.compile(
    r"^\s*(?:[-*•]\s*)?\*{0,2}(?:Gabarito|Resposta)\*{0,2}\s*:\*{0,2}\s*\*{0,2}(?:Alternativa\s+)?\*{0,2}([A-E])\b",
    re.IGNORECASE,
)
INLINE_JUSTIFICATIVA_RE = re.compile(
    r"^\s*(?:[-*•]\s*)?\*{0,2}(?:Justificativa|S[ií]ntese(?:\s+cl[ií]nica|\s+da\s+justificativa)?|Coment[aá]rio)\*{0,2}\s*:\*{0,2}\s*(.+?)\s*$",
    re.IGNORECASE,
)

POSITIONAL_OPTION_RE = re.compile(
    r"\b(?:"
    r"todas\s+as\s+(?:anteriores|alternativas|op[cç][oõ]es)|"
    r"nenhuma\s+das\s+(?:anteriores|alternativas|op[cç][oõ]es)|"
    r"apenas\s+as\s+alternativas\s+[a-e]|"
    r"alternativas\s+[a-e]\s+e\s+[a-e]"
    r")\b",
    re.IGNORECASE,
)

DEFAULT_GROUP_META = build_default_group_meta("questoes")


# ==============================================================================
# UTILITÁRIOS ESPECÍFICOS DE QUESTÕES
# ==============================================================================

def clean_topic_name(filename: str) -> str:
    """Extrai um rótulo limpo de assunto a partir do nome do arquivo .md."""
    stem = Path(filename).stem.replace("_", " ")
    stem = re.sub(
        r"\s*[-–—]\s*(?:Quest[oõ]es|Simulado)\s*$",
        "",
        stem,
        flags=re.IGNORECASE,
    )
    stem = re.sub(
        r"^(?:Quest[oõ]es|Simulado)\s*[-–—]\s*",
        "",
        stem,
        flags=re.IGNORECASE,
    )
    stem = re.sub(r"\s+", " ", stem).strip(" -–—")
    return stem or "Geral"


def make_question_id(group_id: str, enunciado: str) -> str:
    """Gera ID determinístico SHA-1 baseado no grupo e no enunciado normalizado."""
    norm = re.sub(r"\s+", " ", enunciado.strip().lower())
    digest = hashlib.sha1(f"{group_id}|{norm}".encode("utf-8")).hexdigest()
    return f"{group_id[:6]}_q_{digest[:10]}"


def strip_frontmatter_and_fences(raw_text: str) -> str:
    """Remove YAML frontmatter, cercas externas ```markdown e comentários HTML."""
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n").strip()
    text = OUTER_FENCE_START_RE.sub("", text)
    text = OUTER_FENCE_END_RE.sub("", text)

    if text.startswith("---\n"):
        lines = text.splitlines()
        for idx in range(1, min(len(lines), 40)):
            if lines[idx].strip() == "---":
                inner = [ln.strip() for ln in lines[1:idx] if ln.strip()]
                if inner and all(":" in ln and not ln.startswith("#") for ln in inner):
                    text = "\n".join(lines[idx + 1 :])
                break

    return HTML_COMMENT_RE.sub("", text)


BLOCK_PREFIX_RE = re.compile(r"^Bloco\s+\d+\s*[-–—:.]\s*", re.IGNORECASE)


def short_block_title(title: str) -> str:
    """Remove o prefixo 'Bloco N —' para exibir apenas o assunto curto nos filtros do site."""
    return BLOCK_PREFIX_RE.sub("", title).strip() or title


def has_positional_option(options: list[dict[str, str]]) -> bool:
    """Detecta se alguma alternativa depende de posição fixa ('Todas as anteriores', etc.)."""
    return any(POSITIONAL_OPTION_RE.search(opt["texto"]) for opt in options)


# ==============================================================================
# PARSER FALLBACK DE SEÇÃO # GABARITO (COMPATIBILIDADE DEFENSIVA)
# ==============================================================================

def parse_legacy_gabarito_section(lines: list[str]) -> dict[int, dict[str, str]]:
    """Extrai gabaritos separados no final do arquivo apenas como fallback defensivo."""
    fallback: dict[int, dict[str, str]] = {}

    table_row_re = re.compile(
        r"^\|\s*(?:Q(?:uest[aã]o)?\s*)?0*(\d+)\s*\|\s*([A-E])\s*\|\s*(.+?)\s*\|?\s*$",
        re.IGNORECASE,
    )
    for ln in lines:
        m_row = table_row_re.match(ln.strip())
        if m_row:
            q_num = int(m_row.group(1))
            fallback[q_num] = {
                "correta": m_row.group(2).upper(),
                "justificativa": m_row.group(3).strip(),
            }

    current_q: int | None = None
    ans_letter: str | None = None
    synth_lines: list[str] = []
    bullet_lines: list[str] = []

    def flush_sub() -> None:
        nonlocal current_q, ans_letter, synth_lines, bullet_lines
        if current_q is not None and ans_letter and current_q not in fallback:
            just = " ".join(synth_lines).strip() or " ".join(bullet_lines).strip()
            if just:
                fallback[current_q] = {"correta": ans_letter, "justificativa": just}
        current_q = None
        ans_letter = None
        synth_lines = []
        bullet_lines = []

    for ln in lines:
        stripped = ln.strip()
        m_h = HEADING_RE.match(stripped)
        if m_h:
            m_q = QUESTION_HEADING_RE.match(clean_section_title(m_h.group(2)))
            flush_sub()
            if m_q and not m_q.group(1):
                current_q = int(m_q.group(2))
            continue

        if current_q is None or not stripped:
            continue

        m_ans = INLINE_GABARITO_RE.match(stripped)
        if m_ans:
            ans_letter = m_ans.group(1).upper()
            continue

        m_just = INLINE_JUSTIFICATIVA_RE.match(stripped)
        if m_just:
            synth_lines.append(m_just.group(1).strip())
            continue

        if stripped.startswith(("-", "*")):
            bullet_lines.append(re.sub(r"^[-*]\s*", "", stripped))

    flush_sub()
    return fallback


# ==============================================================================
# PARSER PRINCIPAL DE QUESTÕES (.MD CONTRATO INLINE)
# ==============================================================================

def parse_single_question_block(
    q_num: int,
    q_lines: list[str],
    tema_label: str,
    base_topic: str,
    group_id: str,
    source_name: str,
    legacy_gabarito: dict[int, dict[str, str]],
) -> tuple[dict[str, Any] | None, list[str]]:
    """Analisa o corpo de uma única questão objetiva e valida sua integridade."""
    warnings: list[str] = []

    stem_lines: list[str] = []
    options_map: dict[str, list[str]] = {}
    option_order: list[str] = []
    current_opt: str | None = None
    in_justificativa = False
    correta: str | None = None
    justificativa_parts: list[str] = []

    for raw_line in q_lines:
        stripped = raw_line.strip()

        if not stripped:
            if current_opt is None and not in_justificativa and stem_lines and stem_lines[-1] != "":
                stem_lines.append("")
            continue

        if SEPARATOR_RE.match(stripped) or TAG_ONLY_RE.fullmatch(stripped):
            continue

        m_gab = INLINE_GABARITO_RE.match(stripped)
        if m_gab:
            correta = m_gab.group(1).upper()
            current_opt = None
            in_justificativa = False
            continue

        m_just = INLINE_JUSTIFICATIVA_RE.match(stripped)
        if m_just:
            justificativa_parts.append(m_just.group(1).strip())
            current_opt = None
            in_justificativa = True
            continue

        if in_justificativa:
            justificativa_parts.append(stripped)
            continue

        m_opt = OPTION_LINE_RE.match(stripped)
        if m_opt:
            letter = m_opt.group(1).upper()
            opt_text = m_opt.group(2).strip()
            if letter == "A" or ("A" in options_map and letter in "BCDE"):
                current_opt = letter
                if letter not in options_map:
                    option_order.append(letter)
                    options_map[letter] = [opt_text]
                else:
                    warnings.append(
                        f"[{source_name}:Q{q_num:02d}] Alternativa '{letter}' duplicada sobrescrita."
                    )
                    options_map[letter] = [opt_text]
                continue

        if current_opt is not None:
            options_map[current_opt].append(stripped)
        else:
            stem_lines.append(stripped)

    while stem_lines and stem_lines[0] == "":
        stem_lines.pop(0)
    while stem_lines and stem_lines[-1] == "":
        stem_lines.pop()

    enunciado = "\n".join(stem_lines).strip()
    justificativa = " ".join(justificativa_parts).strip()

    if (not correta or not justificativa) and q_num in legacy_gabarito:
        leg = legacy_gabarito[q_num]
        if not correta:
            correta = leg.get("correta")
        if not justificativa:
            justificativa = leg.get("justificativa", "")

    if not enunciado:
        warnings.append(f"[{source_name}:Q{q_num:02d}] Questão ignorada: enunciado vazio.")
        return None, warnings

    if option_order not in (["A", "B", "C", "D"], ["A", "B", "C", "D", "E"]):
        warnings.append(
            f"[{source_name}:Q{q_num:02d}] Questão ignorada: alternativas encontradas {option_order!r} "
            "(esperado ['A', 'B', 'C', 'D'])."
        )
        return None, warnings

    if not correta or correta not in options_map:
        warnings.append(
            f"[{source_name}:Q{q_num:02d}] Questão ignorada: gabarito ausente ou inválido ({correta!r})."
        )
        return None, warnings

    if not justificativa:
        warnings.append(f"[{source_name}:Q{q_num:02d}] Questão ignorada: justificativa ausente.")
        return None, warnings

    alternativas = [
        {"letra": letter, "texto": " ".join(options_map[letter]).strip()}
        for letter in option_order
    ]

    return (
        {
            "id": make_question_id(group_id, enunciado),
            "numero": q_num,
            "tema": tema_label,
            "fonte": base_topic,
            "enunciado": enunciado,
            "alternativas": alternativas,
            "correta": correta,
            "justificativa": justificativa,
            "fixar_ordem_alternativas": has_positional_option(alternativas),
        },
        warnings,
    )


def parse_questoes_markdown(
    raw_text: str,
    source_name: str,
    group_id: str,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Faz parsing completo de um arquivo .md de questões objetivas no contrato inline."""
    warnings: list[str] = []
    questoes: list[dict[str, Any]] = []

    text = strip_frontmatter_and_fences(raw_text)
    all_lines = text.split("\n")

    body_lines: list[str] = []
    gabarito_lines: list[str] = []
    in_gabarito_sec = False

    for ln in all_lines:
        m_h = HEADING_RE.match(ln.strip())
        if m_h and GABARITO_SECTION_RE.match(clean_section_title(m_h.group(2))):
            in_gabarito_sec = True
            continue
        if in_gabarito_sec:
            gabarito_lines.append(ln)
        else:
            body_lines.append(ln)

    legacy_gabarito = parse_legacy_gabarito_section(gabarito_lines) if gabarito_lines else {}
    base_topic = clean_topic_name(source_name)
    current_section: str | None = None

    raw_blocks: list[tuple[int, str, list[str], bool]] = []
    active_q_num: int | None = None
    active_q_tema: str = base_topic
    active_q_discursiva: bool = False
    active_q_lines: list[str] = []

    def flush_active() -> None:
        nonlocal active_q_num, active_q_lines, active_q_discursiva
        if active_q_num is not None:
            raw_blocks.append(
                (active_q_num, active_q_tema, active_q_lines, active_q_discursiva)
            )
        active_q_num = None
        active_q_lines = []
        active_q_discursiva = False

    for ln in body_lines:
        stripped = ln.strip()
        m_h = HEADING_RE.match(stripped)
        if m_h:
            h_level = len(m_h.group(1))
            h_title = clean_section_title(m_h.group(2))
            m_q = QUESTION_HEADING_RE.match(h_title)

            if m_q:
                flush_active()
                active_q_discursiva = bool(m_q.group(1)) or ("discursiva" in h_title.lower())
                active_q_num = int(m_q.group(2))
                active_q_tema = current_section if current_section else base_topic
                continue

            if (
                h_level == 1
                and active_q_num is None
                and current_section is None
                and GENERIC_DOC_TITLE_RE.match(h_title)
            ):
                continue

            flush_active()
            current_section = short_block_title(h_title)
            continue

        if active_q_num is not None:
            active_q_lines.append(ln)

    flush_active()

    for q_num, q_tema, q_lines, is_disc in raw_blocks:
        if is_disc:
            warnings.append(
                f"[{source_name}:Q{q_num:02d}] Questão discursiva ignorada (escopo do portal é 100% objetivo)."
            )
            continue

        q_obj, q_warns = parse_single_question_block(
            q_num=q_num,
            q_lines=q_lines,
            tema_label=q_tema,
            base_topic=base_topic,
            group_id=group_id,
            source_name=source_name,
            legacy_gabarito=legacy_gabarito,
        )
        warnings.extend(q_warns)
        if q_obj is not None:
            questoes.append(q_obj)

    return questoes, warnings


# ==============================================================================
# COMPILAÇÃO E ESCRITA DE BUNDLE
# ==============================================================================

def compile_questoes_bundle(
    modulo: str,
    group_specs: list[dict[str, Any]],
    subtitulo: str = "",
) -> tuple[dict[str, Any], list[str]]:
    """Compila lista de especificações de grupos no payload final do leitor de questões."""
    all_warnings: list[str] = []
    grupos_out: list[dict[str, Any]] = []
    total_questoes = 0

    for spec in group_specs:
        nome = spec["nome"].strip()
        gid = spec.get("id") or slugify(nome)
        meta_default = DEFAULT_GROUP_META.get(
            gid,
            {
                "icone": "clipboard-check",
                "descricao": f"Simulado pré-prova de {nome}.",
                "tag": nome,
            },
        )
        descricao = (spec.get("descricao") or "").strip() or meta_default["descricao"]
        icone = (spec.get("icone") or "").strip() or meta_default["icone"]
        tag = (spec.get("tag") or "").strip() or meta_default["tag"]

        paths = expand_source_paths(spec["arquivos"])
        if not paths:
            all_warnings.append(f"[Grupo {nome}] Nenhum arquivo .md encontrado.")
            continue

        group_questions: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        temas_ordenados: list[str] = []

        for md_path in paths:
            try:
                content = md_path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                content = md_path.read_text(encoding="latin-1")
                all_warnings.append(f"[{md_path.name}] Lido em fallback latin-1.")

            parsed_qs, file_warnings = parse_questoes_markdown(
                content, md_path.name, gid
            )
            all_warnings.extend(file_warnings)

            for q in parsed_qs:
                if q["id"] in seen_ids:
                    all_warnings.append(
                        f"[{md_path.name}:Q{q['numero']:02d}] Questão duplicada ignorada."
                    )
                    continue
                seen_ids.add(q["id"])
                q["ordem"] = len(group_questions) + 1
                group_questions.append(q)
                if q["tema"] not in temas_ordenados:
                    temas_ordenados.append(q["tema"])

        if not group_questions:
            all_warnings.append(f"[Grupo {nome}] 0 questões válidas extraídas — grupo omitido.")
            continue

        total_questoes += len(group_questions)
        grupos_out.append(
            {
                "id": gid,
                "nome": nome,
                "tag": tag,
                "icone": icone,
                "descricao": descricao,
                "total_questoes": len(group_questions),
                "temas": temas_ordenados,
                "questoes": group_questions,
            }
        )

    if not grupos_out or total_questoes == 0:
        detail = (" Detalhes: " + " | ".join(all_warnings[:5])) if all_warnings else ""
        raise RuntimeError(
            "Nenhuma questão objetiva válida foi gerada. Verifique o formato inline "
            "('## Questão XX', alternativas A–D, '**Gabarito:**' e '**Justificativa:**')."
            + detail
        )

    now_iso = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3))).isoformat(timespec="seconds")

    bundle: dict[str, Any] = {
        "versao_schema": 1,
        "modulo": modulo,
        "subtitulo": subtitulo
        or "Responda uma questão por vez com feedback imediato e justificativa direta.",
        "atualizado_em": now_iso,
        "total_grupos": len(grupos_out),
        "total_questoes": total_questoes,
        "grupos": grupos_out,
    }
    return bundle, all_warnings


def write_bundle_outputs(bundle: dict[str, Any], out_dir: Path) -> tuple[Path, Path]:
    """Grava assets/data/questoes-data.json/.js de forma atômica (0644) e carimba ?v= nos HTMLs."""
    data_dir = resolve_site_data_dir(out_dir)
    json_path = data_dir / "questoes-data.json"
    js_path = data_dir / "questoes-data.js"

    json_str = json.dumps(bundle, ensure_ascii=False, indent=2) + "\n"
    js_str = (
        "// Gerado automaticamente por scripts/python/publicar_questoes_site.py\n"
        "// Não edite manualmente.\n"
        f"window.MEDHELP_QUESTOES_DATA = {json_str.rstrip()};\n"
    )

    atomic_write_text(json_path, json_str)
    atomic_write_text(js_path, js_str)

    version = compute_content_version(json_str)
    stamp_html_asset_version(out_dir / "questoes.html", "questoes-data.js", version)
    stamp_html_asset_version(out_dir / "index.html", "questoes-data.js", version)
    return json_path, js_path


def format_letter_distribution(questions: list[dict[str, Any]]) -> str:
    """Formata a distribuição percentual das letras de gabarito originais no .md."""
    if not questions:
        return "sem dados"
    counts: dict[str, int] = {}
    for q in questions:
        letter = q["correta"]
        counts[letter] = counts.get(letter, 0) + 1
    total = len(questions)
    parts = [
        f"{ltr}={counts.get(ltr, 0)} ({round((counts.get(ltr, 0) / total) * 100)}%)"
        for ltr in sorted(set(["A", "B", "C", "D"]) | set(counts.keys()))
        if counts.get(ltr, 0) > 0 or ltr in ("A", "B", "C", "D")
    ]
    return " | ".join(parts)


# ==============================================================================
# INTERFACE DE LINHA DE COMANDO (CLI)
# ==============================================================================

def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Compila arquivos .md de questões objetivas Medhelp para o leitor estático do portal."
    )
    parser.add_argument(
        "--config",
        type=str,
        help="Caminho para manifesto JSON com 'modulo', 'subtitulo' e lista de 'grupos'.",
    )
    parser.add_argument(
        "--modulo",
        type=str,
        default="Módulo Atual",
        help="Nome do módulo exibido nos metadados (ex: 'Módulo de Dor').",
    )
    parser.add_argument(
        "--subtitulo",
        type=str,
        default="",
        help="Subtítulo descritivo opcional.",
    )
    parser.add_argument(
        "--grupo",
        action="append",
        default=[],
        help=(
            "Define um grupo de questões. Pode ser repetido. "
            "Formato: 'Nome|Descrição|arq1.md,arq2.md' ou 'Nome=arq1.md,arq2.md'."
        ),
    )
    parser.add_argument(
        "--out-dir",
        type=str,
        default="/home/vvgfilhos",
        help="Diretório de saída onde questoes-data.json e questoes-data.js serão gravados.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        if args.config:
            cfg_path = Path(args.config).expanduser()
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            modulo = cfg.get("modulo") or args.modulo
            subtitulo = cfg.get("subtitulo") or args.subtitulo
            group_specs = cfg.get("grupos") or []
            out_dir = Path(cfg.get("out_dir") or args.out_dir).expanduser()
        else:
            if not args.grupo:
                parser.error("Informe ao menos um --grupo ou use --config manifesto.json.")
            modulo = args.modulo
            subtitulo = args.subtitulo
            group_specs = [parse_group_cli_spec(g) for g in args.grupo]
            out_dir = Path(args.out_dir).expanduser()

        bundle, warnings = compile_questoes_bundle(modulo, group_specs, subtitulo)
        json_path, js_path = write_bundle_outputs(bundle, out_dir)

        print(f"✅ Simulados compilados com sucesso — {bundle['modulo']}")
        print(f"   • Total: {bundle['total_questoes']} questões em {bundle['total_grupos']} grupo(s)")
        for g in bundle["grupos"]:
            dist = format_letter_distribution(g["questoes"])
            print(
                f"   • {g['nome']} ({g['id']}): {g['total_questoes']} questões | "
                f"{len(g['temas'])} bloco(s) | Gabarito no .md: {dist}"
            )
        print(f"   • Saídas: {json_path} e {js_path}")

        if warnings:
            print(f"\n⚠️  {len(warnings)} aviso(s) durante o parsing:")
            for w in warnings[:25]:
                print(f"   - {w}")
            if len(warnings) > 25:
                print(f"   ... e mais {len(warnings) - 25} aviso(s).")

        return 0
    except Exception as exc:
        print(f"❌ Erro ao compilar questões: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
