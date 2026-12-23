#!/usr/bin/env python3
"""
Compilador e Validador de Flashcards — Guyton & Hall (14ª ed.) Núcleo Duro (P0)
Gera:
  1. Pacote unificado Anki (.apkg) com 6 sub-baralhos sob Fisiologia:: e modelos Cloze + Básico
  2. Arquivos .txt (TSV) compatíveis com Anki 24.06+ (separados por Cloze e Básico)
  3. Backups organizados em Markdown (.md) por grande área + índice geral
"""

import html
import json
import os
import re
import sys
import zipfile
import sqlite3
from pathlib import Path

import genanki

BASE_DIR = Path(__file__).resolve().parent
JSON_DIR = BASE_DIR / "json_blocos"
EXPORT_DIR = BASE_DIR / "anki_export"
MD_DIR = BASE_DIR / "markdown"

EXPECTED_BLOCKS = [
    "cardio_1",
    "cardio_2",
    "renal_1",
    "renal_2",
    "hemostasia",
    "respiratorio",
    "sna",
    "endocrino",
    "imunologia",
]

EXPECTED_CHAPTERS = {
    9: ("Cardiovascular", "Fisiologia::Cardiovascular", (15, 20)),
    16: ("Cardiovascular", "Fisiologia::Cardiovascular", (12, 15)),
    18: ("Cardiovascular", "Fisiologia::Cardiovascular", (12, 15)),
    19: ("Cardiovascular", "Fisiologia::Cardiovascular", (15, 20)),
    20: ("Cardiovascular", "Fisiologia::Cardiovascular", (15, 20)),
    25: ("Renal e Líquidos Corporais", "Fisiologia::Renal e Líquidos Corporais", (15, 20)),
    27: ("Renal e Líquidos Corporais", "Fisiologia::Renal e Líquidos Corporais", (15, 20)),
    28: ("Renal e Líquidos Corporais", "Fisiologia::Renal e Líquidos Corporais", (20, 25)),
    30: ("Renal e Líquidos Corporais", "Fisiologia::Renal e Líquidos Corporais", (12, 15)),
    31: ("Renal e Líquidos Corporais", "Fisiologia::Renal e Líquidos Corporais", (20, 25)),
    34: ("Imunologia", "Fisiologia::Imunologia", (12, 16)),
    35: ("Imunologia", "Fisiologia::Imunologia", (15, 20)),
    37: ("Hemostasia", "Fisiologia::Hemostasia", (18, 22)),
    38: ("Respiratório", "Fisiologia::Respiratório", (15, 20)),
    40: ("Respiratório", "Fisiologia::Respiratório", (15, 20)),
    41: ("Respiratório", "Fisiologia::Respiratório", (15, 20)),
    61: ("Sistema Nervoso Autônomo", "Fisiologia::Sistema Nervoso Autônomo", (20, 25)),
    76: ("Endócrino", "Fisiologia::Endócrino", (15, 20)),
    79: ("Endócrino", "Fisiologia::Endócrino", (15, 20)),
    80: ("Endócrino", "Fisiologia::Endócrino", (15, 20)),
}

DECK_IDS = {
    "Fisiologia::Cardiovascular": 1940100001,
    "Fisiologia::Renal e Líquidos Corporais": 1940100002,
    "Fisiologia::Hemostasia": 1940100003,
    "Fisiologia::Respiratório": 1940100004,
    "Fisiologia::Sistema Nervoso Autônomo": 1940100005,
    "Fisiologia::Endócrino": 1940100006,
    "Fisiologia::Imunologia": 1940100007,
}

AREA_MD_FILES = [
    ("Cardiovascular", "01_Cardiovascular.md"),
    ("Renal e Líquidos Corporais", "02_Renal_e_Liquidos_Corporais.md"),
    ("Hemostasia", "03_Hemostasia.md"),
    ("Respiratório", "04_Respiratorio.md"),
    ("Sistema Nervoso Autônomo", "05_Sistema_Nervoso_Autonomo.md"),
    ("Endócrino", "06_Endocrino.md"),
    ("Imunologia", "07_Imunologia.md"),
]

