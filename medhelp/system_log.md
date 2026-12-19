# Log de Sistema - Medhelp

> **Histórico arquivado:** Entradas anteriores a 31/10/2026 foram preservadas integralmente em [`docs/historico/system_log_archive_2026.md`](file:///home/vvgfilhos/medhelp/docs/historico/system_log_archive_2026.md).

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

