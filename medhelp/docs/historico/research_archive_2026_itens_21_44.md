# Arquivo Histórico de Especificações — Medhelp (2026, Itens 21 a 44)

> Entradas arquivadas de `research.md` (Seções 21 a 44) durante a consolidação arquitetural para manter o documento ativo enxuto.
> Seções anteriores (0 a 20) encontram-se em [`research_archive_2026.md`](file:///home/vvgfilhos/medhelp/docs/historico/research_archive_2026.md).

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

---

## 38. Redesign Editorial dos PDFs de Tutoria no Colab — Variação C: Faixa Assimétrica + Clássico Serifado (`Orquestrador_Hibrido.ipynb` — Item 38)

### 38.1 Diagnóstico & Decision Log Validado com o Usuário
- **Problema Observado:** As capas e separadores gerados pelo [`Orquestrador_Hibrido.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/Orquestrador_Hibrido.ipynb) usavam layout simples em `Helvetica` pura, pouca ênfase visual no número do objetivo e na pergunta norteadora, emojis Unicode (`🎥`, `📋`, `⚠`) incompatíveis com fontes Type1 padrão do ReportLab (gerando glifos `.notdef` em leitores de PDF), separadores excessivamente vazios sem vínculo visual com a capa, ausência de sumário clicável para as fontes e perda do nome do canal do YouTube (`channelTitle`) durante a curadoria na Célula 5.
- **Decisões Aprovadas (Prototipação Interativa v1 → v2 → Variação C Definitiva):**
  - **D1 — Modelo Visual Definitivo (Variação C — Faixa Assimétrica + Clássico Serifado):**
    - **Capa:** Cabeçalho superior *full-bleed* bipartido com bloco esquerdo em verde oliva escuro (`#3F5022`) destacando o número monumental do objetivo em serifa (`OBJETIVO` + `01` + `{FACULDADE}`) e bloco direito em verde musgo (`#556B2F`) com `{MODULO_NOME} • {PROBLEMA_NOME}` e o título em serifa branca; logo abaixo, faixa dedicada de largura total em verde-sálvia suave (`#F4F6F1`) dando protagonismo à **Pergunta Norteadora** em serifa itálica com aspas editoriais (`#A3B18A`); corpo branco limpo no estilo Clássico Serifado.
    - **Separador Interno:** Faixa superior bipartida (`#3F5022` com `OBJETIVO XX` | `#556B2F` com `{MODULO_NOME}` e `{PROBLEMA_NOME}`) + estrutura assimétrica `28/72` com coluna lateral esquerda em `#F4F6F1` (`MEDHELP / {FACULDADE}`, contador monumental `02/03` em serifa e link clicável `↑ Voltar à Capa`) e área principal branca à direita com título do livro em serifa grande, filete verde musgo, capítulo e seção.
  - **D2 — Sem Contracapa e Sem Metadados Poluentes:** Descartada a criação de contracapa final; removidos completamente o badge/coluna de nível (`CONCEITO`/`MECANISMO`/`CLÍNICA`), o cabeçalho `"Obra"`, a expressão `"Roteiro de Tutoria PBL"` e a linha de contagem/páginas originais no separador.
  - **D3 — Nomenclatura e Canal nas Videoaulas:** Renomeada a seção de checklist para **`Tópicos Importantes`** e a de vídeos para **`Videoaulas Complementares`**, preservando `channelTitle` da YouTube Data API v3 no campo `canal` de `config.json` para exibir o selo do canal referência (ex.: `Estratégia MED`, `SanarFlix`).
  - **D4 — Controle Explícito na Célula 2 (`MODULO_NOME`, `PROBLEMA_NOME`, `INCLUIR_INDICE_FONTES`):** Flag booleana `INCLUIR_INDICE_FONTES = True/False` para ligar ou desligar a seção **`Fontes Incluídas`** (com linha pontilhada e número da página no PDF final `p. X` clicável via anotação PDF nativa `/Link`), além de campos opcionais `MODULO_NOME` e `PROBLEMA_NOME` com *graceful fallback* quando vazios.

### 38.2 Especificação Técnica (Ciclo V.L.A.E.G.)
1. **Visão (V):**
   - Entradas: `config.json` calibrado + parâmetros da Célula 2 (`FACULDADE`, `MODULO_NOME`, `PROBLEMA_NOME`, `INCLUIR_INDICE_FONTES`).
   - Saídas: PDFs por objetivo (`Objetivo XX.pdf`) diagramados em A4 com Capa Variação C, Separadores Variação C, anotações internas `/Link` bidirecionais (`Capa ↔ Separadores`), links externos do YouTube e bookmarks digitais (`outline`).
2. **Link (L):**
   - Zero custo adicional de API: `canal` é extraído diretamente do payload `snippet.channelTitle` já retornado por `buscar_youtube` na Célula 5, mantendo retrocompatibilidade total com `config.json` antigos sem a chave `canal`.
3. **Arquitetura (A):**
   - **Tipografia UTF-8 Embarcada com Self-Healing (`_registrar_fontes_editoriais`):** Registro automático de famílias TrueType (`NotoSerif` + `NotoSans` → fallback `LiberationSerif` + `LiberationSans` → `DejaVuSerif` + `DejaVuSans` → fallback Type1 `Times-Roman` + `Helvetica`), garantindo suporte nativo a acentuação, travessões, letras gregas médicas (`α`, `β`) e subscritos (`PaO₂`), substituindo todos os emojis por primitivos vetoriais nítidos no ReportLab.
   - **Flowables Full-Bleed de Altura Dinâmica na Capa:** `BaseDocTemplate` com `Frame` de largura total (`0..W`) combinado a `CoverBipartiteHeaderFlowable`, `GuidingQuestionBandFlowable`, `Indenter(43, 43)`, `TopicChecklistItemFlowable`, `SourceIndexRowFlowable` e `VideoRowFlowable`, impedindo sobreposição ou corte em títulos/perguntas longas e paginando automaticamente capas extensas.
   - **Navegação Clicável Exata (`pypdf.annotations.Link`):** Pré-cálculo determinístico da página exata de cada separador (com recalibração automática em memória caso uma capa ocupe `> 1` página) e injeção de anotações `/Link` sem borda tanto nas linhas de `Fontes Incluídas` (`Capa → Separador`) quanto no botão `↑ Voltar à Capa` (`Separador → Capa pág. 1`).
4. **Estilo (E) — `applying-brand-guidelines` + `impeccable`:**
   - Paleta orgânica Medhelp com contraste verificado WCAG AA (`>= 4.5:1` em todas as superfícies): `#3F5022` e `#556B2F` com textos `#FFFFFF` e `#EBF2E1`; superfície sálvia `#F4F6F1` com borda `#DCE3D3`; texto primário `#243342`/`#2C3E50` e secundário `#5A6872` sobre `#FFFFFF`.
5. **Gatilho (G):**
   - Atualização de `VERSAO_LOCAL` no Guardião de Versão, validação JSON/AST do `.ipynb`, suíte laboratorial cobrindo todos os cenários (com/sem fontes, com/sem módulo e problema, com/sem fusão, títulos longos, capa multipágina, links internos `/Link` e externos `/URI`) e inspeção visual das páginas A4 renderizadas via `pdftoppm`.

---

## 39. Sincronização OCANES `# Prompt Corte` (NotebookLM) ↔ `Orquestrador_Hibrido.ipynb` (Item 39)

### 39.1 Diagnóstico & Decisões Alinhadas com o Usuário
Auditoria cruzada entre o `# Prompt Corte` (usado no NotebookLM) e o motor de conversão/offsets do [`Orquestrador_Hibrido.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/Orquestrador_Hibrido.ipynb) pós-Variação C identificou 5 ajustes cirúrgicos de sincronização:
1. **Vazamento de limitadores manuais para a capa:** comandos como `-> APENAS Capítulo 14` permaneciam em `🎯 OBJETIVO:` e eram copiados para `pergunta_completa` na faixa **Pergunta Norteadora** entregue ao aluno.
2. **Preservação de numeração dos objetivos:** ausência de `[NN]` na linha `🎯 OBJETIVO` permitia renumeração involuntária pela Célula 6 quando um objetivo anterior caía em `⚠️ [SEM COBERTURA]` ou em rodadas parciais.
3. **Respeito determinístico à flag `do leitor`:** `# Prompt Corte` sinalizava `pp. [XX–YY do leitor]`, mas a Célula 6 descartava a flag ao extrair apenas `list[int]`, permitindo deslocamento silencioso indevido quando o livro possuía `offset != 0` em `offsets.json` e `página + offset` ainda cabia no total de páginas do PDF.
4. **Remoção do campo morto `"nivel"` + padronização visual:** `"nivel"` (`conceito`/`mecanismo`/`clinica`) deixou de existir visualmente na Variação C; padronizar `Capítulo X:` nos exemplos e explicitar ordem didática dos blocos `📚` melhora a consistência de **Fontes Incluídas**, separadores e merge exato de capítulos.
5. **Decisões de escopo confirmadas pelo usuário:**
   - Atualizar `# Prompt Corte` (versionado em [`docs/Prompt-Corte-NotebookLM.md`](file:///home/vvgfilhos/medhelp/docs/Prompt-Corte-NotebookLM.md)) + sincronizar Células 0, 5 e 6 de `Orquestrador_Hibrido.ipynb`.
   - Manter teto enxuto de **1 a 2 blocos `📚`** por objetivo (Norma N2).
   - Manter preenchimento manual de `MODULO_NOME` e `PROBLEMA_NOME` na Célula 2.

### 39.2 Especificação Técnica (Ciclo V.L.A.E.G.)
1. **Visão (V):** Entrada = roteiro emitido pelo `# Prompt Corte` no NotebookLM; Saída = `config.json` enxuto (sem `"nivel"`, com `pagina_do_leitor: bool`, numeração preservada e `pergunta_completa` higienizada) pronto para o motor PDF Variação C.
2. **Link (L):** 100% retrocompatível com `config.json` legados (via `corte.get('pagina_do_leitor')` default `False` e ausência opcional de `"nivel"`).
3. **Arquitetura (A):**
   - [`docs/Prompt-Corte-NotebookLM.md`](file:///home/vvgfilhos/medhelp/docs/Prompt-Corte-NotebookLM.md): versão canônica OCANES do `# Prompt Corte` (numeração `🎯 OBJETIVO NN:`, higienização de limitadores em `[A].3`/`N4`/`[E]`/`[S]`, typo `CARDINALIDADE`, ordem didática de blocos `📚`, `Capítulo X:` uniforme, template `[S]` com 1 linha `📂` + bloco explícito `⚠️ [SEM COBERTURA]`).
   - [`scripts/colab/Orquestrador_Hibrido.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/Orquestrador_Hibrido.ipynb):
     - Célula 0: bump de `VERSAO_LOCAL`.
     - Célula 5: substituir `nivel: str` por `pagina_do_leitor: bool = False` em `CorteJSON`; pular aplicação de offset em `aplicar_offsets_deterministicos` quando `corte.get('pagina_do_leitor')` for verdadeiro; preservar integridade de `paginas_originais` em `consolidar_cortes_contiguos` apenas quando os cortes compartilham o mesmo modo `pagina_do_leitor`.
     - Célula 6 (`SYSTEM_PROMPT_CONVERSAO`): remover `"nivel"`, instruir preservação estrita da numeração de objetivos (mesmo após `SEM COBERTURA`), higienizar comandos operacionais de `pergunta_completa`/`titulo` (defesa em profundidade) e preencher `pagina_do_leitor` com base em `"do leitor"` / `"sem numeração impressa"`.
4. **Estilo (E):** Capa e separadores Variação C mais limpos (zero vazamento de comandos internos na Pergunta Norteadora e nomenclatura capitular uniforme em Fontes Incluídas).
5. **Gatilho (G):** Validação JSON/AST do notebook, suíte unitária em Python (offsets com `pagina_do_leitor=True/False`, recalibração idempotente, consolidação contígua e retrocompatibilidade) e **Teste de Laboratório** simulado do `# Prompt Corte` + Célula 6 (conforme `medhelp-prompt-engineering`).

### 39.3 Segunda Passada Forense (Prevenção de Falhas Silenciosas)
Auditoria adicional de casos de borda adicionou 6 salvaguardas preventivas sem alterar o fluxo do usuário:
1. **Fim da contagem manual de inteiros pelo LLM (`IntervaloPaginas` → expansão Python):** `CorteJSON` passa a receber `intervalos: list[IntervaloPaginas]` (`{inicio, fim}`) e `normalizar_objetivos_extraidos` expande deterministicamente para `paginas: list[int]` no `config.json` (eliminando salto de página em seções longas, corte acidental apenas das pontas `[inicio, fim]` e desperdício de tokens, além de capturar intervalos invertidos `fim < inicio`).
2. **Escrita atômica anti-`0 bytes` no Google Drive FUSE (`_salvar_pdf_atomico` / `_salvar_json_atomico`):** gravação prévia em `/tmp` com `flush()` + `os.fsync()`, validação `>= 1024 bytes` para PDFs e cópia com retry para o Drive FUSE (prevenindo o caso real de arquivo `0 B` detectado no Problema 01).
3. **Desduplicação automática de páginas de fronteira (`consolidar_cortes_contiguos`):** quando dois capítulos/seções distintos do mesmo arquivo compartilham página de transição (ex.: `Cap. 5 pp. 141–160` e `Cap. 6 pp. 160–175`), a página repetida é removida do 2º corte (sincronizando `paginas_originais`), evitando bloqueio fatal em `validar_config` e folha duplicada no PDF.
4. **Sanitização determinística pós-LLM (`normalizar_objetivos_extraidos` & `validar_config`):** normalização de IDs (`"Objetivo 1"` → `"01"`), remoção por regex de limitadores residuais (`-> APENAS...`), descarte de objetivos com `cortes: []`, roteamento de `pagina_do_leitor=True` quando `p > total_paginas` em partes fatiadas (`_parte2.pdf`) e aviso não-bloqueante na Célula 7 para cortes `> 80` páginas.
5. **Idempotência na Célula 8 e Alerta de Sobras na Célula 9:** `adicionar_videos` reinicia `obj['videos'] = []` a cada execução (evitando duplicar vídeos ao re-rodar) e envia `titulo + pergunta_completa` para `planejar_videos`; Célula 9 alerta caso existam PDFs antigos em `saida/` fora do lote atual.
6. **Blindagens extras no `# Prompt Corte`:** fallback explícito para diretrizes/protocolos/artigos sem numeração capitular (evitando `"Capítulo 1"` inventado), anti-redundância entre livros equivalentes (proibindo repetir o mesmo eixo em 2 livros), suporte a capítulos curtos/monotemáticos (ex.: Harrison), suporte a página única (`p. XX`) e proibição de asteriscos Markdown (`**`) nas linhas `🎯/📚/📂`.

### 39.4 Diretiva de Fontes Externas em PDF (`USAR PDF:` / `ADICIONAR PDF:` + `[COMPLETO]`)
Para cobrir objetivos em que o livro-texto não tem referência satisfatória e o aluno/monitor baixa artigos ou salva sites em PDF diretamente na pasta do Drive (sem precisar subir esses PDFs no NotebookLM nem contar páginas):
1. **No `# Prompt Corte` (`docs/Prompt-Corte-NotebookLM.md`):**
   - Adicionadas duas diretivas pass-through opcionais na frente do objetivo:
     - `-> USAR PDF: Arquivo.pdf` (opcionalmente `+ Arquivo2.pdf`, `| Título da Referência` ou `| pp. X–Y`): substitui a busca nos livros anexados (sem retornar `⚠️ [SEM COBERTURA]`), higieniza o comando da linha `🎯 OBJETIVO` e emite o bloco `📚` / `📂` com `📄 [COMPLETO]` (ou `📄 pp. [X–Y do leitor]` se páginas forem informadas).
     - `-> ADICIONAR PDF: Arquivo.pdf`: realiza a busca normal no livro-texto (1 bloco `📚`) e anexa o PDF externo informado como 2º bloco `📚` complementar (respeitando o teto N2 de 2 blocos).
2. **No `Orquestrador_Hibrido.ipynb` (Células 0, 3, 5 e 6):**
   - `CorteJSON` ganha `documento_completo: bool` (`intervalos: []` quando `[COMPLETO]`).
   - `normalizar_objetivos_extraidos` preserva cortes com `documento_completo=True` e amplia `_limpar_limitadores_busca` para remover `-> USAR PDF:` / `-> ADICIONAR PDF:` residuais.
   - `aplicar_offsets_deterministicos` resolve o nome do arquivo no Drive (com fuzzy match) e, quando `documento_completo=True`, expande automaticamente `1..total_paginas` via `PdfReader` (marcando `pagina_do_leitor=True`, imune a offsets).
   - Célula 3 explicita que artigos/sites salvos em PDF usam `offset = 0`.

---

## 40. Evolução Integrada do `Orquestrador_Hibrido.ipynb` — Fusão em Memória, Verificador de Texto, Duração no Selo, Rodapé Discreto e PDF Consolidado (Item 40)

### 40.1 Diagnóstico & Escopo
Evolução cirúrgica sobre a base Variação C (`2026-12-27T14:35:00Z`) do [`Orquestrador_Hibrido.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/Orquestrador_Hibrido.ipynb), adicionando 5 capacidades integradas de curadoria, verificação e distribuição sem custo adicional de API e com 100% de retrocompatibilidade com `config.json` anteriores:
1. **Controles declarativos na Célula 2:** `FUSOES = []`, `GERAR_PDF_COMPLETO = False` e `INCLUIR_RODAPE_PAGINAS = True`.
2. **Fusão determinística em memória (`aplicar_fusoes`):** permite fundir pares ou trios de objetivos (ex.: `[("03", "04")]` ou `[("01", "02", "03")]`) nas Células 7, 8 e 9 sem sobrescrever nem destruir os objetivos separados em `config.json` (permitindo alterar `FUSOES` e re-rodar com custo zero de Gemini).
3. **Verificador de offset por texto na Célula 7 (`extrair_preview_primeira_pagina`):** extrai as 2 primeiras linhas não-vazias da 1ª página física de cada corte para auditoria visual imediata do recorte antes de gerar os PDFs, tratando páginas escaneadas sem OCR com fallback explícito.
4. **Duração da videoaula no selo da capa (`Estratégia MED · 28 min`):** persiste `duracao_min` (já retornado por `buscar_youtube`) em `video_entry` e exibe `canal · XX min` (com *graceful fallback* e truncamento apenas do nome do canal para nunca cortar os minutos) na capa Variação C, na Célula 7 e na Célula 8.
5. **Rodapé discreto nas páginas recortadas (`_aplicar_rodape_pagina_recortada`):** carimbo vetorial discreto `Obj. XX · k/N` no canto inferior direito apenas das páginas recortadas dos livros (respeitando `mediabox`/`cropbox` deslocados e `/Rotate` `0/90/180/270` sem mutar o `PdfReader` em cache).
6. **PDF único consolidado do problema (`gerar_pdf_completo`):** gera `{PROBLEMA_NOME} — Completo.pdf` (fallback `Tutoria — Completo.pdf`) com bookmarks hierárquicos de 2 níveis (`Objetivo XX — [Título]` → fontes) e links internos `/Link` recalibrados por deslocamento real (`IndirectObject`, ISO 32000-1).

### 40.2 Especificação Técnica (Ciclo V.L.A.E.G.)
1. **Visão (V):**
   - **Entradas:** `config.json` (objetivos separados preservados em disco) + controles da Célula 2 (`FUSOES`, `GERAR_PDF_COMPLETO`, `INCLUIR_RODAPE_PAGINAS`, `MODULO_NOME`, `PROBLEMA_NOME`, `INCLUIR_INDICE_FONTES`).
   - **Saídas:** `Objetivo XX.pdf` individuais (ex.: `Objetivo 01.pdf`, `Objetivo 03+04.pdf`) e, opcionalmente, `{PROBLEMA_NOME} — Completo.pdf` gravados via `_salvar_pdf_atomico`.
2. **Link (L):**
   - Custo zero de novas chamadas de rede: `duracao_min` reaproveita `contentDetails.duration` já consultado em `buscar_youtube`; `sincronizar_videos_config_base` persiste vídeos curados na Célula 8 de volta aos objetivos originais do `config.json` sem colapsar objetivos separados em disco.
3. **Arquitetura (A):**
   - **`aplicar_fusoes(config, fusoes)` (Célula 5):** função pura e idempotente (`copy.deepcopy`, reconhece IDs compostos já fundidos como `"03+04"` sem re-alertar), normaliza IDs (`"3"` → `"03"`), alerta IDs inexistentes sem interromper a execução, preenche `fusao` (`["Objetivo 03: ...", "Objetivo 04: ..."]` para o `FusionBannerFlowable`), combina `titulo` concisamente, distribui e desduplica `subtopicos` (máximo 6 itens equilibrados entre os objetivos fundidos), intercala vídeos sem duplicatas e executa `consolidar_cortes_contiguos` para fundir trechos contíguos e eliminar páginas repetidas/de fronteira.
   - **`extrair_preview_primeira_pagina` (Célula 5 → Célula 7):** reaproveita `readers_cache`, higieniza quebras/espaços de controle das 2 primeiras linhas não-vazias (~100 caracteres) e retorna `"[página escaneada / sem texto selecionável]"` quando não há camada textual.
   - **`_formatar_selo_video` & `VideoComplementarItemFlowable` (Célula 5):** compõe `canal · XX min` | `canal` | `XX min` | `""`; quando o canal é muito extenso, trunca apenas o prefixo do canal preservando integralmente o sufixo ` · XX min` (largura máxima do texto do selo ampliada para `178 pt`).
   - **`_aplicar_rodape_pagina_recortada` (Célula 5):** calcula a caixa visível (`mediabox ∩ cropbox`) e aplica matriz exata para `/Rotate` (`0`, `90`, `180`, `270`) em ReportLab, mesclando o overlay apenas na cópia `PageObject` já inserida no `PdfWriter` (`writer.add_page(...)`), preservando 100% da integridade do `PdfReader` em cache.
   - **`_montar_objetivo_no_writer` & `gerar_pdf_completo` (Célula 5 → Célula 9):** motor unificado DRY de montagem de objetivo com `base_page_idx = len(writer.pages)`, garantindo numeração `p. X` real, bookmarks de 1 ou 2 níveis (`parent=outline_obj`) e destinos `/Link` (`IndirectObject`) exatos para a capa de cada objetivo (`base_page_idx`, nunca `0` global por engano).
4. **Estilo (E) — Variação C (`applying-brand-guidelines` + `better-ui`):**
   - Pílula de rodapé ultradiscreta no canto inferior direito (`Obj. 01 · 4/18` em `MedSans` `7.2 pt` escalável `#5A6872`, fundo branco semi-opaco `alpha=0.88` e borda fina `#DCE3D3` `0.55 pt`, raio `3 pt`), nunca aplicada a capas nem separadores.
   - Na fusão automática, `FusionBannerFlowable` assume as perguntas originais numeradas sem duplicação textual na faixa superior.
5. **Gatilho (G):**
   - Bump de `VERSAO_LOCAL` (`2026-12-27T15:00:00Z`), validação JSON `nbformat v4` + AST de todas as células de código, suíte automatizada dos 5 eixos e inspeção visual via `pdftoppm`.

---

## 41. Refinamento da Curadoria de Videoaulas do YouTube em 2 Camadas (`YouTubeCurator.js` + `Orquestrador_Hibrido.ipynb` — Item 41)

### 41.1 Diagnóstico & Decision Log (`/medhelp-brainstorming`)
- **Problema Observado:** Tanto [`YouTubeCurator.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/YouTubeCurator.js) quanto [`Orquestrador_Hibrido.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/Orquestrador_Hibrido.ipynb) faziam apenas uma busca simples (`maxResults=10`), sem classificação estruturada de autoridade de canal, com limiares de duração divergentes (`10 min` no GAS vs. `6 min` no Colab), sem teto preferencial para evitar lives extensas de 3h+ e sem reforço direcionado quando nenhum canal consolidado vinha nos top 10.
- **Decisões travadas (Opção 1 aprovada):**
  1. **Critério de canal famoso (Tier 1):** 100% via **Whitelist curada** com padrões normalizados (sem acentos + fronteiras de palavra `\b...\b` contra falsos positivos em siglas curtas): *Estratégia MED, Medway, SanarFlix/Sanar, Medcel, Jaleko, MedCof, EuMédicoResidente, Afya/Medcurso/Medgrupo, Aristo, Revisamed* + universidades/hospitais de referência (*USP/FMUSP, UNIFESP, UFMG, UFRJ, Einstein, Sírio-Libanês*).
  2. **Busca em 2 Camadas na YouTube Data API v3:**
     - **Busca 1 (Ampla):** `maxResults=25`, `relevanceLanguage=pt`, `regionCode=BR`, query `{tema} medicina aula`. Classifica candidatos válidos em `Tier 1 (Whitelist)` e `Tier 2 (Fallback)`.
     - **Busca 2 (Reforço Condicional):** dispara **somente** se `Tier 1` vier vazio na Busca 1 (e, no GAS, se houver folga no orçamento de tempo `tempoInicio`). Query enxuta com operador OR dos principais cursinhos (`maxResults=10`), custando `100` unidades adicionais apenas quando necessário.
  3. **Arbitragem OCANES (1 chamada Gemini):** Pool de até 8 candidatos (até 5 `TIER 1` + até 3 `TIER 2`) explicitamente rotulados `[TIER 1 - PRIORITÁRIO]` e `[TIER 2 - FALLBACK]` (além de flag de duração `> 90 min`). Prioridade forte para Tier 1 quando aderente ao núcleo do tema; válvula de escape para Tier 2 caso Tier 1 seja tangencial/genérico ou ausente.
  4. **Duração e filtros unificados:** mínimo rígido **8 min** (`480s`), teto preferencial **90 min** (`5400s` — ordenação prioriza `8–90 min` antes de `> 90 min` dentro de cada tier), filtro de termos proibidos e detecção de títulos em inglês presentes em ambos os scripts.

### 41.2 Especificação Técnica (Ciclo V.L.A.E.G.)
1. **Visão (V):**
   - **Entradas:** `tema` + `YOUTUBE_API_KEY` + `GEMINI_API_KEY` (e `tempoInicio` no GAS; `ids_usados` em ambos).
   - **Saídas:** Mantém 100% os contratos atuais — `> 🎥 **Aula Sugerida:** [Título](url)` (ou `null`) no GAS; `video_entry` (`termo_busca`, `video_id`, `titulo_formatado`, `canal`, `duracao_min`) no Colab.
2. **Link (L):**
   - Reutiliza `YOUTUBE_API_KEY` e `GEMINI_API_KEY`. Nenhuma chamada extra a `channels.list` ou `statistics`. Consumo de cota controlado em `101` a `202` unidades/tema (folga sobre o limite gratuito de `10.000` u/dia).
3. **Arquitetura (A):**
   - [`YouTubeCurator.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/YouTubeCurator.js): constantes centralizadas no topo (`DURACAO_MIN_SEG = 480`, `DURACAO_PREF_MAX_SEG = 5400`, `WHITELIST_CANAL_REGEX`, `QUERY_REFORCO_CANAIS`, `TERMOS_PROIBIDOS`, `ENGLISH_TERMS`, `PT_INDICATORS`); helpers `_normalizarTexto`, `_ehCanalWhitelist`, `_ehTituloEmIngles`, `_executarBuscaYouTube`, `_selecionarPoolCuradoria`; `buscarVideosNoYouTube(tema, apiKey, tempoInicio)` orquestrando Busca 1 + Busca 2 condicional; prompt OCANES atualizado com árvore de decisão Tier 1 → Tier 2 → NENHUM e logs de tier.
   - [`Orquestrador_Hibrido.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/Orquestrador_Hibrido.ipynb) (Células 0 e 5): bump `VERSAO_LOCAL`, constantes espelhadas `WHITELIST_CANAL_REGEX`, `QUERY_REFORCO_CANAIS`, `DURACAO_MIN_SEG = 480`, `DURACAO_PREF_MAX_SEG = 5400`; `buscar_youtube` com `regionCode=BR`, `maxResults=25`, Busca 2 condicional e retorno de pool rotulado com `tier` (`1` ou `2`) e `acima_teto_pref`; `avaliar_com_llm` e logs de `adicionar_videos` atualizados.
4. **Estilo (E):**
   - Saídas finais inalteradas (preserva Variação C nos PDFs e blockquote limpo nos Resumos). Logs de execução passam a exibir `[Tier 1 - Whitelist]` ou `[Tier 2 - Fallback]` para auditoria rápida.
5. **Gatilho (G):**
   - No GAS, Busca 2 só dispara se `tempoInicio` ainda tiver `>= 30s` de folga frente a `CONFIG.TEMPO_LIMITE_MS`; HTTP 403/429 respeitam Exponential Backoff / aborto gracioso sem quebrar lotes. Validação em laboratório com suíte de testes unitários JS (Node VM) + Python (AST/unitários com mocks HTTP).

---

## 42. Evolução Estrutural dos Resumos e Roteiros de Transcrição Pós-Benchmark (`automacao-transcricoes` + `colab_gerador_pdf_premium.ipynb` + `medhelp-flashcards` — Item 42)

### 42.1 Diagnóstico & Decision Log (Benchmark de 10 Plataformas)
Após benchmark estruturado em 5 dimensões (Arquitetura, Rastreabilidade, Camada Visual, Active Recall e Portabilidade) de 10 plataformas (*Learnco AI, Neural Consult, ARIA AI Tutor, RemNote, Turbo AI, StudyFetch, YouLearn AI, Coconote, Mindgrasp* e *Penseum*) cruzado com auditoria do pipeline local (`Transcribe.ipynb` → `automacao-transcricoes` → `colab_gerador_pdf_premium.ipynb` & `medhelp-flashcards`), foram travadas as seguintes decisões de produto:
1. **Rastreabilidade por Slides (SEM timestamps de áudio):**
   - `Transcribe.ipynb` já injeta `--- Slide N ---` no `.txt`, mas `Prompt.js` descartava essa informação.
   - Adotada citação `(Slide X)` / `(Slides X–Y)` na Seção 1 (*Assuntos que vão cair na prova*) e indicação geral `(Slides X–Y)` ao lado dos títulos de subtópicos no resumo teórico (com **Omissão Dinâmica** rigorosa quando o `.txt` não possuir conteúdo de slides). Timestamps de minuto da aula foram descartados.
   - **Descontinuação de Roteiros OSCE no `automacao-transcricoes`:** removido `SYSTEM_INSTRUCTION_OSCE` de `Prompt.js` e o desvio condicional `ehPratica` de `Main.js`; o pipeline passa a operar exclusivamente com `SYSTEM_INSTRUCTION_TEORIA`.
2. **Fala Curta do Docente na Seção 1:**
   - Quando o docente verbalizar alerta explícito de cobrança ou ênfase marcante, incluir citação curta fiel entre aspas e em itálico (higienizada de disfluências orais) acompanhada do contexto objetivo.
3. **Destravamento dos Chips Visuais de Cascata (`.fluxo`) no Modo Teoria:**
   - `colab_gerador_pdf_premium.ipynb` já possuía o motor `estilizar_fluxos_html()`, mas ele só converte parágrafos isolados `<p>A -&gt; B -&gt; C</p>`, enquanto a Norma 2 antiga de `Prompt.js` proibia parágrafos fora de tabelas.
   - `SYSTEM_INSTRUCTION_TEORIA` passa a permitir **1 linha isolada de cascata fisiopatológica/mecanismo** (`Etapa 1 -> Etapa 2 -> Etapa 3`, 2 a 7 passos curtos `<= 75` caracteres, sem bullet `-` nem `>`) logo abaixo do *Conceito-chave* nos subtópicos que contenham sequência causal/fisiopatológica.
4. **Tabelas Comparativas + Box Editorial de Conduta (`blockquote`):**
   - Reforço explícito de tabelas comparativas lado a lado (patologias, diagnósticos diferenciais, classes farmacológicas, marcadores) e conversão de `**Conduta Geral:**` para `> **Conduta Geral:**` a fim de ativar o CSS `blockquote` já existente no PDF Premium.
5. **Checklist de Domínio (Autoavaliação) + Lembrete Determinístico de Flashcards (SEM Active Recall interno e SEM Mermaid):**
   - Perguntas/respostas de *Active Recall / Deep Think* dentro do resumo foram descartadas para manter a revisão ativa centralizada nos Flashcards/Questões do ecossistema; fluxogramas Mermaid também foram descartados pela fragilidade prática.
   - Adicionada a **Seção 4 (`## 4. Checklist de Domínio (Autoavaliação)`)** nos resumos teóricos com 3 a 5 itens `- [ ]` em 1ª pessoa ancorados na aula, seguida por um rodapé determinístico em `Main.js` lembrando o aluno de revisar nos **Flashcards da plataforma** (com link clicável configurável por turma em `TurmaRouter.js`).

### 42.2 Especificação Técnica (Ciclo V.L.A.E.G.)
1. **Visão (V):**
   - **Entradas:** Arquivos `.txt` gerados pelo `Transcribe.ipynb` (contendo transcrição bruta e, opcionalmente, `--- Slide N ---`).
   - **Saídas:** Resumos `.md` teóricos em 4 seções enxutas + rodapé determinístico de revisão, roteiros OSCE `.md` com indicação geral de slides nos títulos dos blocos, PDFs A4 no Colab com chips `.fluxo` ativos e checkboxes vetoriais `.checklist` sem bullets duplicados, e flashcards `.md` limpos sem vazamento de `(Slide X)`.
2. **Link (L):**
   - Custo zero de novas chamadas de API; o rodapé de revisão nos Flashcards é injetado deterministicamente em `Main.js` via `TurmaRouter.js` (`URL_FLASHCARDS` preenchida na `UNDB` e `null` na `CEUMA`, evitando vazamento de URL entre turmas).
3. **Arquitetura (A):**
   - [`scripts/apps-script/automacao-transcricoes/Prompt.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/Prompt.js):
     - `SYSTEM_INSTRUCTION_TEORIA`: rastreabilidade `(Slide X)` / `(Slides X–Y)` com omissão dinâmica; fala curta higienizada na Seção 1; regra de linha isolada `->` para ativar `.fluxo`; reforço de tabelas comparativas; `> **Conduta Geral:**`; e `## 4. Checklist de Domínio (Autoavaliação)` (3–5 itens `- [ ]`).
     - Remoção definitiva de `SYSTEM_INSTRUCTION_OSCE` (e do desvio `ehPratica` em `Main.js`).
   - [`scripts/apps-script/automacao-transcricoes/TurmaRouter.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/TurmaRouter.js) & [`Main.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/Main.js): adicionar `URL_FLASHCARDS` por turma e helper `construirLembreteFlashcards(configEfetiva)` anexado ao `resumoFinal`.
   - [`scripts/colab/colab_gerador_pdf_premium.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/colab_gerador_pdf_premium.ipynb): bump `VERSAO_LOCAL`, CSS vetorial `.checklist` / `.checkbox-box` (quadrado `8.5pt` em `#556B2F` sem glifos Unicode frágeis) e pós-processador `estilizar_checklists_html(html_str)` convertendo `<li>[ ] ...</li>` e `<li>[x] ...</li>`.
   - [`scripts/apps-script/medhelp-flashcards/Config.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/Config.js): atualizar `[C]` e `[N]` de `buildSystemPromptResumos` para ignorar o rodapé institucional `"Revisão Ativa"` e jamais copiar marcadores `(Slide X)` para o texto dos cartões.
4. **Estilo (E):**
   - Conformidade estrita com `applying-brand-guidelines` (`#556B2F`, `#A3B18A`, `#f8faf7`, zero emojis no corpo técnico gerado pelo LLM, checkboxes vetoriais alinhados opticamente no PDF A4).
5. **Gatilho (G):**
   - Validação sintática (`node --check`), testes unitários em Node VM (GAS) + Python (AST/nbformat + renderização real HTML/WeasyPrint dos chips `.fluxo`, `blockquote` e `.checklist`), e registro em [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md).

---

## 43. Brainstorming & Especificação: Migração dos 3 Notebooks Colab para GitHub Actions + Groq Whisper + Python Workers (Abordagem 01 — Item 43)

### 43.1 Diagnóstico & Decision Log Validado (`/medhelp-brainstorming`)
- **Problema Observado:** O fluxo semanal depende de abrir, montar Drive, instalar pacotes (`apt-get`, CUDA, WeasyPrint) e vigiar manualmente 3 notebooks no Google Colab ([`Transcribe.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/Transcribe.ipynb), [`colab_gerador_pdf_premium.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/colab_gerador_pdf_premium.ipynb) e [`Orquestrador_Hibrido.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/Orquestrador_Hibrido.ipynb)), além da limitação de hardware fora de casa (notebook secundário com apenas **4 GB de RAM**, inviabilizando manipulação local de livros-texto médicos pesados).
- **Insight Arquitetural Central:** A dependência do Colab existia primariamente pela GPU do `faster-whisper` e por binários Linux (`WeasyPrint`/`ffmpeg`). Substituindo o Whisper local pela **Groq API (`whisper-large-v3-turbo` em LPU)** e o OCR pesado por `pypdf` + **Gemini Flash Vision**, os 3 pipelines tornam-se workers Python leves executáveis em segundos no **GitHub Actions** com custo **R$ 0/mês**.
- **Decision Log (D1–D9 — Understanding Lock Aprovado em 28/12/2026):**
  - **D1 (Foco Estratégico):** Priorizar redução de trabalho manual operacional antes de novas features de portal.
  - **D2 (Alvo):** Aposentar gradualmente os 3 notebooks do Google Colab em **3 fases independentes**.
  - **D3 (Orçamento):** Custo zero ou quase zero (até ~R$ 20/mês), aproveitando *free tiers* (GitHub Actions + Groq + Gemini já existente).
  - **D4 (Abordagem Escolhida — Abordagem 01):** **GitHub Actions + Groq Whisper + Python Workers** (descartados Cloud Run e Modal.com neste momento para evitar cartão obrigatório no GCP e manter deploy unificado via `git push`; código Python permanece 100% portável para Cloud Run no futuro se houver escala para 5+ turmas).
  - **D5 (Operação do `Orquestrador_Hibrido` na Nuvem — Fase 3):** Executar também no GitHub Actions (7 GB de RAM + rede gigabit, protegendo o notebook de 4 GB). O usuário cola o roteiro do NotebookLM em um arquivo/Google Doc na pasta da sessão no Drive e aciona `Actions -> Tutoria PBL -> Run workflow` escolhendo `modo: preview` (gera `config.json` e salva `PREVIEW.md` com as 2 primeiras linhas reais de cada corte na pasta privada do Drive e/ou e-mail) ou `modo: gerar` (gera PDFs por objetivo + consolidado direto no Drive).
  - **D6 (Substituição da Célula 3 Manual do `Transcribe.ipynb` — Fase 2):** Convenção **híbrida nas pastas de entrada por turma** (`Entrada UNDB` / `Entrada CEUMA` no Drive):
    - *Aula simples (1 áudio sem slide):* jogar o `.m4a` solto já nomeado (ex.: `TFC Clínico - Asma.m4a`).
    - *Aula composta (2+ partes de áudio e/ou PDF de slides):* criar uma subpasta com o nome da aula (ex.: `LHM - Drogas de Abuso/`) e jogar partes de áudio e PDF lá dentro sem precisar renomear cada arquivo individualmente.
    - *Priming automático:* `prompt_whisper` (~35 termos médicos) passa a ser gerado automaticamente pelo **Gemini Flash** a partir do título da aula e do texto extraído dos slides antes da chamada à Groq.
  - **D7 (Prevenção de Condição de Corrida no Arquivamento de `.md`):** Como tanto `medhelp-flashcards` (`Trigger_Resumos.js`) quanto o gerador de PDF Premium consomem `Resumos_Prontos` e o PDF Premium move o `.md` para `Arquivados`, o encadeamento deve ser **estritamente sequencial**:
    `transcribe_worker.py` → webhook `automacao-transcricoes` (gera `.md`) → webhook `medhelp-flashcards` (gera flashcards) → `repository_dispatch` (`gerar_pdf_premium`) ao final do `medhelp-flashcards` → `pdf_worker.py` (gera `(resumo).pdf` e só então arquiva o `.md`).
  - **D8 (Autenticação Google Drive Pessoal):** Utilizar **OAuth2 com `GDRIVE_REFRESH_TOKEN` do próprio usuário** (app GCP em modo *Production* para não expirar em 7 dias), evitando Service Account (que possui cota `0 bytes` e falha com `storageQuotaExceeded` ao criar arquivos novos em Google Drive pessoal).
  - **D9 (Repositório Público & Blindagem de Logs):** Rodar no próprio repositório `gabrieltrovao12/Medhelp` (minutos ilimitados no GitHub Actions + sinergia com o Portal), aplicando **higienização rigorosa de `stdout`** (`::add-mask::` + logs exclusivamente estatísticos sem transcrições, nomes sensíveis, trechos de livros, IDs de pastas ou URLs do Drive). Relatórios detalhados e `PREVIEW.md` ficam restritos ao Google Drive privado / Sheets / E-mail.

### 43.2 Especificação Técnica (Ciclo V.L.A.E.G.)
1. **Visão (V):**
   - **Fase 1 (`pdf_worker.py` — Piloto):** Lê `.md` pendentes em `Resumos_Prontos` (`UNDB` e `CEUMA`) via Google Drive API v3, renderiza `(resumo).pdf` com WeasyPrint (preservando 100% o CSS editorial, chips `.fluxo`, `blockquote` e `.checklist`), faz upload validado (`> 1024 bytes`) para `PDFs_Premium` e move o `.md` para `Arquivados`.
   - **Fase 2 (`transcribe_worker.py`):** Varre `Entrada UNDB` e `Entrada CEUMA` respeitando **janela de estabilização de ≥ 5 minutos** desde o último upload (evitando processar subpasta com upload em andamento no 4G). Extrai texto de slides (`pypdf` + **Gemini Flash Vision** apenas em páginas escaneadas `< 50` chars), gera `prompt_whisper` via Gemini Flash, converte áudio em `.mp3` mono 64 kbps e fatia com `ffmpeg` (blocos `<= 20 min` com overlap de `5s`), transcreve via **Groq (`whisper-large-v3-turbo`, `temperature=0.0`)** com fallback automático para **Gemini Audio** em caso de `HTTP 429`/indisponibilidade, grava o `.txt` padronizado (incluindo `--- Slide N ---` e `**AUDIOS_ORIGEM:**`) e aciona o webhook de `automacao-transcricoes`.
   - **Fase 3 (`tutoria_worker.py`):** Porta o motor Variação C do `Orquestrador_Hibrido.ipynb` (offsets determinísticos, `pagina_do_leitor`, `[COMPLETO]`, `aplicar_fusoes`, curadoria YouTube em 2 camadas, rodapé discreto e PDF consolidado) para execução via `workflow_dispatch` (`modo: preview | gerar`), lendo roteiro/parâmetros da pasta da sessão no Drive e gravando `PREVIEW.md` e PDFs finais no Drive.
2. **Link (L):**
   - **GitHub Secrets necessários:** `GDRIVE_CLIENT_ID`, `GDRIVE_CLIENT_SECRET`, `GDRIVE_REFRESH_TOKEN`, `GEMINI_API_KEY`, `GROQ_API_KEY` (Fase 2), `YOUTUBE_API_KEY` (Fase 3), `GAS_WEBHOOK_TRANSCRICOES_URL` (Fase 2), `WEBHOOK_SECRET` (Fase 2) e JSON/variável privada de mapeamento de IDs de pastas (`MEDHELP_FOLDERS_JSON`, mantendo IDs fora de logs públicos).
   - **Apps Script (`ScriptProperties`):** Reaproveitar `GITHUB_TOKEN` (já utilizado em [`GitHubPublisher.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-catalogo-drive/GitHubPublisher.js)) para disparar `POST /repos/gabrieltrovao12/Medhelp/dispatches` (`event_type: "gerar_pdf_premium"` no fim do `medhelp-flashcards`, e `event_type: "transcribe_aulas"` no vigia de entrada do Drive).
3. **Arquitetura (A):**
   - `scripts/workers/`:
     - `Dockerfile` (publicado em `ghcr.io/gabrieltrovao12/medhelp-worker:latest` com `weasyprint`, `ffmpeg`, `pypdf`, `reportlab`, `google-api-python-client`, `google-genai`, `httpx` e fontes `Inter` + `Playfair Display` + `Noto` pré-instaladas para *cold start* de ~10s).
     - `common/` (`drive_client.py` com retry/backoff e escrita atômica; `log_guard.py` com mascaramento e logs estatísticos seguros para repo público; `setup_oauth_refresh_token.py` utilitário local one-shot para gerar o `GDRIVE_REFRESH_TOKEN`).
     - `pdf_worker.py` (Fase 1), `transcribe_worker.py` (Fase 2) e `tutoria_worker.py` (Fase 3).
   - `.github/workflows/`:
     - `build_worker_image.yml` (reconstrói imagem `ghcr.io` apenas quando `Dockerfile` ou `requirements` mudam).
     - `pdf_premium.yml` (`repository_dispatch: [gerar_pdf_premium]` + `workflow_dispatch` manual).
     - `transcribe_aulas.yml` (`repository_dispatch: [transcribe_aulas]` + `workflow_dispatch` manual).
     - `tutoria_pbl.yml` (`workflow_dispatch` com inputs `turma`, `modo: preview|gerar`, `pasta_sessao`).
4. **Estilo (E):**
   - Preservação 100% idêntica da diagramação editorial aprovada nos PDFs Premium (Item 23/42) e nos PDFs de Tutoria Variação C (Item 38/40), além de `PREVIEW.md` limpo e escaneável salvo no Drive.
5. **Gatilho (G) & Roteiro de Execução Gradual:**
   - **Executar estritamente 1 fase por vez**, validando em laboratório (testes unitários com mocks de Drive/Groq/Gemini + execução piloto real em 1 arquivo de teste no GitHub Actions) e registrando em [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md) e [`task.md`](file:///home/vvgfilhos/medhelp/task.md) antes de avançar para a próxima fase ou arquivar o respectivo notebook `.ipynb` em `scripts/_legado/colab/`.

### 43.3 Detalhamento de Implementação — Fase 1 (Base Compartilhada + Piloto PDF Premium)
1. **Topologia Física do Repositório Git (`/home/vvgfilhos` ↔ `/home/vvgfilhos/medhelp`):**
   - A raiz Git do repositório `gabrieltrovao12/Medhelp` reside em `/home/vvgfilhos` (com whitelist explícita em [`/.gitignore`](file:///home/vvgfilhos/.gitignore)), enquanto o workspace operacional reside em `/home/vvgfilhos/medhelp` (prefixo `medhelp/` na árvore Git remota).
   - Para que o GitHub Actions reconheça nativamente os workflows, os arquivos YAML residem em [`/.github/workflows/`](file:///home/vvgfilhos/.github/workflows) (liberados via `!/.github/` em [`/.gitignore`](file:///home/vvgfilhos/.gitignore)) e são espelhados no workspace via symlink [`medhelp/.github`](file:///home/vvgfilhos/medhelp/.github) (`-> ../.github`), seguindo o mesmo padrão de `medhelp/portal/`.
   - Os paths internos dos workflows referenciam `medhelp/scripts/workers/...`.
2. **Módulos da Base Compartilhada (`scripts/workers/common/`):**
   - [`log_guard.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/log_guard.py): registro automático de segredos (`::add-mask::` por linha e por valor JSON extraído), filtro/formatter `logging` que redige tokens OAuth/API (`ya29.*`, `1//*`, `AIza*`, `gsk_*`, `ghp_*`, `github_pat_*`), URLs e IDs do Google Drive, além de logs estritamente estatísticos/anonimizados (`item#<hash6>`) para segurança em repositório público (D9).
   - [`drive_client.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/drive_client.py): autenticação OAuth2 pessoal (`GDRIVE_CLIENT_ID`, `GDRIVE_CLIENT_SECRET`, `GDRIVE_REFRESH_TOKEN`, `supportsAllDrives=True` para compatibilidade com pastas compartilhadas da `CEUMA`), *Exponential Backoff* com *Full Jitter* (`HTTP 429/5xx` e `403 rateLimitExceeded`), upload atômico *Create-Verify-Then-Swap* (`size >= min_bytes` + validação `md5Checksum` remoto antes de remover versão antiga) e movimentação atômica entre pastas (`move_file_atomic`).
   - [`setup_oauth_refresh_token.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/setup_oauth_refresh_token.py): utilitário CLI local one-shot (`access_type="offline"`, `prompt="consent"`, aproveitando `config/gcp-oauth.keys.json` por padrão) com smoke test na Drive API e descoberta opcional automática (`--discover-folders`) dos IDs de pastas `UNDB`/`CEUMA` para montar o `MEDHELP_FOLDERS_JSON`.
3. **Motor PDF Premium (`scripts/workers/pdf_worker.py`) & Encadeamento Sequencial D7 (`medhelp-flashcards`):**
   - [`pdf_worker.py`](file:///home/vvgfilhos/medhelp/scripts/workers/pdf_worker.py) preserva 100% do `CSS_PREMIUM_TEMPLATE`, normalizadores Markdown, chips `.fluxo`, `blockquote` e `.checklist` vetoriais do [`colab_gerador_pdf_premium.ipynb`](file:///home/vvgfilhos/medhelp/scripts/colab/colab_gerador_pdf_premium.ipynb), operando de forma bi-turma (`UNDB` e `CEUMA`) com `url_fetcher` defensivo (timeout de 5s com fallback para fontes locais embarcadas na imagem Docker).
   - [`GitHubDispatch.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/GitHubDispatch.js) + [`Trigger_Resumos.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/Trigger_Resumos.js): dispara `repository_dispatch` (`event_type: "gerar_pdf_premium"`) **somente** quando `!atingiuTimeout` (evitando corrida com o Daisy-Chain de 60s) e apenas para turmas com `(sucessoTurma + puladosTurma) > 0 && falhasTurma === 0` (garantindo que nenhum `.md` com falha transitória de flashcard seja arquivado prematuramente e permitindo auto-recuperação no ciclo seguinte).

### 43.4 Detalhamento de Implementação — Fase 2 (`transcribe_worker.py` + Groq Whisper + Vigia de Entrada Híbrida)
1. **Topologia de Pastas no Drive & Compatibilidade Retroativa (`MEDHELP_FOLDERS_JSON`):**
   - Cada turma (`UNDB`, `CEUMA`) opera com:
     - `entrada_audios_id` (`Entrada - UNDB` / `Entrada - CEUMA`): pasta híbrida onde o monitor deposita áudios soltos ou subpastas compostas. Caso não declarada explicitamente no `MEDHELP_FOLDERS_JSON` legado da Fase 1, `transcribe_worker.py` resolve automaticamente a subpasta `Entrada - {SIGLA}` (ou variantes `Entrada {SIGLA}` / `{SIGLA} - Entrada`) a partir de `transcricoes_base_id`.
     - `transcricoes_txt_id` (`Transcricoes_Medicina - UNDB` / `Transcricoes_Medicina - CEUMA`): pasta de saída onde `{nome_saida} (Resumo).txt` é gravado para consumo por `automacao-transcricoes` (resolvida automaticamente via `transcricoes_base_id` ou âncoras conhecidas caso omitida).
     - `audios_arquivados_id` (opcional): se configurada, `transcribe_worker.py` move o áudio solto ou a subpasta da aula para ela após validação MD5 do `.txt`; caso omitida (padrão), move o item processado para a Lixeira do Google Drive (`trash_file`, retenção automática de 30 dias sem consumir cota permanente de 15 GB — D8). Em caso de falha na transcrição/upload, o item permanece intacto na pasta de entrada para retry.
   - [`setup_oauth_refresh_token.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/setup_oauth_refresh_token.py) passa a descobrir/criar também `entrada_audios_id` e `transcricoes_txt_id`.
2. **Descoberta Híbrida (D6) & Janela de Estabilização (`>= 5 min` / `300s`):**
   - **Áudio solto na raiz** (`.m4a`, `.mp3`, `.wav`, `.ogg`, `.opus`, `.flac`, `.aac`, `.webm`, `.mp4`, `.mpeg`, `.mpga`): gera 1 `LessonJob` sem slides (`nome_saida` = stem NFC higienizado). PDFs soltos na raiz são ignorados com aviso seguro para forçar o uso de subpasta em aulas com slides.
   - **Subpasta de aula na raiz** (`mimeType == folder`, ignorando prefixos `.` e `_`): agrupa todos os áudios internos (ordenados por `natural_sort_key` para `parte 2` < `parte 10`) e PDFs de slides internos (`nome_saida` = nome NFC da subpasta). Subpastas sem áudio ou contendo arquivo de `0 bytes` são retidas sem erro (upload em andamento).
   - **Estabilização:** exige ` size > 0` e `(agora_utc - max(modifiedTime, createdTime)) >= 300s` considerando tanto a subpasta quanto **todos** os arquivos filhos (protegendo uploads multiparte via 4G).
3. **Extração de Slides (`pypdf` + Gemini Flash Vision OCANES em páginas `< 50` chars):**
   - Extrai texto nativo página a página com `pypdf.PdfReader`.
   - Páginas com `< 50` caracteres úteis são fatiadas em PDFs unitários em memória (`PdfWriter`, zero dependência de Poppler/Tesseract e zero risco de OOM) e enviadas em micro-lotes (`<= 5` páginas e `<= 12 MB` por chamada, com fallback unitário) ao **Gemini Flash Vision** (`types.Part.from_bytes(..., mime_type="application/pdf")`, `response_schema` estruturado e `SafetySetting` `BLOCK_NONE` médico).
   - Preserva integralmente o marcador `--- Slide N ---` exigido por `automacao-transcricoes/Prompt.js` (Item 42) e a string exata `"Nenhum slide fornecido para esta aula."` quando não há PDF.
4. **Priming Automático (`~35 termos`) + Fatiamento `ffmpeg` + Groq Whisper com Fallback Gemini Audio:**
   - **Priming OCANES (`SYSTEM_PROMPT_PRIMING_OCANES`):** gera `Aula de Medicina: termo1, ..., termo35` a partir do título limpo da aula + amostra dos slides, aplicando corte determinístico na última vírgula antes de `750` caracteres (`< 224` tokens Whisper, prevenindo `HTTP 400` na Groq) e fallback gracioso para o título da aula se a API Gemini oscilar.
   - **Conversão e Fatiamento (`ffmpeg`):** converte cada arquivo de áudio para `.mp3` mono `16 kHz` `64 kbps` (`~0.48 MB/min`) e fatia áudios `> 20 min` (`1200s`) em janelas de `<= 1200s` (`~9.6 MB << 25 MB` limite Groq e `< 20 MB` inline Gemini) com **overlap de `5s`** (passo `1195s`, absorvendo caudas residuais `< 15s` no último bloco para evitar alucinação do Whisper em micro-fatias).
   - **Deduplicação de Fronteira (`mesclar_transcricoes_com_overlap`):** remove repetições de `3..25` palavras normalizadas nas junções de `5s` dentro da mesma gravação, mantendo `SEPARADOR = "\n\n[--- PAUSA NA GRAVAÇÃO / CONTINUAÇÃO DA AULA ---]\n\n"` entre arquivos de áudio distintos.
   - **Transcrição Resiliente:** motor primário `GroqWhisperClient` (`POST /openai/v1/audio/transcriptions`, `model="whisper-large-v3-turbo"`, `language="pt"`, `temperature=0.0`) com Exponential Backoff + Full Jitter; em caso de `HTTP 429` persistente/cota esgotada, `5xx`, falha de rede ou ausência temporária de `GROQ_API_KEY`, aciona automaticamente `GeminiFlashClient.transcribe_audio_chunk` (`audio/mpeg` + `SYSTEM_PROMPT_AUDIO_FALLBACK_OCANES`) e ativa *circuit breaker* em memória se a cota diária da Groq estiver exaurida.
5. **Disparo Downstream & Vigia no `automacao-transcricoes` + Workflow GitHub Actions:**
   - Ao concluir `>= 1` aula no lote (fora de `dry_run`), `transcribe_worker.py` aciona `GAS_WEBHOOK_TRANSCRICOES_URL` (`POST` JSON com `WEBHOOK_SECRET`, `follow_redirects=True` para o `302 -> GET` do Apps Script, timeout `30s` e retry em `429/5xx`).
   - [`/.github/workflows/transcribe_aulas.yml`](file:///home/vvgfilhos/.github/workflows/transcribe_aulas.yml): escuta `repository_dispatch: [transcribe_aulas]` e `workflow_dispatch` (`turma`, `dry_run`, `force`, `min_age_seconds`), serializado por `concurrency` (`medhelp-transcribe-aulas`, `cancel-in-progress: false`) sobre `ghcr.io/gabrieltrovao12/medhelp-worker:latest` com `PUBLIC_LOG_SAFE=true` (D9).
   - **Vigia no Apps Script (`automacao-transcricoes`):** novos módulos [`GitHubDispatch.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/GitHubDispatch.js), [`VigiaEntrada.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/VigiaEntrada.js) e [`Setup.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/Setup.js) (`vigiarEntradaAudios` a cada 10 min), varrendo `Entrada - UNDB`/`CEUMA`, aplicando a mesma regra de estabilização `>= 5 min` e deduplicação por hash SHA-256 do snapshot estabilizado com cooldown de `20 min` em `ScriptProperties` (evitando tempestade de dispatches enquanto o runner processa, com payload estritamente anonimizado `{ origem, turmas }` — D9).

### 43.5 Detalhamento de Implementação — Fase 3 (`tutoria_worker.py` + `tutoria_pbl.yml` — Migração do `Orquestrador_Hibrido.ipynb`)
1. **Topologia de Pastas no Drive, Retrocompatibilidade & Exportação Nativa de Google Docs:**
   - Cada turma (`UNDB`, `CEUMA`) mapeia:
     - `tutoria_livros_id` / `tutoria_base_id` (`Tutoria - UNDB` / `Tutoria - CEUMA`): biblioteca de livros-texto em PDF + `offsets.json` global da turma.
     - `tutoria_saida_id` (`saida` dentro de `Tutoria - {TURMA}`, correspondente a `ID_PASTA_ENTRADA_TUTORIA` de [`TurmaRouter.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/TurmaRouter.js)): destino padrão dos PDFs quando `pasta_sessao` opera na raiz da tutoria.
     - `tutoria_sessoes_id` (opcional): raiz dedicada de subpastas de sessões/problemas; quando omitida, subpastas de `pasta_sessao` (ex.: `Problema 04` ou `Módulo de Dor/Problema 04`, além de suporte a ID ou URL direta de pasta do Drive mascarada via `register_mask`) são resolvidas a partir de `tutoria_base_id`.
   - **Auto-descoberta retrocompatível:** caso o `MEDHELP_FOLDERS_JSON` em produção ainda seja o das Fases 1/2 (sem chaves `tutoria_*`), `tutoria_worker.py` e [`setup_oauth_refresh_token.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/setup_oauth_refresh_token.py) descobrem automaticamente `tutoria_base_id` e `tutoria_saida_id` via âncoras conhecidas (`1woWImU-UQFDEEFPUBrOu9S1s7LJU16TB` na `UNDB` e `1f6yaGoYPaBVgUsw5db08H79yu3ptPJkj` na `CEUMA`) ou via pasta-irmã de `transcricoes_base_id` (`Logística - {TURMA}`).
   - **Suporte nativo a Google Docs (D5):** [`drive_client.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/drive_client.py) ganha `get_file_metadata`, `export_google_doc_text` (`files().export(..., mimeType="text/plain")` para `application/vnd.google-apps.document`, evitando `HTTP 403 fileNotDownloadable`) e `read_text_file` unificado (`.md`, `.txt`, `.json` e Google Docs).
2. **Descoberta de Roteiro/Metadados & Download Sob Demanda de Livros (Lazy Book Cache):**
   - **Leitura de Roteiro e Parâmetros da Sessão (D5):** localiza na pasta da sessão o roteiro do NotebookLM (`roteiro.md`, `roteiro.txt`, Google Doc `Roteiro`/`NotebookLM` ou arquivo único contendo `🎯`/`OBJETIVO`, ignorando `PREVIEW.md` e `*Sumario_Digital.md`) com suporte a frontmatter YAML opcional (`modulo`, `problema`, `fusoes`, `pdf_completo`, `indice_fontes`, `rodape_paginas`, `curar_videos`), mesclado com `sessao.json` opcional e sobrescrito por inputs explícitos do `workflow_dispatch`/CLI.
   - **Catálogo Combinado + Download Lazy:** indexa os metadados (`.pdf`) da biblioteca `tutoria_livros_id` + eventuais PDFs externos avulsos depositados na própria `pasta_sessao` (para `-> USAR PDF:` / `-> ADICIONAR PDF:` sem poluir a biblioteca global), enviando apenas os **nomes** ao Gemini e baixando para o disco temporário do runner **exclusivamente** os PDFs efetivamente referenciados nos cortes (e partes irmãs `_parteN` necessárias para roteamento), economizando gigabytes de rede e RAM.
3. **Paridade Integral do Motor Variação C & Operação em Dois Modos (`preview` | `gerar`):**
   - **Motor preservado 100%:** `SYSTEM_PROMPT_CONVERSAO` OCANES (`ObjetivoJSON`/`CorteJSON`/`IntervaloPaginas`), `normalizar_objetivos_extraidos`, `resolver_arquivo_pdf` + `_tentar_roteamento_partes` + `aplicar_offsets_deterministicos` (`pagina_do_leitor`, `documento_completo` / `[COMPLETO]`, inversão de sinal em volume único e idempotência sobre `paginas_originais`), `consolidar_cortes_contiguos` (com desduplicação de página de fronteira), `aplicar_fusoes` em memória + `sincronizar_videos_config_base`, curadoria YouTube em 2 camadas (`Tier 1 Whitelist` `maxResults=25` + Busca 2 condicional `maxResults=10`, `8–90 min`, `Canal · XX min`), Flowables vetoriais Variação C (`CoverBipartiteHeaderFlowable`, `GuidingQuestionBandFlowable`, `FusionBannerFlowable`, `TopicChecklistItemFlowable`, `SourceIndexRowFlowable`, `VideoComplementarItemFlowable`), separadores 28/72 com `↑ Voltar à Capa`, links internos `/Link` ISO 32000-1 (`IndirectObject`), rodapé discreto `_aplicar_rodape_pagina_recortada` (`mediabox ∩ cropbox` + `/Rotate` `0/90/180/270` sem mutar `PdfReader`) e `gerar_pdf_completo` (bookmarks de 2 níveis).
   - **`modo=preview`:** converte o roteiro via Gemini Flash (ou recalibra `config.json` existente a custo zero de Gemini caso o hash SHA-256 do roteiro não tenha mudado — ex.: ajuste de `offsets.json` ou `fusoes`), executa curadoria YouTube (quando `curar_videos=true`), persiste `config.json` (objetivos separados preservados) + `sessao.json` e grava `PREVIEW.md` na pasta privada da sessão no Drive contendo status de validação, alertas de offset/roteamento/fusão, vídeos curados e as **2 primeiras linhas reais da 1ª página física de cada corte** (`extrair_preview_primeira_pagina`).
   - **`modo=gerar`:** carrega `config.json` da sessão (convertendo o roteiro automaticamente caso `config.json` ainda não exista), reaplica `offsets.json` deterministicamente sobre `paginas_originais`, aplica `FUSOES` em memória, valida integridade integral antes de qualquer upload, renderiza `Objetivo XX.pdf` (+ `{PROBLEMA_NOME} — Completo.pdf` quando `gerar_pdf_completo=true`) com upload atômico *Create-Verify-Then-Swap* na pasta de saída (`saida/` da sessão ou `tutoria_saida_id`) e atualiza `PREVIEW.md` com o relatório final e alerta de eventuais PDFs antigos remanescentes (`sobras`).
4. **Blindagem Estrita de Logs Públicos (D9) & Workflow `tutoria_pbl.yml`:**
   - Nenhum `print()` do Colab é exposto no runner: `tutoria_worker.py` emite em `stdout` unicamente contadores estatísticos e hashes anonimizados (`item#<hash6>`), enquanto todos os nomes de livros, perguntas norteadoras, trechos de páginas e alertas detalhados ficam confinados ao `PREVIEW.md` privado no Drive; `log_guard.py` ganha redação adicional para URLs `googleapis.com/youtube/v3/` e query params `key=...`.
   - [`/.github/workflows/tutoria_pbl.yml`](file:///home/vvgfilhos/.github/workflows/tutoria_pbl.yml): `workflow_dispatch` com `turma` (`UNDB` | `CEUMA`), `modo` (`preview` | `gerar`), `pasta_sessao`, `modulo_nome`, `problema_nome`, `fusoes`, `curar_videos`, `gerar_pdf_completo`, `incluir_indice_fontes` e `incluir_rodape_paginas` (10 inputs, limite exato do GitHub Actions), rodando em `ghcr.io/gabrieltrovao12/medhelp-worker:latest` com `concurrency` por turma/sessão.

---

## 44. Auditoria & Plano de Refatoração Incremental dos Workflows GitHub Actions e Python Workers (Item 44)

### 44.1 Diagnóstico Consolidado (`/workspace-analyst` + `/refactor`)
Auditoria forense em [`.github/workflows/`](file:///home/vvgfilhos/.github/workflows), [`scripts/workers/`](file:///home/vvgfilhos/medhelp/scripts/workers) e suas integrações com o Apps Script (`automacao-transcricoes` e `medhelp-flashcards`) identificou 14 pontos reais (4 críticos, 6 altos e 4 médios/arquiteturais) que escapam aos mocks unitários:
1. **[Crítico] `HTTP 403 insufficientFilePermissions` em `trash_file` nas pastas compartilhadas (`CEUMA`):** arquivos enviados por outro monitor pertencem a ele; o OAuth2 pessoal (`writer`) não tem `canTrash`, gerando erro após upload do `.txt` e loop infinito de retranscrição a cada 20 min em `transcribe_worker.py` (além de falhas na limpeza de versões antigas em `upload_file_atomic`).
2. **[Crítico] Envenenamento permanente de cache (`roteiro_sha256`) em `tutoria_worker.py` (`modo=gerar`):** ao editar `roteiro.md`/Google Doc e disparar `modo=gerar` diretamente, `must_convert_roteiro` fica `False` (usa `config.json` velho), mas `sessao.json` é gravado com o novo `roteiro_sha256`, bloqueando reconversões futuras até exclusão manual do `config.json`.
3. **[Crítico] Código morto em booleanos de `sessao.json` (`tutoria_pbl.yml` → `tutoria_worker.py`):** `workflow_dispatch` sempre injeta `"true"`/`"false"`, tornando `if key in sj:` em `_merge_session_parameters` inalcançável no CI (sobrescrevendo `sessao.json` entre `preview` e `gerar`); além disso, `roteiro_arquivo` é lido mas nunca salvo em `sessao_payload`.
4. **[Crítico] Cancelamento na fila `concurrency` do GitHub Actions entre turmas/sessões:** `cancel-in-progress: false` retém apenas 1 job rodando + 1 pendente; dispatches consecutivos de turmas distintas podem cancelar um job pendente de outra turma enquanto o worker filtra estritamente por `DISPATCH_TURMAS_JSON`. Em `tutoria_pbl.yml`, o grupo omite `pasta_sessao`.
5. **[Alto] Descarte sem transcrição por colisão de nome em `transcribe_worker.py`:** se `txt_filename` já existir em `Transcricoes_Medicina`, `processar_aula_job` move o novo áudio de entrada para a Lixeira sem transcrever.
6. **[Alto] Incompatibilidades `tutoria_worker.py` ↔ `medhelp-flashcards` (`Trigger_Tutoria.js` / `NamingUtils.js`):** PDF consolidado `— Completo.pdf` dispara `ERRO_TAMANHO` (>18 MB) e Rollback Seguro no lote inteiro de flashcards; `pasta_sessao/saida` fica invisível para `Trigger_Tutoria.js`; e `contarObjetivosNoNome` conta apenas `/`, ignorando fusões com `+` (`Objetivo 03+04.pdf`).
7. **[Alto] `/` em nomes de PDFs no Drive quebrando *Lazy Book Cache*:** `os.path.join(local_books_dir, entry.name)` cria subdiretórios invisíveis a `os.listdir(pasta_livros)`.
8. **[Alto] Divergência de IDs de modelos Gemini:** workers Python usam `gemini-2.5-flash` / `gemini-3-flash-preview` / `gemini-2.5-flash-lite`, enquanto `Config.js` de `automacao-transcricoes` e `medhelp-flashcards` apontam para `'gemini-helium'` (codinome interno de IDE) sem fallback `gemini-2.5-flash`.
9. **[Alto] Brechas residuais D9 (`log_guard.py`) e retry de `ENOSPC` (`drive_client.py`):** ausência de redação para URLs `generativelanguage.googleapis.com` / `files.googleapis.com` / `api.groq.com`, spam de linhas estruturais de JSON indentado em `::add-mask::`, risco de exposição de nome real via `stderr` nativo em `/tmp/.../livros/` e retry indevido de `OSError(ENOSPC)`.
10. **[Alto] Acoplamento de container GHCR:** owner `gabrieltrovao12` hardcoded e tag mutável `:latest` nos 3 workflows consumidores, exigindo vínculo explícito de leitura do pacote GHCR no repositório.
11. **[Médio] Bugs de borda:** falta de normalização Unicode `NFC` e desempate por `modifiedTime desc` em `pdf_worker.py`; default `True` indevido para `gerar_pdf_completo` em `extract_roteiro_frontmatter`; risco de drift VBR em `-ss` antes de `-i` + `SlideVisionItem` hardcoded no fallback genérico de `transcribe_worker.py`; paginação fixa em `pageSize=20` em `drive_client.find_files_by_name`.
12. **[Médio] `pydantic` não pinado em `requirements.txt` e smoke test parcial no `Dockerfile`.**
13. **[Médio — `/refactor`] God Module (`tutoria_worker.py` com 5.378 linhas e `run_tutoria_session` com 505 linhas).**
14. **[Médio — `/refactor`] Violação DRY:** duplicação de clientes Gemini, `DEFAULT_ROUTER`, helpers de configuração e descoberta de pastas entre `setup_oauth_refresh_token.py`, `pdf_worker.py`, `transcribe_worker.py` e `tutoria_worker.py`.

### 44.2 Especificação Incremental (Ciclo V.L.A.E.G. em 6 Passos Independentes)
Cada passo deve ser implementado, validado em laboratório (testes unitários Python/Node VM + regressão completa) e registrado em [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md) antes de avançar para o próximo:
- **Passo 44.1 (`common/` — Drive & Log Guard):** suporte seguro a remoção em pastas compartilhadas (`CEUMA`: fallback `removeParents` em `403 insufficientFilePermissions` + suporte a `audios_arquivados_id` em `setup_oauth_refresh_token.py`), exclusão de `ENOSPC`/erros locais do retry, paginação completa em `find_files_by_name` e fechamento das brechas D9 em `log_guard.py`.
- **Passo 44.2 (`.github/workflows/` + `Dockerfile` + `requirements.txt`):** blindagem de `concurrency` (anti-descarte de turmas na fila pendente + inclusão de `pasta_sessao` em `tutoria_pbl.yml`), pinagem explícita de `pydantic` em `requirements.txt`, ampliação do smoke test no `Dockerfile` (`pydantic`, `ffmpeg`, `ffprobe`) e padronização de referência GHCR.
- **Passo 44.3 (`tutoria_worker.py` — Bugs Críticos):** reconversão automática quando `roteiro_changed` também em `modo=gerar`, correção da precedência booleana (`sessao.json` vs `workflow_dispatch` vs frontmatter), persistência de `roteiro_arquivo` em `sessao_payload`, default `False` em `extract_roteiro_frontmatter` para `gerar_pdf_completo` e sanitização de `/` no *Lazy Book Cache*.
- **Passo 44.4 (`transcribe_worker.py` + `pdf_worker.py`):** bloqueio de descarte na Lixeira em colisões de `.txt`, `TypeAdapter(response_schema)` + `http_options` timeout em `GeminiFlashClient`, mitigação de drift VBR no FFmpeg e normalização `NFC` + ordenação `modifiedTime desc` em `pdf_worker.py`.
- **Passo 44.5 (Contratos Worker ↔ Apps Script — Concluído):** ignorar `* — Completo.pdf` e arquivos ocultos/temporários com deduplicação determinística em `Trigger_Tutoria.js`, suportar separadores `+` e `/` imunes a datas/falsos positivos em `NamingUtils.contarObjetivosNoNome`, alinhar política automática de saída em `tutoria_worker.py` (`tutoria_saida_id` / `ID_PASTA_ENTRADA_TUTORIA` como destino padrão mesmo com `pasta_sessao` dedicada, mantendo `config.json`/`sessao.json`/`PREVIEW.md` na sessão e oferecendo opt-in `pasta_saida: local` no frontmatter/CLI) e alinhar a cascata de modelos Gemini (`gemini-2.5-flash` -> `gemini-3-flash-preview` -> `gemini-2.5-flash-lite`) nos dois `Config.js` (`automacao-transcricoes` e `medhelp-flashcards`).
- **Passo 44.6 (Refatoração Estrutural DRY — `/refactor` — Concluído):** extraídos [`common/gemini_client.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/gemini_client.py) (`BaseGeminiFlashClient`, cascata oficial de modelos Flash, timeout HTTP, `BLOCK_NONE`, `TypeAdapter`, `GeminiApiFatalError`) e [`common/folders_config.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/folders_config.py) (`KNOWN_TURMA_DEFAULTS`, `pick_first_id`, `parse_folders_json_dict`, `resolve_target_turmas`, `parse_bool_flag`, `parse_drive_rfc3339` e descoberta de pastas-irmãs), e decomposto [`tutoria_worker.py`](file:///home/vvgfilhos/medhelp/scripts/workers/tutoria_worker.py) (de 5.544 linhas para fachada de 65 linhas) em 6 submódulos acíclicos sob [`scripts/workers/tutoria/`](file:///home/vvgfilhos/medhelp/scripts/workers/tutoria) (`schemas.py`, `youtube.py`, `offsets.py`, `pdf_engine.py`, `drive_topology.py`, `runner.py`) mantendo `python3 -m tutoria_worker` 100% retrocompatível.