SHARED_CSS = """
.card {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  font-size: 18px;
  line-height: 1.55;
  text-align: left;
  color: #1e293b;
  background-color: #f8fafc;
  max-width: 720px;
  margin: 0 auto;
  padding: 20px 22px;
}

.nightMode .card, .night_mode .card {
  color: #e2e8f0;
  background-color: #0f172a;
}

.card-shell {
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  padding: 22px 24px;
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.06);
}

.nightMode .card-shell, .night_mode .card-shell {
  background: #1e293b;
  border-color: #334155;
  box-shadow: 0 2px 10px rgba(0, 0, 0, 0.35);
}

.meta-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-bottom: 14px;
  padding-bottom: 10px;
  border-bottom: 1px solid #e2e8f0;
  font-size: 12px;
  letter-spacing: 0.02em;
}

.nightMode .meta-bar, .night_mode .meta-bar {
  border-bottom-color: #334155;
}

.badge-cap {
  background: #0f4c81;
  color: #ffffff;
  padding: 3px 9px;
  border-radius: 999px;
  font-weight: 600;
}

.nightMode .badge-cap, .night_mode .badge-cap {
  background: #0284c7;
  color: #f8fafc;
}

.badge-sub {
  color: #475569;
  font-weight: 600;
}

.nightMode .badge-sub, .night_mode .badge-sub {
  color: #94a3b8;
}

.badge-id {
  margin-left: auto;
  color: #94a3b8;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 11px;
}

.question, .cloze-text {
  font-size: 19px;
  font-weight: 450;
}

.cloze {
  font-weight: 700;
  color: #0369a1;
  background: #e0f2fe;
  padding: 1px 6px;
  border-radius: 5px;
}

.nightMode .cloze, .night_mode .cloze {
  color: #38bdf8;
  background: rgba(56, 189, 248, 0.16);
}

hr#answer {
  border: none;
  border-top: 2px solid #cbd5e1;
  margin: 18px 0;
}

.nightMode hr#answer, .night_mode hr#answer {
  border-top-color: #475569;
}

.answer-body {
  font-size: 18px;
}

.answer-body ul, .extra-box ul {
  margin: 8px 0;
  padding-left: 22px;
}

.answer-body li, .extra-box li {
  margin-bottom: 5px;
}

.extra-box {
  margin-top: 18px;
  padding: 13px 15px;
  border-left: 4px solid #0284c7;
  background: #f1f5f9;
  border-radius: 0 8px 8px 0;
  font-size: 15px;
  line-height: 1.5;
  color: #334155;
}

.nightMode .extra-box, .night_mode .extra-box {
  background: #0f172a;
  border-left-color: #38bdf8;
  color: #cbd5e1;
}
""".strip()

CLOZE_MODEL = genanki.Model(
    1940200001,
    "Guyton P0 - Cloze",
    model_type=genanki.Model.CLOZE,
    fields=[
        {"name": "Texto"},
        {"name": "Extra"},
        {"name": "Capitulo"},
        {"name": "Subtopico"},
        {"name": "ID"},
    ],
    templates=[
        {
            "name": "Cloze",
            "qfmt": (
                '<div class="card-shell">'
                '<div class="meta-bar">'
                '<span class="badge-cap">{{Capitulo}}</span>'
                '<span class="badge-sub">{{Subtopico}}</span>'
                '<span class="badge-id">{{ID}}</span>'
                "</div>"
                '<div class="cloze-text">{{cloze:Texto}}</div>'
                "</div>"
            ),
            "afmt": (
                '<div class="card-shell">'
                '<div class="meta-bar">'
                '<span class="badge-cap">{{Capitulo}}</span>'
                '<span class="badge-sub">{{Subtopico}}</span>'
                '<span class="badge-id">{{ID}}</span>'
                "</div>"
                '<div class="cloze-text">{{cloze:Texto}}</div>'
                "{{#Extra}}<div class=\"extra-box\">{{Extra}}</div>{{/Extra}}"
                "</div>"
            ),
        }
    ],
    css=SHARED_CSS,
)

BASIC_MODEL = genanki.Model(
    1940200002,
    "Guyton P0 - Básico",
    fields=[
        {"name": "Frente"},
        {"name": "Verso"},
        {"name": "Extra"},
        {"name": "Capitulo"},
        {"name": "Subtopico"},
        {"name": "ID"},
    ],
    templates=[
        {
            "name": "Frente e Verso",
            "qfmt": (
                '<div class="card-shell">'
                '<div class="meta-bar">'
                '<span class="badge-cap">{{Capitulo}}</span>'
                '<span class="badge-sub">{{Subtopico}}</span>'
                '<span class="badge-id">{{ID}}</span>'
                "</div>"
                '<div class="question">{{Frente}}</div>'
                "</div>"
            ),
            "afmt": (
                '<div class="card-shell">'
                '<div class="meta-bar">'
                '<span class="badge-cap">{{Capitulo}}</span>'
                '<span class="badge-sub">{{Subtopico}}</span>'
                '<span class="badge-id">{{ID}}</span>'
                "</div>"
                '<div class="question">{{Frente}}</div>'
                '<hr id="answer">'
                '<div class="answer-body">{{Verso}}</div>'
                "{{#Extra}}<div class=\"extra-box\">{{Extra}}</div>{{/Extra}}"
                "</div>"
            ),
        }
    ],
    css=SHARED_CSS,
)


