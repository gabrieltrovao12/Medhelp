#!/usr/bin/env python3
"""
publicar_flashcards_site.py — Compilador & Publicador de Flashcards Medhelp
============================================================================
Converte arquivos Markdown (.md) no padrão Obsidian Spaced Repetition
(Pergunta / ? / Resposta em tópicos) organizados em grupos (ex: Modular,
TFC, LHM) nos arquivos estáticos `flashcards-data.json` e `flashcards-data.js`
consumidos pelo leitor nativo do Portal Medhelp (`flashcards.html`).

Uso via CLI:
  python3 scripts/python/publicar_flashcards_site.py \
    --modulo "Módulo de Dor" \
    --grupo "Modular|Conferências e Tutoria|arq1.md,arq2.md" \
    --grupo "TFC|Clínico e Cirúrgico|arq3.md" \
    --grupo "LHM|Habilidades Médicas|arq4.md" \
    --out-dir /home/vvgfilhos

Uso via Manifesto JSON:
  python3 scripts/python/publicar_flashcards_site.py --config manifesto.json
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import tempfile
import unicodedata
from pathlib import Path
from typing import Any


# ==============================================================================
# CONFIGURAÇÕES E EXPRESSÕES REGULARES
# ==============================================================================

SR_COMMENT_RE = re.compile(r"<!--\s*SR:[^>]*-->", re.IGNORECASE)
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
LEADING_EMOJI_RE = re.compile(r"^[\W_]+(?=\w)", re.UNICODE)
TAG_ONLY_RE = re.compile(r"^(?:#[A-Za-zÀ-ÿ0-9_/-]+\s*)+$")
SEPARATOR_RE = re.compile(r"^[-*_]{3,}\s*$")
HEADING_H1_RE = re.compile(r"^#\s+(.+)$")
HEADING_H2_RE = re.compile(r"^#{2,3}\s+(.+)$")
QR_QUESTION_RE = re.compile(r"^(?:Q|P)\s*:\s*(.+)$", re.IGNORECASE)
QR_ANSWER_RE = re.compile(r"^(?:R|A)\s*:\s*(.*)$", re.IGNORECASE)
INLINE_DOUBLE_COLON_RE = re.compile(r"^(.+?)\s*::\s*(.+)$")

DEFAULT_GROUP_META: dict[str, dict[str, str]] = {
    "modular": {
        "icone": "layers",
        "descricao": "Conferências, tutorias e temas centrais do módulo para revisão rápida pré-prova.",
        "tag": "Prova Modular",
    },
    "tfc": {
        "icone": "microscope",
        "descricao": "Conceitos clínico-cirúrgicos e raciocínio diagnóstico de TFC.",
        "tag": "TFC",
    },
    "lhm": {
        "icone": "stethoscope",
        "descricao": "Semiologia, condutas práticas e pontos-chave de Habilidades Médicas e OSCE.",
        "tag": "Habilidades",
    },
    "lacuna-zero": {
        "icone": "sparkles",
        "descricao": "Pontos críticos de alto rendimento para fechar lacunas antes da avaliação.",
        "tag": "Lacuna Zero",
    },
}


# ==============================================================================
# UTILITÁRIOS
# ==============================================================================

def slugify(text: str) -> str:
    """Converte um texto em slug ASCII seguro para URLs e chaves."""
    normalized = unicodedata.normalize("NFKD", text or "")
    ascii_only = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_only.lower()).strip("-")
    return slug or "grupo"


def clean_topic_name(filename: str) -> str:
    """Extrai um rótulo limpo de tema a partir do nome do arquivo .md."""
    stem = Path(filename).stem
    stem = stem.replace("_", " ")
    stem = re.sub(r"\s*[-–—]\s*Flashcards\s*$", "", stem, flags=re.IGNORECASE)
    stem = re.sub(r"\s+Flashcards\s*$", "", stem, flags=re.IGNORECASE)
    stem = re.sub(r"\s+", " ", stem).strip(" -–—")
    return stem or "Geral"


def clean_section_title(raw: str) -> str:
    """Remove emojis decorativos iniciais e espaços extras de subtítulos H2/H3."""
    cleaned = raw.strip()
    cleaned = re.sub(r"^[^\wÀ-ÿ(]+", "", cleaned, flags=re.UNICODE).strip()
    return cleaned or raw.strip()


def make_card_id(group_id: str, question: str) -> str:
    """Gera ID determinístico curto para preservar progresso local entre atualizações."""
    norm_q = re.sub(r"\s+", " ", question.strip().lower())
    digest = hashlib.sha1(f"{group_id}|{norm_q}".encode("utf-8")).hexdigest()
    return f"{group_id[:6]}_{digest[:10]}"


def atomic_write_text(dest: Path, content: str) -> None:
    """Escreve arquivo no disco de forma atômica via arquivo temporário + replace."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=f".{dest.name}.", dir=str(dest.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, dest)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


