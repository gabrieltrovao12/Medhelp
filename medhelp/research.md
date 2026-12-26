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

---

## 27. Refatoração Visual e Estrutural do Portal (`index.html` + `styles.css`)

### 27.1 Diagnóstico
- O `index.html` / `styles.css` atual ainda carrega traços visuais genéricos/datados (emojis nos botões e cabeçalhos, badge com ponto verde brilhante, barra colorida de 4px no topo de cada card, sombras flutuantes no hover e grid `auto-fit` de 3 colunas que deixa um vazio na 2ª linha com 5 blocos) e diverge visualmente da linguagem limpa e direta já aprovada em `flashcards.html`/`flashcards.css`.
- Pontos técnicos identificados no `/refactor`: ausência de `rel="noopener noreferrer"` nos links externos (`target="_blank"`), uso de estilos inline (`style="cursor: default;"`, `style="border-top-color..."`), marcação `role="tablist"` incompleta sem `tabpanel`, falta de `<header>`/`<main>`/`<nav>` semânticos, falta de `preconnect` para Google Fonts e setas invisíveis (`opacity: 0`) em telas sensíveis ao toque (iPad/celular).

### 27.2 Especificação (Ciclo V.L.A.E.G.)
1. **Visão (V):** Manter os 5 blocos existentes (`Módulo de Dor - Tutoria`, `Outros`, `Habilidades Médicas`, `TFC`, `Flashcards`), todos os 17 links preservados integralmente e o filtro por categoria, simplificando o visual para ficar direto, funcional e sem estética de IA.
2. **Link (L):** Preservar 100% dos seletores esperados por `analytics.js` (`.pasta-bloco`, `.pasta-header`, `.pasta-nome`, `.sub-item`, `.sub-nome`, `.filtro-btn`, `data-filtro`, `data-categoria`) e todas as URLs do Google Drive e `flashcards.html?grupo=...`.
3. **Arquitetura (A):**
   - HTML semântico (`<header>`, `<nav>`, `<main>`, `<section>`, `<footer>`) sem estilos inline e com `rel="noopener noreferrer"` nos links externos.
   - Grid 2 colunas balanceado em desktop/iPad (`max-width: 920px`): Linha 1 (`Tutoria` | `Outros`), Linha 2 (`Habilidades Médicas` | `TFC`), Linha 3 (`Flashcards` em largura total com os 3 acessos `Modular`, `TFC`, `LHM` lado a lado em 3 colunas; empilhado em mobile).
   - Script de filtragem limpo usando classe CSS (`.is-hidden`) e atributo `aria-pressed` (substituindo `style.display` inline e `role="tab"` incompleto).
4. **Estilo (E):** Unificação total com a paleta de `flashcards.css` (`#F8F9F6` fundo, `#FFFFFF` cards, `#556B2F` verde musgo, `#1F2D3A` texto principal, `#5F6E7B` texto secundário, `#E3E7DF` bordas). Remoção completa de emojis, pontos brilhantes, faixas grossas no topo dos cards, sombras exageradas e textos promocionais. Ícones SVG minimalistas discretos apenas nos cabeçalhos, setas sempre visíveis com suavidade para toque em iPad/celular, e foco acessível (`:focus-visible`).
5. **Gatilho (G):** Validação automatizada de integridade HTML, preservação integral dos 17 links, contrato de seletores do `analytics.js` e sintaxe JS antes da revisão final do usuário.

---

## 28. Brainstorming & Especificação: Agenda Semanal e Mensal no Portal (`agenda.html` + Faixa Semanal no `index.html`)

### 28.1 Decision Log (Brainstorming Validado via `/medhelp-brainstorming`)
- **D1 (Posicionamento):** Faixa compacta no topo do `index.html` ("Esta semana" + lembretes curtos) com botão de 1 clique para a agenda mensal completa (`agenda.html`), evitando quebra de layout no celular.
- **D2 (Fonte de dados):** Arquivo estático no repositório (`agenda-data.js`) alimentado pelos planejamentos das matérias e atualizado semanalmente sob demanda (via Antigravity ou edição direta), publicado no GitHub Pages.
- **D3 (Conteúdo):** Marcos datados (provas, abertura/fechamento de problema, OSCE, TFC, simulados, IESC, feriados, observação curta como *provável data*) + avisos/lembretes pontuais opcionais apenas na faixa do `index.html` (`lembretes: []` vazio por padrão; ausente da `agenda.html`). **Sem** destaque de "Hoje" e **sem** contagem regressiva.
- **D4 (Interação e grade):** Eventos 100% somente leitura (sem links clicáveis) + grade mensal Segunda a Sábado (sábado compacto, igual à referência visual) no desktop/iPad, virando lista vertical limpa por dia no celular.
- **D5 (Abordagem escolhida — Opção A refinada):** `agenda-data.js` único alimentando ambos (`index.html` e `agenda.html`), exibindo na `agenda.html` apenas o mês atual em maior destaque visual (`is-mes-atual` + selo `Mês atual`) seguido dos próximos meses em sequência (sem botão de meses anteriores).

### 28.2 Ciclo V.L.A.E.G.
1. **Visão (V):**
   - **Entrada:** `agenda-data.js` contendo `titulo`, `lembretes` (lista de strings curtas da semana) e `eventos` (`{ data: 'YYYY-MM-DD', titulo, tipo, nota? }`).
   - **Saída:** Faixa semanal enxuta no `index.html` + página completa `agenda.html` (`agenda.css`, `agenda.js`), espelhados via symlink em `/home/vvgfilhos/medhelp/`.
2. **Link (L):** Zero backend, zero login, compatível com `file://` e GitHub Pages; telemetria leve via GA4 já configurado (`G-ZRZ8CP11KF`, `transport_type: 'beacon'`).
3. **Arquitetura (A):**
   - Parser de datas 100% local (`parseLocalDate('YYYY-MM-DD')` sem drift de fuso UTC-3).
   - Lógica de semana Seg–Sáb (domingo já antecipa a semana seguinte); fallback automático para próximos marcos caso a semana atual esteja vazia.
   - Renderização segura via DOM (`createElement` + `textContent`, zero `innerHTML`).
4. **Estilo (E):** Mesma linguagem visual leve e fluida do `index.html` e `flashcards.html` (`#F8F9F6`, `#FFFFFF`, `#556B2F`, `Playfair Display` + `Inter`), etiquetas coloridas discretas e legíveis (WCAG AA) por categoria, sem cara de dashboard de IA.
5. **Gatilho (G):** Validação sintática (`node --check`), testes unitários de calendário/fuso/semana em Node.js, verificação HTML/CSS e preservação integral dos links e eventos GA4 do portal.

---

## 29. Alinhamento & Refatoração Cirúrgica do `medhelp-flashcards` (Apps Script ↔ Leitor Web Nativo)