class StableNote(genanki.Note):
    """Note com GUID determinístico baseado no ID do card para permitir reimportação limpa."""

    def __init__(self, card_id: str, **kwargs):
        self._card_id = card_id
        super().__init__(**kwargs)

    @property
    def guid(self):
        return genanki.guid_for("guyton-p0-14ed", self._card_id)


def sanitize_field(value: str) -> str:
    if value is None:
        return ""
    s = str(value).strip()
    s = s.replace("\r\n", "<br>").replace("\n", "<br>").replace("\t", " ")
    return s


def html_to_md(text: str) -> str:
    """Converte HTML simples dos cards em Markdown legível para backup."""
    s = text
    s = re.sub(r"<br\s*/?>", "\n  ", s)
    s = re.sub(r"<b>(.*?)</b>", r"**\1**", s)
    s = re.sub(r"<i>(.*?)</i>", r"*\1*", s)
    s = re.sub(r"<ul>", "\n", s)
    s = re.sub(r"</ul>", "", s)
    s = re.sub(r"<li>(.*?)</li>", r"  - \1\n", s)
    s = re.sub(r"<sub>(.*?)</sub>", r"_\1", s)
    s = re.sub(r"<sup>(.*?)</sup>", r"^\1", s)
    s = re.sub(r"<[^>]+>", "", s)
    return html.unescape(s).strip()


def validate_and_load():
    errors = []
    warnings = []
    chapters_data = {}
    seen_ids = set()

    for block in EXPECTED_BLOCKS:
        path = JSON_DIR / f"{block}.json"
        if not path.exists():
            errors.append(f"Arquivo ausente: {path}")
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"JSON inválido em {path}: {exc}")
            continue

        for cap in data.get("capitulos", []):
            num = int(cap["numero"])
            if num not in EXPECTED_CHAPTERS:
                errors.append(f"Capítulo inesperado {num} em {block}.json")
                continue
            if num in chapters_data:
                errors.append(f"Capítulo duplicado {num}")
                continue

            area, deck, (min_c, max_c) = EXPECTED_CHAPTERS[num]
            cards = cap.get("cards", [])
            if not (min_c <= len(cards) <= max_c):
                warnings.append(
                    f"Cap. {num}: {len(cards)} cards (faixa esperada: {min_c}–{max_c})"
                )

            cleaned_cards = []
            for idx, c in enumerate(cards, 1):
                cid = str(c.get("id", f"G14-C{num:02d}-{idx:02d}")).strip()
                if cid in seen_ids:
                    errors.append(f"ID duplicado: {cid}")
                seen_ids.add(cid)

                tipo = str(c.get("tipo", "")).strip().lower()
                if tipo not in ("cloze", "basico"):
                    errors.append(f"{cid}: tipo inválido '{tipo}'")
                    continue

                frente = sanitize_field(c.get("frente", ""))
                verso = sanitize_field(c.get("verso", ""))
                extra = sanitize_field(c.get("extra", ""))
                subtopico = sanitize_field(c.get("subtopico", ""))
                tags = [str(t).strip().replace(" ", "_") for t in c.get("tags", []) if str(t).strip()]
                cap_tag = f"guyton::cap{num:02d}"
                if cap_tag not in tags:
                    tags.append(cap_tag)
                for base_tag in ("fisiologia", "guyton", "P0"):
                    if base_tag not in tags:
                        tags.append(base_tag)

                if not frente:
                    errors.append(f"{cid}: campo 'frente' vazio")

                if tipo == "cloze":
                    clozes = re.findall(r"\{\{c(\d+)::(.*?)\}\}", frente)
                    if not clozes:
                        errors.append(f"{cid}: card cloze sem marcação {{c1::...}}")
                    else:
                        indices = {int(m[0]) for m in clozes}
                        if max(indices) > 2:
                            warnings.append(f"{cid}: possui {len(indices)} grupos cloze ({sorted(indices)})")
                    if frente.count("{{") != frente.count("}}"):
                        errors.append(f"{cid}: chaves {{ }} desbalanceadas em cloze")
                else:
                    if not verso:
                        errors.append(f"{cid}: card básico com campo 'verso' vazio")

                # Check for raw markdown or LaTeX leaks
                for field_name, field_val in (("frente", frente), ("verso", verso), ("extra", extra)):
                    if "**" in field_val or "###" in field_val:
                        warnings.append(f"{cid} ({field_name}): possível Markdown bruto ('**' ou '###')")
                    if "$$" in field_val or "\\(" in field_val or "\\)" in field_val:
                        warnings.append(f"{cid} ({field_name}): possível delimitador LaTeX")

                cleaned_cards.append(
                    {
                        "id": cid,
                        "tipo": tipo,
                        "subtopico": subtopico,
                        "frente": frente,
                        "verso": verso,
                        "extra": extra,
                        "tags": tags,
                        "deck": deck,
                        "area": area,
                        "capitulo_num": num,
                        "capitulo_titulo": cap.get("titulo", f"Capítulo {num}"),
                    }
                )

            chapters_data[num] = {
                "numero": num,
                "titulo": cap.get("titulo", f"Capítulo {num}"),
                "area": area,
                "deck": deck,
                "cards": cleaned_cards,
            }

    missing_caps = sorted(set(EXPECTED_CHAPTERS.keys()) - set(chapters_data.keys()))
    if missing_caps:
        errors.append(f"Capítulos ausentes: {missing_caps}")

    return chapters_data, errors, warnings