# ==============================================================================
# PARSER OBSIDIAN SPACED REPETITION (.MD)
# ==============================================================================

def strip_yaml_frontmatter(text: str) -> str:
    """Remove bloco YAML frontmatter (--- ... ---) no início do arquivo, se houver."""
    if text.startswith("---\n") or text.startswith("---\r\n"):
        lines = text.splitlines()
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                return "\n".join(lines[idx + 1 :])
    return text


def parse_obsidian_flashcards(
    raw_text: str,
    source_name: str,
    group_id: str,
) -> tuple[list[dict[str, Any]], list[str]]:
    """
    Faz parsing de um arquivo .md de flashcards no padrão:
      Pergunta (1 ou mais linhas contíguas)
      ?
      Resposta em tópicos ou texto (até linha em branco / separador / heading)

    Retorna (cards, warnings).
    """
    warnings: list[str] = []
    cards: list[dict[str, Any]] = []

    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    text = strip_yaml_frontmatter(text)
    lines = text.split("\n")

    base_topic = clean_topic_name(source_name)
    current_section: str | None = None
    in_header_block = True
    i = 0
    n = len(lines)

    while i < n:
        stripped = lines[i].strip()

        # Ignora linhas vazias, comentários SR/HTML isolados e tags puras (#study)
        if not stripped:
            i += 1
            continue

        if SR_COMMENT_RE.fullmatch(stripped) or HTML_COMMENT_RE.fullmatch(stripped):
            i += 1
            continue

        if TAG_ONLY_RE.fullmatch(stripped):
            i += 1
            continue

        # Metadados iniciais (> **Disciplina/Tema:** ...) e título H1
        if HEADING_H1_RE.match(stripped):
            i += 1
            continue

        if in_header_block and stripped.startswith(">"):
            i += 1
            continue

        if SEPARATOR_RE.match(stripped):
            in_header_block = False
            i += 1
            continue

        # Subseção H2/H3 (ex: ## 📎 Objetivo 05) vira subtema do card
        m_h2 = HEADING_H2_RE.match(stripped)
        if m_h2:
            in_header_block = False
            current_section = clean_section_title(m_h2.group(1))
            i += 1
            continue

        # A partir daqui, tentamos ler um card em um dos 3 formatos suportados:
        # 1) Formato Q:/R: (ou P:/R:, Q:/A:)
        # 2) Formato inline Obsidian (Pergunta :: Resposta)
        # 3) Formato padrão Obsidian multiline (Pergunta / ? / Resposta)
        in_header_block = False

        # --- Formato 1: Q: / R: ---
        m_qr_q = QR_QUESTION_RE.match(stripped)
        if m_qr_q:
            q_parts = [SR_COMMENT_RE.sub("", m_qr_q.group(1)).strip()]
            j = i + 1
            a_parts: list[str] = []
            found_ans = False

            while j < n:
                raw_next = lines[j]
                s_next = raw_next.strip()
                if not s_next:
                    break
                if SEPARATOR_RE.match(s_next) or HEADING_H2_RE.match(s_next) or HEADING_H1_RE.match(s_next):
                    break
                if SR_COMMENT_RE.fullmatch(s_next):
                    j += 1
                    continue
                if not found_ans:
                    m_qr_a = QR_ANSWER_RE.match(s_next)
                    if m_qr_a:
                        found_ans = True
                        first_ans = SR_COMMENT_RE.sub("", m_qr_a.group(1)).strip()
                        if first_ans:
                            a_parts.append(first_ans)
                    elif QR_QUESTION_RE.match(s_next):
                        break
                    else:
                        q_parts.append(SR_COMMENT_RE.sub("", s_next).strip())
                else:
                    if QR_QUESTION_RE.match(s_next):
                        break
                    cleaned_ans = SR_COMMENT_RE.sub("", raw_next).rstrip()
                    if cleaned_ans.strip():
                        a_parts.append(cleaned_ans)
                j += 1

            if found_ans and a_parts:
                question_text = " ".join(p for p in q_parts if p).strip()
                answer_text = "\n".join(a_parts).strip()
                tema_label = current_section if current_section else base_topic
                cards.append(
                    {
                        "id": make_card_id(group_id, question_text),
                        "pergunta": question_text,
                        "resposta": answer_text,
                        "tema": tema_label,
                        "fonte": base_topic,
                    }
                )
            else:
                warnings.append(
                    f"[{source_name}:L{i + 1}] Bloco Q:/P: sem linha R:/A: correspondente: "
                    f"{stripped[:60]!r}"
                )
            i = j
            continue

        # --- Formato 2: Inline Pergunta :: Resposta ---
        m_inline = INLINE_DOUBLE_COLON_RE.match(stripped)
        if m_inline and (i + 1 >= n or lines[i + 1].strip() != "?"):
            question_text = SR_COMMENT_RE.sub("", m_inline.group(1)).strip()
            answer_text = SR_COMMENT_RE.sub("", m_inline.group(2)).strip()
            if question_text and answer_text:
                tema_label = current_section if current_section else base_topic
                cards.append(
                    {
                        "id": make_card_id(group_id, question_text),
                        "pergunta": question_text,
                        "resposta": answer_text,
                        "tema": tema_label,
                        "fonte": base_topic,
                    }
                )
                i += 1
                continue

        # --- Formato 3: Padrão Obsidian Multiline (Pergunta / ? / Resposta) ---
        q_lines: list[str] = []
        j = i
        found_q_sep = False

        while j < n:
            s = lines[j].strip()
            if s == "?":
                found_q_sep = True
                break
            if not s or SEPARATOR_RE.match(s) or HEADING_H2_RE.match(s) or HEADING_H1_RE.match(s):
                break
            cleaned_line = SR_COMMENT_RE.sub("", lines[j]).strip()
            if cleaned_line:
                q_lines.append(cleaned_line)
            j += 1

        if not found_q_sep:
            # Bloco de texto sem delimitador "?" — avança e registra aviso se relevante
            if q_lines and not q_lines[0].startswith(">"):
                warnings.append(
                    f"[{source_name}:L{i + 1}] Bloco ignorado sem delimitador '?': "
                    f"{q_lines[0][:60]!r}"
                )
            i = max(j + 1, i + 1)
            continue

        if not q_lines:
            warnings.append(f"[{source_name}:L{j + 1}] Delimitador '?' sem pergunta anterior.")
            i = j + 1
            continue

        # Captura linhas da resposta após o "?"
        a_lines: list[str] = []
        k = j + 1
        while k < n:
            raw_line = lines[k]
            s = raw_line.strip()
            if not s:
                break
            if SEPARATOR_RE.match(s) or HEADING_H2_RE.match(s) or HEADING_H1_RE.match(s):
                break
            # Se encontrar comentário SR isolado, encerra ou ignora sem quebrar resposta
            if SR_COMMENT_RE.fullmatch(s):
                k += 1
                continue
            cleaned_ans = SR_COMMENT_RE.sub("", raw_line).rstrip()
            if cleaned_ans.strip():
                a_lines.append(cleaned_ans)
            k += 1

        if not a_lines:
            warnings.append(
                f"[{source_name}:L{j + 1}] Pergunta sem resposta ignorada: {q_lines[0][:60]!r}"
            )
            i = k
            continue

        question_text = " ".join(q_lines).strip()
        answer_text = "\n".join(a_lines).strip()

        # Define tema amigável (se arquivo tem subseções como "Objetivo 05", usa-a para filtro fino)
        tema_label = current_section if current_section else base_topic

        cards.append(
            {
                "id": make_card_id(group_id, question_text),
                "pergunta": question_text,
                "resposta": answer_text,
                "tema": tema_label,
                "fonte": base_topic,
            }
        )

        i = k

    return cards, warnings