### 29.1 Diagnóstico
Com a substituição do NotebookLM pelo leitor nativo minimalista (`flashcards.html` / `flashcards.js`) e pelo compilador `publicar_flashcards_site.py`, a auditoria (`/medhelp-developer-core` + `/refactor`) em `scripts/apps-script/medhelp-flashcards/` identificou 5 pontos de alinhamento e limpeza estrutural:
1. **Higiene e Contrato do Markdown Gerado:** LLMs ocasionalmente envolvem a saída em cercas ```` ```markdown ````, usam recuo de 1 espaço em subitens (o `flashcards.js` exige `>= 2` espaços `  - ` para listas aninhadas), inserem `<br>` ou deixam linhas em branco acidentais no meio de uma resposta em lista (o que trunca a resposta no parser). Também não havia validação de contagem mínima de cards válidos antes de gravar no Drive.
2. **Prompts OCANES (`Config.js`):** Ainda referenciavam exclusivamente o plugin do Obsidian, sem explicitar o recuo obrigatório de 2 espaços (`  - `) nem proibir cercas de código ```` ``` ```` e cabeçalhos internos.
3. **Mapeamento de Grupos do Portal e Títulos de Assunto (`NamingUtils.js`, `TurmaRouter.js`, `Trigger_Tutoria.js`):**
   - Arquivos com termos `OSCE`/`Habilidades` caíam em `'Geral'` em vez de `'LHM'`, e `TBL`/`Problema`/`Modular` caíam em `'Geral'` em vez da pasta Modular/Conferência.
   - `Trigger_Tutoria.js` injetava emoji `## 📎 NomeDoPDF` nos cabeçalhos de seção que alimentam os botões de `Assuntos` no leitor iPad-first (violando a diretriz zero-emoji/minimalista).
4. **Metadados & Relatório (`DriveUtils.js`, `NotificationUtils.js`):** Faltava indicar o `Grupo Portal` (`Modular`, `TFC`, `LHM`, `Lacuna Zero`) e a contagem de cards válidos no cabeçalho `>` do `.md` e no e-mail HTML (que ainda usava cabeçalho escuro `#0F172A` em vez da paleta Verde Musgo `#556B2F`).
5. **Code Smells (`/refactor`):** Cálculo duplicado de backoff com Full Jitter em `GeminiAPI.js`, função longa `_processarPdfsTutoria` em `Trigger_Tutoria.js`, e helpers de `LockService`/triggers acoplados dentro de `Trigger_Resumos.js` sendo chamados globalmente por `Trigger_Tutoria.js` e `Webhook.js`.

### 29.2 Ciclo V.L.A.E.G.
1. **Visão (V):** Preservar 100% da compatibilidade com pastas/deduplicação do Drive e Obsidian, garantindo que todo `.md` salvo pelo Apps Script seja ingerido por `publicar_flashcards_site.py` com **0 avisos** e renderizado com **100% de fidelidade** em `flashcards.html`.
2. **Link (L):** Manter `GEMINI_MODELS` intacto (`gemini-helium` + cascata `3.8-flash` / `3.6-flash` / `3.5-flash-lite`), `safetySettings: BLOCK_NONE`, `WEBHOOK_SECRET` e `LockService`.
3. **Arquitetura (A):**
   - Novo módulo `MarkdownUtils.js`: `higienizarFlashcards(rawText)` + `contarCardsValidos(markdownText)`.
   - `NamingUtils.js` & `TurmaRouter.js`: ampliar `detectarCategoria` (`OSCE`/`Habilidades` → `LHM`; `TBL`/`Problema`/`Modular` → `Conferência`), adicionar alias `'Modular'` em `TurmaRouter.js`, `mapearGrupoPortal(categoria)` e `extrairAssuntoLimpo(nomeArquivo)`.
   - `Setup.js`: centralizar `executarComLock`, `_limparTriggersFlashcards` e `_agendarTriggerFlashcards`.
   - `Trigger_Resumos.js` & `Trigger_Tutoria.js`: sanitizar e validar `totalCards > 0` antes de salvar, cabeçalhos `## Assunto` limpos sem emoji na Tutoria e extração de `_processarPdfTutoriaUnico`.
   - `GeminiAPI.js`: extrair `_aguardarBackoffComJitter` eliminando duplicação.
4. **Estilo (E):** Prompts OCANES alinhados ao leitor iPad-first (2 espaços em sublistas, zero cercas de código, zero emojis) e relatório de e-mail em Verde Musgo (`#556B2F`) informando total de cards gerados.
5. **Gatilho (G):** Validação sintática (`node --check`) + suíte integrada Node.js (mocks GAS) acoplada ao compilador Python real (`publicar_flashcards_site.py`) para comprovar paridade ponta a ponta antes de qualquer `clasp push`.

---

## 30. Brainstorming & Especificação: Leitor Nativo de Simulados / Questões 1-a-1 no Portal + Sincronização OCANES com Google AI Studio (Item 30)

### 30.1 Diagnóstico & Decision Log (Brainstorming Validado via `/medhelp-brainstorming`)
- **Motivação:** Substituir a revisão passiva por PDF estático (onde o aluno precisa rolar até a última página para consultar a tabela de gabarito, sofrendo spoilers e viés posicional — ex: 12/13 respostas na letra `A` no caderno de Dor) por um simulado interativo 1-a-1 no mesmo padrão minimalista iPad-first dos Flashcards, alimentado em 1 passo pelos arquivos `.md` gerados no Google AI Studio.
- **Decisões Travadas:**
  1. **D1 (Escopo 100% Objetivo):** Apenas questões objetivas de 4 alternativas (`A–D`, cobrindo Múltipla Escolha Direta, Assertivas Romanas `I–IV` e Comandos Compostos). Questões discursivas foram removidas diretamente do prompt do Google AI Studio.
  2. **D2 (Layout no Portal — Grid `2×3`):** Bloco **Questões / Simulados** posicionado ao lado de **Flashcards** na 3ª linha do `index.html`, utilizando os mesmos grupos (`Modular`, `TFC`, `LHM`) e filtros internos por Bloco/Assunto no leitor.
  3. **D3 (Fluxo de Interação 1-a-1):** Selecionar alternativa → botão **Responder** (evitando toque acidental em telas touch) → feedback visual imediato (verde/vermelho) + gabarito + mini justificativa curta → botão **Próxima** → tela de encerramento com placar e botão **"Refazer só as que errei"**.
  4. **D4 (Anti-Viés de Alternativas):** Embaralhamento automático da ordem das alternativas (`A–D`) por sessão no front-end (com remapeamento dinâmico da letra correta e salvaguarda contra opções autoreferenciais) + instrução explícita de balanceamento (~25% por letra) no prompt OCANES.
  5. **D5 (Sincronização OCANES):** Refatoração cirúrgica do prompt do Google AI Studio (`docs/Prompt-Questoes-AI-Studio.md`), proibindo menção a letras `A–D` dentro do texto da justificativa para preservar consistência após o embaralhamento.
  6. **D6 (Requisitos Não-Funcionais):** Arquitetura 100% estática e zero-login no GitHub Pages, persistência local em `localStorage`, suporte offline (`file://`) e telemetria GA4 (`G-ZRZ8CP11KF`, `transport_type: 'beacon'`).
  7. **D7 (Arquitetura — Opção B):** Leitor dedicado (`questoes.html`, `questoes.css`, `questoes.js`) desacoplado de `flashcards.*` + contrato `.md` estritamente inline (`**Gabarito:** X` e `**Justificativa:** ...` logo após a alternativa `D)`), eliminando erros de pareamento de numeração do LLM em listas longas.

### 30.2 Ciclo V.L.A.E.G.
1. **Visão (V):**
   - **Entrada:** Arquivos `.md` gerados no Google AI Studio organizados por grupo (`Modular`, `TFC`, `LHM`), com blocos temáticos `# Bloco X — Subtema`, questões `## Questão XX`, vinheta clínica, proposições romanas opcionais (`I.`, `II.`...), alternativas `A)` a `D)`, `**Gabarito:** [A-D]` e `**Justificativa:** [síntese curta]`.
   - **Saída:** `questoes-data.json` e `questoes-data.js` (`window.MEDHELP_QUESTOES_DATA`) + leitor interativo `questoes.html`, `questoes.css`, `questoes.js` na raiz `/home/vvgfilhos/` (com *symlinks* em `/home/vvgfilhos/medhelp/`) + atualização do `index.html` e `styles.css`.