def build_apkg(chapters_data):
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    decks = {
        deck_name: genanki.Deck(deck_id, deck_name)
        for deck_name, deck_id in DECK_IDS.items()
    }

    total_notes = 0
    total_anki_cards = 0

    for num in sorted(chapters_data.keys()):
        cap = chapters_data[num]
        cap_label = f"Cap. {num:02d}"
        deck = decks[cap["deck"]]

        for c in cap["cards"]:
            if c["tipo"] == "cloze":
                note = StableNote(
                    card_id=c["id"],
                    model=CLOZE_MODEL,
                    fields=[c["frente"], c["extra"], cap_label, c["subtopico"], c["id"]],
                    tags=c["tags"],
                )
                cloze_nums = {int(m) for m in re.findall(r"\{\{c(\d+)::", c["frente"])}
                total_anki_cards += max(1, len(cloze_nums))
            else:
                note = StableNote(
                    card_id=c["id"],
                    model=BASIC_MODEL,
                    fields=[c["frente"], c["verso"], c["extra"], cap_label, c["subtopico"], c["id"]],
                    tags=c["tags"],
                )
                total_anki_cards += 1

            deck.add_note(note)
            total_notes += 1

    apkg_path = EXPORT_DIR / "Fisiologia_Guyton_P0_Completo.apkg"
    package = genanki.Package(list(decks.values()))
    package.write_to_file(str(apkg_path))

    # Pacote incremental exclusivo de Imunologia (adiciona Fisiologia::Imunologia sem duplicar os demais)
    imuno_apkg_path = EXPORT_DIR / "Fisiologia_Guyton_P0_Imunologia.apkg"
    genanki.Package([decks["Fisiologia::Imunologia"]]).write_to_file(str(imuno_apkg_path))

    return apkg_path, imuno_apkg_path, total_notes, total_anki_cards


def build_tsv(chapters_data):
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    cloze_lines = [
        "#separator:tab",
        "#html:true",
        "#deck column:1",
        "#tags column:4",
    ]
    basic_lines = [
        "#separator:tab",
        "#html:true",
        "#deck column:1",
        "#tags column:4",
    ]

    cloze_count = 0
    basic_count = 0

    for num in sorted(chapters_data.keys()):
        cap = chapters_data[num]
        for c in cap["cards"]:
            tag_str = " ".join(c["tags"])
            cap_prefix = f'<small style="color:#64748b;"><b>Cap. {num:02d} • {c["subtopico"]}</b></small><br>'
            if c["tipo"] == "cloze":
                texto = cap_prefix + c["frente"]
                extra = c["extra"]
                cloze_lines.append(f'{c["deck"]}\t{texto}\t{extra}\t{tag_str}')
                cloze_count += 1
            else:
                frente = cap_prefix + c["frente"]
                verso_full = c["verso"]
                if c["extra"]:
                    verso_full += f'<br><br><div style="border-left:3px solid #0284c7;padding-left:10px;font-size:0.9em;">{c["extra"]}</div>'
                basic_lines.append(f'{c["deck"]}\t{frente}\t{verso_full}\t{tag_str}')
                basic_count += 1

    cloze_path = EXPORT_DIR / "Guyton_P0_Anki_Cloze.txt"
    basic_path = EXPORT_DIR / "Guyton_P0_Anki_Basico.txt"
    cloze_path.write_text("\n".join(cloze_lines) + "\n", encoding="utf-8")
    basic_path.write_text("\n".join(basic_lines) + "\n", encoding="utf-8")
    return cloze_path, basic_path, cloze_count, basic_count


