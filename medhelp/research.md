# Especificações e Pesquisas — Medhelp

> **Histórico arquivado:** Seções anteriores (0 a 20) foram preservadas integralmente em [`docs/historico/research_archive_2026.md`](file:///home/vvgfilhos/medhelp/docs/historico/research_archive_2026.md).

## 21. Brainstorming & Decision Log: Guia de Alto Rendimento / Foco Radical em Prova (Item 21)

### 21.1 Diagnóstico do Problema & Hipótese Central
- **Problema Observado:** Os resumos teóricos gerados a partir de transcrições de aulas (formato atual em PDF com 5 a 6 páginas) não estão sendo consumidos pelos alunos. A turma possui forte apego visual aos slides de aula e rejeita textos longos ou listas extensas de tópicos.
- **Hipótese Solucionadora ("Cavalo de Troia"):** O aluno sempre procurará e abrirá os slides da aula. Ao posicionar um **Guia Ultracondensado de 2 Páginas (Foco Radical em Prova)** como a capa/abertura obrigatória desse PDF de slides, o aluno consome a síntese da aula e o direcionamento de prova imediatamente antes de ver os slides.
- **Independência de Slides:** A IA não depende de arquivos de slides para produzir o Guia de 2 páginas. Quando a aula não tiver slides, o Guia funciona de forma autônoma e completa.

### 21.2 Decision Log (Brainstorming Validado)
- **Decisão 1 (Formato do Material):** Adoção do **Guia Visual Ultracondensado (1 a 2 páginas)** em substituição ao resumo teórico denso de 6 páginas.
  - *Alternativas consideradas:* Deck completo de Flash-Slides Sintéticos 16:9 gerados por IA; Baralhos puros de Flashcards do professor; Resumo tradicional com novo estilo visual.
  - *Motivo da escolha:* O Guia Ultracondensado consome 65% menos tokens de saída, gera menos risco de timeout no GAS, lê-se em menos de 2 minutos e é versátil para qualquer matéria.
- **Decisão 2 (Estratégia de Merge e Distribuição):** Geração do Guia de 2 páginas como PDF independente e **merge manual** subsequente com os slides da aula (via iLovePDF ou similar).
  - *Alternativas consideradas:* Merge automatizado via bibliotecas PDF em Apps Script (rejeitado por alto risco de quebra, limites de memória e dependência de formato dos slides).
  - *Motivo da escolha:* Mantém a automação leve e robusta, e dá controle total ao usuário sobre slides em PPTX, PDF ou fotos.
- **Decisão 3 (Abordagem de Conteúdo — Foco Radical em Prova):**
  - **Página 1 ("Tudo o que pode cair na prova e como cai"):**
    - Mapeamento hierárquico dos temas por probabilidade de cobrança (com ênfase expressa do professor).
    - Modelos de questão e pegadinhas de cobrança.
    - O caso clínico real ou discussão trazida pelo professor em sala (com lição de conduta e erro cometido).
  - **Página 2 ("Tabelas & Armadilhas Conceituais Puras"):**
    - Tabelas comparativas/diferenciais (diferença entre patologias, marcadores ou fármacos lado a lado).
    - Seção de armadilhas conceituais: *"Conceito A NÃO É Conceito B"*.
  - *Motivo da escolha:* Responde diretamente à dor do estudante de medicina (passar na prova e fixar condutas clínicas cruciais sem perda de tempo).
- **Decisão 4 (Métricas de Performance e Custos):**
  - Tokens de entrada: ~14.000 tokens (1h de áudio).
  - Tokens de saída: ~800 a 1.200 tokens (redução drástica frente aos 3.500 anteriores).
  - Tempo de resposta da API Gemini: 5 a 8 segundos.
  - Custo por aula: < R$ 0,01.

### 21.3 Estado Atual do Ciclo
- **Understanding Lock:** Aprovado e travado pelo usuário em 30/10/2026.
- **Status:** Substituído pelo modelo de Resumo Enxuto (Item 22).

---

## 22. Especificação: Refatoração do Prompt de Transcrições para Formato Enxuto (Item 22)

### 22.1 Diagnóstico & Solicitação do Usuário
- **Feedback:** O usuário rejeitou a divisão rígida em "Página 1 e Página 2" do experimento anterior e solicitou o retorno à estrutura base do resumo clássico com podas severas para torná-lo significativamente mais enxuto e visual.
- **Diretrizes Exatas do Usuário:**
  1. **Seção 1:** Substituir "Foco Principal da Aula" por **"1. Assuntos que vão cair na prova"**.
  2. **Eliminação de Exclusões:** Remover integralmente a seção **"O que NÃO priorizar"**.
  3. **Resumo Teórico Estruturado:** Focar o texto puramente nos **conceitos-chave** e converter todo o restante (mecanismos, fisiopatologia, parâmetros e diferenciais) em **Tabelas Markdown de fácil leitura**.
  4. **Conduta Direta:** Remover a seção prolixa de "Correlação clínica" e manter exclusivamente uma seção direta de **"3. Conduta"** (com Conduta Geral e Tabela Se/Então).
  5. **Eliminação de Armadilhas Acessórias:** Remover integralmente a seção **"Erros Comuns e Armadilhas"**.
- **Resultado Estrutural:** O resumo reduz-se estritamente a 3 seções magnas de altíssimo rendimento visual.

### 22.2 Ciclo V.L.A.E.G.
1. **Visão (V):**
   - Entrada: `TRANSCRIÇÃO_DA_AULA_EM_TEXTO_BRUTO` e `CONTEÚDO_DOS_SLIDES_EM_TEXTO` (opcional).
   - Saída: Markdown canônico estruturado em apenas 3 blocos:
     - `## 1. Assuntos que vão cair na prova`
     - `## 2. Resumo Teórico` (Subtópicos com `- **Conceito-chave:**` + Tabelas Markdown de mecanismos/fisiopatologia)
     - `## 3. Conduta` (`**Conduta Geral:**` + `### Tabela de Resolução Rápida (Se/Então)`)
2. **Link (L):**
   - Invocação da Gemini API em Google Apps Script mantendo total resiliência via `GeminiClient.js` e Exponential Backoff.
3. **Arquitetura (A):**
   - `scripts/apps-script/automacao-transcricoes/Prompt.js`: `SYSTEM_INSTRUCTION_TEORIA` reescrito sob o framework OCANES eliminando seções mortas e forçando o modelo mental de "Conceito em 1 linha + Todo o resto em tabela".
   - `Main.js`: Despacho direto `const promptAplicado = ehPratica ? SYSTEM_INSTRUCTION_OSCE : SYSTEM_INSTRUCTION_TEORIA`.
   - `Config.js`: Retorno à configuração canônica limpa.
4. **Estilo (E):**
   - Altíssima escaneabilidade visual: erradicação de listas intermináveis de sub-bullets aninhados.
   - Uso de tabelas Markdown limpas, negrito para termos técnicos centrais e setas inline (`->`) para cascatas fisiológicas rápidas dentro de células.
5. **Gatilho (G):**
   - Validação sintática local e atualização de `task.md` e `system_log.md`.

---

## 23. Especificação: Redesign Visual dos PDFs Premium (Editorial Contemporâneo com WeasyPrint)

### 23.1 Diagnóstico & Oportunidade
- **Contexto:** Com a migração do prompt para um formato mais enxuto e fortemente fundamentado em tabelas e conceitos, o visual padrão em Roboto com tabelas simples de borda preta carecia de distinção editorial.
- **Objetivo Visual:** Elevar o nível estético dos PDFs gerados no Colab (`colab_gerador_pdf_premium.ipynb`) para um visual de revista científica / editorial médico contemporâneo de alto impacto.

### 23.2 Ciclo V.L.A.E.G.
1. **Visão (V):**
   - Entrada: Arquivos Markdown gerados pelo pipeline de transcrições com títulos H1/H2/H3, tabelas conceituais e boxes de conduta (`blockquote`).
   - Saída: PDFs diagramados em tamanho A4 com tipografia hierarquizada e tabelas executivas de alto contraste.
2. **Link (L):**
   - Importação remota segura do Google Fonts via `@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Playfair+Display:ital,wght@0,600;0,700;0,800;1,600&display=swap')`.
   - Pacote `fonts-inter` adicionado preventivamente ao comando `apt-get` no Colab para resiliência local.
3. **Arquitetura (A):**
   - `colab_gerador_pdf_premium.ipynb`:
     - Célula 0: Atualização do `VERSAO_LOCAL = "2026-10-31T17:30:00Z"`.
     - Célula 1: Atualização da descrição em Markdown catalogando os novos recursos de design.
     - Célula 2: Inclusão de `fonts-inter` na instalação do sistema operacional.
     - Célula 4: Reformulação completa do `CSS_PREMIUM_TEMPLATE`.
4. **Estilo (E):**
   - **Tipografia:**
     - Títulos (`h1`, `h2`, `h3`, `h4`): Playfair Display com serifa editorial elegante.
     - Corpo do texto (`body`, `p`, `li`, `table`): Inter geométrica moderna, tamanho 10pt, entrelinha 1.6, cor `#2c3e50`.
     - Título principal (`h1`): 20pt `#1a1a1a`, com destaque sublinhado em Verde Musgo (`1.5pt solid #556B2F`).
     - Títulos de seção (`h2`): 13.5pt `#556B2F` (Verde Musgo) com linha divisória sutil `#e2e8f0`.
   - **Tabelas Executivas de Alto Contraste:**
     - Cabeçalhos (`th`): Fundo sólido em Verde Musgo (`#556B2F`), texto em branco puro (`#ffffff`), padding confortável `7pt 10pt` e cantos executivos.
     - Células (`td`): Padding `7pt 10pt`, borda inferior suave `#e2e8f0`.
     - Zebra Striping: Linhas pares com fundo pastel `#f9faf8` e linhas ímpares com fundo branco.
   - **Box de Conduta Clínica (`blockquote`):**
     - Borda esquerda de destaque em Verde Musgo (`3pt solid #556B2F`), fundo pastel areia/oliva (`#f8faf7`), padding `10pt 14pt`, cantos `0 4pt 4pt 0` e texto em peso normal sem itálico apagado.
5. **Gatilho (G):**
   - Validação da árvore sintática AST das células Python do notebook.
   - Sincronização via Git commit e push para o GitHub.

---

## 24. Auditoria & Refatoração Cirúrgica dos Pipelines Apps Script (`automacao-transcricoes` + `medhelp-flashcards`)

### 24.1 Diagnóstico Consolidado
Auditoria completa nos módulos `scripts/apps-script/automacao-transcricoes` e `scripts/apps-script/medhelp-flashcards` identificou 15 pontos críticos/altos/médios envolvendo resiliência, integridade de dados, concorrência, classificação de domínio e conformidade OCANES/V.L.A.E.G.:
1. **Crash de lote no `medhelp-flashcards`:** `GeminiAPI.fetchWithRetry` lança exceções que não eram capturadas em `Trigger_Resumos.js` e `Trigger_Tutoria.js`, abortando lotes inteiros e silenciando logs.
2. **Perda de dados na Tutoria (`Trigger_Tutoria.js`):** exclusão antecipada (`setTrashed(true)`) do consolidado anterior antes da geração e gravação de parciais com nome completo em caso de timeout.
3. **Subpastas e deduplicação (`DriveUtils.js` + `Trigger_Resumos.js`):** `saveMarkdownToFolder` passava `(subpastaNome, subpastaNome, idPastaRaiz)`, anulando criação de subpastas e desacoplando a verificação de duplicata do destino real.
4. **Timeout e resiliência de rede (`GeminiClient.js` + `GeminiAPI.js`):** reset de `startTime` na recursão de fallback, ausência de retry em HTTP `500/502/504`, `UrlFetchApp.fetch` sem `try/catch`, orçamento de rede desconectado de `tempoInicio` do orquestrador e ausência de `safetySettings: BLOCK_NONE` em `automacao-transcricoes`.
5. **Poluição de saída (`YouTubeCurator.js`):** mensagens de erro interno retornadas como `blockquote` Markdown no topo do resumo entregue ao aluno.
6. **Concorrência & Webhook síncrono:** ausência de `LockService`, `doPost` executando pipelines longos de forma síncrona (risco de timeout HTTP de 60s), ausência de autenticação opcional via `WEBHOOK_SECRET` e ausência de Daisy-Chain Quota-Buster.
7. **Classificação & Regex:** typo `'endrocrino'`, colisões de substring (`'pedia'` capturando `'ortopedia'`, `'onco'` capturando `'bronco*'`, `'lacuna'` mutilando `'Infarto Lacunar'`), filtro frouxo `application/octet-stream` em `DriveManager.js`, e `turmaDetectada` ignorada após checagem de quarentena.
8. **Observabilidade, OCANES e Performance:** duração acumulada em vez de por arquivo, modelo real de fallback ocultado no `SheetsLogger`, `Trigger_Tutoria.js` restrito à UNDB, `system_instruction` não isolada em `medhelp-flashcards`, `searchFiles` não utilizado em `getArquivosRecentes` e e-mails sem alerta de falha nem HTML rico V.L.A.E.G.

### 24.2 Ciclo V.L.A.E.G.
1. **Visão (V):** Preservar 100% do comportamento funcional esperado (entradas `.txt`/`.md`/`.pdf`, saídas `.md` por turma/categoria, logs em Sheets e notificações), eliminando crashes, perda de dados, duplicações e classificações errôneas.
2. **Link (L):** Autenticação retrocompatível via `WEBHOOK_SECRET` (se configurada em `ScriptProperties`, validada em `doPost` e enviada em `acionarWebhookFlashcards`), proteção `LockService.getScriptLock()` e `safetySettings: BLOCK_NONE` em ambos os clientes Gemini.
3. **Arquitetura (A):**
   - `automacao-transcricoes`: cliente iterativo em `GeminiClient.js` retornando `{ texto, modeloUtilizado }`, `YouTubeCurator.js` retornando `null` em falhas + validação de ID + retry, `DriveManager.js` estrito a `.txt` + dedup no `salvarResumo`, `Main.js` com `LockService`, Daisy-Chain trigger, `doPost` assíncrono e roteamento consistente por `turmaDetectada`.
   - `medhelp-flashcards`: `GeminiAPI.js` usando `system_instruction` + orçamento compartilhado + retorno `{ texto, modeloUtilizado }`, `DriveUtils.js` com `resolveDestinoFolder` unificado e `searchFiles`, `Trigger_Resumos.js` e `Trigger_Tutoria.js` (bi-turma) com `try/catch` isolado por item, troca atômica na Tutoria, `LockService`, Daisy-Chain e checagem de tamanho de PDF.
   - `NamingUtils.js` & `Config.js`: correção de `'endocrino'`, matching com fronteira de palavra (`\b`), alinhamento de `gemini-3.8-flash` e cálculo de objetivos de tutoria imune a datas (`DD/MM`).
4. **Estilo (E):** Relatórios de e-mail em HTML editorial (tema Verde Musgo `#556B2F` + alerta visual em falhas) em ambos os módulos e prompts OCANES higienizados sem placeholders manuais nem personas.
5. **Gatilho (G):** `doPost` desacoplado via trigger one-shot (`after(1000)`), Daisy-Chain Quota-Buster (`after(60000)`) com limpeza automática de triggers órfãos, e validação laboratorial em Node.js com mocks GAS.

---

## 25. Auditoria & Refatoração Cirúrgica dos Notebooks Colab (`scripts/colab/`)

### 25.1 Diagnóstico Consolidado
Auditoria arquitetural (`/workspace-analyst`) e de código (`/refactor`) nos 3 notebooks ativos (`Transcribe.ipynb`, `colab_gerador_pdf_premium.ipynb`, `Orquestrador_Hibrido.ipynb`) revelou falhas críticas de integração com o GAS recém-refatorado, bugs matemáticos/lógicos, riscos de OOM/corrupção no Drive FUSE e violações de OCANES:
1. **Contrato de Webhook quebrado (`Transcribe.ipynb` ↔ `automacao-transcricoes/Main.js`):** `doPost` agora retorna `status: "agendado"` e suporta `WEBHOOK_SECRET`; o notebook ainda espera `status == "sucesso"`, não envia `token`, não usa `timeout`, não trata resposta HTML e dispara o webhook duas vezes em "Executar tudo" (Células 4 e 5).
2. **Alinhamento Bi-Turma + Unicode NFD (`Transcribe.ipynb`):** falta `ROUTER` (`UNDB`/`CEUMA`), strings literais de caminho estão em Unicode NFD (risco de pastas duplicadas no Drive FUSE), OCR renderiza todo o intervalo `[min, max]` em 200 DPI (risco de OOM), `PyPDF2` obsoleto + `extract_text()` duplicado, cache `_modelo_whisper` não invalida se o modelo mudar e fallback CPU ignora `ValueError`/`OSError`.
3. **Guardião de Versão, FUSE e Markdown (`colab_gerador_pdf_premium.ipynb`):** `NOME_ARQUIVO` aponta para `pdf-premium/...` (404), `write_pdf` grava direto no FUSE sem escrita atômica (PDF corrompido de 0 bytes leva ao arquivamento do `.md`), `estilizar_fluxos_html` quebra tags HTML aninhadas e ignora `→`, falta `corrigir_tabelas_soltas` e proteção de blocos fenced, `normalizar_indentacao_listas` falha com 1 espaço, falta `apt-get update -qq`, CSS recompilado em loop e falta `thead { display: table-header-group; }`.
4. **Offsets, OCANES, Capa e API (`Orquestrador_Hibrido.ipynb`):** `consolidar_cortes_contiguos` funde cortes em ordem reversa com salto de páginas (`pags_ant[-1] + 1 >= pags_atu[0]`), `recalibrar_config_offsets` reaplica offset sem preservar `paginas_originais`, inversão de sinal testada antes de `_tentar_roteamento_partes`, `writer.add_page(capa.pages[0])` trunca capas multipágina, `call_gemini` engole `asyncio.CancelledError` e inicia pelo `flash-lite`, `YOUTUBE_API_KEY` crasha Célula 1 quando ausente, `buscar_youtube` silencia HTTP 403 e sofre double-escaping de entidades HTML, prompts da Célula 5 violam OCANES (personas + `dQw4w9WgXcQ`), `unicodedata` não importado na Célula 5, `formatar_paginas([])` dá `IndexError` e falta cache de `PdfReader`.
5. **Gerador Legado:** `scripts/python/generate_hybrid_notebook.py` está defasado e ameaça sobrescrever `Orquestrador_Hibrido.ipynb`.

### 25.2 Ciclo V.L.A.E.G.
1. **Visão (V):** Preservar 100% dos fluxos operacionais (transcrição GPU + OCR + webhook, PDFs editoriais WeasyPrint e tutoria PBL com capa minimalista + YouTube + fatiamento) corrigindo bugs críticos e eliminando regressões.
2. **Link (L):** Suporte opcional a `WEBHOOK_SECRET` via Colab Secrets no `Transcribe.ipynb`, `YOUTUBE_API_KEY` opcional na Célula 1 do `Orquestrador_Hibrido.ipynb`, timeout explícito em todas as requisições HTTP (`urllib`, `requests`, `httpx`, `genai.Client`), tratamento de HTTP 403/cota e Guardião de Versão padronizado nos 3 notebooks.
3. **Arquitetura (A):**
   - `Transcribe.ipynb`: `ROUTER` Bi-Turma (NFC), escrita atômica/retry no Drive FUSE, OCR página a página sem OOM com `pypdf`, cache inteligente de `_modelo_whisper`, remoção de duplicação de `apt-get`/PyAV/webhook (Célula 5 apenas acionamento manual explícito), limpeza de `DIR_TEMP` morto e outputs antigos.
   - `colab_gerador_pdf_premium.ipynb`: corrigir `NOME_ARQUIVO`, escrita atômica via `/tmp` + verificação `> 1024 bytes`, `corrigir_tabelas_soltas` + proteção de blocos ` ``` `, parser seguro para fluxos (`->` e `→`) sem quebrar tags HTML, `apt-get update -qq`, CSS/FontConfiguration compilados fora do loop e `ROUTER` limpo sem `else` morto.
   - `Orquestrador_Hibrido.ipynb`: preservar `paginas_originais`, testar `_tentar_roteamento_partes` antes de inversão de sinal, corrigir intervalo em `consolidar_cortes_contiguos`, iterar todas as páginas da capa, remover parâmetros mortos de índice da capa, cache de `PdfReader`/contagem de páginas, `call_gemini` com `gemini-3.5-flash` primeiro e sem engolir `CancelledError`, `html.unescape` + pool `httpx` + detecção de 403 no YouTube, e prompts da Célula 5 migrados para OCANES puro sem personas.
   - Arquivar `scripts/python/generate_hybrid_notebook.py` em `scripts/_legado/python/` e atualizar `README.md`.
4. **Estilo (E):** Polimento editorial no `colab_gerador_pdf_premium.ipynb` (`thead { display: table-header-group; }`, `hr`, `code`, `pre`, controle de `orphans`/`widows`, escape seguro de `MONITOR_NOME`).
5. **Gatilho (G):** Bump sincronizado de `VERSAO_LOCAL` (`2026-12-23T...Z`) nos 3 notebooks e validação laboratorial (AST + JSON + suíte de testes unitários com mocks/dados sintéticos cobrindo todos os cenários de borda).

---

## 26. Brainstorming & Especificação: Leitor Nativo de Flashcards no Portal + Publicador em 1 Passo (Item 26)

### 26.1 Diagnóstico & Decision Log (Brainstorming Validado)
- **Problema Observado:** Flashcards publicados externamente no NotebookLM apresentam baixa utilização (sem telemetria de engajamento real além do clique de saída) e alto atrito operacional (upload via MCP + Prompt Anti-Alucinação V3 para conter bugs de LaTeX e aglutinação de listas).
- **Decisões Travadas:**
  1. **D1 (Uso Pré-Prova):** Foco em revisão rápida pré-prova (virar card + fila de sessão "Já sei / Revisar de novo" salva em `localStorage`), sem algoritmo complexo SM-2 ou contas de usuário.
  2. **D2 (Acesso Zero Login):** Mesmo modelo de baixo atrito do portal estático (`index.html`), abrindo com 1 clique sem exigir conta Google ou senha.
  3. **D3 (Publicação Manual Curada):** O criador reúne os arquivos `.md` por matéria perto das provas (geralmente 2–3 grupos, ex: `Modular`, `TFC`, `LHM`) e publica sob demanda (inclusive via Antigravity), sem sincronização automática com o Drive.
  4. **D4 (Escopo v1):** Portal principal UNDB; multi-turma fica para depois que a adoção for validada via GA4.
  5. **D5 (Arquitetura):** Leitor estático nativo hospedado no mesmo GitHub Pages do portal + script compilador Python `.md -> JSON`.

### 26.2 Ciclo V.L.A.E.G.
1. **Visão (V):**
   - **Entrada:** Arquivos `.md` no padrão Obsidian Spaced Repetition (`Pergunta` / `?` / resposta em tópicos Markdown, com eventual frontmatter, tags `#study`, subseções `## ...` e comentários `<!--SR:...-->`), organizados em 2–3 grupos por prova (ex: `Modular`, `TFC`, `LHM`).
   - **Saída:** `flashcards-data.json` compilado + leitor web interativo (`flashcards.html`, `flashcards.css`, `flashcards.js`) hospedado na raiz do GitHub Pages (`/home/vvgfilhos/`) e vinculado via symlink em `/home/vvgfilhos/medhelp/`.
2. **Link (L):**
   - Sem chaves de API, sem backend e sem dependência externa de runtime.
   - Reaproveitamento da propriedade GA4 existente (`G-ZRZ8CP11KF`) com `transport_type: 'beacon'` para telemetria real de estudo (`flashcard_open_group`, `flashcard_flip`, `flashcard_mark_known`, `flashcard_mark_review`, `flashcard_session_complete`).
3. **Arquitetura (A):**
   - `scripts/python/publicar_flashcards_site.py`: Parser defensivo de Markdown (suporta `#study`, `> metadata`, `---`, `## subseções`, remove `<!--SR:...-->`, sanitiza espaços, gera IDs determinísticos por hash para preservar progresso na sessão) + CLI com suporte a manifesto JSON ou argumentos `--grupo "Nome=arquivo1.md,arquivo2.md"` + relatório de validação.
   - `flashcards.html`, `flashcards.css`, `flashcards.js` (na raiz `/home/vvgfilhos/` + symlinks em `/home/vvgfilhos/medhelp/`):
     - **Tela 1 (Hero + Seletor de Grupos):** Hero editorial minimalista com breadcrumb para o portal, eyebrow do módulo, título serifado, resumo quantitativo e cards dos 2–3 grupos (ex: `Modular`, `TFC`, `LHM`) com contagem de cards, barra de progresso local da sessão e lista dos temas incluídos.
     - **Tela 2 (Estudo Pré-Prova):** Cabeçalho enxuto com filtro por subtema/arquivo dentro do grupo, barra de progresso linear, card interativo com virada suave (suporte a clique/toque, `Espaço`/`Enter`, setas `←`/`→`, `S` embaralhar), renderizador seguro de Markdown (negrito, itálico, código inline, setas `→`, listas aninhadas — com escape XSS completo), e ações **"Revisar de novo"** (reinsere na fila da sessão) e **"Já sei"** (marca como dominado na sessão).
     - **Fallback offline/file://:** Carrega `flashcards-data.json` via `fetch` com fallback opcional para `window.FLASHCARDS_DATA` (`flashcards-data.js`) para funcionar inclusive se aberto diretamente via `file://` sem servidor local!
4. **Estilo (E):**
   - Adesão estrita ao `applying-brand-guidelines` e `creating-landing-pages`: modo claro orgânico (`#ffffff` / `#f9faf8`), Verde Musgo (`#556B2F`), Verde Claro (`#A3B18A`), texto `#2c3e50`, bordas suaves `#e8ebe4`, tipografia `Playfair Display` + `Inter`, ícones Lucide SVG inline, animações de entrada staggered com `animation-fill-mode: both` e `opacity: 0.01`, WCAG 2.1 AA.
5. **Gatilho (G):**
   - Fluxo de publicação em 1 passo (via CLI Python ou pedido direto no Antigravity) com validação automática pré-escrita (bloqueia publicação se 0 cards válidos forem extraídos) + suíte de testes unitários em Python e validação visual no navegador antes de alterar os links em produção no `index.html`.