# ==============================================================================
# MONTAGEM DE GRUPOS E COMPILAÇÃO
# ==============================================================================

def expand_source_paths(raw_paths: list[str]) -> list[Path]:
    """Expande caminhos de arquivos .md ou diretórios contendo .md em ordem determinística."""
    resolved: list[Path] = []
    for item in raw_paths:
        p = Path(item).expanduser()
        if not p.exists():
            raise FileNotFoundError(f"Caminho não encontrado: {p}")
        if p.is_dir():
            md_files = sorted(p.glob("*.md"), key=lambda x: x.name.lower())
            resolved.extend(md_files)
        elif p.suffix.lower() == ".md":
            resolved.append(p)
        else:
            raise ValueError(f"Arquivo ignorado (não é .md): {p}")
    return resolved


def parse_group_cli_spec(spec: str) -> dict[str, Any]:
    """
    Aceita dois formatos convenientes via CLI:
      1) "Nome|Descrição opcional|arq1.md,arq2.md"
      2) "Nome=arq1.md,arq2.md"
    """
    if "|" in spec:
        parts = [p.strip() for p in spec.split("|")]
        if len(parts) == 2:
            nome, files_str = parts
            descricao = ""
        elif len(parts) >= 3:
            nome, descricao = parts[0], parts[1]
            files_str = "|".join(parts[2:])
        else:
            raise ValueError(f"Especificação de --grupo inválida: {spec!r}")
    elif "=" in spec:
        nome, files_str = [p.strip() for p in spec.split("=", 1)]
        descricao = ""
    else:
        raise ValueError(
            f"Formato inválido em --grupo: {spec!r}. "
            "Use 'Nome|Descrição|arq1.md,arq2.md' ou 'Nome=arq1.md,arq2.md'."
        )

    arquivos = [f.strip() for f in files_str.split(",") if f.strip()]
    if not nome or not arquivos:
        raise ValueError(f"Grupo sem nome ou sem arquivos .md: {spec!r}")

    return {"nome": nome, "descricao": descricao, "arquivos": arquivos}


