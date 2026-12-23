# Log de Sistema - Medhelp

> **Histórico arquivado:** Entradas anteriores a 31/10/2026 foram preservadas integralmente em [`docs/historico/system_log_archive_2026.md`](file:///home/vvgfilhos/medhelp/docs/historico/system_log_archive_2026.md).

## 2026-12-23 — Catálogo Espelhado do Google Drive no Portal (`medhelp-catalogo-drive` + `materiais.html` — Item 32)
- **Novos arquivos criados:**
  - Apps Script (`scripts/apps-script/medhelp-catalogo-drive/`): [`appsscript.json`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-catalogo-drive/appsscript.json), [`Config.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-catalogo-drive/Config.js), [`DriveScanner.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-catalogo-drive/DriveScanner.js), [`GitHubPublisher.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-catalogo-drive/GitHubPublisher.js), [`Main.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-catalogo-drive/Main.js) e [`README.md`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-catalogo-drive/README.md).
  - Portal Web (`/home/vvgfilhos/` + *symlinks* em `/home/vvgfilhos/medhelp/`): [`materiais.html`](file:///home/vvgfilhos/materiais.html), [`materiais.css`](file:///home/vvgfilhos/materiais.css), [`materiais.js`](file:///home/vvgfilhos/materiais.js) e [`materiais-data.json`](file:///home/vvgfilhos/materiais-data.json).
- **Arquivos atualizados:** [`index.html`](file:///home/vvgfilhos/index.html), [`.gitignore`](file:///home/vvgfilhos/.gitignore), [`README.md`](file:///home/vvgfilhos/medhelp/README.md), [`research.md`](file:///home/vvgfilhos/medhelp/research.md) e [`task.md`](file:///home/vvgfilhos/medhelp/task.md).
- **Implementação entregue (D1–D6 / Opção A — Seção 32 de `research.md`):**
  1. **Sincronizador Automático GAS → GitHub Pages (`medhelp-catalogo-drive`):** varredura recursiva (até 4 níveis) das 13 pastas do portal com escopo mínimo `drive.readonly`, resolução anti-ciclo de atalhos, ordenação natural `pt-BR`, exclusão automática de rascunhos (`_` / `.`) e arquivos na lixeira, URLs limpas sem `/u/0/` ou `/u/1/` (incluindo `/export?format=pdf` para Google Docs/Slides/Sheets nativos), hash SHA-256 canônico (zero chamadas ao GitHub quando nada mudou), *Exponential Backoff + Full Jitter*, retry automático em `HTTP 409 Conflict`, parada preventiva aos 4.5 min (*Daisy-Chain*) sem sobrescrever JSON parcial e alerta HTML por e-mail com *cooldown* de 12h.
  2. **Catálogo Nativo iPad-First (`materiais.html`, `materiais.css`, `materiais.js`):** reaproveita `study-base.css` e `study-core.js`, carrega `materiais-data.json` via *Stale-While-Revalidate* (`localStorage` 0 ms + `fetch` `no-cache`), exibe pílulas de pastas (`Todos` + subpastas do bloco), busca instantânea (quando `>= 5` arquivos), subpastas internas recursivas em `<details>`, selo `Novo` (últimos 7 dias), botões duplos `Abrir` e `Baixar`, estado inicial orientativo com link direto ao Drive antes da 1ª sincronização, renderização 100% DOM pura (zero `innerHTML`) e eventos GA4 (`materiais_open_pasta`, `materiais_click_abrir`, `materiais_click_baixar`, `materiais_click_drive_folder`).
  3. **Integração no Portal & Prevenção de Deploy Incompleto (`.gitignore`):** atualizados os 13 links dos 4 blocos de materiais em `index.html` para `materiais.html?bloco=...` na mesma aba (preservando os seletores de `analytics.js`) e liberados `materiais.*`, `study-*` e `questoes.*` na whitelist raiz de `/.gitignore`.
- **Validação de Laboratório:** `node --check` aprovado em todos os `.js`; suíte `test_catalogo_full.js` 100% aprovada (6 cenários GAS: 1ª publicação UTF-8, skip sem HTTP quando inalterado, idempotência por hash remoto, auto-recuperação `409 Conflict`, alerta `401` com cooldown 12h e `TIMEOUT_PREVENTIVO` Daisy-Chain; simulação DOM completa: bootstrap → SWR → recursão → busca → XSS → pílulas → GA4; auditoria das 13 rotas de `index.html`, CSS, permissões `0644`, symlinks e `git check-ignore`).
- **Auditoria Pós-Sincronização Real (`/refactor` sobre os 96 arquivos reais do Drive):**
  1. **Recolhimento inteligente de subpastas históricas (`Assuntos Antigos`):** em `TFC Clínico` e `TFC Cirúrgico`, subpastas com padrão `/\b(antig[oa]s?|arquivad[oa]s?|anteriores|legad[oa]s?)\b/i` agora iniciam recolhidas por padrão (destacando as aulas do módulo atual no topo) e expandem automaticamente ao pesquisar um termo interno.
  2. **Extensões duplas (`.docx.pdf`) e Unicode NFD → NFC:** `DriveScanner.js` e `materiais.js` (`cleanDisplayTitle`) agora removem extensões encadeadas (ex.: `UNDB_LHMV_READS_...docx.pdf`) e normalizam acentos decompostos NFD do macOS/iPad (`Hipertensão`, `ANTIBIÓTICO`) para NFC.
  3. **Consistência de GA4, Datas Multi-Ano e Decomposição SRP (`<= 50` linhas):** corrigido `pasta_nome` no evento `materiais_open_pasta` do carregamento inicial (enviando o nome humano da pasta em vez do slug), adicionado ano explícito em datas de anos anteriores, alerta `[AVISO ARQUIVO 0 BYTES]` no scanner GAS (que detectou `Objetivo 01.pdf` com `0 B` em `Tutoria > Problema 01` no Drive) e decompostas todas as 50+ funções dos 5 módulos JS para `<= 50` linhas (`clasp push` atualizado no projeto `1BdGtGvrIKeLB29LMxXB80OBo0DZL-hV_0gBeypiiQ3WmU_oeF4YYFNU5`).

## 2026-12-23 — Auditoria & Refatoração Cirúrgica Global do Portal Web (`/refactor` — Item 31)
- **Novos módulos compartilhados:** [`scripts/python/_site_publish_utils.py`](file:///home/vvgfilhos/medhelp/scripts/python/_site_publish_utils.py), [`study-base.css`](file:///home/vvgfilhos/study-base.css) e [`study-core.js`](file:///home/vvgfilhos/study-core.js) (+ *symlinks* em `/home/vvgfilhos/medhelp/`).
- **Arquivos refatorados:** [`index.html`](file:///home/vvgfilhos/index.html), [`styles.css`](file:///home/vvgfilhos/styles.css), [`analytics.js`](file:///home/vvgfilhos/analytics.js), [`agenda.html`](file:///home/vvgfilhos/agenda.html), [`agenda.css`](file:///home/vvgfilhos/agenda.css), [`agenda.js`](file:///home/vvgfilhos/agenda.js), [`flashcards.html`](file:///home/vvgfilhos/flashcards.html), [`flashcards.css`](file:///home/vvgfilhos/flashcards.css), [`flashcards.js`](file:///home/vvgfilhos/flashcards.js), [`questoes.html`](file:///home/vvgfilhos/questoes.html), [`questoes.css`](file:///home/vvgfilhos/questoes.css), [`questoes.js`](file:///home/vvgfilhos/questoes.js), [`publicar_flashcards_site.py`](file:///home/vvgfilhos/medhelp/scripts/python/publicar_flashcards_site.py) e [`publicar_questoes_site.py`](file:///home/vvgfilhos/medhelp/scripts/python/publicar_questoes_site.py).
- **Melhorias cirúrgicas aplicadas (100% preservação comportamental):**
  1. **Cache-busting automático de dados (`?v=<sha1_8>`):** `_site_publish_utils.stamp_html_asset_version` carimba automaticamente o hash curto do conteúdo em `flashcards-data.js?v=...` e `questoes-data.js?v=...` a cada compilação (e aplicado também em `agenda-data.js?v=...`), eliminando cache stale no Safari de iPad/celular.
  2. **Eliminação de duplicação (DRY) no Front-end e Python:** extraídos ~230 linhas de CSS comum para `study-base.css` (`flashcards.css` reduzido para 139 linhas e `questoes.css` para 239 linhas), ~140 linhas de JS comum para `study-core.js` (`window.MedhelpStudyCore`) e ~180 linhas de utilitários Python para `_site_publish_utils.py` (com permissão `0644` garantida em `flashcards-data.*` e `questoes-data.*`).
  3. **Correções sutis de Markdown, Fallback e Acessibilidade:** regex de `*itálico*` corrigida para funcionar adjacente a aspas HTML-escapadas (`"*dor em aperto*"` e `*"febre"*`); tela limpa *"Em breve"* padronizada também em `flashcards.html`/`flashcards.js` para grupos ainda sem cards; substituição de `role="tablist"`/`role="tab"` + `innerHTML` por `role="group"` + `aria-pressed` via DOM puro (`createElement`/`createTextNode`).
  4. **Navegação unificada, remoção de código morto e SRP:** links internos (`flashcards.html`, `questoes.html`, `agenda.html`) em `index.html` agora abrem na mesma aba sem duplicar abas ao clicar em `← Voltar` (mantendo `target="_blank" rel="noopener noreferrer"` nas 13 pastas do Google Drive); removidos listeners mortos (`.filtro-btn`, `.badge-tag`) de `analytics.js` e `data-categoria` órfãos de `index.html`; unificados tokens `:root` (`#1F2D3A`, `#5F6E7B`, `#E3E7DF`) e decomposto `renderMonthSection` de `agenda.js` em 4 funções `< 50` linhas.
- **Validação de Laboratório:** `python3 -m py_compile` + `node --check` aprovados em todos os arquivos; suíte completa `test_refactor_regression.py` 100% aprovada (carimbo automático `?v=`, permissões `0644`, 19 symlinks íntegros, 4 HTMLs e 5 CSS validados, testes unitários de Markdown/XSS/Agenda e simulação DOM completa de Flashcards e Questões).

## 2026-12-23 — Simulados / Questões 1-a-1 no Portal + Sincronização OCANES com Google AI Studio (Item 30)
- **Arquivos criados:** [`questoes.html`](file:///home/vvgfilhos/questoes.html), [`questoes.css`](file:///home/vvgfilhos/questoes.css), [`questoes.js`](file:///home/vvgfilhos/questoes.js), [`questoes-data.js`](file:///home/vvgfilhos/questoes-data.js), [`questoes-data.json`](file:///home/vvgfilhos/questoes-data.json) (com *symlinks* em `/home/vvgfilhos/medhelp/`), [`scripts/python/publicar_questoes_site.py`](file:///home/vvgfilhos/medhelp/scripts/python/publicar_questoes_site.py) e [`docs/Prompt-Questoes-AI-Studio.md`](file:///home/vvgfilhos/medhelp/docs/Prompt-Questoes-AI-Studio.md).
- **Arquivos atualizados:** [`index.html`](file:///home/vvgfilhos/index.html), [`styles.css`](file:///home/vvgfilhos/styles.css), [`research.md`](file:///home/vvgfilhos/medhelp/research.md), [`task.md`](file:///home/vvgfilhos/medhelp/task.md).
- **Implementação entregue (D1–D7 / Opção B — Seção 30 de `research.md`):**
  1. **Prompt OCANES sincronizado (`docs/Prompt-Questoes-AI-Studio.md`):** 100% questões objetivas (`A–D`, excluindo discursivas), particionadas em `# Bloco X — Subtema`, balanceamento obrigatório de gabarito (~25% por letra), contrato inline (`**Gabarito:**` + `**Justificativa:**` enxuta logo abaixo de `D)`) e proibição estrita de mencionar letras `A–D` na justificativa ou criar opções posicionais ("Todas as anteriores").
  2. **Compilador & Publicador (`scripts/python/publicar_questoes_site.py`):** parser defensivo (remove cercas ```` ```markdown ````, frontmatter YAML e comentários HTML, extrai blocos temáticos, ignora discursivas residuais com aviso, valida presença estrita de alternativas `A–D`, gabarito e justificativa, inclui fallback para gabarito ao final em legados, gera IDs determinísticos SHA-1, imprime distribuição percentual `A/B/C/D` e grava `questoes-data.json`/`.js` atomicamente com permissão `0644`).
  3. **Leitor Web 1-a-1 iPad-First (`questoes.html`, `questoes.css`, `questoes.js`):** mesma linguagem visual minimalista de `flashcards.html`, renderizador Markdown XSS-safe com estilização dedicada para proposições romanas (`I.`, `II.`, `III.`, `IV.`), embaralhamento automático das alternativas `A–D` (com salvaguarda para opções posicionais), fluxo em 2 passos (`Selecionar` → `Responder`), feedback imediato verde/vermelho com gabarito e mini justificativa, persistência em `localStorage`, modo **"Refazer só as que errei"**, tela limpa de *"Em breve"* para grupos ainda sem simulado e eventos GA4 (`questao_open_group`, `questao_filter_topic`, `questao_answer`, `questao_retry_wrong`, `questao_session_complete`).
  4. **Portal `2×3` (`index.html` + `styles.css`):** `Flashcards` e `Questões e Simulados` lado a lado na 3ª linha do grid com os grupos `Modular`, `TFC` e `LHM` (e simulado inicial de **Dor** — 13 questões objetivas nos 5 blocos — já compilado e ativo em `Modular`).
- **Anomalia Interceptada em Laboratório & Reparo Aplicado:**
  - *Arquivo:* `scripts/python/publicar_questoes_site.py` (`INLINE_GABARITO_RE` / `INLINE_JUSTIFICATIVA_RE`).
  - *Comportamento anormal:* Na 1ª execução de laboratório, linhas com dois-pontos dentro do negrito (`**Gabarito:** A` e `**Justificativa:** ...`) não casavam com a regex que esperava `:` apenas fora do fechamento `**` (`**Gabarito**: A`).
  - *Correção aplicada:* Generalização das expressões regulares para `\*{0,2}...\*{0,2}\s*:\*{0,2}`, aceitando `:` dentro ou fora de `**` tanto em gabarito/justificativa quanto nas alternativas `A)–D)`, além de ajuste explícito `os.chmod(tmp_path, 0o644)` antes do `os.replace` para evitar permissão restrita `0600` do `mkstemp`.
- **Validação Final:** `python3 -m py_compile` + `node --check` aprovados; suíte automatizada (`test_questoes_pipeline.py`) 100% aprovada (compilação sintética e real das 13 questões de Dor com 0 avisos, sanitização XSS, fluxo completo de erro → placar → *Refazer só as que errei* → 100%, integridade HTML dos 20 links de `index.html` e balanço CSS).

## 2026-12-23 — Alinhamento & Refatoração Cirúrgica do `medhelp-flashcards` (Apps Script ↔ Leitor Web Nativo)
- **Arquivos criados / atualizados em `scripts/apps-script/medhelp-flashcards/`:**
  - Novo: [`MarkdownUtils.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/MarkdownUtils.js)
  - Atualizados: [`Config.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/Config.js), [`NamingUtils.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/NamingUtils.js), [`TurmaRouter.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/TurmaRouter.js), [`DriveUtils.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/DriveUtils.js), [`Setup.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/Setup.js), [`Trigger_Resumos.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/Trigger_Resumos.js), [`Trigger_Tutoria.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/Trigger_Tutoria.js), [`GeminiAPI.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/GeminiAPI.js), [`NotificationUtils.js`](file:///home/vvgfilhos/medhelp/scripts/apps-script/medhelp-flashcards/NotificationUtils.js)
- **Alinhamentos & Refatorações (`/medhelp-developer-core` + `/refactor`):**
  1. **Sanitizador e Validador Determinístico (`MarkdownUtils.js`):** remove cercas ```` ```markdown ````, tags `<br>`/`<div>` (preservando operadores clínicos `< 37,8 °C` e `> 1,5`), títulos `#` espúrios, normaliza subitens para exatos **2 espaços (`  - `)** exigidos pelo `flashcards.js`, reconecta linhas em branco acidentais intra-resposta e bloqueia gravação caso `contarCardsValidos === 0` (`ERRO_FORMATO`).
  2. **Prompts OCANES (`Config.js`):** alinhados ao contrato visual do leitor nativo (`flashcards.html` em iPad/celular) + Obsidian, exigindo 2 espaços em sublistas, proibindo cercas ```` ``` ```` e mantendo zero emojis.
  3. **Grupos do Portal & Títulos de Assunto (`NamingUtils.js`, `TurmaRouter.js`, `DriveUtils.js`, `Trigger_Tutoria.js`):** `OSCE`/`Habilidades` roteados para `LHM` (`?grupo=lhm`), `TBL`/`Problema`/`Modular` para `Conferência`/`Modular` (`?grupo=modular`), metadados `> **Grupo Portal:**` + `> **Cards Gerados:**` adicionados ao cabeçalho do `.md` e remoção do emoji `📎` dos cabeçalhos `## Assunto` na Tutoria.
  4. **Limpeza Estrutural (`/refactor`):** extraído `_aguardarBackoffComJitter` em `GeminiAPI.js`, extraído `_processarPdfTutoriaUnico` em `Trigger_Tutoria.js`, centralizados `executarComLock` e helpers de triggers one-shot em `Setup.js`, e atualizado o relatório HTML de `NotificationUtils.js` para a paleta Verde Musgo (`#556B2F`) com total de cards válidos.
- **Validação de Laboratório:** `node --check` aprovado nos 13 arquivos `.js` e suíte de integração ponta a ponta (`GAS VM Sandbox` → `.md` exportado → `publicar_flashcards_site.py` com **0 avisos** → renderizador `flashcards.js`) 100% aprovada.

## 2026-12-23 — Agenda Semanal e Mensal no Portal (`index.html` + `agenda.html`)
- **Arquivos criados:** [`agenda-data.js`](file:///home/vvgfilhos/agenda-data.js), [`agenda.js`](file:///home/vvgfilhos/agenda.js), [`agenda.html`](file:///home/vvgfilhos/agenda.html), [`agenda.css`](file:///home/vvgfilhos/agenda.css) + symlinks correspondentes em `/home/vvgfilhos/medhelp/`.
- **Arquivos atualizados:** [`index.html`](file:///home/vvgfilhos/index.html), [`styles.css`](file:///home/vvgfilhos/styles.css), [`task.md`](file:///home/vvgfilhos/medhelp/task.md).
- **Implementação entregue (D1–D5 / Seção 28 de `research.md`):**
  1. **Fonte única estática (`agenda-data.js`):** abastece `index.html` e `agenda.html` via `window.MEDHELP_AGENDA_DATA` (compatível com `file://`, servidor local e GitHub Pages), populado inicialmente com marcos de exemplo (Dez/2026 a Fev/2027) e `lembretes: []` vazio por padrão (exibido apenas no `index.html` em avisos pontuais).
  2. **Motor determinístico de datas e calendário (`agenda.js`):** parser estrito `parseLocalDate('YYYY-MM-DD')` às 12:00 locais (imune a drift UTC-3 e DST), semana Seg–Sáb com antecipação automática aos domingos e fallback para `Próximos marcos`, grade mensal Seg–Sáb a partir do mês atual (`getActiveMonths`, descartando meses passados sem botão de histórico), renderização 100% segura via `createElement`/`textContent` (zero `innerHTML`) e eventos 100% somente leitura — sem destaque de "Hoje" e sem contagem regressiva.
  3. **Faixa semanal compacta (`index.html` + `styles.css`):** posicionada logo abaixo do cabeçalho com período, marcos da semana, bloco opcional de aviso pontual (oculto quando `lembretes: []`) e botão de 1 clique (`Ver agenda completa` → `agenda.html`), preservando todos os 16 links originais e o contrato de seletores do `analytics.js`.
  4. **Página mensal com hierarquia de foco (`agenda.html` + `agenda.css`):** sem bloco de lembretes e sem meses anteriores; protagonismo visual claro no mês em visualização (`.is-mes-atual` com topo de `4px` em Verde Musgo, cabeçalho destacado, título `1.45rem`, selo `Mês atual` e células mais amplas), seguido de divisor `Próximos meses` e meses subsequentes em enquadramento secundário limpo (`.is-mes-seguinte`), coluna de sábado mais compacta no desktop/iPad e lista vertical limpa por dia no celular.
- **Validação de Laboratório:** `node --check` aprovado em todos os `.js`; suíte unitária em `TZ=America/Sao_Paulo` e `TZ=UTC` aprovada (parse local, datas inválidas, virada de ano no domingo, fallback, matriz Seg–Sáb e particionamento de meses); integridade HTML (`HTMLParser`), balanço de chaves CSS, symlinks, zero `innerHTML`, zero emojis e preservação dos 16 links originais validados.

## 2026-12-23 — Refatoração Visual e Estrutural do Portal (`index.html` + `styles.css`)
- **Arquivos atualizados:** [`index.html`](file:///home/vvgfilhos/index.html), [`styles.css`](file:///home/vvgfilhos/styles.css), [`research.md`](file:///home/vvgfilhos/medhelp/research.md), [`task.md`](file:///home/vvgfilhos/medhelp/task.md)
- **Alterações realizadas (anti-IA, simples e fluido):**
  1. **Remoção da barra de filtros superior:** eliminados botões de categoria e script inline desnecessário (todos os 5 blocos já ficam visíveis direto na tela).
  2. **Fluidez preservada e polida:** mantido o movimento suave dos cards (`translateY(-3px)`, sombra leve e `cubic-bezier`), cabeçalho em Verde Musgo (`Playfair Display`), detalhe de `border-top: 3px` e marcadores sutis com animação no hover — removendo emojis, ponto verde brilhante e estilos inline.
  3. **Layout balanceado sem buraco no grid:** grid 2 colunas com altura alinhada (`Tutoria` | `Outros`; `Habilidades Médicas` | `TFC`) + bloco `Flashcards` em largura total com `Modular`, `TFC` e `LHM` lado a lado (empilhado em celular).
  4. **Refatoração estrutural e acessibilidade:** HTML semântico (`<header>`, `<main>`, `<section>`, `<h2>`), `rel="noopener noreferrer"` nos links externos, `preconnect` para fontes, ícones SVG minimalistas e setas visíveis para toque no iPad/celular.
- **Validação de Laboratório:** 16/16 links preservados verbatim, árvore HTML íntegra, contrato de seletores do `analytics.js` validado, CSS balanceado e sintaxe JS aprovada (`node --check`).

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

