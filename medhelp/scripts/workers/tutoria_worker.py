#!/usr/bin/env python3
"""
tutoria_worker.py — Entrypoint CLI retrocompatível (`python3 -m tutoria_worker`) da Fase 3.

A partir do Passo 44.6 (Refatoração Estrutural DRY), a implementação do Orquestrador Híbrido
Variação C foi decomposta em submódulos coesos sob `scripts/workers/tutoria/`:
  - `tutoria.schemas`        — constantes, prompts OCANES, schemas Pydantic, dataclasses e helpers puros
  - `tutoria.youtube`        — curadoria de videoaulas do YouTube em 2 camadas (Tier 1 / Tier 2)
  - `tutoria.offsets`        — resolução de PDFs, offsets determinísticos, fusões e validação
  - `tutoria.pdf_engine`     — motor editorial A4 Variação C (ReportLab + PyPDF)
  - `tutoria.drive_topology` — topologia Drive, política de saída, Lazy Book Cache e `PREVIEW.md`
  - `tutoria.runner`         — orquestração da sessão (`preview` | `gerar`) e CLI

Este módulo preserva 100% de retrocompatibilidade para o workflow `.github/workflows/tutoria_pbl.yml`
(`python3 -m tutoria_worker`) e para todos os importadores e testes existentes.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

_WORKERS_DIR = Path(__file__).resolve().parent
if str(_WORKERS_DIR) not in sys.path:
    sys.path.insert(0, str(_WORKERS_DIR))

# Silencia avisos internos do pypdf que poderiam expor metadados de PDFs em logs públicos (D9)
logging.getLogger("pypdf").setLevel(logging.ERROR)

from tutoria import *  # noqa: E402, F401, F403
from tutoria import (  # noqa: E402, F401
    _adicionar_link_interno,
    _aplicar_rodape_pagina_recortada,
    _build_medical_safety_settings,
    _combinar_subtopicos_fusao,
    _combinar_titulos_fusao,
    _cortes_precisam_separador,
    _encurtar_em_palavra,
    _executar_busca_youtube,
    _extract_gemini_status_code,
    _extrair_duracao_min_video,
    _extrair_offset_e_total_salvo,
    _find_child_folder_case_insensitive,
    _formatar_selo_video,
    _is_generated_output_pdf_name,
    _limpar_limitadores_busca,
    _limpar_para_busca,
    _merge_session_parameters,
    _montar_objetivo_no_writer,
    _normalizar_id_objetivo,
    _normalizar_texto_yt,
    _obter_total_paginas,
    _parse_bool_flag,
    _pick_first_id,
    _registrar_fontes_editoriais,
    _salvar_pdf_atomico,
    _selecionar_pool_curadoria,
    _tentar_roteamento_partes,
    _youtube_get_with_retry,
    main,
)

if __name__ == "__main__":
    raise SystemExit(main())