2. **Link (L):**
   - Zero backend, zero login, zero chaves expostas.
   - Telemetria GA4 (`G-ZRZ8CP11KF`) rastreando cliques de entrada via `analytics.js` (`.pasta-bloco`, `.sub-item`) e eventos internos de estudo (`questao_open_group`, `questao_filter_topic`, `questao_answer`, `questao_retry_wrong`, `questao_session_complete`).
3. **Arquitetura (A):**
   - `docs/Prompt-Questoes-AI-Studio.md`: Prompt OCANES oficial sincronizado com o contrato inline.
   - `scripts/python/publicar_questoes_site.py`: Parser defensivo (suporta contrato inline principal + fallback opcional para tabela de gabarito ao final caso necessário para legados, higieniza cercas ```` ``` ```` e metadados, extrai blocos temáticos, valida presença estrita de alternativas `A–D`, gabarito válido e justificativa não-vazia, gera IDs determinísticos SHA-1 e grava saídas de forma atômica via `tempfile` + `os.replace`).
   - `questoes.html`, `questoes.css`, `questoes.js`: Renderizador Markdown XSS-safe (suporte a parágrafos clínicos, negrito, itálico, código inline, setas `→` e destaque tipográfico para proposições romanas `I.`, `II.`, `III.`, `IV.`), embaralhador Fisher-Yates de alternativas com detector de opções autoreferenciais, confirmação em 2 passos (`Selecionar` → `Responder`), persistência de respostas (`corretas` e `erradas`) em `localStorage` (`medhelp_q_v1_<grupo>`) e modo focado **"Refazer só as que errei"**.
   - `index.html` & `styles.css`: Conversão da 3ª linha em par simétrico `Flashcards` | `Questões` (grid `2×3` em desktop/iPad, empilhado em mobile).
4. **Estilo (E):**
   - Paleta editorial orgânica unificada (`#F8F9F6` fundo, `#FFFFFF` superfície, `#556B2F` Verde Musgo, `#1F2D3A` texto, `Playfair Display` + `Inter`), estados semânticos sóbrios de acerto (verde musgo suave) e erro (terracota suave `#FCF2F0` / `#9E3327` com contraste WCAG AA), alvos de toque `>= 52px` para iPad/celular e zero emojis ou ornamentos artificiais.
5. **Gatilho (G):**
   - Validação sintática (`node --check`, `python3 -m py_compile`), suíte de testes unitários em diretório temporário (cobrindo casos válidos, proposições romanas, erros de validação, XSS e embaralhamento) e compilação inicial real com as 13 questões objetivas do caderno de **Dor** (5 blocos temáticos) já prontas para uso.

---

## 31. Auditoria & Refatoração Cirúrgica Global do Portal Web (`/refactor` — Item 31)

### 31.1 Diagnóstico Consolidado
1. **Cache Stale de Dados no iPad/GitHub Pages:** `flashcards-data.js`, `questoes-data.js` e `agenda-data.js` eram referenciados sem `?v=...` nos HTMLs, permitindo que o Safari móvel exibisse cartões/questões antigos após novos deploys.
2. **Duplicação Estrutural (Violação DRY):**
   - `publicar_flashcards_site.py` e `publicar_questoes_site.py` duplicavam ~180 linhas de utilitários (`slugify`, `clean_section_title`, `atomic_write_text`, `expand_source_paths`, `parse_group_cli_spec`, `DEFAULT_GROUP_META`), além de `publicar_flashcards_site.py` manter permissão `0600` (`mkstemp`) em `flashcards-data.*`.
   - `flashcards.css` e `questoes.css` duplicavam ~230 linhas de layout base (`.header`, `.group-tabs`, `.topics-section`, `.progress-track`, `.action-bar`, `.btn-*`, `.complete-box`, `.toast`).
   - `flashcards.js` e `questoes.js` duplicavam ~140 linhas de infraestrutura (GA4, sanitizador Markdown, Fisher-Yates, `localStorage`, `toast`, pílulas de assunto).
3. **Bugs Sutis & Acessibilidade:**
   - Regex de itálico em `renderInlineMarkdown` falhava quando `*termo*` vinha imediatamente entre aspas (`"*dor em aperto*"` → `&quot;*dor em aperto*&quot;`).
   - `flashcards.js` fazia fallback silencioso para `grupos[0]` quando `?grupo=...` ainda não possuía cartões publicados, divergindo do estado limpo *"Em breve"* de `questoes.js`.
   - Filtros de `Assuntos` usavam `role="tablist"`/`role="tab"` sem `tabpanel` e com `innerHTML`, em vez de `role="group"` + `aria-pressed` via DOM puro.
   - Links internos (`flashcards.html`, `questoes.html`) no `index.html` usavam `target="_blank"`, empilhando abas duplicadas ao acionar `← Voltar`.
4. **Código Morto & Funções Longas:**
   - `analytics.js` continha listeners mortos da antiga barra `.filtro-btn`, clonagem de `.badge-tag`/`.badge-status` e evento `click_item_em_breve`, e `index.html` mantinha atributos `data-categoria` órfãos.
   - `renderMonthSection` (`agenda.js`, 118 linhas), `renderStemMarkdown` e `submitAnswer` (`questoes.js`) excediam o limite de responsabilidade única (< 50 linhas).

### 31.2 Especificação da Refatoração (Ciclo V.L.A.E.G.)
1. **Visão (V):** Preservar 100% das funcionalidades e estética do portal, eliminando duplicação, código morto, bugs de cache/itálico/fallback e inconsistências de acessibilidade/navegação.
2. **Link (L):** Manter `G-ZRZ8CP11KF` (`transport_type: 'beacon'`) e todos os nomes de eventos GA4 existentes intactos.
3. **Arquitetura (A):**
   - `scripts/python/_site_publish_utils.py`: Utilitários compartilhados de compilação, escrita atômica `0644` e carimbo automático `?v=<sha1_8>` nos `<script src="*-data.js">` dos HTMLs.
   - `study-base.css` & `study-core.js` (em `/home/vvgfilhos/` + symlinks em `medhelp/`): Base visual e núcleo JS compartilhado entre `flashcards.*` e `questoes.*` (`window.MedhelpStudyCore`), deixando cada leitor focado apenas na sua mecânica de estudo.
   - Limpeza de `index.html`, `analytics.js` e decomposição modular em `agenda.js` e `questoes.js`.
4. **Estilo (E):** Unificação total dos tokens cromáticos `:root` (`#F8F9F6`, `#FFFFFF`, `#556B2F`, `#1F2D3A`, `#5F6E7B`, `#E3E7DF`) entre `styles.css`, `agenda.css` e `study-base.css`.
5. **Gatilho (G):** Suíte automatizada validando compiladores Python, carimbo `?v=`, `node --check` em todos os scripts, testes unitários de `study-core.js` / `flashcards.js` / `questoes.js` / `agenda.js`, integridade HTML/CSS e symlinks.

---

## 32. Catálogo Espelhado do Google Drive no Portal (`medhelp-catalogo-drive` + `materiais.html` — Item 32)

### 32.1 Diagnóstico & Decisões de Brainstorming (D1–D6 / Opção A)
A navegação bruta por pastas do Google Drive em celulares e iPads prejudicava a experiência dos alunos (múltiplos toques, interface poluída e URLs misturando `/u/0/` e `/u/1/` que falhavam em dispositivos com conta única). Após entrevista estruturada (`/medhelp-brainstorming`), foram travadas as seguintes decisões:
- **D1 — Sincronização Automática GAS → GitHub Pages:** Um projeto Apps Script dedicado (`scripts/apps-script/medhelp-catalogo-drive/`) varre o Drive periodicamente (15 min) e atualiza o catálogo via GitHub Contents API **somente quando o hash canônico mudar** (0 ms para o aluno, sem `git push` manual e imune a picos pré-prova).
- **D2 — Tela Nativa `materiais.html`:** Mesmo padrão editorial iPad-first de `flashcards.html`, `questoes.html` e `agenda.html`, reaproveitando `study-base.css` e `study-core.js`.
- **D3 — Varredura Recursiva e Multi-Formato:** Suporte tanto a arquivos soltos quanto a subpastas internas (até 4 níveis, resolução segura de atalhos sem ciclos e ordenação natural `pt-BR`), cobrindo PDFs, mapas mentais (`PNG`/`JPG`), slides (`PPTX`), documentos e Google Docs/Slides/Sheets nativos.
- **D4 — Segurança no Drive + Ações Duplas (`Abrir` e `Baixar`):** Metadados leves públicos no catálogo (`materiais-data.json`), mantendo 100% da proteção de acesso via ACL do Google Drive, com botões `Abrir` (`/view`) e `Baixar` (`uc?export=download` ou `/export?format=pdf`) + link discreto *"Abrir pasta no Drive"*.
- **D5 — Conta Google Única & Normalização de Links:** Todas as 13 pastas do portal residem/são acessíveis na mesma conta Google; todas as URLs são normalizadas sem `/u/0/` ou `/u/1/`.
- **D6 — Arquitetura Opção A (`materiais-data.json` isolado + SWR):** O bot commita **exclusivamente** `materiais-data.json` (zero risco de conflito de Git em `index.html` ou `materiais.html`), enquanto `materiais.js` aplica *Stale-While-Revalidate* (`localStorage` 0 ms + `fetch` com `cache: 'no-cache'`) para eliminar cache stale no Safari/iPad.

### 32.2 Especificação Técnica (Ciclo V.L.A.E.G.)
1. **Visão (V):**
   - **Entradas:** 4 blocos e 10 subpastas do Google Drive mapeados em `Config.js` (mesmos 13 IDs de `index.html`).
   - **Saídas:** `materiais-data.json` (~10–25 KB) na raiz do repositório GitHub Pages (`gabrieltrovao12/Medhelp`), consumido por `materiais.html`.
2. **Link (L):**
   - Escopo mínimo no GAS (`drive.readonly`, `script.external_request`, `script.send_mail`, `script.scriptapp`, `userinfo.email`).
   - Credencial `GITHUB_TOKEN` (Fine-Grained PAT restrito a `Contents: Read and write` em `gabrieltrovao12/Medhelp`) armazenada exclusivamente em `PropertiesService.getScriptProperties()`.
   - Função `diagnosticarConexao()` para validar token do GitHub e leitura das 13 pastas do Drive antes de ativar o trigger.
3. **Arquitetura (A):**
   - **Módulo GAS (`scripts/apps-script/medhelp-catalogo-drive/`):**
     - `appsscript.json`: manifesto V8 (`America/Sao_Paulo`) com escopo `drive.readonly`.
     - `Config.js`: constantes de timeout (4.5 min), profundidade máxima (4), filtros (`_`, `.`), config GitHub e mapa completo dos 4 blocos (`tutoria`, `outros`, `habilidades`, `tfc`).
     - `DriveScanner.js`: varredura recursiva defensiva, resolução de atalhos anti-ciclo, limpeza de extensão no título exibido, classificação de tipo/tamanho, URLs `urlAbrir`/`urlBaixar` e hash SHA-256 canônico (excluindo `geradoEm` para evitar commits sem mudança real).
     - `GitHubPublisher.js`: cliente GitHub Contents API com *Exponential Backoff + Full Jitter*, codificação Base64 UTF-8, retry automático em `409 Conflict` e alerta por e-mail com *throttling* (12h) em caso de `401/403` (token expirado).
     - `Main.js`: `sincronizarCatalogoDrive()` (com `LockService` e Daisy-Chain em `TIMEOUT_PREVENTIVO`), `forcarSincronizacaoCatalogo()`, `diagnosticarConexao()`, `configurarTokenGitHub()` e `instalarTriggerCatalogo()`.
   - **Frontend (`materiais.html`, `materiais.css`, `materiais.js` + `materiais-data.json` inicial):**
     - Navegação via `materiais.html?bloco=<id>&pasta=<id>` (ou `?bloco=<id>` para visão consolidada *"Todos"* do bloco).
     - Pílulas de pasta no topo (`Todos` + subpastas do bloco), busca instantânea por nome, renderização de arquivos soltos e seções de subpastas recursivas via DOM puro (`createElement`/`textContent`, zero `innerHTML`), selo discreto `Novo` (últimos 7 dias), estado limpo para sincronização inicial/pasta vazia com botão direto *"Abrir pasta no Google Drive"* e eventos GA4 (`materiais_open_pasta`, `materiais_click_abrir`, `materiais_click_baixar`, `materiais_click_drive_folder`).
   - **Portal & Git (`index.html`, `README.md`, `.gitignore`):**
     - Atualização dos links dos 4 blocos de materiais em `index.html` para `materiais.html?bloco=...` (mesma aba, compatível com `← Voltar` e preservando `analytics.js`), atualização da whitelist do `/.gitignore` (incluindo `materiais.*`, `study-*` e `questoes.*`) e criação dos symlinks em `medhelp/`.
4. **Estilo (E):**
   - Paleta editorial orgânica (`#F8F9F6`, `#FFFFFF`, `#556B2F` Verde Musgo, `#1F2D3A`, `Playfair Display` + `Inter`), badges tipográficos sóbrios por formato (`PDF`, `SLIDE`, `DOC`, `MAPA`), alvos de toque confortáveis para iPad/celular (`>= 44–52px`) e zero emojis.
5. **Gatilho (G):**
   - Suíte automatizada em diretório temporário validando: sintaxe `node --check` em todos os scripts GAS e frontend, simulação VM completa do GAS (`DriveApp` mockado com subpastas recursivas, Google Docs, atalhos, arquivos `_rascunho`, idempotência de hash SHA-256, UTF-8 Base64, retry `409`/`429` e alerta `401`), simulação DOM de `materiais.js` (SWR, filtros, busca, XSS, GA4), integridade HTML/CSS e symlinks.

---

## 33. Higienização e Otimização do Orçamento de Tokens de Customizações (Item 33)

### 33.1 Diagnóstico Forense do Consumo de Tokens (Screenshot de Plugins)
O painel de Customizações acusou consumo elevado em dois orçamentos independentes de 20.000 tokens cada:
- **Other Customizations: `14.571 / 20.000 tokens (72,9%)`**
  - **Skills (`14.052 tokens` — 96 breakdowns):**
    1. **Plugins Globais do Marketplace (`74` das `96` skills — ~77% do consumo de Skills):** 6 plugins instalados globalmente em `~/.gemini/config/plugins/` estão ativos simultaneamente em todos os projetos:
       - `chemistry` (14 skills de quimioinformática/RDKit/ChEMBL)
       - `genomics` (18 skills de genômica/AlphaGenome/ClinVar/gnomAD)
       - `structural-biology` (18 skills de AlphaFold/PyMOL/PDB + 1 Rule + 1 MCP)
       - `scientific-literature` (19 skills de arXiv/bioRxiv/OpenFDA/`predictingthepast` + 2 MCPs)
       - `science-overview` (1 skill)
       - `firebase` (13 skills de Firebase/Firestore/Xcode + 1 Rule + 1 Subagent `firestore-rules-author`)
    2. **Skills Locais do Workspace (`22` skills em `medhelp/.agents/skills/`):**
       - **13 Core Medhelp & Medicina:** `medhelp-developer-core`, `medhelp-prompt-engineering`, `medhelp-brainstorming`, `workspace-analyst`, `applying-brand-guidelines` (paleta Verde Musgo do Medhelp), `criar-flashcards`, `publicar-flashcards-notebooklm`, `elaborar-questoes-prova`, `resumo-tutoria`, `roteiro-osce-lhm`, `roteiro-rco`, `estrategista-intervencao-5w2h`, `orquestrador-estudos-datasus`.
       - **6 Skills Externas Genéricas / Marketing / Templates (`skills-lock.json` — candidatas à remoção):** `social-proof-and-testimonials` (frontmatter de 1.080 B com referências inexistentes como WoopSocial), `copywriting` (18,6 KB, referências órfãs), `creating-landing-pages` (SaaS genérico), `canvas-design` (arte estática + dezenas de fontes `.ttf` pesadas em `canvas-fonts/`), `scientific-slides` (50,2 KB LaTeX Beamer), `skill-creator` (33 KB de evals do Smithery).
       - **3 Utilitários Técnicos Externos (`skills-lock.json`):** `refactor`, `pdf`, `frontend-design` (parcialmente sobreposto à Seção 5 de `medhelp-developer-core`).
  - **Subagents (`109 tokens` — 1 breakdown):** `firestore-rules-author` (injetado pelo plugin `firebase`, sem uso no Medhelp).
  - **MCP Tools (`410 tokens` — 8 breakdowns):** Inclui 2 MCPs do plugin `scientific-literature` e `brave-search` configurado com chave placeholder inválida (`"COLE_SUA_CHAVE_BRAVE_AQUI"`), além de entradas órfãs `pubmed` e `consensus` em `mcp_config.json` / `.agents/mcp.json`.
- **Rules: `5.464 / 20.000 tokens (27,3%)` — 4 breakdowns:**
  1. `~/.gemini/GEMINI.md` (regra global `user_global`, 4.984 B)
  2. `medhelp/.agents/AGENTS.md` (7.926 B — **~85% duplicado** palavra por palavra de `~/.gemini/GEMINI.md`, injetando OCANES, Protocolo Zero, V.L.A.E.G. e Debugging duas vezes em todo turno)
  3. `~/.gemini/config/plugins/firebase/rules/remote-env-auth.md` (do plugin `firebase`)
  4. `~/.gemini/config/plugins/structural-biology/rules/AGENTS.md` (do plugin `structural-biology`)

### 33.2 Plano Técnico de Otimização (Ciclo V.L.A.E.G.)
1. **Visão (V):** Reduzir o consumo de *Other Customizations* de ~73% (`14.571 tokens`, 96 skills) para **~10–15% (~2.000–3.000 tokens, ~14–16 skills)** e o de *Rules* de ~27,3% (`5.464 tokens`) para **~10–12% (~2.000 tokens)**, sem perder nenhuma capacidade real do Medhelp ou dos estudos médicos.
2. **Link (L):** Respeitar integralmente as restrições do Language Server (`config.json` nunca é editado manualmente; plugins globais são desativados/desinstalados via links diretos `customization://<dir>` na UI com efeito imediato sem restart) e preservar credenciais válidas de `gdrive` e `github-mcp-server`.
3. **Arquitetura (A):**
   - **Plugins Globais:** Fornecer links diretos `customization://<dir>` para desativação/desinstalação em 1 clique dos plugins não utilizados (`firebase`, `chemistry`, `genomics`, `structural-biology`, `science-overview` e, opcionalmente, `scientific-literature`).
   - **Skills do Workspace (`medhelp/.agents/skills/` + `skills-lock.json` + `README.md`):** Remover as skills externas não utilizadas aprovadas pelo usuário, limpar `skills-lock.json` e enxugar `description` verbosas no frontmatter YAML das skills mantidas.
   - **Deduplicação de Rules (`medhelp/.agents/AGENTS.md`):** Manter em `.agents/AGENTS.md` apenas as regras específicas do repositório Medhelp (complementares ao `~/.gemini/GEMINI.md` global), eliminando a repetição integral das mesmas seções.
   - **Higiene de MCP (`~/.gemini/config/mcp_config.json` e `medhelp/.agents/mcp.json`):** Remover servidores quebrados/sem chave configurada (`brave-search` com placeholder, `pubmed`/`consensus` inativos via Smithery), se autorizado.
4. **Estilo (E) & Gatilho (G):** Validar integridade do YAML frontmatter de todas as skills remanescentes, JSON válido em `skills-lock.json` / `mcp.json`, atualização do contador em `README.md` e registro em `task.md` e `system_log.md`.


---

## 34. Refinamento Visual Editorial e Polimento de Superfícies do Portal (`applying-brand-guidelines` + `impeccable` + `better-ui` — Item 34)

### 34.1 Diagnóstico Consolidado
Inspeção completa das 5 páginas do portal (`index.html`, `materiais.html`, `flashcards.html`, `questoes.html`, `agenda.html`) e das 6 folhas de estilo (`styles.css`, `study-base.css`, `materiais.css`, `flashcards.css`, `questoes.css`, `agenda.css`) identificou oportunidades pontuais de acabamento visual (Refinement, preservando 100% da arquitetura, navegação, contratos JS e GA4):
1. **Deriva de Tokens e Ícones:** variações sutis entre `styles.css`, `study-base.css` e `agenda.css` em `--verde-soft` (`0.07` / `0.075` / `0.08`), `--verde-borda` (`0.22` / `0.24` / `0.28`), divisores hardcoded em `rgba(...)` e `stroke-width` heterogêneo nos SVGs (`1.85`, `1.9`, `2`).
2. **Excesso de Barras Superiores/Laterais e Raios Não-Concêntricos:** repetição de `border-top: 3px solid var(--verde)` em 7 blocos consecutivos na Home (`.agenda-semana` + 6 `.pasta-bloco`), além de `.folder-panel`, `.mes-bloco` e barras laterais (`border-left`) em caixas arredondadas, combinadas com raios internos desconectados do padding (`12px` externo com `9px` interno e `18px` de padding).
3. **Cabeçalho e Faixa Semanal da Home:** redundância textual entre `h1` (`2026.2 - Material de apoio Medhelp`) e `.modulo-badge` (`Módulo de Dor`), e ausência de diferenciação sutil entre eventos já passados na semana e o compromisso de hoje / próximo marco na faixa `"Esta semana"`.
4. **Ergonomia Touch e `:hover` em Dispositivos de Toque:** regras `:hover` fora de `@media (hover: hover)` (causando estado "preso" após toque no iPad/iPhone) e controles auxiliares abaixo do piso ergonômico de `44px` (`.agenda-cta`, `.back-link`, `.btn-subtle`, `.group-tab`, `.topic-pill`, `.search-clear`, `.folder-panel-drive`, `.btn-file-open`/`.btn-file-download` no iPad).
5. **Conforto de Leitura no Estudo Ativo (`flashcards` e `questoes`):** ausência de limite de largura de linha (`ch`) e `text-wrap: pretty` dentro dos cartões largos, transição seca na revelação da resposta e oportunidade de maior nitidez nos estados selecionado/correto/incorreto.

### 34.2 Especificação Técnica (Ciclo V.L.A.E.G.)
1. **Visão (V):** Elevar a coesão editorial e o acabamento tátil ("papel sobre mesa") nas 5 páginas do portal em modo claro orgânico (`#F8F9F6` / `#FFFFFF` / `#556B2F` / `#A3B18A` / `#1F2D3A` / `#5F6E7B`, `Playfair Display` + `Inter`), mantendo intactos o layout, o grid `2×3` unificado da Home, os links, os dados e o rastreamento GA4.
2. **Link (L):** Zero alteração em chaves, rotas, URLs de destino, contratos de dados (`*-data.js` / `*-data.json`) ou eventos do `analytics.js` / GA4.
3. **Arquitetura (A):**
   - **Tokens Unificados (`styles.css`, `study-base.css`, `agenda.css`):** padronização de cores, opacidades (`--verde-soft: rgba(85, 107, 47, 0.08)`, `--verde-borda: rgba(85, 107, 47, 0.24)`), bordas (`--borda: #E3E7DF`, `--borda-suave: #ECEFE9`, `--borda-forte: #CFD6C9`), escala de espaçamento base `4px`, sombra mínima natural de contato (`--shadow-card`), raios concêntricos (`--radius-xs: 6px`, `--radius-sm: 8px`, `--radius-md: 12px`, `--radius-lg: 16px`) e `stroke-width: 1.5px` uniforme com `vector-effect: non-scaling-stroke` em todos os `.icon`.
   - **Home (`index.html`, `styles.css`, `agenda.js` apresentacional):** cabeçalho editorial com eyebrow `MEDHELP · 2026.2 · MÓDULO DE DOR`, título limpo em `Playfair Display` e instrução concisa; remoção das barras `border-top: 3px` nos 7 blocos; marcação puramente apresentacional em `renderWeeklyStrip` (`is-hoje`, `is-proximo`, `is-passado` + selo discreto `Hoje`/`Próximo`) sem tocar na lógica de negócio de `getWeeklySummary`.
   - **Superfícies, Leitura e Touch (`study-base.css`, `materiais.css`, `flashcards.css`, `questoes.css`, `agenda.css`):** geometria concêntrica (`outer = inner + padding`), alinhamento óptico de padding em botões com ícone (`2px` menor no lado do ícone), substituição de bordas unilaterais por bordas completas suaves, medida de leitura `64–68ch` com revelação suave de 180 ms sem 3D, alvos de toque `>= 44px` em desktop/iPad/mobile e isolamento de `:hover` sob `@media (hover: hover)`.
4. **Estilo (E) & Gatilho (G):** Inspeção visual renderizada em viewports desktop e mobile via `impeccable shot` / `measure align` e validação automatizada de regressão (sintaxe JS, contratos DOM/GA4, links e symlinks).


---

## 35. Reestruturação Editorial 2 Colunas da Home & Catálogo Híbrido Inteligente (`index` + `materiais` — Item 35)

### 35.1 Diagnóstico Estrutural e Tese Espacial (`impeccable layout` + `better-ui`)
1. **Home (`index.html` + `styles.css`):**
   - No layout anterior em coluna única (`max-width: 960px`), a faixa horizontal `"Esta semana"` empurrava os materiais para baixo e o grid `2×3` exibia simultaneamente todas as 16 linhas internas dos 6 cartões com o mesmo peso visual, sem contadores quantitativos de cards, questões ou arquivos.
   - **Tese espacial:** separar a página em **2 colunas assimétricas** no desktop/iPad (`minmax(0, 1.55fr) minmax(300px, 0.95fr)`, empilhando em `1fr` em `<= 860px`):
     - **Coluna Principal (Esquerda):** abre com **Prática Ativa** em destaque verde sálvia (`#F3F6EE` / borda `--verde-borda` / ícone `#556B2F`) em 2 cartões lado a lado (`Flashcards` e `Questões e Simulados`) com contadores reais (`90 cards`, `13 questões`, `Em breve`), seguida pelas **Pastas do Drive em Fichário Acordeão** (`<details class="pasta-bloco pasta-acordeao">`) em estética papel/pedra sem cabeçalho verde, iniciando apenas `Tutoria` aberta (`open`) e mantendo `Habilidades Médicas`, `TFC` e `Outros` recolhidos em 1 linha escaneável com badge `N pastas · X arq.`.
     - **Coluna Lateral Sticky (Direita, `#agenda-semana`):** cartão vertical `"Esta semana"` com cabeçalho sólido em Verde Musgo (`#556B2F`), linha do tempo vertical dos compromissos (passados atenuados com contraste `>= 4.5:1`, marco `Hoje`/`Próximo` em caixa `--verde-soft`) e botão inferior de largura total `"Abrir agenda mensal"`. A ordem DOM (`main` → `aside`) coincide 100% com a leitura esquerda→direita no desktop e prioriza estudo ativo + Tutoria na primeira dobra do celular (`<= 860px`).
2. **Catálogo de Materiais (`materiais.html` + `materiais.css` + `materiais.js`):**
   - O modelo anterior usava apenas pílulas horizontais de 1º nível e `<details>` internos com 4 cores diferentes por profundidade (`depth-2` azul, `depth-3` âmbar, `depth-4` roxo), dificultando a navegação profunda em pastas como `TFC Clínico > Assuntos Antigos` e `Habilidades > OSCE > Clínico` em telas largas e gerando ruído cromático no celular.
   - **Tese espacial (Híbrido Inteligente com breakpoint `820px`):**
     - **Desktop e iPad Paisagem (`> 820px`) — Explorer em 2 Colunas:** sidebar sticky à esquerda (`260px`, superfície verde sálvia `#F3F6EE`, `overscroll-behavior: contain`) com árvore hierárquica completa do bloco ativo (`Todos os arquivos` + pastas e subpastas recursivas com conector de nível e contadores, nó ativo em `#556B2F` com texto `#FFFFFF`; filhos internos de pastas arquivadas como `Assuntos Antigos` expandem na árvore sob demanda ao selecionar o nó) + painel principal branco (`#FFFFFF`) à direita contendo: (1) cabeçalho com **Breadcrumb clicável** + contador + `"Abrir no Drive"`, (2) **Faixa de Subpastas Clicáveis** sincronizada com a árvore (posicionando pastas históricas discretamente ao final), e (3) lista direta de arquivos com badges de formato, selo `Novo` e ações `Abrir` / `Baixar`.
     - **Mobile e Telas Estreitas (`<= 820px`) — Pílulas + Árvore Monocromática:** oculta a sidebar fixa, exibe pílulas horizontais no topo e renderiza subpastas recursivas em `<details>` estritamente monocromáticos: nível 1 em oliva suave (`#F1F4EC` / borda `#D8E0CE`) e níveis 2+ em pedra quente (`#F5F4EF` / borda `#E5E4DE`) conectados por linha-guia vertical fina (`1.5px solid #D6DDD0`), iniciando `Assuntos Antigos` recolhido por padrão.
     - **Busca Instantânea (`#search-input`):** pesquisa transversal em todo o escopo selecionado, achatando/exibindo automaticamente arquivos correspondentes de subpastas profundas com trilha da pasta de origem (`file-origin-path`).

### 35.2 Especificação Técnica (Ciclo V.L.A.E.G.)
1. **Visão (V):**
   - Entradas: `flashcards-data.js` (`window.MEDHELP_FLASHCARDS_DATA`), `questoes-data.js` (`window.MEDHELP_QUESTOES_DATA`), `agenda-data.js` (`window.MEDHELP_AGENDA_DATA`) e `materiais-data.json` (cache `localStorage` `medhelp_materiais_cache_v1` + `fetch` `no-cache`).
   - Saídas: interface reestruturada na Home (`index.html`, `styles.css`, `home.js`) e no Catálogo (`materiais.html`, `materiais.css`, `materiais.js`), mantendo 100% de compatibilidade com `analytics.js`, `agenda.js`, `_site_publish_utils.py`, GitHub Pages (`/home/vvgfilhos/`) e symlinks em `/home/vvgfilhos/medhelp/`.
2. **Link (L):**
   - Zero modificação em IDs de pastas do Google Drive, URLs de visualização/download, dados de `*-data.js` / `*-data.json` ou ID GA4 (`G-ZRZ8CP11KF`).
   - Carregamento seguro de `materiais-data.json` em `home.js` com `try/catch`, leitura instantânea de `localStorage` (`medhelp_materiais_cache_v1`) e fallback limpo (exibindo apenas `3 pastas` sem números quebrados caso aberto via `file://` offline sem cache).
3. **Arquitetura (A):**
   - **`index.html` + `styles.css` + `home.js` (+ symlink `medhelp/home.js` e whitelist em `/.gitignore`):**
     - Preservação estrita do contrato DOM de `analytics.js`: todo item navegável permanece como `a.sub-item[href]` dentro de `.pasta-bloco` contendo `.pasta-nome`, com o rótulo isolado em `.sub-nome` e a contagem separada em `.sub-count`.
     - Preservação estrita do contrato DOM de `agenda.js`: `#agenda-semana`, `#agenda-semana-titulo`, `#agenda-semana-periodo`, `#agenda-semana-eventos`, `#agenda-semana-lembretes` e `.agenda-cta`.
     - Atualização de `publicar_flashcards_site.py` e `publicar_questoes_site.py` para carimbar `stamp_html_asset_version` também em `index.html` a cada publicação futura.
   - **`materiais.html` + `materiais.css` + `materiais.js`:**
     - Resolução hierárquica de nós (`findNodePath`) suportando `?bloco=`, `?pasta=` e `?sub=` com sincronização `history.replaceState` sem quebrar rotas existentes.
     - Adaptação responsiva sincronizada via CSS + `window.matchMedia('(max-width: 820px)')` mantendo estado único entre árvore lateral, breadcrumb, faixa de subpastas clicáveis, pílulas mobile e busca instantânea.
     - Construção 100% DOM pura (`createElement`, `createElementNS`, `textContent` — zero `innerHTML`).
4. **Estilo (E) — `applying-brand-guidelines` + `impeccable` + `better-ui`:**
   - Modo claro obrigatório (`#F8F9F6`, `#FFFFFF`, `#FAFBF8`, `#F3F6EE`), uso estrito do Verde Musgo (`#556B2F`) apenas em `"Esta semana"`, `Flashcards`/`Questões` e controles primários ativos.
   - Raios concêntricos (`outerRadius = innerRadius + padding`), alinhamento óptico de `2px` no lado de ícones, `stroke-width: 1.5px` com `vector-effect: non-scaling-stroke`, alvos de toque `>= 44px` em 100% dos controles interativos, `:hover` isolado em `@media (hover: hover)` e contraste WCAG AA `>= 4.5:1`.
5. **Gatilho (G):**
   - Validação sintática (`node --check`), testes automatizados de contratos DOM/GA4/SWR/rotas, `impeccable detect`, `impeccable measure align` (`0 findings`) e inspeção visual renderizada em `1440×900`, `1024×768`, `768×1024` e `390×844`.


---

## 36. Calculadora de Notas do 6º Período & Contagem Regressiva Automática de Provas (`calculadora` + `agenda` — Item 36)

### 36.1 Diagnóstico & Brainstorming Validado (`/medhelp-brainstorming`)
- **Dor 1 — Calculadora de Notas (`calculadora.html`):** Todo semestre o grupo da sala repete *"quanto preciso tirar na próxima prova para passar?"*. Os estudantes do **6º período de Medicina UNDB (2026.2)** precisam de uma página limpa, pré-configurada com os pesos oficiais do Regimento (arts. 9º e 16), que salve as notas apenas no dispositivo (`localStorage`) e calcule instantaneamente quanto falta tirar na(s) avaliação(ões) pendente(s) para atingir $\text{MF} = \frac{N_1 + N_2 + N_3}{3} \ge 7{,}0$ ($N_1 + N_2 + N_3 \ge 21{,}0$), **sem** calculadora de faltas e **sem** pesos editáveis.
- **Dor 2 — Contagem Regressiva Automática de Provas (`agenda-data.js` + `agenda.js`):** Como a agenda já possui datas estruturadas, o portal deve calcular automaticamente quantos dias restam para a **próxima Prova ou OSCE** (ignorando aulas comuns de habilidades e simulados) e exibir apenas o próximo marco em destaque no topo do card `"Esta semana"` (`index.html`) e no topo de `agenda.html`.
- **Decision Log Aprovado (D1–D6, Opção 1):**
  - **D1:** Escopo fixo nas 3 disciplinas do 6º período (`Módulo [Modular + TFC]`, `LHM` e `IESC`), sem faltas.
  - **D2:** Média simples $(N_1 + N_2 + N_3)/3 \ge 7{,}0$ para todas; em `Módulo`, $N_1 = 100\%$ Tutoria, $N_2 = 50\%$ Prova Cognitiva $+ 50\%$ Prova TFC, $N_3 = 40\%$ Lacuna Zero $+ 40\%$ Mentoria $+ 10\%$ Conferência $+ 10\%$ TBL; em `LHM`, $N_1 = 100\%$ OSCE, $N_2 = 100\%$ Prova Cognitiva, $N_3 = 25\%$ Prática Simulada $+ 25\%$ READ $+ 50\%$ Práticas Monitoradas; em `IESC`, $N_1 = 100\%$ RCO, $N_2 = 100\%$ Prova Institucional, $N_3 = 100\%$ Dossiê de Problematização + Banner.
  - **D3:** Página dedicada `calculadora.html` acessada por um card/atalho compacto na sidebar (`portal-sidebar`) do `index.html`.
  - **D4:** Contagem regressiva restrita a `tipo: 'prova'` (salvo `contagem: false`) e eventos explicitamente marcados com `contagem: true` (como o `OSCE — Estações Práticas`, mantendo `tipo: 'habilidades'` para preservar a paleta e a legenda mensal).
  - **D5:** Persistência 100% privada em `localStorage` com `try/catch` (fallback em memória no Safari Privado) e zero transmissão de notas ao GA4.
  - **D6:** Interface com controle segmentado por disciplina (`Módulo` · `LHM` · `IESC`), motor declarativo isolado em `calculadora-config.js` e solver linear algébrico em `calculadora.js`.

### 36.2 Especificação Técnica (Ciclo V.L.A.E.G.)
1. **Visão (V):**
   - Entradas: Notas de `0` a `10` (aceitando `,` ou `.`) digitadas pelo aluno em `calculadora.html` + marcos de `agenda-data.js`.
   - Saídas: Veredito instantâneo da nota necessária na(s) avaliação(ões) em branco (ou média final fechada) persistido em `localStorage` (`medhelp_calculadora_6p_v1`) + faixa automática da próxima Prova/OSCE (`É hoje!`, `Amanhã`, `em X dias`) em `index.html` e `agenda.html`.
2. **Link (L):**
   - Zero chamadas de rede para cálculo; GA4 (`G-ZRZ8CP11KF`) registra apenas navegação e troca de aba (`click_calculadora_home`, `calculadora_trocar_disciplina`, `calculadora_limpar`), jamais valores numéricos das notas.
3. **Arquitetura (A):**
   - **Separação de Camadas:** `calculadora-config.js` (pesos e metadados das 3 disciplinas) separado de `calculadora.js` (solver linear algébrico, `safeStorage`, formatação `pt-BR` e construção DOM pura sem `innerHTML`).
   - **Agenda (`agenda-data.js` + `agenda.js`):** campo opcional `contagem: true | false` normalizado em `normalizeEvents` (`incluirContagem = item.contagem === true || (tipo === 'prova' && item.contagem !== false)`) + helper puro `getNextExamCountdown(normalizedEvents, referenceDate)` exportado em `MedhelpAgenda`.
   - **Raiz GitHub Pages & Espelhamento:** arquivos físicos em `/home/vvgfilhos/` (`calculadora.html`, `calculadora.css`, `calculadora-config.js`, `calculadora.js`), symlinks em `/home/vvgfilhos/medhelp/` e liberação em `/home/vvgfilhos/.gitignore`.
4. **Estilo (E) — `applying-brand-guidelines` + `impeccable` + `better-ui`:**
   - Modo claro orgânico (`#F8F9F6`, `#FFFFFF`, `#F3F6EE`, `#556B2F`), `Playfair Display` + `Inter` com `font-variant-numeric: tabular-nums`, raios concêntricos (`outer = inner + padding`), zero barras unilaterais em caixas arredondadas, zero eyebrows proibidos na nova superfície, ícones SVG `stroke-width: 1.5px` (`currentColor`), alvos de toque `>= 44px`, `:hover` sob `@media (hover: hover)` e contraste WCAG AA `>= 4.5:1`.
5. **Gatilho (G):**
   - Validação sintática (`node --check`), suíte unitária exaustiva do solver algébrico e da contagem regressiva em datas-limite, auditoria `impeccable measure align` e inspeção visual renderizada desktop/mobile, documentadas em `system_log.md`.

---

## 37. Reorganização Estrutural dos Arquivos do Portal Web (`assets/{css,js,data}` + `medhelp/portal/` — Item 37)

### 37.1 Diagnóstico & Decision Log Validado (`/medhelp-brainstorming`)
- **Problema Observado:** O crescimento do Portal Medhelp para 6 páginas interativas resultou em **28 arquivos soltos** na raiz de `$HOME` (`/home/vvgfilhos/`, raiz do GitHub Pages) e **28 symlinks soltos** poluindo a raiz do workspace VS Code (`/home/vvgfilhos/medhelp/`).
- **Decisões Aprovadas com o Usuário:**
  - **D1 — Preservação de URLs Públicas e Deploy Nativo do GitHub Pages:** Manter apenas as **6 páginas `.html`** (`index.html`, `flashcards.html`, `questoes.html`, `materiais.html`, `agenda.html`, `calculadora.html`) na raiz do repositório Git (`/home/vvgfilhos/*.html`), garantindo zero quebra de favoritos/links compartilhados pelos alunos, preservação integral de `localStorage` e funcionamento contínuo do modo `Deploy from a branch (main / root)` sem intervenção manual no painel do GitHub.
  - **D2 — Hierarquia Modular Única (`assets/{css,js,data}`):** Concentrar todos os **22 arquivos não-HTML** da raiz sob um único diretório `/home/vvgfilhos/assets/` subdividido por responsabilidade:
    - `assets/css/`: `styles.css`, `study-base.css`, `flashcards.css`, `questoes.css`, `materiais.css`, `agenda.css`, `calculadora.css` (7 arquivos).
    - `assets/js/`: `home.js`, `analytics.js`, `study-core.js`, `flashcards.js`, `questoes.js`, `materiais.js`, `agenda.js`, `calculadora.js` (8 motores).
    - `assets/data/`: `flashcards-data.js`, `flashcards-data.json`, `questoes-data.js`, `questoes-data.json`, `materiais-data.json`, `agenda-data.js`, `calculadora-config.js` (7 payloads de dados/configuração).
  - **D3 — Limpeza Total da Raiz do Workspace (`medhelp/portal/`):** Remover os 28 symlinks soltos da raiz de `/home/vvgfilhos/medhelp/` e substituí-los por um único diretório [`medhelp/portal/`](file:///home/vvgfilhos/medhelp/portal) contendo os symlinks das 6 páginas `.html` (`-> ../../<pagina>.html`) e o symlink de diretório `assets -> ../../assets`, garantindo paridade relativa `1:1` entre `https://gabrieltrovao12.github.io/Medhelp/`, `file:///home/vvgfilhos/index.html` e `file:///home/vvgfilhos/medhelp/portal/index.html`.
  - **D4 — Sincronização Coordenada do Bot `medhelp-catalogo-drive` e Compiladores Python:** Atualizar `CATALOGO_CONFIG.GITHUB.FILE_PATH` para `'assets/data/materiais-data.json'` com deploy coordenado via `clasp push` + `git push` (isolando apenas os arquivos do portal/governança sem tocar em modificações locais pendentes de `.agents/`), evitando recriação de `materiais-data.json` na raiz pelo trigger de 15 minutos.

### 37.2 Especificação Técnica (Ciclo V.L.A.E.G.)
1. **Visão (V):**
   - Entradas: 28 arquivos atuais do portal + scripts publicadores Python + projeto GAS `medhelp-catalogo-drive`.
   - Saídas: Raiz `medhelp/` 100% limpa (apenas `medhelp/portal/`), raiz Git com apenas os 6 `.html` + `assets/{css,js,data}` e pipelines de publicação apontando para `assets/data/`.
2. **Link (L):**
   - Atualização de `/.gitignore` (substituindo as 22 entradas soltas por `!/assets/` e `!/assets/**`).
   - Sincronização de `scripts/apps-script/medhelp-catalogo-drive/Config.js` via `clasp push` no `scriptId` de produção (`1BdGtGvrIKeLB29LMxXB80OBo0DZL-hV_0gBeypiiQ3WmU_oeF4YYFNU5`).
3. **Arquitetura (A):**
   - **HTMLs (`6` páginas):** `<link rel="stylesheet" href="assets/css/...">`, `<script src="assets/js/...">` e `<script src="assets/data/...">` (mantendo links internos `<a href="*.html">` intactos).
   - **Motores JS (`flashcards.js`, `questoes.js`, `materiais.js`):** atualização das constantes/chamadas `fetch()` para `'assets/data/flashcards-data.json'`, `'assets/data/questoes-data.json'` e `'assets/data/materiais-data.json'`.
   - **Compiladores Python (`_site_publish_utils.py`, `publicar_flashcards_site.py`, `publicar_questoes_site.py`):**
     - `atomic_write_text`: resolver `dest = dest.resolve()` quando o alvo já existir como symlink, impedindo substituição acidental de symlinks por arquivos regulares caso `--out-dir` aponte para `medhelp/portal`.
     - `stamp_html_asset_version`: suportar caminhos com ou sem prefixo de subpasta (`(?:assets/data/)?<asset_filename>`), preservando o prefixo existente no HTML.
     - `write_bundle_outputs`: gravar `*-data.json` e `*-data.js` em `out_dir / "assets" / "data"` quando `out_dir` contiver a estrutura do portal (ou criar `assets/data` por padrão no diretório de saída do site).
4. **Estilo (E):**
   - Zero alteração visual nas 6 páginas; atualização limpa da documentação em `medhelp/README.md` e `scripts/apps-script/medhelp-catalogo-drive/README.md`.
5. **Gatilho (G):**
   - Validação sintática (`node --check`, `py_compile`), suíte automatizada verificando resolução física de 100% dos `<link>`, `<script>`, `<a>` e `fetch()` tanto a partir de `/home/vvgfilhos/` quanto de `/home/vvgfilhos/medhelp/portal/`, testes unitários dos compiladores Python e VM do `medhelp-catalogo-drive`, seguidos de `clasp push` e `git push`.
