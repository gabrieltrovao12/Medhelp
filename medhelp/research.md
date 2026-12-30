# Especificações Técnicas e Arquitetura Ativa — Medhelp

> **Histórico arquivado (zero perda):**
> - Itens 0 a 20: [`docs/historico/research_archive_2026.md`](file:///home/vvgfilhos/medhelp/docs/historico/research_archive_2026.md)
> - Itens 21 a 44: [`docs/historico/research_archive_2026_itens_21_44.md`](file:///home/vvgfilhos/medhelp/docs/historico/research_archive_2026_itens_21_44.md)
>
> **Regra de manutenção:** Este documento consolida apenas o estado **vigente** da arquitetura, contratos e decisões ativas do ecossistema. Novas especificações V.L.A.E.G. e *Decision Logs* devem ser adicionados ao final a partir do **Item 45**.

---

## 1. Fundações Transversais (Topologia, IA, Segurança e Estilo)

### 1.1 Topologia Git e Espelhamento
- **Raiz real do repositório Git (`gabrieltrovao12/Medhelp`):** `/home/vvgfilhos` (controlado por whitelist explícita em [`/.gitignore`](file:///home/vvgfilhos/.gitignore)).
- **Workspace operacional:** `/home/vvgfilhos/medhelp`, com symlinks centrais evitando arquivos soltos na raiz:
  - [`medhelp/portal/`](file:///home/vvgfilhos/medhelp/portal) → espelha os 6 `.html` da raiz (`/home/vvgfilhos/*.html`) e `assets/{css,js,data}`.
  - [`medhelp/.github/`](file:///home/vvgfilhos/medhelp/.github) → espelha [`/.github/`](file:///home/vvgfilhos/.github) (obrigatório na raiz Git para o GitHub Actions reconhecer os workflows).

### 1.2 Padrões de IA, Resiliência e Segurança Pública
- **Cascata oficial Gemini (Workers Python + Apps Script):** `gemini-2.5-flash` → `gemini-3-flash-preview` → `gemini-2.5-flash-lite`, sempre com `safetySettings: BLOCK_NONE` para conteúdo médico, *Exponential Backoff + Full Jitter* e timeout explícito (`300_000 ms` nos workers; orçamento compartilhado `4,5 min` + *Daisy-Chain* de `60s` no Apps Script).
- **Autenticação Drive (D8):** OAuth2 pessoal (`GDRIVE_REFRESH_TOKEN` com app GCP em *Production* — nunca Service Account, que tem cota `0 B` em Drive pessoal) + `supportsAllDrives=True` para pastas compartilhadas (`CEUMA`).
- **Blindagem de Repositório Público (D9):** `gabrieltrovao12/Medhelp` é público. Os workers em GitHub Actions emitem apenas contadores estatísticos e IDs anonimizados (`item#<hash6>`). [`log_guard.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/log_guard.py) mascara valores sensíveis via `::add-mask::` (sem spam de linhas JSON) e redige tokens (`ya29.*`, `1//*`, `AIza*`, `gsk_*`, `ghp_*`, `github_pat_*`, `x-goog-api-key`) e URLs Drive / GAS / YouTube / Gemini / Groq. Relatórios detalhados (`PREVIEW.md`, Sheets, e-mail) ficam restritos a canais privados.

### 1.3 Design System Editorial Unificado (Portal & PDFs)
- **Paleta orgânica clara:** fundo `#F8F9F6`, superfície `#FFFFFF`, destaque sálvia `#F3F6EE` / `#F4F6F1`, primário Verde Musgo `#556B2F` (oliva escuro `#3F5022`), secundário `#A3B18A`, texto `#1F2D3A` / `#2C3E50` e secundário `#5F6E7B`, bordas `#E3E7DF`.
- **Tipografia & Acabamento:** `Playfair Display` (títulos) + `Inter` (corpo), `tabular-nums` em números, zero emojis em interfaces/PDFs, contraste WCAG AA (`>= 4,5:1`), alvos touch `>= 44 px`, raios concêntricos e `:hover` isolado em `@media (hover: hover)`.

---

## 2. Pipeline Cloud de Aulas, Resumos e PDFs Premium

### 2.1 Encadeamento Sequencial Estrito (D7 — Anti-Race Condition)
O fluxo completo é 100% sequencial para impedir que `pdf_worker.py` arquive `.md` antes do `medhelp-flashcards` processá-lo:

```text
Entrada - {TURMA} (Drive)
  -> Vigia GAS (automacao-transcricoes/VigiaEntrada.js, 10 min, estabilização >= 5 min, cooldown 20 min)
  -> repository_dispatch("transcribe_aulas") -> transcribe_worker.py (GitHub Actions)
  -> Webhook automacao-transcricoes (gera .md em Resumos_Prontos)
  -> Webhook medhelp-flashcards (gera flashcards .md)
  -> repository_dispatch("gerar_pdf_premium") [só se !atingiuTimeout && falhasTurma === 0]
  -> pdf_worker.py (gera "(resumo).pdf" em PDFs_Premium e só então arquiva .md)
```

### 2.2 Base Compartilhada e CI/CD (`scripts/workers/` + `/.github/workflows/`)
- **Container GHCR (`scripts/workers/Dockerfile` + `requirements.txt`):** `python:3.12-slim-bookworm` com `weasyprint`, `ffmpeg`/`ffprobe`, `pymupdf` (`fitz`), `pypdf`, `reportlab`, `pydantic>=2.7,<3.0`, SDKs Google e fontes `Playfair Display`, `Inter` e `Noto` pré-instaladas. Workflows aceitam override via `MEDHELP_WORKER_IMAGE` / `MEDHELP_WORKER_IMAGE_TAG`.
- **Concorrência segura:** `pdf_premium.yml` e `transcribe_aulas.yml` usam job `prepare` + `strategy.matrix` (`fail-fast: false`) com `concurrency.group` isolado por turma (`UNDB` / `CEUMA`), impedindo cancelamento cruzado na fila.
- **Módulos DRY (`scripts/workers/common/`):**
  - [`drive_client.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/drive_client.py): upload atômico *Create-Verify-Then-Swap* (`md5Checksum`), `trash_file` com fallback `removeParents` em `HTTP 403 insufficientFilePermissions` (arquivos de terceiros na `CEUMA`), paginação completa em `find_files_by_name`, exportação Google Docs (`text/plain`) e exclusão de erros locais de FS (`ENOSPC` etc.) do retry de rede.
  - [`gemini_client.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/gemini_client.py): `BaseGeminiFlashClient` unificado com cascata oficial, `TypeAdapter(response_schema)`, `http_options` timeout e `BLOCK_NONE`.
  - [`folders_config.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/folders_config.py): fonte única de `KNOWN_TURMA_DEFAULTS`, parsing de `MEDHELP_FOLDERS_JSON` e auto-descoberta de pastas bi-turma (`UNDB` / `CEUMA`).
  - [`gas_webhook.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/gas_webhook.py): cliente HTTP DRY para Web Apps GAS (`follow_redirects=True` no `302 -> GET`, *Exponential Backoff + Full Jitter* e blindagem D9), compartilhado entre `transcribe_worker.py` e `tutoria/runner.py`.
  - [`setup_oauth_refresh_token.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/setup_oauth_refresh_token.py): CLI one-shot local para gerar `GDRIVE_REFRESH_TOKEN` e mapear IDs de pastas.
- **GitHub Secrets ativos:** `GDRIVE_CLIENT_ID`, `GDRIVE_CLIENT_SECRET`, `GDRIVE_REFRESH_TOKEN`, `GEMINI_API_KEY`, `GROQ_API_KEY`, `YOUTUBE_API_KEY`, `GAS_WEBHOOK_TRANSCRICOES_URL`, `GAS_WEBHOOK_FLASHCARDS_URL`, `WEBHOOK_SECRET` (e `WEBHOOK_FLASHCARDS_SECRET` opcional), `MEDHELP_FOLDERS_JSON`.

### 2.3 Transcrição (`transcribe_worker.py` + `transcribe_aulas.yml`)
- **Entrada Híbrida (D6):** aceita **áudio solto** na raiz de `Entrada - {TURMA}` (aula simples sem slides) ou **subpasta com o nome da aula** (múltiplos áudios ordenados naturalmente + PDFs de slides).
- **Janela de estabilização:** exige arquivos `> 0 bytes` e `>= 5 min` (`300s`) desde o último `modifiedTime`/`createdTime` (protegendo uploads 4G).
- **Slides & Priming:** extração página a página via `pypdf` + **Gemini Flash Vision** apenas nas páginas `< 50` chars (preservando `--- Slide N ---`); priming automático OCANES (`~35` termos médicos, truncado em `<= 750` chars na última vírgula).
- **Áudio & Transcrição:** FFmpeg `.mp3` mono `16 kHz 64 kbps`, `-i` antes de `-ss` (anti-drift VBR), fatias `<= 20 min` com overlap de `5s` e deduplicação de fronteira; **Groq `whisper-large-v3-turbo`** (`temperature=0.0`) com *circuit breaker* e fallback automático para **Gemini Audio**.
- **Proteção contra perda:** em colisão de `.txt` pendente (sem `--force`), o áudio/subpasta de entrada é preservado intacto (nunca enviado à Lixeira).

### 2.4 Compilação de Resumos (`scripts/apps-script/automacao-transcricoes/`)
- **Escopo único (`Prompt.js` + `Main.js`):** opera exclusivamente com `SYSTEM_INSTRUCTION_TEORIA` (`SYSTEM_INSTRUCTION_OSCE` e desvio `ehPratica` foram removidos).
- **Estrutura canônica de 4 seções:**
  1. `## 1. Assuntos que vão cair na prova` — prioridades de prova, fala curta higienizada do docente em itálico e citação `(Slide X)` / `(Slides X–Y)` (omissão dinâmica quando não houver slides).
  2. `## 2. Resumo Teórico` — subtópicos com `- **Conceito-chave:**`, linha isolada `Etapa 1 -> Etapa 2 -> Etapa 3` (2–7 passos `<= 75` chars para ativar chips `.fluxo`), tabelas comparativas e indicação `(Slides X–Y)`.
  3. `## 3. Conduta` — box `> **Conduta Geral:**` + tabela rápida `Se / Então`.
  4. `## 4. Checklist de Domínio (Autoavaliação)` — 3 a 5 itens `- [ ]` em 1ª pessoa.
- **Rodapé determinístico (`TurmaRouter.js` + `Main.js`):** anexa lembrete de revisão nos Flashcards usando `URL_FLASHCARDS` apenas para turmas habilitadas (`UNDB`; `null` na `CEUMA`).
- **Infra GAS:** `LockService`, *Daisy-Chain* em `4,5 min`, `doPost` assíncrono com `WEBHOOK_SECRET`, e-mail HTML Verde Musgo e `SheetsLogger` com modelo real utilizado.

### 2.5 Motor de PDFs Premium (`pdf_worker.py` + `pdf_premium.yml`)
- Normaliza nomes em Unicode `NFC`, desempata duplicatas por `modifiedTime desc` e garante sufixo obrigatório `[Título Limpo] (resumo).pdf`.
- Renderiza A4 via WeasyPrint com tabelas Verde Musgo (`thead` repetível), chips `.fluxo`, boxes `blockquote`, checkboxes vetoriais `.checklist` e fallback para fontes locais embarcadas.

---

## 3. Pipeline de Tutoria PBL (NotebookLM + `scripts/workers/tutoria/`)

### 3.1 Arquitetura Modular & Workflow
- **Entrypoint retrocompatível:** [`tutoria_worker.py`](file:///home/vvgfilhos/medhelp/scripts/workers/tutoria_worker.py) delega para 7 submódulos acíclicos em [`scripts/workers/tutoria/`](file:///home/vvgfilhos/medhelp/scripts/workers/tutoria): `schemas.py`, `youtube.py`, `pdf_inspector.py`, `offsets.py`, `pdf_engine.py`, `drive_topology.py` e `runner.py`.
- **Workflow [`tutoria_pbl.yml`](file:///home/vvgfilhos/.github/workflows/tutoria_pbl.yml):** `workflow_dispatch` (10 inputs: `turma`, `modo`, `pasta_sessao`, `modulo_nome`, `problema_nome`, `fusoes`, `curar_videos`, `gerar_pdf_completo`, `incluir_indice_fontes`, `incluir_rodape_paginas`), com `concurrency` isolado por turma + hash SHA-256 de `pasta_sessao` (D9).

### 3.2 Contrato OCANES (`docs/prompts/Prompt-Corte-NotebookLM.md`)
- Numeração preservada (`🎯 OBJETIVO NN:`, mesmo após `⚠️ [SEM COBERTURA]`), teto de 1–2 blocos `📚` por objetivo, `Capítulo X:` uniforme (com fallback para diretrizes sem capítulos) e zero asteriscos Markdown em linhas estruturais.
- **Diretivas pass-through de PDFs externos:** `-> USAR PDF: Arquivo.pdf` (substitui livros do NotebookLM) e `-> ADICIONAR PDF: Arquivo.pdf` (anexa como 2º bloco), emitindo `📄 [COMPLETO]` (`documento_completo=True`, expandido para `1..total_paginas` com `pagina_do_leitor=True`). Todos os limitadores (`-> APENAS...`, `-> USAR PDF:...`) são higienizados antes de ir para a capa.
- **Motor determinístico de páginas:** o LLM retorna `IntervaloPaginas { inicio, fim }` (nunca listas extensas de inteiros); Python expande `paginas`, respeita `pagina_do_leitor=True`, roteia volumes `_parteN`, desduplica páginas de fronteira em `consolidar_cortes_contiguos` e preserva `paginas_originais` para recalibração idempotente.

### 3.3 Operação Cloud (`preview` | `gerar`) & Diagramação Variação C
- **Entradas & *Lazy Book Cache*:** lê roteiro `.md`/`.txt`/Google Doc (com frontmatter YAML opcional), mescla com `sessao.json` e overrides do workflow (`CLI > workflow_dispatch ≠ default > frontmatter > sessao.json > defaults`, default `gerar_pdf_completo: False`), persiste `roteiro_arquivo` e baixa sob demanda apenas os livros referenciados (com sanitização determinística de `/` e validação de contenção de path).
- **`modo=preview`:** converte o roteiro (ou recalibra `config.json` a custo zero se `roteiro_sha256` não mudou), cura vídeos, aplica `FUSOES` em memória (mantendo objetivos separados em `config.json`) e grava `PREVIEW.md` privado no Drive com as **2 primeiras linhas reais** da 1ª página de cada corte.
- **`modo=gerar`:** reconverte automaticamente se `roteiro_sha256` mudou, valida integridade integral antes de subir qualquer arquivo, grava os PDFs por padrão direto em `tutoria_saida_id` (`ID_PASTA_ENTRADA_TUTORIA` monitorada pelo `medhelp-flashcards`; opt-in `pasta_saida: local` grava em `<pasta_sessao>/saida/`) e aciona imediatamente o webhook do `medhelp-flashcards` (`modo: "tutoria"`, `turma`) quando os PDFs são enviados à pasta oficial.
- **Editorial Variação C (`pdf_engine.py`):** capa bipartida (`#3F5022` / `#556B2F`) + faixa de Pergunta Norteadora (`#F4F6F1`) + separadores assimétricos `28/72`, tipografia TrueType UTF-8, links internos bidirecionais `/Link` ISO 32000-1 (`Capa ↔ Separadores`), rodapé vetorial discreto `Obj. XX · k/N` apenas nas páginas recortadas (respeitando `cropbox` e `/Rotate` sem mutar `PdfReader`), e `{PROBLEMA_NOME} — Completo.pdf` opcional com bookmarks de 2 níveis.

---

## 4. Curadoria de Videoaulas YouTube em 2 Camadas

Compartilhada com paridade entre [`YouTubeCurator.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/automacao-transcricoes/YouTubeCurator.js) e [`scripts/workers/tutoria/youtube.py`](file:///home/vvgfilhos/medhelp/scripts/workers/tutoria/youtube.py):
- **Whitelist Tier 1 (regex normalizado com `\b`):** *Estratégia MED, Medway, SanarFlix/Sanar, Medcel, Jaleko, MedCof, EuMédicoResidente, Afya/Medcurso/Medgrupo, Aristo, Revisamed* + *USP/FMUSP, UNIFESP, UFMG, UFRJ, Einstein, Sírio-Libanês*.
- **Busca em 2 Camadas:** Busca 1 ampla (`maxResults=25`, `pt`, `BR`); Busca 2 de reforço (`maxResults=10`) dispara **somente** se Tier 1 vier vazio (no GAS, condicionada a folga `>= 30s` de timeout).
- **Filtros & Arbitragem OCANES:** duração mínima rígida `8 min` (`480s`), teto preferencial `90 min` (`5400s`), filtro anti-inglês e de termos proibidos; pool de até 8 candidatos (até 5 Tier 1 + até 3 Tier 2) arbitrado em 1 chamada Gemini. Exibe selo `Canal · XX min` na Tutoria e retorna `null` silencioso em falhas no GAS (nunca polui o `.md` entregue ao aluno).

---

## 5. Pipeline de Flashcards (`scripts/apps-script/medhelp-flashcards/`)

- **Modos:** Resumos (`Trigger_Resumos.js`, dispara `gerar_pdf_premium` ao final) e Tutoria bi-turma (`Trigger_Tutoria.js`, acionado imediatamente via webhook pós-`modo=gerar` + rede de segurança a cada 6h, com troca atômica somente após sucesso integral do lote), roteados por [`Webhook.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/Webhook.js) (`modo: "resumos" | "tutoria" | "ambos"`) e protegidos por `LockService` com auto-reagendamento defensivo (`60s`, até 5 tentativas) e *Daisy-Chain* centralizados em [`Setup.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/Setup.js).
- **Contrato Markdown (`MarkdownUtils.js` + `Config.js`):** higieniza cercas ```` ``` ````, impõe recuo de **2 espaços** (`  - `) em sublistas para o leitor web, remove `<br>` e linhas em branco intra-card, valida `totalCards > 0` antes de salvar, ignora o rodapé `"Revisão Ativa"` e proíbe vazar `(Slide X)` nos cartões.
- **Alinhamento com Tutoria Cloud (`Trigger_Tutoria.js` + `NamingUtils.js`):**
  - `_deveIgnorarPdfTutoria` ignora PDFs consolidados `* — Completo.pdf` (prevenindo `ERRO_TAMANHO > 18 MB` e rollback do lote) e arquivos ocultos/temporários, com deduplicação determinística NFC.
  - `contarObjetivosNoNome` suporta fusões `+` e `/` (`Objetivo 03+04.pdf` → `2`, `Objetivo 1/2.pdf` → `2`) imune a datas (`DD/MM`) e termos clínicos (`Gram+`, `Na+/K+`, `PA 120/80`).

---

## 6. Portal Web Estático (`portal/` — GitHub Pages, Zero Login)

- **Arquivos físicos:** 6 `.html` na raiz Git (`/home/vvgfilhos/*.html`) + `assets/{css,js,data}` (espelhados em [`medhelp/portal/`](file:///home/vvgfilhos/medhelp/portal)). Telemetria GA4 `G-ZRZ8CP11KF` (`transport_type: 'beacon'`, jamais transmite notas).
- **Home (`index.html`, `styles.css`, `home.js`):** grid editorial 2 colunas (`1.55fr` / `0.95fr`, empilha `<= 860px`): **Prática Ativa** (Flashcards + Questões com contadores reais) + **Pastas do Drive** em acordeão `<details>` (apenas Tutoria aberta) + sidebar sticky (`Esta semana` com contagem regressiva automática da próxima Prova/OSCE + atalho Calculadora).
- **Catálogo de Materiais (`materiais.html` + GAS [`medhelp-catalogo-drive`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-catalogo-drive)):** GAS varre recursivamente as pastas do Drive a cada 15 min (somente `drive.readonly`) e commita `assets/data/materiais-data.json` via GitHub Contents API **apenas se o hash SHA-256 canônico mudar**. Frontend usa *Stale-While-Revalidate* (`localStorage` + `fetch no-cache`), Explorer 2 colunas (`> 820px`), Pílulas + árvore monocromática (`<= 820px`), busca transversal e botões `Abrir`/`Baixar` preservando ACL do Drive.
- **Leitores de Estudo Ativo (`flashcards.html` + `questoes.html`):**
  - Base DRY: `assets/css/study-base.css`, `assets/js/study-core.js` (`window.MedhelpStudyCore`) e [`scripts/python/_site_publish_utils.py`](file:///home/vvgfilhos/medhelp/scripts/python/_site_publish_utils.py) (escrita atômica `0644`, proteção de symlinks, carimbo automático `?v=<sha1_8>` contra cache stale no Safari/iPad e suporte `file://`).
  - **Flashcards (`publicar_flashcards_site.py`):** grupos `Modular`, `TFC`, `LHM`; revisão rápida pré-prova ("Já sei / Revisar de novo" em `localStorage`).
  - **Simulados/Questões (`publicar_questoes_site.py` + [`docs/prompts/Prompt-Questoes-AI-Studio.md`](file:///home/vvgfilhos/medhelp/docs/prompts/Prompt-Questoes-AI-Studio.md)):** 100% objetivas `A–D` com `**Gabarito:**` e `**Justificativa:**` inline (proibido citar letras `A–D` na justificativa), interação 1-a-1 em 2 passos (`Selecionar → Responder`), embaralhamento Fisher-Yates anti-viés e modo *"Refazer só as que errei"*.
- **Agenda (`agenda.html` + `assets/data/agenda-data.js`):** grade mensal Seg–Sáb somente leitura, parser local anti-drift UTC-3 e contagem regressiva automática para `tipo: 'prova'` (salvo `contagem: false`) e itens com `contagem: true` (ex.: OSCE).
- **Calculadora de Notas (`calculadora.html` + `assets/data/calculadora-config.js`):** fixa para o **6º período UNDB (2026.2)** com aprovação em $\text{MF} = \frac{N_1 + N_2 + N_3}{3} \ge 7{,}0$ ($N_1 + N_2 + N_3 \ge 21{,}0$), persistência 100% local (`medhelp_calculadora_6p_v1`):
  - **Módulo:** $N_1$ = Tutoria (100%); $N_2$ = Prova Cognitiva (50%) + Prova TFC (50%); $N_3$ = Lacuna Zero (40%) + Mentoria (40%) + Conferência (10%) + TBL (10%).
  - **LHM:** $N_1$ = OSCE (100%); $N_2$ = Prova Cognitiva (100%); $N_3$ = Prática Simulada (25%) + READ (25%) + Práticas Monitoradas (50%).
  - **IESC:** $N_1$ = RCO (100%); $N_2$ = Prova Institucional (100%); $N_3$ = Dossiê de Problematização + Banner (100%).

---

## 7. Descontinuação Definitiva do Google Colab (2026-12-29)

Os 3 notebooks legados de `scripts/colab/` (`Transcribe.ipynb`, `colab_gerador_pdf_premium.ipynb` e `Orquestrador_Hibrido.ipynb`) foram **removidos definitivamente** após a consolidação integral dos 3 workers em GitHub Actions (`scripts/workers/` + `/.github/workflows/`). Os testes de paridade em `test_fase1_workers.py` e `test_fase3_tutoria_worker.py` foram desacoplados para validar diretamente as invariantes canônicas em `pdf_worker.py` e `tutoria/schemas.py`. O arquivo histórico de módulos antigos permanece preservado em `scripts/_legado/`.

---

## 8. Próximas Especificações Ativas (Item 45+)

### Item 45 — Motor Híbrido Auto-Calibrado de Paginação, Partes Fatiadas (`parte 01`/`parte 02`) e Ancoragem de Cortes (`scripts/workers/tutoria/`)

#### 45.1 Diagnóstico Raiz
1. **Aceitação cega por faixa (`1..total_paginas`):** `aplicar_offsets_deterministicos` aceitava qualquer `[p + offset]` dentro do total físico do PDF sem auditar o conteúdo da página, falhando silenciosamente em livros sem entrada em `offsets.json` (especialmente em `parte 02`, onde páginas impressas `490–500` cabem em `1..500` físicas e recortam o final errado do volume).
2. **Bug de regex em partes com zero à esquerda (`parte 01`):** `_LATER_PART_BOOK_RE` usava `([2-9]|\d{2,})`, classificando `"parte 01"` / `"vol 01"` como volume posterior, além de não reconhecer variações como `pt 02` ou `(Parte 02)`.
3. **Conflito `Sumario_Digital.md` vs `offsets.json`:** `extrair_sumario_digital.py` exporta páginas físicas do leitor (`doc.get_toc()`), mas o roteiro omite `"do leitor"` (`pagina_do_leitor=False`); se o livro possuía offset ≠ 0 em `offsets.json`, o worker deslocava páginas já físicas.
4. **Desperdício de metadados nativos e títulos:** o worker não lia bookmarks embutidos (`get_toc`/`outline`), `/PageLabels`, números impressos em cabeçalhos/rodapés nem os títulos de `capitulo`/`secao` para corrigir desvios de `±1–3` páginas do NotebookLM ou offsets variáveis no meio de scans.

#### 45.2 Decision Log (Brainstorming Aprovado)
- **D1 — Zero Custo de Tokens LLM:** toda a inspeção de PDF (TOC, PageLabels, cabeçalho/rodapé e títulos) executa 100% localmente em C/Python na CPU do worker (~50–150 ms/livro), sem enviar páginas ao Gemini.
- **D2 — Motor `PyMuPDF (fitz)` + Fallback `pypdf` (Opção A aprovada):** `pymupdf>=1.24.0,<2.0.0` adicionado a `requirements.txt` e validado no smoke test do `Dockerfile` (com fallback gracioso em `pypdf`), mantendo a montagem vetorial final intacta em `pypdf` + `ReportLab`.
- **D3 — Cascata de Resolução em 4 Camadas (`tutoria/pdf_inspector.py` + `tutoria/offsets.py`):**
  1. **Metadados Nativos do PDF:** árvore de bookmarks (`get_toc`/`outline`, filtrando bookmarks degenerados de fatiadores que colapsam capítulos de outras partes na pág. 1 ou fora do range) e mapa `/PageLabels` não-trivial.
  2. **Auto-Calibração Ultraleve nas Páginas Iniciais (*Early-Exit*) + Salto Local Preguiçoso (*Lazy Drift Jump*):** em vez de varrer o livro inteiro, lê apenas as tirinhas de cabeçalho/rodapé (~13% da `cropbox`, sem extrair o corpo da página) nas páginas iniciais (`[1, 2, 3, 4, 6, 9, 13, 18, 24, 31, 39, 48]`) e **interrompe imediatamente** assim que 3 páginas concordam no mesmo `phys - printed` (ex.: em `parte 02`, lê apenas 3 cabeçalhos/rodapés e para!). `/PageLabels` e `get_toc()` são lidos direto do catálogo PDF (`0` páginas carregadas). Para scans com páginas faltando no meio, verifica preguiçosamente apenas a página alvo do corte (`1` página) e, se detectar desvio local, salta direto para `probe + (alvo - lido)` em `1` leitura extra.
  3. **Famílias Fatiadas (`parte 01`, `parte 02`, `pt 02`, `vol 02`) & Desambiguação `Leitor` vs `Impresso`:** parser numérico `parse_book_part_info` (`part_index >= 2`), download sob demanda de partes irmãs no *Lazy Book Cache* quando a página citada escapa da faixa impressa real da parte citada (ou quando `part_index >= 2` não possui `offsets.json` nem calibração local conclusiva), roteamento cruzado por faixa impressa/TOC/soma cumulativa e arbitragem objetiva entre $H_{\text{impresso}}$ e $H_{\text{leitor}}$.
  4. **Snap-to-Heading (`±3` páginas) & Auditoria `PREVIEW.md`:** ajuste fino da página inicial/final ancorado no título de `secao`/`capitulo` (com peso para fontes maiores via `PyMuPDF`) quando houver evidência unívoca, preservando `offsets.json` manual como override soberano em PDFs escaneados sem OCR (`is_scanned_no_text`). `PREVIEW.md` passa a exibir método/confiança, número impresso detectado e preview textual tanto da **1ª** quanto da **última página** de cada corte.
- **D4 — Imutabilidade do Drive & Blindagem D9:** `tutoria_livros_id` permanece estritamente read-only (seguro para pastas compartilhadas como `CEUMA`) e nenhum título/trecho de PDF vaza nos logs públicos do GitHub Actions.

#### 45.3 Plano V.L.A.E.G.
1. **Visão (V):** Entrada = `config_base` + PDFs baixados no *Lazy Book Cache* + `offsets.json` opcional; Saída = cortes fisicamente calibrados/roteados com metadados de auditoria (`_resolucao_meta`) renderizados em `PREVIEW.md` e nos PDFs finais Variação C.
2. **Link (L):** Zero novas credenciais ou chamadas externas; `pymupdf` empacotado estaticamente na imagem `ghcr.io/<owner>/medhelp-worker:latest`.
3. **Arquitetura (A):** Novo submódulo folha [`scripts/workers/tutoria/pdf_inspector.py`](file:///home/vvgfilhos/medhelp/scripts/workers/tutoria/pdf_inspector.py) (`PdfPaginationProfile`, `parse_book_part_info`, extração de TOC/PageLabels/margens, busca piecewise e Snap-to-Heading) consumido por `offsets.py` e `drive_topology.py` sem ciclos.
4. **Estilo (E):** Seção de auditoria por corte em `PREVIEW.md` com badges claros de origem/confiança, números impressos (`1ª → última`) e amostra textual de abertura e fechamento do corte.
5. **Gatilho (G):** Smoke test de `fitz` no `Dockerfile`, preservação integral dos `49/49` testes legados e nova suíte cobrindo TOC nativo, bookmarks corrompidos pós-split, PageLabels, auto-calibração sem `offsets.json`, offset variável (páginas faltando), roteamento `parte 01 ↔ parte 02`, conflito `Sumario_Digital.md` vs `offsets.json`, Snap-to-Heading e PDF escaneado sem texto.

---

### Item 47 — Disparo Imediato dos Flashcards de Tutoria (`tutoria_worker.py` → Webhook `medhelp-flashcards`)

#### 47.1 Diagnóstico Técnico e Restrições Identificadas
1. **Roteamento fixo em `medhelp-flashcards/Webhook.js`:** hoje, `doPost(e)` agenda exclusivamente `_TRIGGER_CONTINUACAO_RESUMOS` (`continuarFlashcardsDeResumos`), sem distinguir chamadas de Resumos (`automacao-transcricoes`) de chamadas de Tutoria (`tutoria_worker.py`).
2. **Contenção silenciosa no `LockService` compartilhado (`Setup.js`):** Resumos e Tutoria usam o mesmo `LockService.getScriptLock()`. Quando um trigger one-shot (`continuarFlashcardsDeTutoria` ou `continuarFlashcardsDeResumos`) executa, ele primeiro apaga o próprio trigger e depois tenta `tryLock(10000)`. Se a outra rotina estiver rodando no momento, o disparo imediato abortava silenciosamente e só rodava no próximo relógio periódico (4h/6h).
3. **Isolamento de `pasta_saida: local` e teto de inputs do GitHub Actions:**
   - Se a sessão configurar saída isolada (`pasta_saida: local`, onde `output_folder_id != turma_cfg.tutoria_saida_id`), os PDFs não entram na pasta monitorada por `Trigger_Tutoria.js`; logo, o webhook só deve disparar quando o destino efetivo for `turma_cfg.tutoria_saida_id`.
   - [`tutoria_pbl.yml`](file:///home/vvgfilhos/.github/workflows/tutoria_pbl.yml) já ocupa o limite máximo do GitHub Actions de **10 `inputs`** em `workflow_dispatch`; portanto, nenhum 11º input deve ser adicionado ao YAML (usa-se injeção de `env` secrets e opt-out opcional `disparar_flashcards: false` via frontmatter/`sessao.json` ou `--sem-webhook-flashcards` na CLI).
4. **Implantação Versionada de Web App GAS:** no Apps Script, `clasp push` atualiza apenas `HEAD` (`/dev`), enquanto a URL pública `/exec` executa uma versão fixada (`@N`). Para ativar o roteamento `modo: "tutoria"` em produção, a implantação existente precisa receber nova versão (`clasp deploy -i <deploymentId>`).

#### 47.2 Plano Arquitetural V.L.A.E.G.
1. **Visão (V):**
   - **Entrada:** término do upload atômico de PDFs de objetivos em `modo=gerar` (`!dry_run`, ao menos 1 PDF de objetivo válido enviado e `output_folder_id == turma_cfg.tutoria_saida_id`).
   - **Saída:** POST autenticado (`{ origem: "github-actions-tutoria", modo: "tutoria", turma: "<SIGLA>", token: "<SECRET>" }`) ao Web App `medhelp-flashcards`, agendando `continuarFlashcardsDeTutoria` em `~3s` (preservando o relógio de `6h` como rede de segurança), com status registrado em `TutoriaExecutionResult` e no `PREVIEW.md` privado.
2. **Link (L):**
   - Novo GitHub Secret `GAS_WEBHOOK_FLASHCARDS_URL` (mesma URL `/exec` já usada em `WEBHOOK_FLASHCARDS_URL` do `automacao-transcricoes`) + reutilização de `WEBHOOK_SECRET` (com override opcional `WEBHOOK_FLASHCARDS_SECRET`).
   - Adição de `GAS_WEBHOOK_FLASHCARDS_URL` e `WEBHOOK_FLASHCARDS_SECRET` em `DEFAULT_SECRET_ENV_KEYS` de [`common/log_guard.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/log_guard.py) para blindagem D9 integral.
3. **Arquitetura (A):**
   - **Cliente DRY [`scripts/workers/common/gas_webhook.py`](file:///home/vvgfilhos/medhelp/scripts/workers/common/gas_webhook.py):** unifica `trigger_gas_webhook` (`follow_redirects=True` para o redirect `302 -> GET` do Apps Script, *Exponential Backoff + Full Jitter* em `429/5xx`/rede e validação `status in ("agendado", "sucesso")`), reutilizado por [`transcribe_worker.py`](file:///home/vvgfilhos/medhelp/scripts/workers/transcribe_worker.py) e [`tutoria/runner.py`](file:///home/vvgfilhos/medhelp/scripts/workers/tutoria/runner.py).
   - **Integração Fail-Safe no Worker de Tutoria (`tutoria/schemas.py`, `tutoria/runner.py`, `tutoria/drive_topology.py`, `/.github/workflows/tutoria_pbl.yml`):** se a URL não estiver configurada ou o GAS falhar após os retries, o worker **não** falha o job (os PDFs já estão salvos no Drive), emitindo `WARNING` D9-safe e nota informativa no `PREVIEW.md`.
   - **Roteamento e Resiliência no GAS (`medhelp-flashcards/Webhook.js`, `Setup.js`, `Trigger_Tutoria.js`):**
     - `doPost(e)` roteia por `modo` / `pipeline` (`"tutoria"` → `_TRIGGER_CONTINUACAO_TUTORIA`; `"ambos"` → ambos; `"resumos"` ou omitido → `_TRIGGER_CONTINUACAO_RESUMOS`, mantendo 100% de compatibilidade com `automacao-transcricoes`).
     - Quando `turma` vier informada no payload (`UNDB` ou `CEUMA`), grava `TUTORIA_WEBHOOK_PRIORITY_TURMA` em `ScriptProperties` para `Trigger_Tutoria.js` processar essa turma em **1º lugar** dentro da janela de `4,5 min`.
     - `executarComLock` passa a suportar `reagendarHandler` para triggers one-shot: se o `ScriptLock` estiver ocupado por outra rotina, reagenda automaticamente para `DAISY_CHAIN_DELAY_MS` (`60s`, limitado a `MAX_LOCK_RETRIES = 5` tentativas consecutivas em `ScriptProperties`) em vez de descartar o disparo.
4. **Estilo (E):** indicador de status do disparo de Flashcards no cabeçalho do `PREVIEW.md` após `modo=gerar` e atualização da tabela/fluxograma em [`docs/guias/Guia-Workflow-GitHub-Actions.md`](file:///home/vvgfilhos/medhelp/docs/guias/Guia-Workflow-GitHub-Actions.md).
5. **Gatilho (G):** testes unitários Python (`common/gas_webhook.py` + `tutoria_worker` E2E em `modo=gerar` vs `preview` vs `pasta_saida: local` vs `dry_run` + regressão `transcribe_worker`) e Node VM (`Webhook.js` roteando `tutoria`/`resumos`, priorização de turma e auto-reagendamento sob contenção de `ScriptLock`), mantendo o trigger periódico de `6h` ativo como fallback.
