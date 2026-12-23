# Medhelp — Ecossistema de Automação e Estudos Médicos

Repositório operacional das automações do Medhelp (Apps Script, Google Colab, Python, MCPs) e projetos pessoais de estudo/pesquisa.

## Estrutura de Pastas

- **[`.agents/`](file:///home/vvgfilhos/medhelp/.agents)** — Regras do projeto (`AGENTS.md`), referência MCP (`mcp.json`) e todas as **17 skills** ativas do Antigravity (Medhelp + estudos acadêmicos).
- **[`scripts/`](file:///home/vvgfilhos/medhelp/scripts)** — Código e pipelines de automação:
  - [`apps-script/`](file:///home/vvgfilhos/medhelp/scripts/apps-script) — Projetos GAS ativos (`automacao-transcricoes/`, `medhelp-flashcards/`, `medhelp-catalogo-drive/`).
  - [`colab/`](file:///home/vvgfilhos/medhelp/scripts/colab) — Notebooks ativos (`Orquestrador_Hibrido.ipynb`, `Transcribe.ipynb`, `colab_gerador_pdf_premium.ipynb`).
  - [`python/`](file:///home/vvgfilhos/medhelp/scripts/python) — Utilitários ativos (`extrair_sumario_digital.py`, `juntar_medicina.py`).
  - [`node/`](file:///home/vvgfilhos/medhelp/scripts/node) — Wrapper do NotebookLM MCP (`notebooklm-wrapper.js`).
  - [`_legado/`](file:///home/vvgfilhos/medhelp/scripts/_legado) — Projetos e scripts arquivados (`ambulatorio-soap`, `Roteiro_Tutoria.ipynb`, `Trigger_Colab.py`, `generate_hybrid_notebook.py`, orquestradores/utilitários antigos).
- **[`docs/`](file:///home/vvgfilhos/medhelp/docs)** — Documentação de negócio (`Modelo-de-Negocio.md`), arquitetura (`Arquitetura-Bi-Turma.md`), guia operacional (`Guia-Monitor-Parceiro.md`) e [`historico/`](file:///home/vvgfilhos/medhelp/docs/historico) (arquivos históricos de logs e especificações).
- **[`config/`](file:///home/vvgfilhos/medhelp/config)** — Credenciais OAuth (`gcp-oauth.keys.json`, ignorado no Git) e configuração `inotify` para Overgrive/Obsidian.
- **[`pessoal/`](file:///home/vvgfilhos/medhelp/pessoal)** — Estudos médicos, pesquisa DATASUS em R e documentação de infraestrutura do PC (ver [`pessoal/README.md`](file:///home/vvgfilhos/medhelp/pessoal/README.md)).

## Documentos de Governança (Protocolo Zero)

- [`gemini.md`](file:///home/vvgfilhos/medhelp/gemini.md) — Constituição e regras de negócio.
- [`research.md`](file:///home/vvgfilhos/medhelp/research.md) — Especificações técnicas ativas (histórico em `docs/historico/`).
- [`task.md`](file:///home/vvgfilhos/medhelp/task.md) — Checklist e rastreamento de entregas.
- [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md) — Log ativo de erros, correções e mudanças arquiteturais (histórico em `docs/historico/`).

> **Nota sobre o Portal Web:** Os arquivos `index.html`, `styles.css` e `analytics.js` na raiz de `medhelp/` são *symlinks* para o diretório pai (`/home/vvgfilhos/`), raiz do repositório Git publicado no GitHub Pages.