def compile_flashcards_bundle(
    modulo: str,
    group_specs: list[dict[str, Any]],
    subtitulo: str = "",
) -> tuple[dict[str, Any], list[str]]:
    """Compila lista de especificações de grupos no payload final do leitor."""
    all_warnings: list[str] = []
    grupos_out: list[dict[str, Any]] = []
    total_cards = 0

    for spec in group_specs:
        nome = spec["nome"].strip()
        gid = spec.get("id") or slugify(nome)
        meta_default = DEFAULT_GROUP_META.get(
            gid,
            {
                "icone": "book-open",
                "descricao": f"Revisão rápida pré-prova de {nome}.",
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

        group_cards: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        temas_ordenados: list[str] = []

        for md_path in paths:
            try:
                content = md_path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                content = md_path.read_text(encoding="latin-1")
                all_warnings.append(f"[{md_path.name}] Lido em fallback latin-1.")

            parsed_cards, file_warnings = parse_obsidian_flashcards(
                content, md_path.name, gid
            )
            all_warnings.extend(file_warnings)

            for card in parsed_cards:
                if card["id"] in seen_ids:
                    all_warnings.append(
                        f"[{md_path.name}] Card duplicado ignorado: {card['pergunta'][:50]!r}"
                    )
                    continue
                seen_ids.add(card["id"])
                group_cards.append(card)
                if card["tema"] not in temas_ordenados:
                    temas_ordenados.append(card["tema"])

        if not group_cards:
            all_warnings.append(f"[Grupo {nome}] 0 cards válidos extraídos — grupo omitido.")
            continue

        total_cards += len(group_cards)
        grupos_out.append(
            {
                "id": gid,
                "nome": nome,
                "tag": tag,
                "icone": icone,
                "descricao": descricao,
                "total_cards": len(group_cards),
                "temas": temas_ordenados,
                "cards": group_cards,
            }
        )

    if not grupos_out or total_cards == 0:
        raise RuntimeError(
            "Nenhum flashcard válido foi gerado. Verifique o formato 'Pergunta / ? / Resposta' dos arquivos .md."
        )

    now_iso = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3))).isoformat(timespec="seconds")

    bundle: dict[str, Any] = {
        "versao_schema": 1,
        "modulo": modulo,
        "subtitulo": subtitulo
        or "Escolha a matéria abaixo para revisão rápida de alto rendimento antes da prova.",
        "atualizado_em": now_iso,
        "total_grupos": len(grupos_out),
        "total_cards": total_cards,
        "grupos": grupos_out,
    }
    return bundle, all_warnings