def build_markdown(chapters_data, total_notes, total_anki_cards, cloze_count, basic_count):
    MD_DIR.mkdir(parents=True, exist_ok=True)

    # Group chapters by area
    by_area = {}
    for num in sorted(chapters_data.keys()):
        cap = chapters_data[num]
        by_area.setdefault(cap["area"], []).append(cap)

    index_lines = [
        "---",
        "tags:",
        "  - medicina",
        "  - fisiologia",
        "  - guyton",
        "  - anki",
        "  - P0",
        "---",
        "",
        "# Guyton & Hall (14ª ed.) — Flashcards Núcleo Duro (P0) para Anki",
        "",
        f"> **Total de Notas:** {total_notes} ({cloze_count} Cloze + {basic_count} Básico) | **Total de Cartões Anki gerados:** {total_anki_cards}",
        "",
        "## Como Importar no Anki",
        "",
        "### Opção 1 — 1 Clique (Recomendada): `.apkg`",
        "1. No Anki, vá em **Arquivo → Importar** e selecione `anki_export/Fisiologia_Guyton_P0_Completo.apkg`.",
        "2. O pacote cria automaticamente o baralho pai **Fisiologia** com os **7 sub-baralhos**, todas as **tags** (`guyton::capXX`, `P0`, etc.) e os modelos visuais **Guyton P0 - Cloze** e **Guyton P0 - Básico** (com suporte a modo claro e escuro).",
        "3. Para adicionar **apenas** Imunologia a uma importação prévia, use `anki_export/Fisiologia_Guyton_P0_Imunologia.apkg`.",
        "",
        "### Opção 2 — Importação via `.txt` (usando seus tipos de nota nativos)",
        "1. Importe `anki_export/Guyton_P0_Anki_Cloze.txt` selecionando o tipo de nota **Omissão de palavras (Cloze)**.",
        "2. Importe `anki_export/Guyton_P0_Anki_Basico.txt` selecionando o tipo de nota **Básico (Basic)**.",
        "3. Os sub-baralhos e tags são mapeados automaticamente pelos cabeçalhos `#deck column:1` e `#tags column:4`.",
        "",
        "## Resumo por Grande Área e Capítulo",
        "",
        "| Sub-baralho Anki | Capítulos | Notas | Cloze | Básico | Backup Markdown |",
        "| :--- | :--- | :---: | :---: | :---: | :--- |",
    ]

    for area, md_filename in AREA_MD_FILES:
        caps = by_area.get(area, [])
        deck_name = caps[0]["deck"] if caps else f"Fisiologia::{area}"
        area_notes = sum(len(c["cards"]) for c in caps)
        area_cloze = sum(1 for c in caps for card in c["cards"] if card["tipo"] == "cloze")
        area_basic = area_notes - area_cloze
        cap_nums = ", ".join(f"Cap. {c['numero']}" for c in caps)

        index_lines.append(
            f"| `{deck_name}` | {cap_nums} | **{area_notes}** | {area_cloze} | {area_basic} | `{md_filename}` |"
        )

        # Write area markdown file
        md_lines = [
            "---",
            "tags:",
            "  - medicina",
            "  - fisiologia",
            "  - guyton",
            "  - anki",
            "  - P0",
            "---",
            "",
            f"# {deck_name}",
            "",
            f"> **Capítulos:** {cap_nums} | **Total:** {area_notes} notas ({area_cloze} Cloze / {area_basic} Básico)",
            "",
        ]
        for cap in caps:
            md_lines.append(f"## Cap. {cap['numero']} — {cap['titulo']} ({len(cap['cards'])} notas)")
            md_lines.append("")
            for card in cap["cards"]:
                tipo_badge = "CLOZE" if card["tipo"] == "cloze" else "BÁSICO"
                md_lines.append(f"### `{card['id']}` [{tipo_badge}] — {card['subtopico']}")
                if card["tipo"] == "cloze":
                    md_lines.append(f"- **Texto:** {html_to_md(card['frente'])}")
                else:
                    md_lines.append(f"- **Frente:** {html_to_md(card['frente'])}")
                    md_lines.append(f"- **Verso:** {html_to_md(card['verso'])}")
                if card["extra"]:
                    md_lines.append(f"- **Extra:** {html_to_md(card['extra'])}")
                md_lines.append(f"- **Tags:** `{' '.join(card['tags'])}`")
                md_lines.append("")

        (MD_DIR / md_filename).write_text("\n".join(md_lines), encoding="utf-8")

    # Add detailed per-chapter breakdown to index
    index_lines.extend([
        "",
        "## Detalhamento por Capítulo",
        "",
        "| Cap. | Título | Sub-baralho | Notas | Faixa Meta | Cloze | Básico |",
        "| :---: | :--- | :--- | :---: | :---: | :---: | :---: |",
    ])
    for num in sorted(chapters_data.keys()):
        cap = chapters_data[num]
        min_c, max_c = EXPECTED_CHAPTERS[num][2]
        n = len(cap["cards"])
        nc = sum(1 for x in cap["cards"] if x["tipo"] == "cloze")
        nb = n - nc
        index_lines.append(
            f"| {num} | {cap['titulo']} | `{cap['deck']}` | **{n}** | {min_c}–{max_c} | {nc} | {nb} |"
        )

    index_path = MD_DIR / "00_Indice_Guyton_P0.md"
    index_path.write_text("\n".join(index_lines) + "\n", encoding="utf-8")
    return index_path


