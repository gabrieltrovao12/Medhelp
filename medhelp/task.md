# Tarefas do Projeto - Medhelp

## FASE ATUAL: Migração Colab -> GitHub Actions — Fase 3: `tutoria_worker.py` + `tutoria_pbl.yml` (Item 43.3) — Concluído & Validado em Laboratório (Pronto para Piloto)
- [x] Revisar Seção 43 de [`research.md`](file:///home/vvgfilhos/medhelp/research.md), ativar `medhelp-developer-core`, inspecionar [`Orquestrador_Hibrido.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/Orquestrador_Hibrido.ipynb) e especificar a Seção 43.5 (Protocolo Zero).
- [x] Evoluir [`drive_client.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/drive_client.py) (suporte a `get_file_metadata`, exportação de Google Docs `text/plain`, `read_text_file` e `upload_text_atomic`), [`log_guard.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/log_guard.py) (redação de URLs YouTube API / `key=`) e [`setup_oauth_refresh_token.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/setup_oauth_refresh_token.py) (mapeamento automático de `tutoria_livros_id` e `tutoria_saida_id`).
- [x] Implementar [`scripts/workers/tutoria_worker.py`](file:///home/vvgfilhos/medhelp/scripts/workers/tutoria_worker.py): port integral do motor Variação C (conversão OCANES `IntervaloPaginas`, offsets determinísticos + `pagina_do_leitor` + roteamento de partes + `[COMPLETO]`, `aplicar_fusoes` em memória, curadoria YouTube 2 camadas Tier 1/Tier 2, rodapé discreto e PDF consolidado) + operação na nuvem D5 (`modo=preview` com `PREVIEW.md` privado, *Lazy Book Cache* e `modo=gerar` com upload atômico e logs 100% blindados D9).
- [x] Criar workflow [`/.github/workflows/tutoria_pbl.yml`](file:///home/vvgfilhos/.github/workflows/tutoria_pbl.yml) (`workflow_dispatch` com `turma`, `modo: preview|gerar`, `pasta_sessao` e flags operacionais).
- [x] Validar suíte completa de testes unitários Python (`test_fase3_tutoria_worker.py` + regressão Fases 1 e 2: `31/31` aprovados), Node VM (`12/12` cenários) e inspeção visual A4 (`pdftoppm`), atualizando [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md), [`task.md`](file:///home/vvgfilhos/medhelp/task.md) e [`README.md`](file:///home/vvgfilhos/medhelp/README.md).

## FASE ANTERIOR: Migração Colab -> GitHub Actions — Fase 2: `transcribe_worker.py` + Groq Whisper + Entrada Híbrida no Drive (Item 43.2) — Concluído & Validado em Produção
- [x] Revisar Seção 43 de [`research.md`](file:///home/vvgfilhos/medhelp/research.md), ativar `medhelp-developer-core` + `medhelp-prompt-engineering` e especificar a Seção 43.4 (Protocolo Zero).
- [x] Atualizar [`log_guard.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/log_guard.py) (redação defensiva de URLs `script.google*.com`) e [`setup_oauth_refresh_token.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/setup_oauth_refresh_token.py) (descoberta automática de `entrada_audios_id` e `transcricoes_txt_id`).
- [x] Implementar [`scripts/workers/transcribe_worker.py`](file:///home/vvgfilhos/medhelp/scripts/workers/transcribe_worker.py): entrada híbrida (áudio solto ou subpasta com áudios/slides), janela de estabilização `>= 5 min`, `pypdf` + Gemini Flash Vision (`< 50` chars), priming OCANES (`~35` termos), fatiamento `ffmpeg` (`<= 20 min`, overlap `5s`), Groq `whisper-large-v3-turbo` com fallback Gemini Audio, upload atômico do `.txt`, limpeza segura da entrada e disparo do webhook `automacao-transcricoes`.
- [x] Criar workflow [`/.github/workflows/transcribe_aulas.yml`](file:///home/vvgfilhos/.github/workflows/transcribe_aulas.yml) (`repository_dispatch: [transcribe_aulas]` + `workflow_dispatch`).
- [x] Implementar Vigia de Entrada e disparo `repository_dispatch` em `scripts/apps-script/automacao-transcricoes/` ([`GitHubDispatch.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/GitHubDispatch.js), [`VigiaEntrada.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/VigiaEntrada.js), [`Setup.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/Setup.js), [`Config.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/Config.js) e [`TurmaRouter.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/TurmaRouter.js)).
- [x] Validar suíte completa de testes unitários Python (`test_fase2_transcribe_worker.py` + regressão `test_fase1_workers.py`) e Node VM (`test_transcricoes_vigia_dispatch_vm.js` + `node --check`), registrando resultados em [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md) e [`README.md`](file:///home/vvgfilhos/medhelp/README.md).

## FASE ANTERIOR: Migração Colab -> GitHub Actions — Fase 1: Base Compartilhada + Piloto PDF Premium (Item 43.1) — Concluído & Validado em Produção
- [x] Revisar Seção 43 de [`research.md`](file:///home/vvgfilhos/medhelp/research.md), ativar `medhelp-developer-core`, mapear topologia Git (`/home/vvgfilhos` ↔ `medhelp/`) e detalhar Seção 43.3 (Protocolo Zero).
- [x] Implementar base compartilhada em [`scripts/workers/common/`](file:///home/vvgfilhos/medhelp/scripts/workers/common) ([`log_guard.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/log_guard.py), [`drive_client.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/drive_client.py) com retry/escrita atômica e [`setup_oauth_refresh_token.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/setup_oauth_refresh_token.py) OAuth2 pessoal + descoberta de pastas).
- [x] Criar [`scripts/workers/requirements.txt`](file:///home/vvgfilhos/medhelp/scripts/workers/requirements.txt), [`scripts/workers/Dockerfile`](file:///home/vvgfilhos/medhelp/scripts/workers/Dockerfile) (`ghcr.io/gabrieltrovao12/medhelp-worker:latest` com fontes `Inter`, `Playfair Display` e `Noto` pré-instaladas) e workflows [`build_worker_image.yml`](file:///home/vvgfilhos/.github/workflows/build_worker_image.yml) + [`pdf_premium.yml`](file:///home/vvgfilhos/.github/workflows/pdf_premium.yml) (com whitelist `!/.github/` e symlink `medhelp/.github`).
- [x] Portar motor integral do [`colab_gerador_pdf_premium.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/colab_gerador_pdf_premium.ipynb) (bi-turma `UNDB`/`CEUMA`, CSS editorial, `.fluxo`, `blockquote` e `.checklist`) para [`scripts/workers/pdf_worker.py`](file:///home/vvgfilhos/medhelp/scripts/workers/pdf_worker.py).
- [x] Integrar disparo sequencial `repository_dispatch` (`"gerar_pdf_premium"`) ao final do `medhelp-flashcards` ([`GitHubDispatch.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/GitHubDispatch.js) + [`Trigger_Resumos.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/Trigger_Resumos.js) + [`Config.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/Config.js), respeitando D7 e proteção Daisy-Chain/falhas).
- [x] Validar suíte completa de testes unitários (`16/16` em [`test_fase1_workers.py`](file:///home/vvgfilhos/medhelp/scripts/workers/tests/test_fase1_workers.py) + `6/6` cenários D7 em [`test_flashcards_dispatch_vm.js`](file:///home/vvgfilhos/medhelp/scripts/workers/tests/test_flashcards_dispatch_vm.js) + `node --check`) e registrar resultados em [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md).

## FASE ANTERIOR: Evolução Estrutural dos Resumos e Roteiros Pós-Benchmark (`automacao-transcricoes` + `colab_gerador_pdf_premium.ipynb` + `medhelp-flashcards` — Item 42) — Concluído & Validado
- [x] Executar benchmark de 10 plataformas nas 5 dimensões, auditar pipeline local, prototipar 6 estruturas em HTML e travar decisões com o usuário (Seção 42 de [`research.md`](file:///home/vvgfilhos/medhelp/research.md)).
- [x] Evoluir [`Prompt.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/Prompt.js) (`SYSTEM_INSTRUCTION_TEORIA`) e remover definitivamente `SYSTEM_INSTRUCTION_OSCE` + desvio `ehPratica` em [`Main.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/Main.js): citações `(Slide X)` / `(Slides X–Y)` com omissão dinâmica, fala curta do docente na Seção 1, linha isolada `->` para chips `.fluxo`, tabelas comparativas, `> **Conduta Geral:**` e `## 4. Checklist de Domínio (Autoavaliação)`.
- [x] Adicionar rodapé determinístico de lembrete dos Flashcards da plataforma (ciente de turma) em [`TurmaRouter.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/TurmaRouter.js) e [`Main.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/Main.js).
- [x] Adicionar suporte visual a checklists Markdown (`- [ ]` / `- [x]` → checkbox vetorial CSS sem bullet duplicado) em [`colab_gerador_pdf_premium.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/colab_gerador_pdf_premium.ipynb) e blindar [`medhelp-flashcards/Config.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/Config.js) contra vazamento de `(Slide X)` e do rodapé institucional.
- [x] Executar validação de laboratório (`node --check`, testes unitários Node VM + Python AST/nbformat + teste de renderização HTML/PDF de `.fluxo` e `.checklist`) e registrar em [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md).

## FASE ANTERIOR: Refinamento da Curadoria de Videoaulas do YouTube em 2 Camadas (`YouTubeCurator.js` + `Orquestrador_Hibrido.ipynb` — Item 41) — Concluído & Validado
- [x] Concluir `/medhelp-brainstorming` (Understanding Lock + Decision Log D1–D5 + Opção 1 aprovada) e documentar especificação V.L.A.E.G. na Seção 41 de [`research.md`](file:///home/vvgfilhos/medhelp/research.md).
- [x] Refinar [`YouTubeCurator.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/YouTubeCurator.js): Whitelist regex (Tier 1/Tier 2), Busca 1 ampla (`maxResults=25`) + Busca 2 condicional com guarda de timeout GAS, duração unificada (`8–90 min` preferencial), filtro anti-inglês/proibidos e prompt OCANES atualizado.
- [x] Refinar [`Orquestrador_Hibrido.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/Orquestrador_Hibrido.ipynb) (Células 0 e 5): espelhar Whitelist regex, Busca 1 (`maxResults=25`, `regionCode=BR`) + Busca 2 condicional, duração unificada (`8–90 min` preferencial), prompt OCANES e logs de Tier.
- [x] Executar validação de laboratório (`node --check` + suíte unitária Node VM para GAS + `nbformat`/AST + suíte unitária Python para Colab) e registrar em [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md).

## FASE ANTERIOR: Evolução Integrada do `Orquestrador_Hibrido.ipynb` — 5 Melhorias sobre Variação C (Item 40) — Concluído & Validado
- [x] Executar Protocolo Zero: inspecionar [`Orquestrador_Hibrido.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/Orquestrador_Hibrido.ipynb) (`2026-12-27T14:35:00Z`) e documentar especificação V.L.A.E.G. na Seção 40 de [`research.md`](file:///home/vvgfilhos/medhelp/research.md).
- [x] Atualizar Células 0, 2, 5, 7, 8 e 9 (+ descrições Markdown) de [`Orquestrador_Hibrido.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/Orquestrador_Hibrido.ipynb): controles `FUSOES`/`GERAR_PDF_COMPLETO`/`INCLUIR_RODAPE_PAGINAS`, `aplicar_fusoes` idempotente em memória, verificador de texto na Célula 7, `duracao_min` no selo de vídeo, rodapé vetorial discreto `_aplicar_rodape_pagina_recortada` e PDF único consolidado `gerar_pdf_completo`.
- [x] Validar JSON `nbformat v4`, AST de todas as células de código e executar suíte automatizada de testes cobrindo os 5 eixos e casos de borda (`mediabox` deslocado, `/Rotate`, `PdfReader` imutável, bookmarks hierárquicos e links `/Link` ISO 32000-1).
- [x] Renderizar amostras visuais via `pdftoppm` (capa com `canal · XX min`, página recortada com rodapé discreto e capa fundida) e inspecionar acabamento editorial Variação C.
- [x] Consolidar registro técnico final em [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md) e [`task.md`](file:///home/vvgfilhos/medhelp/task.md).

## FASE ANTERIOR: Sincronização OCANES `# Prompt Corte` (NotebookLM) ↔ `Orquestrador_Hibrido.ipynb` (Item 39) — Concluído & Validado
- [x] Auditar `# Prompt Corte` frente às Células 2, 5 e 6 de [`Orquestrador_Hibrido.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/Orquestrador_Hibrido.ipynb), alinhar decisões de escopo com o usuário e documentar Seção 39 em [`research.md`](file:///home/vvgfilhos/medhelp/research.md).
- [x] Refatorar `# Prompt Corte` no padrão OCANES e versionar a fonte canônica em [`docs/Prompt-Corte-NotebookLM.md`](file:///home/vvgfilhos/medhelp/docs/Prompt-Corte-NotebookLM.md) (incluindo blindagens para diretrizes sem capítulos, anti-redundância entre livros, capítulos monotemáticos e zero asteriscos Markdown).
- [x] Aplicar 2ª passada de blindagens anti-erro nas Células 0, 5, 6, 7, 8 e 9 de [`Orquestrador_Hibrido.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/Orquestrador_Hibrido.ipynb) (`IntervaloPaginas` expandido em Python, escrita atômica FUSE anti-`0 bytes`, desduplicação de página de fronteira entre capítulos, normalização de ID `"01"`, idempotência da Célula 8 e alerta de PDFs antigos em `saida/`).
- [x] Adicionar diretiva pass-through de fontes externas (`-> USAR PDF:` / `-> ADICIONAR PDF:` + `📄 [COMPLETO]`) em [`docs/Prompt-Corte-NotebookLM.md`](file:///home/vvgfilhos/medhelp/docs/Prompt-Corte-NotebookLM.md) e suporte determinístico a `documento_completo` nas Células 0, 3, 5 e 6 de [`Orquestrador_Hibrido.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/Orquestrador_Hibrido.ipynb).
- [x] Executar validação de laboratório (AST + testes unitários de `[COMPLETO]`, `USAR PDF`, `ADICIONAR PDF`, fuzzy match e PDF real) e atualizar [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md).

## FASE ANTERIOR: Redesign Editorial dos PDFs de Tutoria — Variação C (`Orquestrador_Hibrido.ipynb` — Item 38) — Concluído & Validado
- [x] Prototipar demonstrativos interativos A4 (v1 com 6 conceitos → v2 refinado com 3 variações) e travar a **Variação C (Faixa Assimétrica + Clássico Serifado)** para Capa e Separador, documentando o ciclo V.L.A.E.G. na Seção 38 de [`research.md`](file:///home/vvgfilhos/medhelp/research.md).
- [x] Atualizar Células 0, 1, 2, 5, 7 e 9 de [`Orquestrador_Hibrido.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/Orquestrador_Hibrido.ipynb): adicionar configurações `MODULO_NOME`, `PROBLEMA_NOME` e `INCLUIR_INDICE_FONTES` na Célula 2, preservar `canal` na curadoria do YouTube, implementar motor tipográfico UTF-8 + Flowables vetoriais da Variação C (Capa e Separador) e injetar links internos clicáveis (`pypdf.annotations.Link`).
- [x] Executar validação de laboratório (JSON/AST do notebook, testes unitários de casos de borda e links PDF, renderização real via `pdftoppm` e inspeção visual das páginas A4).
- [x] Registrar entrega e resultados de validação em [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md).

## FASE ANTERIOR: Reorganização Estrutural dos Arquivos do Portal Web (`assets/{css,js,data}` + `medhelp/portal/` — Item 37) — Concluído & Validado
- [x] Mapear acoplamentos dos 28 arquivos do site, alinhar arquitetura com o usuário (`/medhelp-brainstorming` D1–D4) e documentar especificação V.L.A.E.G. na Seção 37 de [`research.md`](file:///home/vvgfilhos/medhelp/research.md).
- [x] Estruturar `/home/vvgfilhos/assets/{css,js,data}` e [`medhelp/portal/`](file:///home/vvgfilhos/medhelp/portal) (removendo os 28 symlinks soltos da raiz de `medhelp/`) e atualizar [`/.gitignore`](file:///home/vvgfilhos/.gitignore), [`medhelp/.gitignore`](file:///home/vvgfilhos/medhelp/.gitignore) e [`README.md`](file:///home/vvgfilhos/medhelp/README.md).
- [x] Atualizar referências nos 6 arquivos `.html`, nos 3 `fetch()` JS (`flashcards.js`, `questoes.js`, `materiais.js`), nos compiladores Python (`_site_publish_utils.py`, `publicar_flashcards_site.py`, `publicar_questoes_site.py`) e em [`medhelp-catalogo-drive`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-catalogo-drive/Config.js).
- [x] Executar validação de laboratório completa (`node --check`, `py_compile`, resolução de links/assets via `~/` e `~/medhelp/portal/`, proteção de symlinks nos compiladores Python, VM GAS e `git check-ignore`).
- [x] Sincronizar produção (`clasp push` + `git commit` seletivo do portal + `git push`) e registrar em [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md).

## FASE ANTERIOR: Calculadora de Notas do 6º Período & Contagem Regressiva Automática de Provas (`calculadora` + `agenda` — Item 36) — Concluído & Validado
- [x] Concluir `/medhelp-brainstorming` (Understanding Lock + Decision Log D1–D6 + Opção 1 aprovada) e documentar especificação V.L.A.E.G. na Seção 36 de [`research.md`](file:///home/vvgfilhos/medhelp/research.md).
- [x] Implementar Contagem Regressiva Automática de Provas e OSCE em [`agenda-data.js`](file:///home/vvgfilhos/agenda-data.js), [`agenda.js`](file:///home/vvgfilhos/agenda.js), [`index.html`](file:///home/vvgfilhos/index.html), [`styles.css`](file:///home/vvgfilhos/styles.css), [`agenda.html`](file:///home/vvgfilhos/agenda.html) e [`agenda.css`](file:///home/vvgfilhos/agenda.css).
- [x] Construir Calculadora de Notas ([`calculadora-config.js`](file:///home/vvgfilhos/calculadora-config.js), [`calculadora.js`](file:///home/vvgfilhos/calculadora.js), [`calculadora.css`](file:///home/vvgfilhos/calculadora.css), [`calculadora.html`](file:///home/vvgfilhos/calculadora.html)) + card compacto de acesso na sidebar do [`index.html`](file:///home/vvgfilhos/index.html).
- [x] Configurar symlinks em `/home/vvgfilhos/medhelp/`, liberar novos arquivos em [`/.gitignore`](file:///home/vvgfilhos/.gitignore) e adicionar rastreamento de navegação (sem notas) em [`analytics.js`](file:///home/vvgfilhos/analytics.js).
- [x] Validar em laboratório (`node --check`, testes unitários do solver linear e datas, E2E Playwright desktop/mobile, `impeccable measure align` com 0 findings, contraste WCAG AA e touch `>= 44px`) e registrar em [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md).

## FASE ANTERIOR: Reestruturação Editorial 2 Colunas da Home & Catálogo Híbrido Inteligente (`index` + `materiais` — Item 35) — Concluído & Validado
- [x] Executar Protocolo Zero: inspecionar skills (`medhelp-developer-core`, `applying-brand-guidelines`, `impeccable`, `better-ui`) e arquivos atuais do portal, documentando a especificação V.L.A.E.G. na Seção 35 de [`research.md`](file:///home/vvgfilhos/medhelp/research.md).
- [x] Reestruturar a Home ([`index.html`](file:///home/vvgfilhos/index.html), [`styles.css`](file:///home/vvgfilhos/styles.css) e [`home.js`](file:///home/vvgfilhos/home.js) + symlink/whitelist/stamping): grid editorial de 2 colunas (`1.55fr` / `0.95fr`), Prática Ativa destacada em verde com contadores reais, Pastas do Drive em Fichário Acordeão `<details>` (apenas Tutoria aberta) e card sticky vertical `"Esta semana"` com cabeçalho verde musgo.
- [x] Reestruturar o Catálogo ([`materiais.html`](file:///home/vvgfilhos/materiais.html), [`materiais.css`](file:///home/vvgfilhos/materiais.css) e [`materiais.js`](file:///home/vvgfilhos/materiais.js)): Explorer de 2 colunas em `> 820px` (árvore sticky verde sálvia + Breadcrumb clicável + faixa de subpastas clicáveis + lista de arquivos), Pílulas + Árvore Monocromática oliva/pedra quente em `<= 820px` e busca transversal com indicação da pasta de origem.
- [x] Validar sintaxe (`node --check`), symlinks, `_site_publish_utils.py`, contratos GA4 (`analytics.js` e `materiais_*`), contraste WCAG AA (`>= 4.5:1`), `impeccable measure align` (`0 findings`) e renderização visual (`1440×900`, `1024×768`, `768×1024`, `390×844`), registrando em [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md).

## FASE ANTERIOR: Refinamento Visual Editorial do Portal Medhelp (`applying-brand-guidelines` + `impeccable` + `better-ui` — Item 34) — Concluído & Validado
- [x] Inspecionar as 3 skills de design (`applying-brand-guidelines`, `impeccable` + playbooks/craft-floor, `better-ui` + `surfaces.md`/`icons.md`) e os arquivos HTML/CSS/JS das 5 páginas do portal, documentando na Seção 34 de [`research.md`](file:///home/vvgfilhos/medhelp/research.md).
- [x] Unificar tokens visuais (`--verde-soft`, `--verde-borda`, bordas, escala de espaçamento, sombras estilo papel e `stroke-width` único nos SVGs) entre [`styles.css`](file:///home/vvgfilhos/styles.css), [`study-base.css`](file:///home/vvgfilhos/study-base.css) e [`agenda.css`](file:///home/vvgfilhos/agenda.css).
- [x] Refinar a Home ([`index.html`](file:///home/vvgfilhos/index.html) + [`styles.css`](file:///home/vvgfilhos/styles.css) + destaque apresentacional na faixa semanal em [`agenda.js`](file:///home/vvgfilhos/agenda.js)): eyebrow editorial `MEDHELP · 2026.2 · MÓDULO DE DOR`, remoção de `border-top: 3px` nos cards mantendo o grid unificado de 6 blocos e destaque sutil ao evento de hoje / próximo compromisso.
- [x] Aplicar `better-ui`, conforto de leitura e ergonomia touch (`>= 44px`, raios concêntricos, alinhamento óptico, `@media (hover: hover)`, estados `:active`/`:focus-visible`) em [`materiais.css`](file:///home/vvgfilhos/materiais.css), [`flashcards.css`](file:///home/vvgfilhos/flashcards.css), [`questoes.css`](file:///home/vvgfilhos/questoes.css) e [`agenda.css`](file:///home/vvgfilhos/agenda.css).
- [x] Validar visualmente todas as 5 páginas renderizadas (desktop, iPad e mobile) e registrar os testes em [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md).

## FASE ANTERIOR: Higienização e Otimização de Tokens de Customizações (`Skills`, `Plugins`, `Rules` e `MCP` — Item 33) — Concluído & Validado
- [x] Auditoria forense do consumo de tokens (`14.571 / 20.000` em Customizations e `5.464 / 20.000` em Rules) documentada na Seção 33 de [`research.md`](file:///home/vvgfilhos/medhelp/research.md) e alinhada com o usuário.
- [x] Remover 7 skills externas sem uso (`social-proof-and-testimonials`, `copywriting`, `creating-landing-pages`, `canvas-design`, `scientific-slides`, `skill-creator`, `frontend-design`), mantendo as 15 skills ativas (13 Medhelp/Medicina + `refactor` + `pdf`), e atualizar [`skills-lock.json`](file:///home/vvgfilhos/medhelp/skills-lock.json) e [`README.md`](file:///home/vvgfilhos/medhelp/README.md).
- [x] Deduplicar [`.agents/AGENTS.md`](file:///home/vvgfilhos/medhelp/.agents/AGENTS.md) em relação ao `~/.gemini/GEMINI.md` global (redução de ~64% do arquivo sem perda de regras locais).
- [x] Limpar entradas MCP quebradas/inativas (`brave-search` com chave placeholder, `pubmed` e `consensus`) em `~/.gemini/config/mcp_config.json` e [`.agents/mcp.json`](file:///home/vvgfilhos/medhelp/.agents/mcp.json).
- [x] Validar JSONs, frontmatter YAML das 15 skills e inventário `GetAllPlugins`, fornecendo links diretos `customization://<dir>` para desativação/desinstalação dos 6 plugins globais (~74 skills).

## FASE ANTERIOR: Catálogo Espelhado do Drive no Portal (`medhelp-catalogo-drive` + `materiais.html` — Item 32) — Concluído & Validado
- [x] Brainstorming estruturado (`/medhelp-brainstorming`) com Understanding Lock e Decision Log (D1–D6, Opção A) aprovados pelo usuário.
- [x] Especificação técnica e ciclo V.L.A.E.G. documentados na Seção 32 de [`research.md`](file:///home/vvgfilhos/medhelp/research.md).
- [x] Criar módulo Apps Script [`scripts/apps-script/medhelp-catalogo-drive/`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-catalogo-drive) (`appsscript.json`, `Config.js`, `DriveScanner.js`, `GitHubPublisher.js`, `Main.js`, `README.md`).
- [x] Criar interface web nativa iPad-first ([`materiais.html`](file:///home/vvgfilhos/materiais.html), [`materiais.css`](file:///home/vvgfilhos/materiais.css), [`materiais.js`](file:///home/vvgfilhos/materiais.js), [`materiais-data.json`](file:///home/vvgfilhos/materiais-data.json) + symlinks em `medhelp/`).
- [x] Integrar links dos 4 blocos de materiais em [`index.html`](file:///home/vvgfilhos/index.html) e atualizar whitelists de [`.gitignore`](file:///home/vvgfilhos/.gitignore) e [`README.md`](file:///home/vvgfilhos/medhelp/README.md).
- [x] Executar suíte completa de testes de laboratório (VM Apps Script + DOM Frontend + XSS + HTML/CSS + symlinks) e registrar em [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md).

## FASE ANTERIOR: Auditoria & Refatoração Global do Portal Web (`/refactor` — Item 31) — Concluído & Validado
- [x] Diagnóstico forense completo (`/refactor`) dos HTMLs, CSS, JS e compiladores Python documentado na Seção 31 de [`research.md`](file:///home/vvgfilhos/medhelp/research.md).
- [x] Extrair [`scripts/python/_site_publish_utils.py`](file:///home/vvgfilhos/medhelp/scripts/python/_site_publish_utils.py) (escrita atômica `0644`, utilitários DRY e cache-busting automático `?v=<hash>` nos HTMLs) e refatorar [`publicar_flashcards_site.py`](file:///home/vvgfilhos/medhelp/scripts/python/publicar_flashcards_site.py) + [`publicar_questoes_site.py`](file:///home/vvgfilhos/medhelp/scripts/python/publicar_questoes_site.py).
- [x] Extrair [`study-base.css`](file:///home/vvgfilhos/study-base.css) e [`study-core.js`](file:///home/vvgfilhos/study-core.js) (+ symlinks em `medhelp/`), corrigindo regex de `*itálico*` entre aspas, acessibilidade `role="group"` + `aria-pressed` sem `innerHTML` e estado *"Em breve"* unificado em `flashcards.*` e `questoes.*`.
- [x] Limpar código morto em [`analytics.js`](file:///home/vvgfilhos/analytics.js) e [`index.html`](file:///home/vvgfilhos/index.html) (navegação interna na mesma aba, cache-busting `?v=`), unificar tokens `:root` e decompor funções longas em [`agenda.js`](file:///home/vvgfilhos/agenda.js) e [`questoes.js`](file:///home/vvgfilhos/questoes.js).
- [x] Executar suíte completa de regressão (Python + Node VM + HTML/CSS) e registrar em [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md).

## FASE ANTERIOR: Simulados / Questões 1-a-1 no Portal + Sincronização OCANES com Google AI Studio (Item 30) — Concluído & Validado
- [x] Brainstorming estruturado (`/medhelp-brainstorming`) e mapeamento (`/workspace-analyst`) com Understanding Lock e Decision Log (D1–D7, Opção B) aprovados.
- [x] Especificação técnica e ciclo V.L.A.E.G. documentados na Seção 30 de [`research.md`](file:///home/vvgfilhos/medhelp/research.md).
- [x] Sincronizar e documentar o prompt OCANES do Google AI Studio em [`docs/Prompt-Questoes-AI-Studio.md`](file:///home/vvgfilhos/medhelp/docs/Prompt-Questoes-AI-Studio.md) (100% objetivas, balanceamento `A–D`, gabarito + mini justificativa inline sem referenciar letras móveis).
- [x] Criar compilador/publicador [`scripts/python/publicar_questoes_site.py`](file:///home/vvgfilhos/medhelp/scripts/python/publicar_questoes_site.py) (`.md` inline → `questoes-data.json` + `questoes-data.js` com escrita atômica e validação estrita).
- [x] Construir leitor nativo minimalista iPad-first ([`questoes.html`](file:///home/vvgfilhos/questoes.html), [`questoes.css`](file:///home/vvgfilhos/questoes.css), [`questoes.js`](file:///home/vvgfilhos/questoes.js) em `/home/vvgfilhos/` + symlinks em `medhelp/`).
- [x] Atualizar [`index.html`](file:///home/vvgfilhos/index.html) e [`styles.css`](file:///home/vvgfilhos/styles.css) para grid `2×3` equilibrado (`Flashcards` ao lado de `Questões e Simulados` com grupos `Modular`, `TFC`, `LHM`).
- [x] Compilar simulado inicial de **Dor** (13 questões objetivas dos 5 blocos) + validar em laboratório (`node --check`, testes unitários Python/JS, XSS, retry de erradas, integridade HTML/CSS e `analytics.js`) e registrar em [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md).

## FASE ANTERIOR: Alinhamento & Refatoração do `medhelp-flashcards` (Apps Script ↔ Leitor Nativo do Portal) — Concluído & Validado
- [x] Auditoria completa dos 12 arquivos de `scripts/apps-script/medhelp-flashcards/` (`/medhelp-developer-core` + `/refactor`).
- [x] Especificação e ciclo V.L.A.E.G. documentados na Seção 29 de [`research.md`](file:///home/vvgfilhos/medhelp/research.md).
- [x] Criar [`MarkdownUtils.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/MarkdownUtils.js) (sanitização de cercas ```` ``` ````, sublistas de 2 espaços `  - `, reparo de linhas em branco intra-resposta e validação `contarCardsValidos`).
- [x] Atualizar [`Config.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/Config.js), [`NamingUtils.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/NamingUtils.js), [`TurmaRouter.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/TurmaRouter.js) e [`DriveUtils.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/DriveUtils.js).
- [x] Refatorar [`Setup.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/Setup.js), [`Trigger_Resumos.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/Trigger_Resumos.js), [`Trigger_Tutoria.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/Trigger_Tutoria.js), [`GeminiAPI.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/GeminiAPI.js) e [`NotificationUtils.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/NotificationUtils.js).
- [x] Executar validação de laboratório (`node --check` + suíte integrada GAS → `publicar_flashcards_site.py` → `flashcards.js`) e registrar em [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md).

## FASE ANTERIOR: Agenda Semanal e Mensal no Portal (`index.html` + `agenda.html`) — Concluído & Validado
- [x] Brainstorming estruturado (`/medhelp-brainstorming`) com Understanding Lock e Decision Log (D1–D5) aprovados.
- [x] Especificação técnica e ciclo V.L.A.E.G. documentados na Seção 28 de [`research.md`](file:///home/vvgfilhos/medhelp/research.md).
- [x] Criar [`agenda-data.js`](file:///home/vvgfilhos/agenda-data.js), [`agenda.js`](file:///home/vvgfilhos/agenda.js), [`agenda.html`](file:///home/vvgfilhos/agenda.html) e [`agenda.css`](file:///home/vvgfilhos/agenda.css) + symlinks em `medhelp/`.
- [x] Integrar faixa compacta semanal ("Esta semana" + lembretes + link 1 clique) no [`index.html`](file:///home/vvgfilhos/index.html) e [`styles.css`](file:///home/vvgfilhos/styles.css).
- [x] Validar em laboratório (`node --check`, testes unitários de datas/semana/calendário, integridade HTML/CSS e `analytics.js`).
- [x] Registrar entrega em [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md).

## FASE ANTERIOR: Refatoração Visual e Estrutural do Portal (`index.html` + `styles.css`) — Concluído & Validado
- [x] Especificação técnica e ciclo V.L.A.E.G. documentados na Seção 27 de [`research.md`](file:///home/vvgfilhos/medhelp/research.md).
- [x] Refatorar [`index.html`](file:///home/vvgfilhos/index.html) (HTML semântico, remoção de emojis/estilos inline, `rel="noopener noreferrer"`, filtro limpo com `aria-pressed`).
- [x] Refatorar [`styles.css`](file:///home/vvgfilhos/styles.css) (alinhamento visual com `flashcards.css`, grid 2 colunas + faixa de Flashcards, ergonomia iPad/mobile, zero estética genérica de IA).
- [x] Validar em laboratório (integridade HTML, preservação dos 16 links, contrato de seletores do `analytics.js` e sintaxe JS).
- [x] Registrar alterações em [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md).

## FASE ANTERIOR: Leitor Nativo de Flashcards no Portal + Script Publicador (Item 26) — Concluído & Publicado
- [x] Brainstorming estruturado (`/medhelp-brainstorming`) com Understanding Lock e Decision Log validados.
- [x] Especificação técnica e ciclo V.L.A.E.G. documentados na Seção 26 de [`research.md`](file:///home/vvgfilhos/medhelp/research.md).
- [x] Criar script compilador/publicador [`scripts/python/publicar_flashcards_site.py`](file:///home/vvgfilhos/medhelp/scripts/python/publicar_flashcards_site.py) (`.md` Obsidian `?`, `Q:/R:` e `::` → `flashcards-data.json` + `flashcards-data.js`).
- [x] Construir e refinar leitor web oficial minimalista iPad-first (`flashcards.html`, `flashcards.css`, `flashcards.js`): entrada direta nos cartões (sem aba intermediária de grupos), filtro de `Assuntos` em destaque, remoção do botão Reiniciar e remoção total de ruído visual/textos de IA.
- [x] Gerar pacote de teste real com 3 grupos (`Modular`, `TFC`, `LHM` — 219 flashcards) e validar em laboratório (`node --check`, testes unitários Python e renderizador Markdown/XSS).
- [x] Registrar evolução e ajustes de UX em [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md).
- [x] Atualizar links do bloco Flashcards em [`index.html`](file:///home/vvgfilhos/index.html) e publicar via `git push` no GitHub Pages.

## FASE ANTERIOR: Auditoria & Refatoração Cirúrgica dos Notebooks Colab (`scripts/colab/`) — Concluído & Validado
- [x] Auditoria arquitetural (`workspace-analyst`) e forense (`refactor`) dos 3 notebooks concluída.
- [x] Especificação técnica e ciclo V.L.A.E.G. documentados na Seção 25 de [`research.md`](file:///home/vvgfilhos/medhelp/research.md).
- [x] Refatorar [`Transcribe.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/Transcribe.ipynb):
  - [x] Alinhar Guardião de Versão (`timeout=5`, bump `VERSAO_LOCAL`, sem `json` morto).
  - [x] Adicionar `ROUTER` Bi-Turma (`UNDB`/`CEUMA`), normalizar caminhos para NFC e remover `apt-get` duplicado da Célula 3.
  - [x] Atualizar contrato de Webhook (`status in ('agendado', 'sucesso')`, suporte opcional a `WEBHOOK_SECRET`, `timeout=30`, tratamento de HTML/JSON, evitar disparo duplo com Célula 5).
  - [x] Corrigir OCR página a página com `pypdf` (fim do risco de OOM e `extract_text()` duplicado), cache inteligente de `_modelo_whisper`, fallback CUDA amplo, escrita FUSE com retry/`fsync` e remoção de código morto (`DIR_TEMP`, outputs antigos).
- [x] Refatorar [`colab_gerador_pdf_premium.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/colab_gerador_pdf_premium.ipynb):
  - [x] Corrigir `NOME_ARQUIVO` no Guardião de Versão (`colab_gerador_pdf_premium.ipynb`), `timeout=5` e bump `VERSAO_LOCAL`.
  - [x] Adicionar `apt-get update -qq` na Célula 2 e simplificar `ROUTER` na Célula 3 (remover `else` morto).
  - [x] Implementar `corrigir_tabelas_soltas`, proteção de blocos ` ``` `, correção de `normalizar_indentacao_listas` (1 espaço → 4) e parser seguro de fluxos (`->`/`→`) sem quebrar tags HTML.
  - [x] Implementar escrita atômica via `/tmp` + verificação `> 1024 bytes` + retry FUSE, compilar CSS/FontConfiguration fora do loop e adicionar polimento editorial (`thead`, `hr`, `code`, `pre`, `orphans`/`widows`).
- [x] Refatorar [`Orquestrador_Hibrido.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/Orquestrador_Hibrido.ipynb):
  - [x] Alinhar Guardião de Versão (`timeout=5`, bump `VERSAO_LOCAL`) e tornar `YOUTUBE_API_KEY` opcional na Célula 1.
  - [x] Corrigir `call_gemini` (ordem `gemini-3.5-flash` primeiro, não engolir `asyncio.CancelledError`, abortar em `403`/`API_KEY_INVALID`, timeout no `genai.Client` em `adicionar_videos`).
  - [x] Refatorar `buscar_youtube` (pool `httpx` com `timeout`, detecção de cota `403`, `html.unescape`, filtro de idioma ampliado) e migrar prompts da Célula 5 para OCANES sem personas nem `dQw4w9WgXcQ`.
  - [x] Corrigir motor de offsets e cortes: preservar `paginas_originais` para idempotência em `recalibrar_config_offsets`, testar `_tentar_roteamento_partes` antes de inversão de sinal, corrigir bug matemático em `consolidar_cortes_contiguos`, importar `unicodedata` na Célula 5 e cachear `PdfReader`/contagem de páginas.
  - [x] Corrigir geração de PDF e validação: iterar todas as páginas da capa, remover parâmetros mortos (`cortes`, `pasta_livros`, `_agrupar_cortes_para_capa`), sanitizar nome do PDF, proteger `formatar_paginas([])`, case-insensitive `.pdf`, sugestão com nome real e guard clause na Célula 6.
- [x] Mover [`generate_hybrid_notebook.py`](file:///home/vvgfilhos/medhelp/scripts/_legado/python/generate_hybrid_notebook.py) para `scripts/_legado/python/` e atualizar [`README.md`](file:///home/vvgfilhos/medhelp/README.md).
- [x] Validação de laboratório (JSON + AST + suíte de testes unitários cobrindo todos os motores e casos de borda) e registro em [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md).

## FASE ANTERIOR: Refatoração & Correção de Bugs nos Pipelines Apps Script (`automacao-transcricoes` + `medhelp-flashcards`) — Concluído & Validado
- [x] Auditoria arquitetural (`workspace-analyst`) e forense (`refactor` + `medhelp-developer-core`) concluídas.
- [x] Especificação e ciclo V.L.A.E.G. documentados na Seção 24 de [`research.md`](file:///home/vvgfilhos/medhelp/research.md).
- [x] Refatorar `scripts/apps-script/automacao-transcricoes`:
  - [x] `GeminiClient.js`: reescrever fallback de recursivo para iterativo, compartilhar `tempoInicio`, retry em `429/500/502/503/504`, `try/catch` em `UrlFetchApp.fetch`, adicionar `safetySettings: BLOCK_NONE`, retornar `{ resultado, modeloUtilizado }`.
  - [x] `YouTubeCurator.js`: retornar `null` em falhas (nunca poluir `.md` do aluno), backoff na YouTube API, higienizar prompt OCANES (sem persona + com `[E]`), validar se `video_escolhido_id` pertence aos candidatos.
  - [x] `DriveManager.js`: restringir `obterArquivosTextoPendentes` a arquivos `.txt`, cachear pastas e evitar duplicata em `salvarResumo`.
  - [x] `Main.js`: adicionar `LockService`, Daisy-Chain trigger aos 4.5 min, `doPost` assíncrono com suporte a `WEBHOOK_SECRET`, usar `turmaDetectada` real, corrigir duração por arquivo, corrigir regex de `limparNomeArquivo` (`\b`, `[aa]`), e-mail HTML V.L.A.E.G.
  - [x] `Prompt.js` & `SheetsLogger.js` & `TurmaRouter.js`: higienizar placeholders e typo `"racicionio"`, adicionar `[E]` ao OSCE, registrar modelo real e cachear `Sheet` no `SheetsLogger`.
- [x] Refatorar `scripts/apps-script/medhelp-flashcards`:
  - [x] `Config.js` & `NamingUtils.js`: alinhar `gemini-3.8-flash`, corrigir `'endocrino'`, eliminar colisões (`ortopedia`/`pedia`, `onco`/`bronco`, `lacuna`/`lacunar`) com `\b`, blindar contagem de objetivos contra datas (`DD/MM`), separar prompts em `systemInstruction` + `userPrompt`.
  - [x] `GeminiAPI.js`: suportar `system_instruction`, `try/catch` em `UrlFetchApp.fetch`, aceitar `tempoInicio` do lote e retornar `{ texto, modeloUtilizado }`.
  - [x] `DriveUtils.js`: corrigir `saveMarkdownToFolder` + criar `resolveDestinoFolder` unificado, otimizar `getArquivosRecentes` com `searchFiles`, remover código morto (`saveMarkdown`).
  - [x] `Trigger_Resumos.js`: `try/catch` isolado por arquivo, `LockService`, Daisy-Chain trigger, deduplicação na subpasta correta (com fallback na raiz legada), usar `turmaDetectada`, duração por arquivo, contador de falhas e sleep condicional.
  - [x] `Trigger_Tutoria.js`: suporte bi-turma (`UNDB` + `CEUMA`), `try/catch` por PDF, validação de tamanho de PDF antes do Base64, troca atômica (só apagar consolidado antigo após sucesso completo do lote), `LockService` e Daisy-Chain.
  - [x] `Webhook.js`, `NotificationUtils.js`, `SheetsLogger.js`, `TurmaRouter.js`, `Setup.js`: `doPost` assíncrono com `WEBHOOK_SECRET`, e-mail HTML reportando sucessos e falhas, cache de `Sheet` + modelo real, limpeza de triggers órfãos.
- [x] Validação de laboratório:
  - [x] Verificação sintática (`node --check`) de todos os 19 arquivos `.js`.
  - [x] Suíte de 12 testes unitários e de integração em Node.js com mocks do Google Apps Script (100% aprovados).
- [x] Registrar histórico analítico em [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md).

## FASE ANTERIOR: Redesign Visual dos PDFs Premium (Editorial Contemporâneo) & Refactoring Defensivo — Concluído & Validado
- [x] Brainstorming e alinhamento de design concluídos via `/medhelp-brainstorming` com Understanding Lock aprovado pelo usuário.
- [x] Especificação e ciclo V.L.A.E.G. documentados na Seção 23 de [research.md](file:///home/vvgfilhos/medhelp/research.md).
- [x] Refatorar [`colab_gerador_pdf_premium.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/pdf-premium/colab_gerador_pdf_premium.ipynb):
  - [x] Célula 0: Atualizar Guardião de Versões sincronizado com GitHub.
  - [x] Célula 1: Atualizar Markdown com catálogo dos novos recursos do design editorial.
  - [x] Célula 2: Adicionar pacote de fontes `fonts-inter` no comando `apt-get`.
  - [x] Célula 3: Adicionar criação defensiva de `RESUMOS_DIR` (`os.makedirs(RESUMOS_DIR, exist_ok=True)`).
  - [x] Célula 4: Reformular `CSS_PREMIUM_TEMPLATE` com Playfair Display, Inter, tabelas executivas Verde Musgo (`#556B2F`) e blockquotes firmes.
  - [x] Célula 4: Aplicar refatoração defensiva em `mover_arquivo_com_retry` (remoção preventiva de destino existente para evitar `FileExistsError` no Google Drive FUSE).
  - [x] Célula 4: Injetar guarda de diretório em `processar_diretorio` caso `resumos_dir` não exista.
  - [x] Célula 4: Aprimorar regex de normalização para evitar duplicações de extensão (`.pdf.md`).
- [x] Validação de laboratório:
  - [x] Validação sintática AST em todas as células de código do notebook.
  - [x] Verificação de integridade do JSON do notebook.
- [x] Registrar histórico analítico em [system_log.md](file:///home/vvgfilhos/medhelp/system_log.md).
- [x] Commit e push para `origin main`.

## FASE ANTERIOR: Refatoração do Prompt de Resumo Enxuto (Conceitos + Tabelas + Conduta) — Concluído
- [x] Especificação e ciclo V.L.A.E.G. documentados na Seção 22 de [research.md](file:///home/vvgfilhos/medhelp/research.md).
- [x] Refatorar [Prompt.js](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/Prompt.js) com as diretrizes do usuário:
  - [x] Substituir título inicial por `## 1. Assuntos que vão cair na prova`.
  - [x] Remover completamente a seção `2. O que NÃO priorizar`.
  - [x] No Resumo Teórico, restringir o texto descritivo exclusivamente a `- **Conceito-chave:**` e estruturar todo o restante em **Tabelas Markdown de fácil leitura**.
  - [x] Substituir "Correlação clínica e conduta" por `## 3. Conduta` direta (`**Conduta Geral:**` + Tabela Se/Então).
  - [x] Remover completamente a seção `Erros Comuns e Armadilhas`.
- [x] Atualizar [Main.js](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/Main.js) para apontar diretamente para `SYSTEM_INSTRUCTION_TEORIA`.
- [x] Restaurar [Config.js](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/Config.js) removendo flags temporárias.
- [x] Registrar histórico analítico em [system_log.md](file:///home/vvgfilhos/medhelp/system_log.md).

## FASE ANTERIOR: Padronização Obrigatória do Sufixo "(resumo)" nos PDFs Premium (`colab_gerador_pdf_premium.ipynb`) - Concluído & Validado
- [x] Especificação técnica e ciclo V.L.A.E.G. documentados em `research.md`.
- [x] Refatorar a Célula 4 de `scripts/colab/pdf-premium/colab_gerador_pdf_premium.ipynb`:
  - [x] Implementar extração e normalização resiliente de nome (`re.sub` para desduplicar `(resumo)` existente).
  - [x] Forçar concatenação unívoca de ` (resumo).pdf` no `pdf_filename`.
  - [x] Substituir chamada `shutil.move` direta por `mover_arquivo_com_retry` com backoff no arquivamento.
  - [x] Atualizar descrição em markdown na Célula 1 documentando a padronização.
- [x] Validação de laboratório:
  - [x] Executar script de teste unitário sintético com casos de borda (arquivos sem sufixo, com sufixo em minúsculas, com sufixo maiúsculo, sem espaço antes dos parênteses).
  - [x] Validar sintaxe AST do código gerado no notebook `.ipynb`.
- [x] Atualizar Guardião de Versões (`VERSAO_LOCAL`).
- [x] Registrar histórico analítico de alterações em `system_log.md`.


## FASE ANTERIOR: Atualização de Conferências e Remoção de TBL no Portal (index.html) - Concluído & Validado
- [x] Especificação técnica e ciclo V.L.A.E.G. documentados em `research.md`.
- [x] Atualizar o link da pasta de Conferências para `https://drive.google.com/drive/u/0/folders/12d8cwaMFHzbPBJrMBJK4Mo1xfuLnOE0j` no bloco Outros de `index.html`.
- [x] Remover o subitem de TBL da lista de subpastas do bloco Outros, ajustando filtros e meta description.
- [x] Validar compatibilidade semântica, acessibilidade (`aria-label`), integridade da árvore HTML e rastreamento em `analytics.js`.
- [x] Registrar histórico analítico de alterações em `system_log.md`.
- [x] Criar commit semântico e realizar push para `origin main` (GitHub Pages).

## FASE ANTERIOR: Transição para o Módulo de Dor e Adição de OSCE em Habilidades Médicas (index.html) - Concluído & Validado
- [x] Especificação técnica e ciclo V.L.A.E.G. documentados em `research.md`.
- [x] Atualizar badge do módulo e meta description no `index.html` para "Módulo de Dor".
- [x] Atualizar bloco Tutoria com a pasta principal do Módulo de Dor e os Problemas 01, 02 e 03.
- [x] Adicionar o subgrupo OSCE com seu link do Drive no bloco de Habilidades Médicas.
- [x] Validar compatibilidade semântica, acessibilidade (`aria-label`), integridade da árvore HTML e rastreamento em `analytics.js`.
- [x] Registrar histórico analítico de alterações em `system_log.md`.
- [x] Criar commit semântico e realizar push para `origin main` (GitHub Pages).

## FASE ANTERIOR: Atualização do Bloco Flashcards com Cognitiva (NotebookLM) no Portal (index.html) - Concluído & Validado
- [x] Especificação técnica e ciclo V.L.A.E.G. documentados em `research.md`.
- [x] Substituir o item Lacuna Zero pelo caderno de flashcards de Cognitiva (`https://notebooklm.link.google/FZj81DdprGxO`) no bloco Flashcards de `index.html`.
- [x] Validar compatibilidade semântica, acessibilidade (`aria-label`), integridade da árvore HTML e rastreamento em `analytics.js`.
- [x] Registrar histórico analítico de alterações em `system_log.md`.
- [x] Criar commit semântico e realizar push para `origin main` (GitHub Pages).

## FASE ANTERIOR: Slides de Tutoria — ITU, Pielonefrite e Sepse (Gemini Canvas) - Concluído (Versão Resumida)
- [x] Mapear 4 Perguntas Norteadoras e gerar 14 slides objetivos (Tipos A–G) em `pessoal/geral/slides_tutoria_itu_pielonefrite_sepse.md`.

## FASE ANTERIOR: Unificação do Bloco Flashcards em Lacuna Zero no Portal (index.html) - Concluído & Validado
- [x] Especificação técnica e ciclo V.L.A.E.G. documentados em `research.md`.
- [x] Substituir o conteúdo de `.subpastas-lista` do bloco Flashcards em `index.html` deixando exclusivamente o link de Lacuna Zero (`https://notebooklm.link.google/aOaQN6cI1NYQ`).
- [x] Validar compatibilidade semântica, acessibilidade (`aria-label`), integridade da árvore HTML e rastreamento em `analytics.js`.
- [x] Registrar histórico analítico de alterações em `system_log.md`.
- [x] Criar commit semântico e realizar push para `origin main` (GitHub Pages).

## FASE ANTERIOR: Atualização do Link do Flashcard de TFC Cirúrgico no Portal (index.html) - Concluído & Validado
- [x] Especificação técnica e ciclo V.L.A.E.G. documentados em `research.md`.
- [x] Atualizar o link do caderno NotebookLM de TFC Cirúrgico para `https://notebooklm.link.google/Io3b1Z5d4mqf` no bloco Flashcards de `index.html`.
- [x] Validar compatibilidade semântica, integridade do HTML e consistência com `analytics.js`.
- [x] Registrar histórico analítico de alterações em `system_log.md`.
- [x] Criar commit semântico e realizar push para `origin main` (GitHub Pages).

## FASE ANTERIOR: Publicação dos Flashcards de TFC Clínico e TFC Cirúrgico no Portal (index.html) - Concluído & Validado
- [x] Especificação técnica e ciclo V.L.A.E.G. documentados em `research.md`.
- [x] Integrar os links dos cadernos NotebookLM de TFC Clínico e Cirúrgico no card Flashcards de `index.html`.
- [x] Validar compatibilidade semântica, acessibilidade (`aria-label`) e eventos no `analytics.js`.
- [x] Executar testes laboratoriais de integridade da árvore HTML.
- [x] Registrar histórico analítico de alterações em `system_log.md`.
- [x] Criar commit semântico e realizar push para `origin main` (GitHub Pages).

## FASE ANTERIOR: Geração de Slides de Tutoria — Meningites (Gemini Canvas / scientific-slides) - Concluído & Validado (Versão Resumida)
- [x] Mapear as 5 Perguntas Norteadoras da tutoria de Meningites e decompor em subtemas pedagógicos.
- [x] Aplicar o protocolo estrito do Gemini Canvas (Medhelp) com cabeçalho de renderização e arquétipos Tipo A a J.
- [x] Cumprir regras de densidade e síntese de alto impacto (16 slides objetivos, máx 2 H2, bullets telegráficos).
- [x] Gerar arquivo markdown consolidado `pessoal/geral/slides_tutoria_meningites.md` (16 slides essenciais).
- [x] Apresentar os slides estruturados ao usuário.

## FASE ANTERIOR: Refatoração Cirúrgica do Orquestrador Híbrido — Resolução Determinística de Offsets e Livros Digitais Multi-Partes (Concluído & Validado)
- [x] Especificar arquitetura de desacoplamento: LLM extrai páginas brutas e Python resolve offsets e limites físicos.
- [x] Refatorar Célula 3 (`_pedir_offset`): melhorar UX/instruções para livros digitais de volume único vs livros fatiados em partes (`_parte1`, `_parte2`, `_parte3`).
- [x] Refatorar Célula 5 (Motor):
  - [x] Implementar `resolver_arquivo_pdf` para pareamento resiliente de nomes de arquivos.
  - [x] Implementar `aplicar_offsets_deterministicos` com proteção self-healing contra offsets duplicados e suporte a múltiplos volumes.
  - [x] Aprimorar `validar_config` com relatórios ricos e alertas acionáveis.
- [x] Refatorar Célula 6 (`converter_notebooklm_para_json`):
  - [x] Atualizar `SYSTEM_PROMPT_CONVERSAO` removendo exigência de contas aritméticas pelo Gemini.
  - [x] Encadear pipeline pós-LLM com resolução determinística de arquivos e offsets + consolidação contígua.
- [x] Validação laboratorial:
  - [x] Validar sintaxe AST de todas as células do notebook.
  - [x] Executar simulação de teste com cenários de borda (livro digital parte 2 com offset negativo, páginas já físicas no leitor, livro com offset positivo).
- [x] Alinhamento estrito dos modelos Gemini da geração 3.x (`gemini-3.5-flash-lite`, `gemini-3.6-flash`, `gemini-3.5-flash`, `gemini-3.8-flash`) e expurgo definitivo de modelos legados (2.5, 2.0, 1.5).
- [x] Registrar histórico no `system_log.md`.


## FASE ANTERIOR: Curadoria & Fusão de Objetivos de Tutoria — Meningites (Orquestrador Híbrido) - Concluído
- [x] Mapear os 5 objetivos e identificar sobreposições de páginas e eixos conceituais (Protocolo pp. 8–25 e Harrison Cap. 138).
- [x] Transcrever e processar o áudio com as instruções de fusão do usuário (sub-objetivos tutoriais e modelo do Orquestrador).
- [x] Formatar a fusão primária (Objetivos 3 e 4) e alternativa (Objetivos 2, 3 e 4) no padrão estrito de input da Célula 4.
- [x] Validar offset do Protocolo (+1) e Harrison (0 - Digital).
- [x] Documentar no `research.md` e registrar no `system_log.md`.

## FASE ANTERIOR: Extrator de Sumário Digital — Microbiologia Tortora 12ª ed. (Concluído & Validado)
- [x] Refinar `preliminares_ignorar` em `scripts/python/extrair_sumario_digital.py` para ignorar seções pré-textuais editoriais (`iniciais`, `ficha catalográfica`, `ficha técnica`, `sobre os autores`, `sumário detalhado`).
- [x] Executar a extração no arquivo `Microbiologia Tortora 12. ed.pdf` em `~/Downloads/Livros - Sumário Digital/`.
- [x] Validar o arquivo gerado `Microbiologia Tortora 12. ed - Sumario_Digital.md` (42 tópicos, 5 partes, 28 capítulos + apêndices, páginas 23 a 962).
- [x] Registrar a execução e validação no `system_log.md` e `research.md`.

## FASE ANTERIOR: Refatoração do Orquestrador Híbrido (Célula 6.5 & Offsets Digitais) - Concluído & Validado
- [x] Diagnóstico da falha de offsets para Livros Digitais (`VERIFICAR_OFFSET`) e descompasso da Célula 6.5.
- [x] Brainstorming iterativo e alinhamento de decisões com o usuário (`medhelp-brainstorming`).
- [x] Confirmação do Understanding Lock (Decisões 1 a 4 aprovadas).
- [x] Refatorar Célula 5 (`CorteJSON`, `ObjetivoJSON`, `validar_config`, normalização NFC).
- [x] Refatorar Célula 6 (`SYSTEM_PROMPT_CONVERSAO` enxuto, remoção de fusão/offsets alucinados, consolidação determinística integrada).
- [x] Remover Célula 6.5 (Células 16 e 17 de Markdown e Código do subagente obsoleto).
- [x] Validar sintaxe AST de todas as células do `Orquestrador_Hibrido.ipynb`.
- [x] Teste laboratorial com o caso real do usuário (Objetivo 01 de PAC).
- [x] Registrar correções no `system_log.md`.

## FASE ANTERIOR: Refatoração & Correção PyAV 19.0.0 (`Transcribe.ipynb`) - Concluído & Validado
- [x] Implementar blindagem de dependências na Célula 1 (`"av<19"`).
- [x] Implementar Hotfix de Self-Healing em tempo de execução na Célula 4 para descartar `metadata_errors` em `av.open`.
- [x] Corrigir sintaxe e indentação do Guardião de Versão na Célula 0.
- [x] Atualizar banner do pipeline para v2.5 (CUDA + OCR + PyAV-Fix).
- [x] Validar sintaxe Python de todas as células do notebook via AST.
- [x] Registrar correções no `system_log.md`.

## FASE ANTERIOR: Extrator de Sumário Digital — Arquitetura 100% Genérica & CLI Global
- [x] Eliminar qualquer lógica hardcoded ou nomes de livros específicos em `scripts/python/extrair_sumario_digital.py`.
- [x] Preservar motor genérico para livros de 2 níveis (Abbas, Robbins, Junqueira completo) e tratados de 3 níveis (Harrison, Guyton).
- [x] Criar binário executável global `~/.local/bin/extrair_sumario_digital` no `$PATH` do usuário.
- [x] Processar `Histologia - Junqueira.pdf` (1.832 páginas, 228 tópicos) gerando `Histologia - Junqueira - Sumario_Digital.md`.
- [x] Registrar no `system_log.md` e atualizar `research.md`.

## FASE ANTERIOR: Atualização da Pasta-Mãe de Tutoria (Febre, Inflamação e Infecção) - Concluído & Validado
- [x] Atualizar o link `.pasta-header` do card Tutoria em `index.html` para `1vKNhlHaeWpFFtXXKLxuubL9P3Cy1_sm4`.
- [x] Validar integridade dos links de Problema 01 a 04.
- [x] Registrar alteração em `system_log.md`.

## FASE ANTERIOR: Limpeza Visual e Ativação do TBL no Portal (index.html) - Concluído & Validado
- [x] Remover tag "Nivelamento" de Lacuna Zero no card "Outros".
- [x] Remover tag "Gravações & Slides" de Conferências no card "Outros".
- [x] Converter "TBL — Team-Based Learning" para apenas "TBL" e ativar link do Drive (`1RE5uK-9Y9qGf73gmerAhBCY6T2egSzPD`).
- [x] Padronizar badges da seção Flashcards ("Em elaboração" e "Aguarde") para "Em breve".
- [x] Validar renderização e integridade do HTML.
- [x] Registrar correções e testes em `system_log.md`.

## FASE ANTERIOR: Crivo do Google Analytics & Dashboard Looker Studio (Item 15) - Concluído & Validado
- [x] Brainstorming iterativo e validação do Understanding Lock com o usuário (concluído em `research.md`).
- [x] Escolha da Abordagem 1: Padronização Universal no JS + Dashboard no Looker Studio.
- [x] Refatorar [`analytics.js`](file:///home/vvgfilhos/medhelp/analytics.js) com:
  - [x] Envio via `transport: 'beacon'` para blindar links externos do Drive contra perdas de requisição.
  - [x] Parâmetros canônicos do GA4 (`item_name`, `item_category`, `link_url`, `content_type`).
  - [x] Preservação de parâmetros legados (`nome_item`, `categoria_pai`, `url_destino`) para retrocompatibilidade.
  - [x] Detecção de intenção para itens placeholder (`click_item_em_breve`).
  - [x] Console logger elegante para depuração em tempo real no F12.
- [x] Fornecer guia prático passo a passo para:
  - [x] Cadastro das Dimensões Personalizadas no painel do GA4 (60 segundos).
  - [x] Conexão e criação do Dashboard no Google Looker Studio com ranking de materiais e padrões de horário.
- [x] Validação sintática do script (`node -c`) e registro detalhado em `system_log.md`.

## FASE ANTERIOR: Ajeitar o Portal (index.html) — Novo Módulo, Lacuna Zero, TBL e Conferências (Item 12) - Concluído & Validado
- [x] Especificação e arquitetura documentadas em `research.md`.
- [x] Backup de segurança do `~/index.html`, `~/styles.css` e `~/analytics.js`.
- [x] Atualização do Módulo Principal:
  - [x] Substituir "Manifestações Abdominais - Tutoria" por "Febre, Inflamação e Infecção - Tutoria".
  - [x] Inserir links de Problema 01 a 04 no Drive.
- [x] Refinamento Solicitado pelo Usuário: Bloco "Outros":
  - [x] Consolidar Lacuna Zero, Conferências e TBL como subtópicos do card/bloco **"Outros"**.
  - [x] Garantir que o cabeçalho "Outros" **não seja clicável** (`cursor: default;`), sendo apenas os subtópicos clicáveis.
  - [x] Ajustar o card de Tutoria para conter Problemas 01 a 04.
  - [x] Atualizar filtros e responsividade.
- [x] Otimização de Localização dos Arquivos:
  - [x] Centralizar/sincronizar os arquivos do site dentro de `medhelp/` e manter link/espelhamento com `~/` para eliminar barreiras de permissão do IDE.
- [x] Validação visual e registro em `system_log.md`.

## FASE ANTERIOR: Subcapa / Seção de Abertura com Índice de Subtópicos por Objetivo (Item 11) - Concluído & Validado
- [x] Análise técnica comparativa: Orquestrador Híbrido vs. Prompt do NotebookLM (Concluída em `research.md`).
- [x] Alinhamento com o usuário: Escolha por Integração na Capa (Página 1) como Dashboard de Estudo.
- [x] Implementação no Orquestrador Híbrido:
  - [x] Atualização do schema `ObjetivoJSON` com `subtopicos: list[str] | None = None`.
  - [x] Enriquecimento do prompt OCANES da Célula 6 para síntese determinística de 3 a 5 subtópicos curtos baseados na pergunta norteadora.
  - [x] Implementação do componente visual de checklist no ReportLab (`_build_study_checklist`) na Célula 5.
  - [x] Inclusão da seção na renderização da Capa (`gerar_capa`) e no preview do console da Célula 7.
- [x] Teste de laboratório com dados reais de objetivos médicos (ex: H. pylori) e validação de 1 página A4 no ReportLab.
- [x] Revisão e Refatoração Crítica (/refactor): sanitização de prompt, escape XML e blindagem de layout.
- [x] Registro em `system_log.md`.

## FASE ANTERIOR: Extrator de Sumário Digital para NotebookLM (Concluído & Validado)
- [x] Pesquisa técnica na web sobre limitações do parser de PDF do NotebookLM (descarta `/Outlines`).
- [x] Brainstorming iterativo e validação do Understanding Lock com o usuário.
- [x] Definição de arquitetura: extração de Capítulos H1 e Seções-Mãe H2 em `.md` via PyMuPDF.
- [x] Criação do script `extrair_sumario_digital.py` em `scripts/python/` com suporte a arquivo único e lote.
- [x] Execução e validação na pasta real do usuário (`~/Downloads/Livros - Sumário Digital`).
- [x] Refatoração e blindagem final do Prompt OCANES (v5) com proteção de nome de fonte PDF (N5) e prioridade de sumário.
- [x] Validação em produção pelo usuário: extração de Objetivos 1 e 2 do Abbas 9ª Ed. com 100% de paridade manual e sem fragmentação.
- [x] Registro final em `system_log.md`.

## FASE ANTERIOR: Engenharia de Prompts (NotebookLM) — Roteiro de Evidências v5 (Sem Offset & Curadoria Top-Down)
- [x] Diagnóstico comparativo entre roteiro manual do usuário e extração automática do NotebookLM.
- [x] Especificação e arquitetura da simplificação sem offset em `research.md`.
- [x] Eliminação completa da lógica de offset a pedido do usuário (sem esforço matemático manual).
- [x] Refatoração do Prompt OCANES (v5) com Busca Curatorial Top-Down e Consolidação de Seções-Mãe.
- [x] Registro técnico no `system_log.md` e entrega do prompt simplificado para cópia no Obsidian.

## FASE ANTERIOR: Publicação dos Flashcards da Cognitiva 02 no Portal Medhelp
- [x] Adicionar link dos Flashcards da Cognitiva 02 no bloco Flashcards de `~/index.html`.
- [x] Validar estrutura HTML, atributos de acessibilidade e integração com `analytics.js`.
- [x] Registrar alteração em `system_log.md` e validar persistência no repositório.

## FASE ANTERIOR: Engenharia de Prompts OCANES V3 para Flashcards do NotebookLM
- [x] Diagnóstico da falha de renderização no NotebookLM (geração de LaTeX `$ > 3 \text{ cm} $` e aglutinação de linhas).
- [x] Reversão da abordagem de CAIXA ALTA conforme solicitação expressa do usuário (retorno à capitalização natural).
- [x] Refatoração do prompt no padrão estrito OCANES ([O], [C], [A], [N], [E], [S]).
- [x] Teste de laboratório e simulação com os casos reais de vias biliares.
- [x] Atualização da skill `publicar-flashcards-notebooklm/SKILL.md` e artefatos de documentação.