def write_bundle_outputs(bundle: dict[str, Any], out_dir: Path) -> tuple[Path, Path]:
    """Grava flashcards-data.json e flashcards-data.js de forma atômica."""
    json_path = out_dir / "flashcards-data.json"
    js_path = out_dir / "flashcards-data.js"

    json_str = json.dumps(bundle, ensure_ascii=False, indent=2) + "\n"
    js_str = (
        "// Gerado automaticamente por scripts/python/publicar_flashcards_site.py\n"
        "// Não edite manualmente.\n"
        f"window.MEDHELP_FLASHCARDS_DATA = {json_str.rstrip()};\n"
    )

    atomic_write_text(json_path, json_str)
    atomic_write_text(js_path, js_str)
    return json_path, js_path


# ==============================================================================
# INTERFACE DE LINHA DE COMANDO (CLI)
# ==============================================================================

def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Compila arquivos .md de flashcards Medhelp para o leitor estático do portal."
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
        help="Nome do módulo exibido no topo da página (ex: 'Módulo de Dor').",
    )
    parser.add_argument(
        "--subtitulo",
        type=str,
        default="",
        help="Subtítulo editorial exibido abaixo do título principal.",
    )
    parser.add_argument(
        "--grupo",
        action="append",
        default=[],
        help=(
            "Define um grupo de flashcards. Pode ser repetido. "
            "Formato: 'Nome|Descrição|arq1.md,arq2.md' ou 'Nome=arq1.md,arq2.md'."
        ),
    )
    parser.add_argument(
        "--out-dir",
        type=str,
        default="/home/vvgfilhos",
        help="Diretório de saída onde flashcards-data.json e flashcards-data.js serão gravados.",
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

        bundle, warnings = compile_flashcards_bundle(modulo, group_specs, subtitulo)
        json_path, js_path = write_bundle_outputs(bundle, out_dir)

        print(f"✅ Publicação compilada com sucesso — {bundle['modulo']}")
        print(f"   • Total: {bundle['total_cards']} flashcards em {bundle['total_grupos']} grupos")
        for g in bundle["grupos"]:
            print(f"   • {g['nome']} ({g['id']}): {g['total_cards']} cards | {len(g['temas'])} tema(s)")
        print(f"   • Saídas: {json_path} e {js_path}")

        if warnings:
            print(f"\n⚠️  {len(warnings)} aviso(s) durante o parsing:")
            for w in warnings[:20]:
                print(f"   - {w}")
            if len(warnings) > 20:
                print(f"   ... e mais {len(warnings) - 20} aviso(s).")

        return 0
    except Exception as exc:
        print(f"❌ Erro ao compilar flashcards: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
