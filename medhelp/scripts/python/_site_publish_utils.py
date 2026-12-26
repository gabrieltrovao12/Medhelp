#!/usr/bin/env python3
"""
_site_publish_utils.py — Utilitários Compartilhados de Publicação Estática Medhelp
==================================================================================
Centraliza escrita atômica (0644), normalização de slugs/títulos, expansão de fontes
Markdown, parser de especificações CLI `--grupo` e atualização automática de hash
de cache-busting (`?v=<hash>`) nos arquivos HTML do Portal Medhelp.
"""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
import unicodedata
from pathlib import Path
from typing import Any


HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
TAG_ONLY_RE = re.compile(r"^(?:#[A-Za-zÀ-ÿ0-9_/-]+\s*)+$")
SEPARATOR_RE = re.compile(r"^[-*_]{3,}\s*$")


def build_default_group_meta(kind: str) -> dict[str, dict[str, str]]:
    """Retorna metadados padrão dos grupos do portal para 'flashcards' ou 'questoes'."""
    if kind == "questoes":
        return {
            "modular": {
                "icone": "layers",
                "descricao": "Simulados e questões clínicas de Tutoria e Conferências do módulo.",
                "tag": "Prova Modular",
            },
            "tfc": {
                "icone": "microscope",
                "descricao": "Casos clínicos e condutas médico-cirúrgicas voltados ao TFC.",
                "tag": "TFC",
            },
            "lhm": {
                "icone": "stethoscope",
                "descricao": "Questões aplicadas de Semiologia, Habilidades Médicas e raciocínio prático.",
                "tag": "Habilidades",
            },
            "lacuna-zero": {
                "icone": "sparkles",
                "descricao": "Bateria intensiva de alto rendimento para revisão final pré-prova.",
                "tag": "Lacuna Zero",
            },
        }

    return {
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


def slugify(text: str) -> str:
    """Converte um texto em slug ASCII seguro para URLs e chaves."""
    normalized = unicodedata.normalize("NFKD", text or "")
    ascii_only = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_only.lower()).strip("-")
    return slug or "grupo"


def clean_section_title(raw: str) -> str:
    """Remove emojis ou símbolos decorativos iniciais de subtítulos H1–H4."""
    cleaned = raw.strip()
    cleaned = re.sub(r"^[^\wÀ-ÿ(]+", "", cleaned, flags=re.UNICODE).strip()
    return cleaned or raw.strip()


def resolve_site_data_dir(out_dir: Path) -> Path:
    """
    Resolve o subdiretório de dados estáticos (`assets/data`) a partir da raiz do portal.
    Se o usuário já apontar `--out-dir` diretamente para `.../assets/data`, evita aninhamento duplo.
    """
    if out_dir.name == "data" and out_dir.parent.name == "assets":
        return out_dir
    return out_dir / "assets" / "data"


def atomic_write_text(dest: Path, content: str, mode: int = 0o644) -> None:
    """Grava arquivo no disco de forma atômica via tempfile + fsync + chmod + os.replace, preservando symlinks."""
    target = dest.resolve() if dest.is_symlink() else dest
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=f".{target.name}.", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp_path, mode)
        os.replace(tmp_path, target)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def compute_content_version(content: str) -> str:
    """Gera hash SHA-1 curto (8 chars) determinístico para cache-busting de dados."""
    return hashlib.sha1(content.encode("utf-8")).hexdigest()[:8]


def stamp_html_asset_version(html_path: Path, asset_filename: str, version: str) -> bool:
    """
    Atualiza `src="[prefix/]asset_filename"` ou `src="[prefix/]asset_filename?v=..."` no HTML alvo
    com `?v=<version>` de forma atômica, preservando subpastas (ex: `assets/data/`).
    Retorna True se o HTML existia e continha a referência.
    """
    if not html_path.is_file():
        return False

    original = html_path.read_text(encoding="utf-8")
    escaped_asset = re.escape(Path(asset_filename).name)
    pattern = re.compile(rf'((?:src|href)="(?:[^"?#]+/)?){escaped_asset}(?:\?v=[^"]*)?(")')
    updated, count = pattern.subn(rf"\g<1>{Path(asset_filename).name}?v={version}\g<2>", original)

    if count > 0 and updated != original:
        atomic_write_text(html_path, updated)
    return count > 0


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
