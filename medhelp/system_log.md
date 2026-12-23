# Log de Sistema - Medhelp

> **Histórico arquivado:** Entradas anteriores a 31/10/2026 foram preservadas integralmente em [`docs/historico/system_log_archive_2026.md`](file:///home/vvgfilhos/medhelp/docs/historico/system_log_archive_2026.md).

## 2026-12-23 — Refinamento Oficial iPad-First do Leitor de Flashcards (Minimalismo Radical)
- **Arquivos atualizados:** [`flashcards.html`](file:///home/vvgfilhos/flashcards.html), [`flashcards.css`](file:///home/vvgfilhos/flashcards.css), [`flashcards.js`](file:///home/vvgfilhos/flashcards.js)
- **Feedback aplicado (Polimento dos 10%):**
  1. **Eliminada a tela/aba intermediária de grupos:** o aluno clica no grupo direto no `index.html` (`?grupo=modular`, `?grupo=tfc`, etc.) e já cai no primeiro cartão. Se abrir `flashcards.html` sem parâmetro, entra direto no 1º grupo com abas discretas no topo.
  2. **Assuntos mais evidentes:** bloco dedicado `Assuntos` logo acima do cartão, com pílulas amplas que quebram linha naturalmente no iPad (`flex-wrap: wrap`) para seleção em 1 toque.
  3. **Remoção total de ruído visual e "cara de IA":** removidos hero, textos decorativos, botão *Reiniciar* da barra superior, rótulos redundantes (`Pergunta`/`Resposta`/`Origem`), legenda de atalhos, subtítulos de botões, rodapé e animações com blur.
  4. **Ergonomia para iPad:** cartão branco limpo com respiro amplo (`38px 40px`), fonte confortável (`1.38rem` na pergunta / `1.05rem` na resposta) e botões de toque altos (`min-height: 54px`: `Ver resposta` → `Revisar` / `Já sei`).
- **Validação:** `node --check` + teste do renderizador Markdown/XSS aprovados.

## 2026-12-23 — Protótipo do Leitor Nativo de Flashcards no Portal + Script Publicador (Item 26)
- **Arquivos criados:**
  - [`scripts/python/publicar_flashcards_site.py`](file:///home/vvgfilhos/medhelp/scripts/python/publicar_flashcards_site.py): compilador `.md` → `flashcards-data.json` + `flashcards-data.js` com escrita atômica e IDs determinísticos.
  - [`flashcards.html`](file:///home/vvgfilhos/flashcards.html), [`flashcards.css`](file:///home/vvgfilhos/flashcards.css), [`flashcards.js`](file:///home/vvgfilhos/flashcards.js) (raiz do GitHub Pages + symlinks em `medhelp/`).
  - Dados de teste compilados: [`flashcards-data.json`](file:///home/vvgfilhos/flashcards-data.json) e [`flashcards-data.js`](file:///home/vvgfilhos/flashcards-data.js) (3 grupos reais: `Modular` 90 cards, `TFC` 90 cards, `LHM` 39 cards = 219 flashcards).
- **Anomalia Interceptada em Laboratório & Correção:**
  - Durante a primeira compilação com os `.md` reais do acervo, os arquivos de `TFC` (`Cirrose`, `Gastrite`, `H. pylori`) foram ignorados (91 avisos) porque usam o formato legado `Q: ... / R: ...` em vez do delimitador `?`.
  - **Causa-raiz:** Parser inicial previa apenas o delimitador `?` do Obsidian Spaced Repetition.
  - **Correção aplicada:** Estendido `parse_obsidian_flashcards` em `publicar_flashcards_site.py` para suportar nativamente os 3 padrões (`Pergunta / ? / Resposta`, `Q:/R:` / `P:/R:` / `Q:/A:`, e inline `::`), reduzindo os avisos de 91 para 0 e elevando a extração para 219 cards íntegros em 3 grupos.
- **Validação de Laboratório:**
  - `node --check` em `flashcards.js` e `flashcards-data.js` aprovado.
  - Suíte Python (6/6 asserções) aprovada: 3 grupos, zero vazamento de `<!--SR:...-->`, frontmatter YAML, subseções `##`, deduplicação e todos os 3 formatos de card.
  - Suíte Node.js do renderizador Markdown aprovada: escape XSS seguro preservando operadores clínicos (`< 37,8 °C`, `> 1,5`), listas aninhadas, códigos inline e setas `→`.
  - `index.html` preservado intacto (produção protegida) até validação visual do protótipo pelo usuário.

## 2026-12-23 — Refatoração OCANES do Prompt de Flashcards de Resumos (Filtro Anti-Trivialidade / Foco em Prova)
- **Arquivo alterado:** [`medhelp-flashcards/Config.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/Config.js) (`PROMPTS.buildSystemPromptResumos`; `buildSystemPromptTutoria` preservado intacto)
- **Diagnóstico:** A cota rígida anterior (`entre 18 e 20`) e a ausência de hierarquia avaliativa/normas negativas forçavam o modelo a gerar flashcards aleatórios sobre comentários acessórios ou periféricos da aula para bater número.
- **Alterações Cirúrgicas:**
  1. Substituída cota rígida por faixa orientada a rendimento (**8 a 18 cards**, com instrução explícita de parar ao esgotar pontos cobráveis).
  2. Adicionada **Triagem por Prioridade Avaliativa** em 3 níveis (alinhada às seções do resumo: *Assuntos que vão cair na prova* + *Conduta* → *Diferenciais/Tabelas/Pontos de corte* → *Conceitos estruturantes*).
  3. Injetado **Filtro Binário de Testabilidade em Prova** no `[A]` e guardrails negativos explícitos no `[N]` contra curiosidades históricas, causos de consultório, logística, link de *Aula Sugerida*, repetições e perguntas autorreferentes ("segundo o professor").
  4. Atualizado `[E]` com 2 exemplos pareados (Diferencial laboratorial + Decisão de conduta Se/Então).
- **Validação:** `node --check` + 12 suítes laboratoriais aprovadas e simulação de teste de laboratório realizada.

## 2026-12-23 — Atualização Global da Cadeia Gemini para `gemini-3.8-flash` (Remoção do `gemini-3.5-flash` deprecado)
- **Arquivos alterados:**
  - [`automacao-transcricoes/Config.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/Config.js)
  - [`medhelp-flashcards/Config.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/Config.js)
  - [`Orquestrador_Hibrido.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/Orquestrador_Hibrido.ipynb) (inclui bump do Guardião para `2026-12-23T13:45:00Z`)
- **Motivação & Mudanças:**
  - Conforme a documentação oficial do Gemini API (`ai.google.dev`), `gemini-3.5-flash` foi oficialmente deprecado (com roteamento automático para versões mais novas) e `gemini-3.8-flash` é o modelo Flash estável mais atual (1M tokens de entrada / 65K de saída).
  - Padronizada a cascata em todos os projetos ativos para: primário `'gemini-3.8-flash'` → fallback `['gemini-3.6-flash', 'gemini-3.5-flash-lite']`.
- **Validação:** `node --check` nos dois `Config.js` e validação JSON + AST no `Orquestrador_Hibrido.ipynb`.

## 2026-12-23 — Auditoria e Refatoração Cirúrgica dos Notebooks Colab (`scripts/colab/`)
- **Arquivos alterados:**
  - [`Transcribe.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/Transcribe.ipynb), [`colab_gerador_pdf_premium.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/colab_gerador_pdf_premium.ipynb), [`Orquestrador_Hibrido.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/Orquestrador_Hibrido.ipynb)
  - [`README.md`](file:///home/vvgfilhos/medhelp/README.md), [`research.md`](file:///home/vvgfilhos/medhelp/research.md), [`task.md`](file:///home/vvgfilhos/medhelp/task.md)
  - Arquivado: `scripts/python/generate_hybrid_notebook.py` → [`scripts/_legado/python/generate_hybrid_notebook.py`](file:///home/vvgfilhos/medhelp/scripts/_legado/python/generate_hybrid_notebook.py)
- **Causas-Raiz Identificadas e Correções Aplicadas:**
  1. **Guardião de Versão (`timeout=5`, bump `2026-12-23T13:30:00Z`):** corrigido `NOME_ARQUIVO` quebrado (`pdf-premium/...` → `colab_gerador_pdf_premium.ipynb`), removido `import json` morto e adicionado diagnóstico local vs remoto nos 3 notebooks.
  2. **[`Transcribe.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/Transcribe.ipynb):**
     - **Contrato Webhook v2:** atualizado `acionar_webhook_gas` para aceitar `status in ('agendado', 'sucesso')`, enviar `WEBHOOK_SECRET` (opcional via Colab Secrets), aplicar `timeout=30`, tratar respostas HTML de erro, aguardar sync FUSE (`3s`) e impedir disparo duplo entre Célula 4 e Célula 5.
     - **Bi-Turma & NFC:** adicionado `ROUTER` (`UNDB`/`CEUMA`), normalizados todos os caminhos para NFC com `resolver_caminho_drive` (NFC/NFD fallback), validação de vírgulas em nomes de áudio (`AUDIOS_ORIGEM`) e remoção de `apt-get` duplicado na Célula 3.
     - **Memória, OCR & FUSE:** substituído `PyPDF2` por `pypdf` (1 chamada `extract_text()` por página), OCR seletivo página a página com `.close()` (elimina OOM em PDFs grandes), escrita atômica via `/tmp` + `fsync` + retry FUSE, cache inteligente de `_modelo_whisper` com fallback CPU em `(RuntimeError, ValueError, OSError)` e remoção de `DIR_TEMP` morto e outputs antigos.
  3. **[`colab_gerador_pdf_premium.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/colab_gerador_pdf_premium.ipynb):**
     - **Markdown & HTML seguros:** adicionado `corrigir_tabelas_soltas`, proteção contra alteração de blocos fenced ` ``` `, correção de `normalizar_indentacao_listas` (1 espaço → 4) e parser seguro de fluxos (`->`/`→`) com verificação de balanceamento de tags HTML e limite por passo.
     - **Integridade FUSE & Performance:** escrita atômica em `/tmp` com validação `>= 1024 bytes` antes de mover ao Drive, compilação única de `CSS` + `FontConfiguration` fora do loop, `apt-get update -qq`, ordenação determinística (`sorted`) e polimento CSS (`thead { display: table-header-group; }`, `hr`, `code`, `pre`, `orphans`/`widows`, escape de `MONITOR_NOME`).
  4. **[`Orquestrador_Hibrido.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/Orquestrador_Hibrido.ipynb):**
     - **Offsets & Consolidação:** corrigido bug matemático em `consolidar_cortes_contiguos` (imune a cortes fora de ordem com salto), preservado `paginas_originais` para idempotência em `recalibrar_config_offsets`, priorizado `_tentar_roteamento_partes` antes de inversão de sinal, importado `unicodedata`/`copy` na Célula 5 e adicionado cache de `PdfReader`/contagem de páginas.
     - **API, OCANES & PDF:** reordenado `GEMINI_FALLBACK_MODELS` (`gemini-3.5-flash` primeiro), relançamento imediato de `asyncio.CancelledError`, aborto em `403`/`API_KEY_INVALID`, `YOUTUBE_API_KEY` opcional na Célula 1, pool `httpx` + `YouTubeQuotaError` (403) + `html.unescape`, prompts OCANES sem personas nem `dQw4w9WgXcQ`, preservação de todas as páginas da capa, remoção de `_agrupar_cortes_para_capa`/parâmetros mortos, sanitização do nome do PDF, `formatar_paginas([])` seguro e sugestão de nome real em `validar_config`.
- **Validação de Laboratório:**
  - 100% dos 3 notebooks validados em JSON, normalização NFC estrita, Guardião de Versão e sintaxe AST em todas as células de código.
  - Suíte automatizada de testes unitários com mocks/dados sintéticos aprovada (100%) cobrindo webhook v2, OCR seletivo, escrita atômica, Markdown/tabelas/fluxos, offsets idempotentes, roteamento de partes, merge contíguo, capa multipágina, `CancelledError` e cota YouTube 403.

## 2026-12-23 — Auditoria e Refatoração Cirúrgica dos Pipelines Apps Script (`automacao-transcricoes` + `medhelp-flashcards`)
- **Arquivos alterados:**
  - `automacao-transcricoes`: [`Config.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/Config.js), [`Main.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/Main.js), [`GeminiClient.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/GeminiClient.js), [`DriveManager.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/DriveManager.js), [`YouTubeCurator.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/YouTubeCurator.js), [`Prompt.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/Prompt.js), [`SheetsLogger.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/SheetsLogger.js), [`TurmaRouter.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/TurmaRouter.js)
  - `medhelp-flashcards`: [`Config.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/Config.js), [`GeminiAPI.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/GeminiAPI.js), [`DriveUtils.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/DriveUtils.js), [`NamingUtils.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/NamingUtils.js), [`TurmaRouter.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/TurmaRouter.js), [`Trigger_Resumos.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/Trigger_Resumos.js), [`Trigger_Tutoria.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/Trigger_Tutoria.js), [`Webhook.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/Webhook.js), [`NotificationUtils.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/NotificationUtils.js), [`SheetsLogger.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/SheetsLogger.js), [`Setup.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/Setup.js)
- **Causas-Raiz Identificadas e Correções Aplicadas:**
  1. **Crash de lote no `medhelp-flashcards`:** `GeminiAPI.fetchWithRetry` lançava exceções não capturadas em `Trigger_Resumos.js` e `Trigger_Tutoria.js`. Isolado por item com `try/catch`, contador de falhas e log `ERRO_API`.
  2. **Perda de dados na Tutoria:** `_verificarDeduplicacao` apagava o consolidado anterior antes de gerar o novo e gravava parciais em caso de timeout. Corrigido com substituição atômica (só salva e substitui se 100% dos PDFs concluírem), guarda de 18 MB por PDF e expansão bi-turma (`UNDB` + `CEUMA`).
  3. **Subpastas quebradas + deduplicação (`DriveUtils.js`):** `saveMarkdownToFolder` passava `(subpastaNome, subpastaNome, idPastaRaiz)`, anulando criação de subpastas. Unificado em `resolveDestinoFolder` + `checkArquivoExistente` (com checagem retrocompatível na raiz legada) e busca indexada via `searchFiles`.
  4. **Resiliência de rede (`GeminiClient.js` + `GeminiAPI.js`):** eliminado reset de `startTime` na recursão (reescrito iterativamente com `tempoInicio` compartilhado do lote), adicionado `try/catch` em `UrlFetchApp.fetch`, retry em HTTP `429/5xx`, `safetySettings: BLOCK_NONE` em `automacao-transcricoes`, isolamento via `system_instruction` em `medhelp-flashcards` e atualização do modelo primário para `gemini-helium` (fallback `['gemini-3.8-flash', 'gemini-3.6-flash', 'gemini-3.5-flash-lite']`), removendo o descontinuado `gemini-3.5-flash`.
  5. **Poluição de saída (`YouTubeCurator.js`):** falhas e rejeições agora retornam `null` (nunca mensagens de aviso no Markdown do aluno), com retry na YouTube API, validação anti-alucinação do ID escolhido e prompt OCANES sem persona + com `[E]`.
  6. **Concorrência, Webhooks & Daisy-Chain:** adicionado `LockService.getScriptLock()`, `doPost` assíncrono via trigger one-shot com validação retrocompatível de `WEBHOOK_SECRET`, e Daisy-Chain Quota-Buster aos `4.5 min` em todos os orquestradores.
  7. **Classificação & Regex:** corrigido typo `'endocrino'`, colisões de substring (`ortopedia`/`pedia`, `onco`/`bronco`, `lacuna`/`lacunar`) com `\b`, filtro estrito `.txt` em `DriveManager.js`, roteamento efetivo por `turmaDetectada` e contagem de objetivos imune a datas `DD/MM`.
  8. **Observabilidade & Estilo V.L.A.E.G.:** corrigidos duração por arquivo, modelo real de fallback e cache de `Sheet` nos `SheetsLogger.js`, além de notificações HTML editoriais com alerta de falhas.
- **Validação de Laboratório:**
  - `node --check` aprovado nos 19 arquivos `.js` de ambos os projetos.
  - 12 suítes unitárias/integração com mocks do Google Apps Script executadas com 100% de aprovação.

## 2026-12-19 — Auditoria, Limpeza e Reorganização de Diretórios (`workspace-analyst`)
- **Arquivos/Pastas alterados:** [`README.md`](file:///home/vvgfilhos/medhelp/README.md), [`pessoal/README.md`](file:///home/vvgfilhos/medhelp/pessoal/README.md), [`pessoal/infra_pc/`](file:///home/vvgfilhos/medhelp/pessoal/infra_pc), [`.agents/skills/`](file:///home/vvgfilhos/medhelp/.agents/skills), [`scripts/_legado/`](file:///home/vvgfilhos/medhelp/scripts/_legado)
- **Ações Executadas (conforme aprovação do usuário):**
  1. **Remoção de resíduos (~43 MB liberados):** apagados `scratch/` (incluindo `backup-pre-rewrite.bundle`), `fix_notebooks.py` na raiz e 16 arquivos descartáveis em `scripts/colab/` (`apply_orq_prompts.py`, `bump_version*.py`, `extract_orq.py`, `fix_6_5.py`, `fix_json_parsing.py`, `log_append*.py`, `patch_notebook.py`, `remove_index.py`, `Orquestrador_Hibrido.ipynb.bak`, `orquestrador_cells.txt`, `test_outline*.pdf`), além de `scripts/python/__pycache__`.
  2. **Reorganização pessoal:** criada [`pessoal/infra_pc/`](file:///home/vvgfilhos/medhelp/pessoal/infra_pc) centralizando `relatorio-ram-m93p.md`, `guia_upgrade_ram_m93p.md` e `otimizar_ram.sh`.
  3. **Promoção de skills:** movidas as 6 skills acadêmicas (`criar-flashcards`, `elaborar-questoes-prova`, `estrategista-intervencao-5w2h`, `resumo-tutoria`, `roteiro-osce-lhm`, `roteiro-rco`) de `pessoal/.agents/skills/` para [`.agents/skills/`](file:///home/vvgfilhos/medhelp/.agents/skills) para ativação automática no Antigravity.
  4. **Arquivamento de legados:** movidos para [`scripts/_legado/`](file:///home/vvgfilhos/medhelp/scripts/_legado) os módulos fora do fluxo principal (`ambulatorio-soap/`, `Roteiro_Tutoria.ipynb`, `Trigger_Colab.py`, `orquestrador_academico.py`, `orquestrador_tutoria.py`, `fix_toc.py`, `update_notebooks.py`).
  5. **Documentação e Memória:** preenchido [`README.md`](file:///home/vvgfilhos/medhelp/README.md), atualizado [`pessoal/README.md`](file:///home/vvgfilhos/medhelp/pessoal/README.md), generalizada a Constituição ([`gemini.md`](file:///home/vvgfilhos/medhelp/gemini.md)), renomeado `docs/Modelo-de-Negocio.md` e arquivadas entradas antigas de `research.md` e `system_log.md` em [`docs/historico/`](file:///home/vvgfilhos/medhelp/docs/historico).
  6. **Refino adicional (Rodada 2):** corrigido `GDRIVE_OAUTH_PATH` em `~/.gemini/config/mcp_config.json`; removidos `scripts/mcp_servers/` (~316 MB), `scripts/sync_mcp.ps1`, `.venv/` vazio, pasta fantasma `medhelp/.git/`, branch mergeada `teste-guia-alto-rendimento` e patches soltos `modify_notebook*.py` na Home; renomeada `pessoal/geral/` para [`pessoal/faculdade/`](file:///home/vvgfilhos/medhelp/pessoal/faculdade) (recebendo `abdome_agudo.pptx`, com atualização de `compilar_anki.py` e `guia_upgrade_ram_m93p.md`); consolidado `pessoal/datasus_r/setup_packages.R` (com `rfsaldanha/microdatasus`); atualizados `.agents/mcp.json`, `requirements.txt` e `.gitignore`.

## 2026-10-31 — Redesign Visual Editorial Contemporâneo dos PDFs Premium (WeasyPrint)
- **Arquivos:** [`colab_gerador_pdf_premium.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/pdf-premium/colab_gerador_pdf_premium.ipynb), [`research.md`](file:///home/vvgfilhos/medhelp/research.md), [`task.md`](file:///home/vvgfilhos/medhelp/task.md)
- **Contexto e Motivação:**
  - Após brainstorming e aprovação via Understanding Lock, os PDFs de resumos de transcrições ganharam uma identidade editorial contemporânea inspirada em periódicos médicos modernos.
  - O estilo anterior (Roboto com bordas de tabela pretas simples) foi substituído por uma tipografia serifada de alto padrão e tabelas executivas que combinam com os novos resumos focados em conceitos e tabelas.
- **Modificações Pontuais Realizadas:**
  1. **Tipografia Editorial:**
     - Títulos (`h1`, `h2`, `h3`, `h4`): Playfair Display com serifa acadêmica e imponente.
     - Corpo e Tabelas: Inter geométrica moderna em 10pt/line-height 1.6 para máxima legibilidade.
     - Título principal (`h1`): 20pt `#1a1a1a` com linha de destaque em Verde Musgo (`1.5pt solid #556B2F`).
     - Títulos secundários (`h2`): 13.5pt em Verde Musgo (`#556B2F`) com linha base sutil `#e2e8f0`.
  2. **Tabelas Executivas de Alto Contraste:**
     - Cabeçalho (`th`): Fundo sólido em Verde Musgo (`#556B2F`), tipografia Inter 9pt sem serifa, texto em branco puro (`#ffffff`) com padding confortável `7pt 10pt`.
     - Zebra Striping: Linhas pares em `#f9faf8` e ímpares em `#ffffff` para conforto visual ao ler tabelas densas.
     - Divisórias: Linhas suaves `#e2e8f0` entre linhas (`td`).
  3. **Box de Conduta Clínica (`blockquote`):**
     - Borda esquerda encorpada de `3pt solid #556B2F`, fundo pastel suave `#f8faf7`, cantos `0 4pt 4pt 0` e texto regular sem itálico apagado.
  4. **Resiliência e Dependências:**
     - Injeção de `@import url(...)` do Google Fonts no CSS.
     - Adição do pacote `fonts-inter` via `apt-get` no Colab para garantir renderização local.
     - Bump do Guardião de Versões sincronizado com GitHub.
  5. **Refatoração Cirúrgica & Self-Healing (Refactor / Medhelp-Developer-Core):**
     - `os.makedirs(RESUMOS_DIR, exist_ok=True)` adicionado na Célula 3 para evitar `FileNotFoundError`.
     - Guarda de diretório injetada em `processar_diretorio` com criação automática caso o diretório não exista.
     - `mover_arquivo_com_retry`: remoção preventiva de arquivo de destino pré-existente antes de `shutil.move`, blindando contra falhas de `FileExistsError` no Google Drive FUSE.
     - Regex de desduplicação de nome aprimorada para `re.sub(r'(\.[Pp][Dd][Ff])?\.[Mm][Dd]$', '', filename)` para evitar artefatos em arquivos renomeados.
- **Validação de Laboratório:**
  - Validação de integridade sintática Python AST em todas as células de código do notebook.
  - Verificação de parsing do formato JSON do notebook.

## 2026-10-31 — Refatoração do Prompt de Transcrições para Formato Enxuto (Conceitos + Tabelas + Conduta)
- **Arquivos:** [`Prompt.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/Prompt.js), [`Config.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/Config.js), [`Main.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/Main.js), [`research.md`](file:///home/vvgfilhos/medhelp/research.md), [`task.md`](file:///home/vvgfilhos/medhelp/task.md)
- **Contexto e Motivação:**
  - Após revisão do usuário, abandonou-se a divisão rígida em "Páginas 1 e 2" e retornou-se à topologia do resumo clássico com podas severas para deixá-lo enxuto e estritamente visual.
- **Modificações Pontuais Realizadas:**
  1. **Seção 1:** Título alterado para `## 1. Assuntos que vão cair na prova`.
  2. **Remoção de "O que NÃO priorizar":** Extirpado completamente da instrução e da saída.
  3. **Resumo Teórico Focado em Conceitos e Tabelas:** Texto descritivo limitado ao `Conceito-chave` em bullets curtos; todo o desdobramento mecânico/fisiopatológico foi forçado obrigatoriamente para **Tabelas Markdown de fácil leitura**.
  4. **Seção de Conduta Direta:** Removida a introdução de "Correlação clínica", mantendo a seção `## 3. Conduta` com `Conduta Geral` e a `Tabela de Resolução Rápida (Se/Então)`.
  5. **Remoção de "Erros Comuns e Armadilhas":** Extirpado completamente da instrução e da saída.
- **Validação:**
  - Sintaxe JS validada, compatibilidade garantida com o ecossistema Google Apps Script.

## 2026-10-31 — Implementação do Guia de Alto Rendimento / Foco Radical em Prova (2 Páginas Reversível)
- **Arquivos:** [`Prompt.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/Prompt.js), [`Config.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/Config.js), [`Main.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/Main.js), [`research.md`](file:///home/vvgfilhos/medhelp/research.md), [`task.md`](file:///home/vvgfilhos/medhelp/task.md)
- **Contexto e Motivação:**
  - O formato legado de resumos teóricos em tópicos densos (5 a 6 páginas em PDF) vinha sofrendo rejeição pelos estudantes, que priorizam estudar pelos slides de aula.
  - Implementou-se a estratégia "Cavalo de Troia": o resumo agora é um **Guia de Alto Rendimento (Foco Radical em Prova)** de exatamente 2 páginas, projetado para servir como abertura/capa antes dos slides da aula.
- **Arquitetura de Dupla Camada de Reversão:**
  - **Camada Git:** Criada e ativada a branch dedicada `teste-guia-alto-rendimento`. A qualquer momento, o usuário pode retornar ao estado anterior com `git checkout main`.
  - **Camada de Configuração (Feature Flag):** Em `Config.js`, adicionada a chave `MODO_RESUMO: 'GUIA_PROVA'`. Para voltar ao resumo legado de 6 páginas, basta alterar para `'TEORIA_COMPLETA'`.
- **Engenharia de Prompt (Framework OCANES):**
  - Prompt clássico preservado em `SYSTEM_INSTRUCTION_TEORIA_LEGADO`.
  - Novo prompt `SYSTEM_INSTRUCTION_GUIA_PROVA` implementado com teto rígido de 2 páginas:
    - **Página 1:** Foco Avaliativo & Probabilidade de Cobrança, Modelos de Questão & Pegadinhas do Docente, e Caso Clínico da Aula / Erro Prático.
    - **Página 2:** Tabela Comparativa / Diagnóstico Diferencial, Tabela de Resolução Rápida (Se/Então), e Armadilhas Fatais (*Conceito A NÃO É Conceito B*).
  - Marcador de quebra física de página injetado: `<div style="page-break-before: always;"></div>` e `---`.
- **Validação de Laboratório:**
  - Simulação realizada com a transcrição real da aula de Dengue (1h 05m), gerando o artefato de teste [`Conferencia_Dengue_Guia_Laboratorio.md`](file:///home/vvgfilhos/medhelp/scratch/Conferencia_Dengue_Guia_Laboratorio.md).
  - Resultado: Redução de ~65% nos tokens de saída, resposta rápida e enquadramento cirúrgico em 2 páginas.

