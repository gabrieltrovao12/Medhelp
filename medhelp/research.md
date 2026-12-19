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