def verify_apkg(apkg_path: Path):
    """Abre o .apkg gerado e verifica integridade SQLite de decks, notes e cards."""
    with zipfile.ZipFile(apkg_path, "r") as zf:
        names = zf.namelist()
        assert "collection.anki2" in names, f"collection.anki2 ausente em {apkg_path}"
        tmp_db = EXPORT_DIR / ".tmp_verify.anki2"
        tmp_db.write_bytes(zf.read("collection.anki2"))
    try:
        conn = sqlite3.connect(str(tmp_db))
        cur = conn.cursor()
        notes_cnt = cur.execute("SELECT COUNT(*) FROM notes").fetchone()[0]
        cards_cnt = cur.execute("SELECT COUNT(*) FROM cards").fetchone()[0]
        decks_json = json.loads(cur.execute("SELECT decks FROM col").fetchone()[0])
        deck_names = sorted(d["name"] for d in decks_json.values() if d["name"] != "Default")
        conn.close()
    finally:
        if tmp_db.exists():
            tmp_db.unlink()
    return notes_cnt, cards_cnt, deck_names


def main():
    chapters_data, errors, warnings = validate_and_load()
    print("=== VALIDAÇÃO DOS BLOCOS JSON ===")
    if warnings:
        print(f"Avisos ({len(warnings)}):")
        for w in warnings:
            print(f"  [WARN] {w}")
    if errors:
        print(f"ERROS ({len(errors)}):")
        for e in errors:
            print(f"  [ERROR] {e}")
        sys.exit(1)

    print(f"Todos os {len(chapters_data)} capítulos validados sem erros!\n")

    apkg_path, imuno_apkg_path, total_notes, total_anki_cards = build_apkg(chapters_data)
    cloze_path, basic_path, cloze_count, basic_count = build_tsv(chapters_data)
    index_path = build_markdown(chapters_data, total_notes, total_anki_cards, cloze_count, basic_count)
    db_notes, db_cards, deck_names = verify_apkg(apkg_path)
    imuno_notes, imuno_cards, imuno_decks = verify_apkg(imuno_apkg_path)

    print("=== COMPILAÇÃO E VERIFICAÇÃO FINAL ===")
    print(f"Notas totais:       {total_notes} (Cloze: {cloze_count} | Básico: {basic_count})")
    print(f"Cartões Anki (DB):  {db_cards} (Notas no SQLite: {db_notes})")
    print(f"Sub-baralhos no DB: {deck_names}")
    print(f"APKG Completo:      {apkg_path} ({apkg_path.stat().st_size:,} bytes)")
    print(f"APKG Imunologia:    {imuno_apkg_path} ({imuno_apkg_path.stat().st_size:,} bytes | {imuno_notes} notas / {imuno_cards} cartões | {imuno_decks})")
    print(f"TSV Cloze:          {cloze_path}")
    print(f"TSV Básico:         {basic_path}")
    print(f"Índice Markdown:    {index_path}")


if __name__ == "__main__":
    main()

