# Medhelp — Ecossistema de Automação e Estudos Médicos

Repositório operacional das automações do Medhelp (GitHub Actions Workers, Google Apps Script, utilitários Python, Portal Web e MCPs).

## Estrutura de Pastas

- **[`.agents/`](file:///home/vvgfilhos/medhelp/.agents)** — Regras do repositório (`AGENTS.md`), referência MCP (`mcp.json`) e as **17 skills** ativas do Antigravity.
- **[`.github/`](file:///home/vvgfilhos/medhelp/.github)** *(symlink para `/.github/`)* — Workflows do GitHub Actions (`transcribe_aulas.yml`, `pdf_premium.yml`, `tutoria_pbl.yml` e `build_worker_image.yml`).
- **[`scripts/`](file:///home/vvgfilhos/medhelp/scripts)** — Código e pipelines de automação:
  - [`workers/`](file:///home/vvgfilhos/medhelp/scripts/workers) — Workers Cloud (GitHub Actions / `ghcr.io`): base compartilhada (`common/`: Drive OAuth2, Gemini Flash, configuração bi-turma e LogGuard D9), motor editorial `pdf_worker.py` (Fase 1), motor de transcrição `transcribe_worker.py` com Groq Whisper + Gemini Flash (Fase 2), orquestrador de Tutoria PBL Variação C modularizado em `tutoria/` + entrypoint `tutoria_worker.py` (Fase 3 + motor híbrido de paginação `pdf_inspector.py`) e suíte de testes em `tests/`.
  - [`apps-script/`](file:///home/vvgfilhos/medhelp/scripts/apps-script) — Projetos GAS ativos (`automacao-transcricoes/`, `medhelp-flashcards/`, `medhelp-catalogo-drive/`).
  - [`python/`](file:///home/vvgfilhos/medhelp/scripts/python) — Utilitários locais ativos: publicadores do portal (`publicar_flashcards_site.py`, `publicar_questoes_site.py`, `_site_publish_utils.py`) e extrator de sumário PDF (`extrair_sumario_digital.py`).
  - [`_legado/`](file:///home/vvgfilhos/medhelp/scripts/_legado) — Arquivo histórico de módulos fora do fluxo ativo (`ambulatorio-soap/`, `Roteiro_Tutoria.ipynb`, `Trigger_Colab.py`, `generate_hybrid_notebook.py`, orquestradores antigos).
- **[`docs/`](file:///home/vvgfilhos/medhelp/docs)** — Documentação organizada por domínio:
  - [`guias/`](file:///home/vvgfilhos/medhelp/docs/guias) — Operação prática (`Guia-Workflow-GitHub-Actions.md`, `Guia-Monitor-Parceiro.md`).
  - [`prompts/`](file:///home/vvgfilhos/medhelp/docs/prompts) — Prompts canônicos OCANES (`Prompt-Corte-NotebookLM.md`, `Prompt-Questoes-AI-Studio.md`, `Estrutura-Slides-Gemini-Canvas.md`).
  - [`arquitetura/`](file:///home/vvgfilhos/medhelp/docs/arquitetura) — Desenho de sistema e negócio (`Arquitetura-Bi-Turma.md`, `Modelo-de-Negocio.md`).
  - [`historico/`](file:///home/vvgfilhos/medhelp/docs/historico) — Arquivos históricos de especificações, logs e tarefas concluídas (zero perda).
- **[`portal/`](file:///home/vvgfilhos/medhelp/portal)** — Portal Web estático (GitHub Pages): páginas de entrada (`index.html`, `flashcards.html`, `questoes.html`, `materiais.html`, `agenda.html`, `calculadora.html`) e subpastas modulares em `portal/assets/` (`css/`, `js/` e `data/`).
- **[`config/`](file:///home/vvgfilhos/medhelp/config)** — Credenciais OAuth (`gcp-oauth.keys.json`, ignorado no Git) e configuração `inotify` para Overgrive/Obsidian.
- **Projeto pessoal** — Mantido em repositório separado em `~/pessoal` (fora do Medhelp).

## Documentos de Governança (Protocolo Zero)

- [`gemini.md`](file:///home/vvgfilhos/medhelp/gemini.md) — Constituição e regras de negócio.
- [`research.md`](file:///home/vvgfilhos/medhelp/research.md) — Especificações técnicas e arquitetura ativa (histórico em `docs/historico/`).
- [`task.md`](file:///home/vvgfilhos/medhelp/task.md) — Checklist ativo e rastreamento de entregas (histórico em `docs/historico/`).
- [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md) — Log ativo de erros, correções e mudanças arquiteturais (histórico em `docs/historico/`).

> **Nota sobre o Portal Web:** Para preservar as URLs públicas dos alunos no GitHub Pages (`Deploy from a branch: main /`), os 6 arquivos `.html` e o diretório `assets/{css,js,data}` residem na raiz do repositório Git (`/home/vvgfilhos/`) e são espelhados de forma centralizada em [`medhelp/portal/`](file:///home/vvgfilhos/medhelp/portal).
