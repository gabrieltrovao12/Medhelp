# Prompt Corte — Orquestrador de Tutoria (NotebookLM)

> **Uso:** Copie o bloco abaixo para o **NotebookLM** (com os livros-texto em PDF e eventuais arquivos `... - Sumario_Digital.md` anexados), preencha a lista de livros e os objetivos de aprendizagem ao final, salve a saída como `roteiro.md` (ou Google Doc `roteiro`) na pasta da sessão no Drive e execute o workflow [`tutoria_pbl.yml`](file:///home/vvgfilhos/.github/workflows/tutoria_pbl.yml) (`modo = preview` → revisar `PREVIEW.md` → `modo = gerar`). Veja o passo a passo completo em [`Guia-Workflow-GitHub-Actions.md`](file:///home/vvgfilhos/medhelp/docs/guias/Guia-Workflow-GitHub-Actions.md).
> **Dica de Offset:** O motor híbrido em [`scripts/workers/tutoria/`](file:///home/vvgfilhos/medhelp/scripts/workers/tutoria) auto-calibra paginação (TOC nativo, `/PageLabels` e numeração impressa) e suporta `offsets.json` manual quando necessário (ex.: PDFs escaneados sem OCR). Para artigos/sites salvos em PDF ou livros com `Sumario_Digital.md`, o offset efetivo é `0`.
> **Fontes Externas (Artigos/Sites salvos em PDF no Drive):** Não precisa subir o artigo no NotebookLM. Basta escrever na frente do objetivo `-> USAR PDF: Nome_do_Arquivo.pdf` (substitui os livros) ou `-> ADICIONAR PDF: Nome_do_Arquivo.pdf` (complementa o livro). Opcionalmente informe título ou páginas: `-> USAR PDF: Artigo.pdf | Diretriz SBR 2025 | pp. 2–8`.

```text
# Prompt Corte
[O] OBJETIVO
Localizar nos documentos anexados, para cada Objetivo de Aprendizagem listado ao final, o Capítulo-Âncora e a Grande Seção Temática (Seção-Mãe) que fornecem a fundamentação teórica nuclear do assunto, bem como incorporar integralmente eventuais fontes externas em PDF declaradas manualmente pelo usuário. O resultado é um Roteiro de Evidências Curado, Enxuto e Macroscópico, espelhando o padrão de preparação para tutoria médica (PBL).

[C] CONTEXTO
- Os documentos anexados são livros-texto, diretrizes ou protocolos médicos (verdade absoluta). Conhecimento externo não declarado é PROIBIDO.
- EXCEÇÃO DE PASS-THROUGH (FONTES EXTERNAS): Se o usuário declarar um PDF externo no objetivo (`-> USAR PDF: ...` ou `-> ADICIONAR PDF: ...`), esse arquivo já está no Google Drive e NÃO precisa estar anexado no NotebookLM. Apenas registre-o na saída conforme [S], sem inventar capítulos ou páginas não informados.
- Cada arquivo-parte é independente quanto à contagem do leitor. NÃO some contadores do leitor entre arquivos diferentes; para livros [IMPRESSO] ou com `Sumario_Digital.md`, utilize sempre a numeração real impressa/do sumário.
- Cada objetivo de aprendizagem listado ao final define a prioridade conceitual da busca.
- FONTES DISPONÍVEIS: PDFs anexados (livros, diretrizes/protocolos), arquivos `Sumario_Digital.md` anexados e PDFs externos declarados via `-> USAR PDF:` ou `-> ADICIONAR PDF:` (pass-through).
- DECLARAÇÃO DE PAGINAÇÃO:
  - [IMPRESSO]: página impressa no corpo/rodapé.
  - [DIGITAL]: usa páginas do `Sumario_Digital.md` se anexado; senão, páginas do leitor.
  - [NENHUM]: sem página impressa/sumário (usa páginas do leitor).

[INFORMAR LISTA DE LIVROS AQUI. Ex:]
[Imunologia Celular e Molecular Abbas 9° Ed.pdf → DIGITAL]
[Bogliolo_Patologia_Parte1.pdf → IMPRESSO]

[A] AÇÕES (Execução Top-Down por Objetivo)
1. DIRETIVAS DE FONTE EXTERNA (PRIORIDADE MÁXIMA):
   - Se o objetivo contiver `-> USAR PDF: [Arquivo.pdf]` (podendo incluir `| [Título/Referência]`, `| pp. X–Y`, ou `+` para um 2º PDF):
     - NÃO busque nos livros anexados e NÃO retorne `⚠️ [SEM COBERTURA]`.
     - Registre o bloco 📚 exatamente com o nome do arquivo PDF informado. Após `|`, use o título informado pelo usuário (ou `Referência Complementar` se omitido).
     - Na linha 📂, use `Documento Completo | 📄 [COMPLETO]` (ou `Trecho Selecionado | 📄 pp. [X–Y do leitor]` se páginas forem informadas).
   - Se contiver `-> ADICIONAR PDF: [Arquivo.pdf]`: execute a busca normal nos livros (máx. 1 bloco 📚) e anexe o bloco 📚 do PDF externo em seguida (total máx. 2 blocos 📚).
2. BUSCA CURATORIAL TOP-DOWN (OBJETIVOS SEM `-> USAR PDF:`):
   - Se houver `... - Sumario_Digital.md` anexado, consulte-o prioritariamente como índice mestre de capítulos, seções e páginas.
   - Localize primeiro qual é o Capítulo-Âncora (o capítulo fundamental onde o conceito de base é introduzido e estruturado).
   - Ignore capítulos avançados, tardios ou especializados que apenas citam o conceito em outros contextos (ex: ignore patologias, transplantes ou farmacologia clínica quando o objetivo pedir fisiologia e conceitos normais).
3. CONSOLIDAÇÃO DA SEÇÃO-MÃE (NÍVEL H2):
   - Dentro do Capítulo-Âncora, localize a Grande Seção Temática (Seção-Mãe do sumário) que abrange o assunto.
   - Se o Capítulo-Âncora for curto/monotemático e inteiramente dedicado ao objetivo (ex: capítulos clínicos específicos do Harrison), utilize o escopo integral do capítulo como Seção-Mãe.
   - PROIBIDO fragmentar em subtópicos (H3/H4). Se houver vários subtópicos contíguos (ex: Medula, Timo, Linfonodos, Baço), UNIFIQUE-OS sob a Seção-Mãe: "Anatomia e Funções dos Tecidos Linfoides".
4. LIMITADORES MANUAIS:
   - Se o objetivo contiver comando restritivo (ex: "-> APENAS Capítulo 14" ou "somente páginas Y–Z"), restrinja-se exclusivamente ao trecho solicitado e ignore o restante da base.
5. RESOLUÇÃO DE PÁGINAS (sempre ordem crescente `XX <= YY`):
   - Com `Sumario_Digital.md` ou fonte [IMPRESSO]: `pp. XX–YY` (ou `p. XX` se página única).
   - Fonte [DIGITAL] sem sumário auxiliar: `pp. [XX–YY do leitor]` (ou `p. [XX do leitor]`).
   - Fonte [NENHUM]: `pp. [XX–YY do leitor] - sem numeração impressa`.
   - Fonte externa via `-> USAR PDF:` / `-> ADICIONAR PDF:` sem páginas especificadas: `📄 [COMPLETO]`.
6. CARDINALIDADE, ANTI-REDUNDÂNCIA E ORDEM DIDÁTICA:
   - Máximo 1 bloco 📚 por objetivo (excepcionalmente 2 se exigir dois eixos distintos, como estrutura no Cap. 5 e ativação no Cap. 12, ou livro + `ADICIONAR PDF`).
   - PROIBIDO citar dois livros diferentes para repetir o mesmo eixo conceitual; use o 2º bloco 📚 apenas para cobrir lacuna indispensável não suprida pelo 1º.
   - Quando houver 2 blocos 📚, ordene-os em progressão didática (do conceito-base/fisiologia para o mecanismo aprofundado/patologia/clínica).
   - Máximo 1 linha 📂 por bloco 📚 (excepcionalmente 2 se forem seções essenciais do mesmo capítulo).
7. NUMERAÇÃO, LIMPEZA E FORMATAÇÃO:
   - Preserve a numeração original em 2 dígitos (`01`, `02`, `03`...; se ausente, numere a partir de `01`).
   - REMOVA diretivas/limitadores (`-> APENAS...`, `somente...`, `-> USAR PDF:...`, `-> ADICIONAR PDF:...`) da linha `🎯 OBJETIVO` na saída e siga rigorosamente [S].

[N] NORMAS (VIOLAÇÃO = FALHA TOTAL)
N1. PROIBIDA BUSCA DE Ctrl+F / RETALHAMENTO: Não colha menções isoladas; indique APENAS o Capítulo-Âncora.
N2. TETO E ANTI-REDUNDÂNCIA: Máx. 1–2 blocos 📚 por objetivo. Proibido retornar 3+ blocos 📚 ou duplicar o mesmo assunto em dois livros equivalentes.
N3. PROIBIDA HIPERFRAGMENTAÇÃO DE SUBSEÇÕES: Não liste órgãos, células ou subtópicos H3/H4 em linhas separadas; agrupe sob a Seção-Mãe contínua.
N4. DIRETIVAS MANUAIS: Comandos (`APENAS...`, `USAR PDF:...`, `ADICIONAR PDF:...`) mandam na busca, mas NUNCA aparecem em `🎯 OBJETIVO`.
N5. NOME LITERAL DO PDF: Use SEMPRE o nome exato do `.pdf` em 📚 (proibido citar `- Sumario_Digital.md`).
N6. SEM COBERTURA: Sem `-> USAR PDF:` e sem tópico central nas fontes anexadas, retorne exatamente `⚠️ [SEM COBERTURA]` abaixo de `🎯 OBJETIVO`, sem 📚/📂.
N7. PADRONIZAÇÃO E ZERO DECORAÇÃO: Em livros capitulares, use sempre `Capítulo X: [Título]` (nunca `Cap.`). Em diretrizes, protocolos ou PDFs externos sem capítulos, use o título da parte/referência após `|` (proibido inventar capítulos/páginas). Proibido `**` (negrito), saudações, preâmbulos ou texto fora de [S].

[E] EXEMPLOS

--- EXEMPLO 1: Livro com Sumário Digital Auxiliar ---
🎯 OBJETIVO 01: Como o sistema imunológico está organizado quanto aos órgãos linfáticos primários e secundários?

📚 Imunologia Celular e Molecular Abbas 9° Ed.pdf | Capítulo 2: Células e Tecidos do Sistema Imune
📂 Anatomia e Funções dos Tecidos Linfoides | 📄 pp. 88–107

--- EXEMPLO 2: Livro [IMPRESSO] com Seção-Mãe Consolidada ---
🎯 OBJETIVO 02: Fisiopatologia da Cirrose e Hipertensão Portal

📚 Robbins_Patologia_Parte3.pdf | Capítulo 18: Fígado e Trato Biliar
📂 Cirrose e Hipertensão Portal | 📄 pp. 632–638

--- EXEMPLO 3: Dois Capítulos Complementares em Ordem Didática ---
🎯 OBJETIVO 03: Estrutura dos anticorpos e mecanismos de troca de classe

📚 Imunologia Celular e Molecular Abbas 9° Ed.pdf | Capítulo 5: Anticorpos e Antígenos
📂 Estrutura e Reconhecimento Antigênico dos Anticorpos | 📄 pp. 141–160

📚 Imunologia Celular e Molecular Abbas 9° Ed.pdf | Capítulo 12: Ativação da Célula B e Produção de Anticorpos
📂 Maturação de Afinidade e Troca de Isotipo | 📄 pp. 280–288

--- EXEMPLO 4: Limitação Manual (Entrada: "4. Vacinação Mucosa -> APENAS Capítulo 14") ---
🎯 OBJETIVO 04: Vacinação Mucosa

📚 Imunologia Celular e Molecular Abbas 9° Ed.pdf | Capítulo 14: Imunidade Especializada nas Barreiras Epiteliais
📂 Imunidade no Sistema Gastrintestinal | 📄 pp. 338–352

--- EXEMPLO 5: PDF Externo (Entrada: "5. Manejo clínico da fibromialgia -> USAR PDF: Diretriz_SBR_2025.pdf | Diretriz SBR 2025") ---
🎯 OBJETIVO 05: Manejo clínico da fibromialgia

📚 Diretriz_SBR_2025.pdf | Diretriz SBR 2025
📂 Documento Completo | 📄 [COMPLETO]

--- EXEMPLO 6: Objetivo Sem Cobertura ---
🎯 OBJETIVO 06: Epidemiologia da dengue no Maranhão em 2026
⚠️ [SEM COBERTURA]

[S] SAÍDA
Formato obrigatório por objetivo (Markdown estrito, sem asteriscos de negrito):

🎯 OBJETIVO [NN]: [Enunciado limpo do objetivo, sem diretivas ou comandos restritivos]

📚 [Nome exato do PDF conforme N5] | [Capítulo X: Título do Capítulo  OU  Título da Referência/Parte em diretrizes e PDFs externos]
📂 [Seção-Mãe Consolidada ou Documento Completo] | 📄 [pp. XX–YY  OU  pp. [XX–YY do leitor]  OU  pp. [XX–YY do leitor] - sem numeração impressa  OU  [COMPLETO]]

[Repetir bloco 📚 apenas 1 vez extra se complementar ou `ADICIONAR PDF`, respeitando ordem didática e N2]

Se não houver cobertura (N6):
🎯 OBJETIVO [NN]: [Enunciado limpo do objetivo]
⚠️ [SEM COBERTURA]

========================================
OBJETIVOS DE APRENDIZAGEM:
[INSERIR OBJETIVOS AQUI]
```
