# Guia Prático de Operação — Workflows do Medhelp (GitHub Actions + Apps Script)

> **Resumo em 1 frase:** Você não precisa mais abrir o Google Colab no dia a dia. Para **aulas**, basta jogar o áudio/slides na pasta certa do Drive; para **tutoria PBL**, basta salvar o roteiro do NotebookLM no Drive e apertar 2 botões no GitHub Actions (`preview` → `gerar`).

---

## 1. Visão Geral Rápida: O que é automático vs. o que você faz

| Ação que você quer fazer | O que VOCÊ faz | O que roda 100% AUTOMÁTICO | Onde o resultado final aparece |
| :--- | :--- | :--- | :--- |
| **Transformar aula gravada em Resumo + Flashcards + PDF Premium** | Jogar áudio (e slides) em `Entrada - {TURMA}` | Vigia GAS (10 min) → GitHub Actions (`transcribe_aulas`) → Resumo GAS → Flashcards GAS → GitHub Actions (`pdf_premium`) | PDF em `PDFs_Premium - {TURMA}` e Flashcards em `Flashcards` |
| **Gerar PDFs de Tutoria PBL + Flashcards de Tutoria** | Salvar roteiro do NotebookLM no Drive → rodar `preview` → conferir `PREVIEW.md` → rodar `gerar` | GitHub Actions (`tutoria_pbl`) recorta livros, cura YouTube, sobe PDFs e **aciona na hora o webhook de Flashcards** (com relógio de 6h como rede de segurança) | PDFs em `Tutoria - {TURMA}/saida` e Flashcards em `Flashcards/Modular` (UNDB) ou `Flashcards - CEUMA` em poucos minutos |
| **Atualizar Catálogo de Materiais do Portal (`materiais.html`)** | Copiar/mover o PDF pronto para a pasta pública do módulo/disciplina no Drive | Apps Script (`medhelp-catalogo-drive`) varre o Drive a cada **15 min** e publica no GitHub Pages se houver novidade | Portal Web → `materiais.html` |
| **Publicar Flashcards ou Simulados no Portal Web** | Rodar script Python local (`publicar_flashcards_site.py` ou `publicar_questoes_site.py`) + `git push` | GitHub Pages republica o site em ~1 min | Portal Web → `flashcards.html` / `questoes.html` |
| **Atualizar imagem Docker dos Workers** | Só se mexer em `Dockerfile` ou `requirements.txt` + `git push` na `main` | GitHub Actions (`build_worker_image.yml`) reconstrói e publica no GHCR | `ghcr.io/gabrieltrovao12/medhelp-worker:latest` |

---

## 2. Os 4 Workflows no GitHub Actions (Para que serve cada um)

No GitHub (`Repositório Medhelp → aba Actions`), existem **4 workflows**:

| Workflow no GitHub Actions | Quando dispara | Você precisa clicar nele? | O que ele faz |
| :--- | :--- | :--- | :--- |
| **1. `Transcricao de Aulas (Groq Whisper + Gemini Flash)`** (`transcribe_aulas.yml`) | **Automático** (disparado pelo Vigia GAS) ou manual | **Não** (só se quiser forçar na hora sem esperar o Vigia) | Lê `Entrada - {TURMA}`, extrai slides, transcreve áudio, gera `.txt` e aciona o resumo |
| **2. `PDF Premium (WeasyPrint)`** (`pdf_premium.yml`) | **Automático** (disparado no fim dos Flashcards) ou manual | **Não** (só se quiser regerar um PDF manualmente) | Converte `.md` de `Resumos_Prontos` em `(resumo).pdf` em `PDFs_Premium` e arquiva o `.md` |
| **3. `Tutoria PBL (Orquestrador Hibrido Variacao C)`** (`tutoria_pbl.yml`) | **Manual** (`workflow_dispatch`) | **Sim** (1 clique para `preview`, 1 clique para `gerar`) | Lê roteiro do NotebookLM, baixa só os livros usados, cura YouTube e gera os PDFs Variação C |
| **4. `Build Medhelp Worker Image`** (`build_worker_image.yml`) | **Automático** ao alterar `Dockerfile` ou `requirements.txt` | **Não** (infraestrutura) | Atualiza o container com Python, FFmpeg, WeasyPrint, pypdf e fontes editoriais |

> **Nota sobre privacidade dos logs:** Como o repositório `Medhelp` é público, os logs da aba **Actions** mostram apenas contadores e IDs anonimizados (sem nomes de arquivos, sem conteúdo de aulas e sem links do Drive). Para ver detalhes completos de execução, consulte:
> - **Aulas / Resumos / Flashcards:** seu e-mail de relatório automático e a planilha de logs (`SheetsLogger`).
> - **Tutoria PBL:** o arquivo privado `PREVIEW.md` dentro da pasta da sessão no Google Drive.

---

## 3. Passo a Passo Mastigado de Cada Ação

### Ação 1 — Processar uma Aula Gravada (Áudio + Slides → Resumo + Flashcards + PDF Premium)

#### O que acontece por baixo dos panos (cadeia 100% automática)

```mermaid
flowchart TD
    A["1. Você joga áudio/slides em Entrada - TURMA"] --> B["2. Vigia GAS roda a cada 10 min (espera arquivo parado >= 5 min)"]
    B --> C["3. GitHub Actions: transcribe_aulas.yml (Groq Whisper + Gemini Vision)"]
    C --> D["Salva .txt em Transcricoes_Medicina e arquiva/limpa a entrada"]
    D --> E["4. Apps Script: automacao-transcricoes (gera Resumo .md + YouTube)"]
    E --> F["Salva .md em Resumos_Prontos e arquiva o .txt"]
    F --> G["5. Apps Script: medhelp-flashcards (gera Flashcards .md)"]
    G --> H["6. GitHub Actions: pdf_premium.yml (WeasyPrint A4)"]
    H --> I["Salva '(resumo).pdf' em PDFs_Premium e move .md para Arquivados"]
```

> **Por que essa ordem fixa?** O `PDF Premium` só é disparado **depois** que o `medhelp-flashcards` termina todos os resumos da turma sem erro. Isso impede que o `.md` seja arquivado antes dos flashcards serem gerados.

#### O que VOCÊ precisa fazer

1. **Escolha a pasta de entrada da turma certa:**
   - **UNDB:** `Entrada - UNDB`
   - **CEUMA:** `Entrada - CEUMA`
2. **Suba o material usando a regra híbrida:**
   - **Aula simples (1 áudio, sem slides):** jogue o arquivo de áudio solto direto na raiz de `Entrada - {TURMA}`, já com o nome limpo da aula.
     - Exemplo UNDB: `TFC Clínico - Asma.m4a`
     - Exemplo CEUMA: `CEUMA - LMF - Cardiologia Básica.m4a`
   - **Aula composta (2+ partes de áudio e/ou PDF de slides):** crie uma **subpasta** com o nome da aula dentro de `Entrada - {TURMA}` e jogue todos os áudios e PDFs lá dentro (não precisa renomear cada arquivo interno).
     - Exemplo: `Entrada - UNDB / LHM - Drogas de Abuso /` contendo `parte1.m4a`, `parte2.m4a`, `slides.pdf`.
3. **Aguarde o fluxo automático terminar:**
   - O Vigia espera **5 minutos** após o fim do upload (para não pegar upload cortado no 4G) e verifica a pasta a cada **10 minutos**.
   - Quando terminar tudo, você recebe os relatórios no e-mail e o PDF pronto aparece em `PDFs_Premium - {TURMA}` (com os flashcards já salvos na pasta de Flashcards).
4. **Entrega final aos alunos:**
   - Pegue o arquivo `[Título] (resumo).pdf` em `PDFs_Premium - {TURMA}` e coloque na pasta pública da disciplina no Drive (ex.: `TFC`, `Habilidades Médicas`, `Conferências`, `Lacuna Zero`).
   - Em até **15 minutos**, o site (`materiais.html`) atualiza sozinho.

#### Quando usar o botão manual na aba Actions (opcional)

- **Não quer esperar os 10–15 min da transcrição?**
  - Vá em `Actions → Transcricao de Aulas → Run workflow`, escolha a `turma` e coloque `min_age_seconds: 0`.
  - Se já existir um `.txt` pendente com o mesmo nome e você quiser sobrescrever, marque `force: true`.
- **Quer regerar um PDF Premium manualmente?**
  - Coloque (ou mantenha) o `.md` em `Resumos_Prontos - {TURMA}`.
  - Vá em `Actions → PDF Premium (WeasyPrint) → Run workflow`, escolha a `turma` e (se já existir PDF pronto) marque `force: true`.

---

### Ação 2 — Produzir uma Tutoria PBL (Roteiro NotebookLM → PDFs dos Objetivos + Flashcards)

#### O que acontece por baixo dos panos

```mermaid
flowchart TD
    A["1. Você cola roteiro do NotebookLM na pasta da sessão (ex: Problema 04)"] --> B["2. Actions: tutoria_pbl.yml (modo = preview)"]
    B --> C["Baixa só os livros citados, aplica offsets, cura YouTube e grava PREVIEW.md"]
    C --> D["3. Você abre PREVIEW.md no Drive e confere páginas e cortes"]
    D --> E{"Tudo certo?"}
    E -- "Não (ajustar offset, roteiro ou fusões)" --> A
    E -- "Sim" --> F["4. Actions: tutoria_pbl.yml (modo = gerar)"]
    F --> G["Gera PDFs Variação C em Tutoria - TURMA / saida"]
    G --> H["5. Webhook imediato -> Apps Script: medhelp-flashcards gera Flashcards da Tutoria em ~2-3 min"]
```

#### O que VOCÊ precisa fazer

1. **Verifique os livros na biblioteca (`Tutoria - {TURMA}`):**
   - Os PDFs dos livros-texto e o arquivo `offsets.json` ficam na pasta base `Tutoria - UNDB` (ou `Tutoria - CEUMA`).
   - Se algum objetivo usar um artigo/diretriz avulso (`-> USAR PDF: Artigo.pdf` ou `-> ADICIONAR PDF: Artigo.pdf`), basta jogar esse PDF na biblioteca **ou** direto dentro da pasta da sessão (`Problema XX`).
2. **Gere o roteiro no NotebookLM:**
   - Use o prompt canônico [`docs/prompts/Prompt-Corte-NotebookLM.md`](file:///home/vvgfilhos/medhelp/docs/prompts/Prompt-Corte-NotebookLM.md) com os livros e os objetivos da semana.
3. **Salve o roteiro no Google Drive:**
   - Dentro de `Tutoria - {TURMA}`, crie a subpasta do problema (ex.: `Problema 04`).
   - Cole o texto gerado pelo NotebookLM em um arquivo chamado `roteiro.md`, `roteiro.txt` ou em um **Google Doc** chamado `roteiro`.
   - *(Opcional)* Você pode colocar um cabeçalho YAML no topo do roteiro para não precisar digitar os nomes no GitHub:
     ```yaml
     ---
     modulo_nome: Módulo de Dor
     problema_nome: Problema 04
     fusoes: 03+04
     ---
     ```
4. **Rode o `preview` no GitHub Actions:**
   - Abra `Actions → Tutoria PBL (Orquestrador Hibrido Variacao C) → Run workflow`.
   - Preencha:
     - `turma`: `UNDB` ou `CEUMA`
     - `modo`: **`preview`**
     - `pasta_sessao`: nome da subpasta (ex.: `Problema 04`) — deixe vazio se salvou na raiz de `Tutoria - {TURMA}`. *(Também aceita caminho tipo `Módulo IV/Problema 04`, ID ou URL da pasta.)*
     - `modulo_nome`: ex.: `Módulo de Dor`
     - `problema_nome`: ex.: `Problema 04`
     - `fusoes`: ex.: `03+04` ou `01+02, 05+06` (deixe vazio se não quiser fundir; escreva `nenhuma` para limpar fusões salvas antes).
     - Deixe as caixas padrão marcadas conforme desejado (`curar_videos: true`, `gerar_pdf_completo: false`, `incluir_indice_fontes: true`, `incluir_rodape_paginas: true`).
5. **Revise o `PREVIEW.md` no Drive:**
   - Abra `Tutoria - {TURMA} / Problema 04 / PREVIEW.md`.
   - Ele mostra:
     - Status de validação (se faltou algum PDF ou página fora do intervalo).
     - As **2 primeiras linhas reais** da 1ª página de cada corte (para confirmar que o offset bateu exato!).
     - Os vídeos do YouTube selecionados e alertas de offset/fusão.
   - Precisa corrigir algo? Edite `offsets.json` ou `roteiro.md` (ou ajuste `fusoes`) e rode `preview` de novo. Se o texto do roteiro não mudou, ele recalibra sem gastar nova conversão de IA.
6. **Rode o `gerar` no GitHub Actions:**
   - Antes de gerar um **problema novo**, confira se `Tutoria - {TURMA} / saida` está limpa de PDFs do problema anterior (para os Flashcards de Tutoria não misturarem dois problemas — o `PREVIEW.md` também alerta se houver sobras antigas).
   - Vá em `Actions → Tutoria PBL → Run workflow`.
   - Selecione a mesma `turma` e `pasta_sessao`, troque `modo` para **`gerar`** e execute. *(Os parâmetros do `preview` já ficam lembrados em `sessao.json`.)*
7. **Entrega final aos alunos:**
   - Os PDFs prontos caem automaticamente em `Tutoria - {TURMA} / saida` e o `tutoria_worker.py` **aciona imediatamente o webhook do `medhelp-flashcards`** (`modo: "tutoria"`), deixando o consolidado de flashcards pronto em poucos minutos (ignorando o `* — Completo.pdf` caso você tenha ativado essa opção; o relógio de **6h** permanece ativo como rede de segurança).
   - Copie/mova os PDFs prontos para a pasta pública do problema (ex.: `Módulo de Dor - Tutoria / Problema 04`). Em até **15 min**, eles aparecem no Portal (`materiais.html`).

> **Dica (saída isolada sem disparar flashcards):** Se um dia quiser gerar PDFs de teste sem cair na pasta oficial `saida/` monitorada pelos flashcards, adicione `pasta_saida: local` (ou `disparar_flashcards: false`) no frontmatter YAML do roteiro (ou no `sessao.json`). Com `pasta_saida: local`, os PDFs serão salvos em `Problema 04/saida/` e o webhook de flashcards será pulado automaticamente.

---

### Ação 3 — Atualizar o Portal Web (`materiais`, `flashcards`, `questoes`, `agenda`)

| Parte do Portal | Automático ou Manual? | O que você precisa fazer |
| :--- | :--- | :--- |
| **Catálogo de Materiais (`materiais.html`)** | **100% Automático** | Só colocar/remover arquivos nas pastas públicas do Drive. O GAS `medhelp-catalogo-drive` sincroniza a cada **15 min** |
| **Flashcards no Portal (`flashcards.html`)** | **Manual (local)** | Rodar `python3 medhelp/scripts/python/publicar_flashcards_site.py ...` e fazer `git push` |
| **Simulados/Questões (`questoes.html`)** | **Manual (local)** | Gerar `.md` no AI Studio ([`Prompt-Questoes-AI-Studio.md`](file:///home/vvgfilhos/medhelp/docs/prompts/Prompt-Questoes-AI-Studio.md)), rodar `python3 medhelp/scripts/python/publicar_questoes_site.py ...` e fazer `git push` |
| **Agenda (`agenda.html`)** | **Manual (local)** | Editar [`portal/assets/data/agenda-data.js`](file:///home/vvgfilhos/medhelp/portal/assets/data/agenda-data.js) e fazer `git push` |

---

## 4. Mapa Completo das Pastas do Google Drive Envolvidas

### 4.1 Pastas Operacionais (Backoffice — por turma: `UNDB` e `CEUMA`)

```text
Logística - {TURMA}
├── Transcrições - {TURMA}/
│   ├── Entrada - {TURMA}/                ⬅️ [VOCÊ USA] Jogue aqui áudio solto OU subpasta (áudios + slides PDF)
│   ├── Audios_Arquivados - {TURMA}/      🤖 [AUTO] Destino dos áudios/subpastas após transcrição (ou Lixeira 30d)
│   ├── Transcricoes_Medicina - {TURMA}/  🤖 [AUTO] transcribe_worker salva .txt → automacao-transcricoes lê
│   ├── Arquivados (txt)/                 🤖 [AUTO] automacao-transcricoes move os .txt já resumidos
│   ├── Resumos_Prontos - {TURMA}/        🤖 [AUTO] Resumos .md prontos → Flashcards lê → PDF Premium lê
│   ├── PDFs_Premium - {TURMA}/           📤 [VOCÊ PEGA] PDFs finais "(resumo).pdf" prontos para entregar
│   └── Arquivados - {TURMA}/             🤖 [AUTO] pdf_worker move os .md já transformados em PDF
│
├── Tutoria - {TURMA}/                    📚 [BIBLIOTECA] Livros-texto em PDF + offsets.json
│   ├── Problema XX/                      ⬅️ [VOCÊ USA] Subpasta da sessão: roteiro (.md/.txt/Google Doc) + PDFs extras
│   │   ├── PREVIEW.md                    👀 [VOCÊ LÊ] Relatório de conferência gerado pelo modo=preview/gerar
│   │   ├── config.json / sessao.json     🤖 [AUTO] Cache e estado salvos automaticamente pelo worker
│   │   └── saida/                        ⚙️ [OPCIONAL] Só usado se você definir pasta_saida: local
│   └── saida/                            📤 [VOCÊ PEGA + AUTO] Destino padrão dos PDFs finais; dispara Flashcards via webhook imediato (+ fallback 6h)
│
└── Flashcards - {TURMA}/                 📤 [VOCÊ PEGA] Flashcards .md gerados automaticamente
    ├── (UNDB tem subpastas por categoria: TFC, LHM, Conferência/Modular, Lacuna Zero + geral)
    └── (CEUMA salva direto na pasta geral Flashcards - CEUMA)
```

> **Onde ficam os IDs dessas pastas?** Todos os IDs ficam centralizados no GitHub Secret privado `MEDHELP_FOLDERS_JSON` (usado pelos workers do GitHub Actions) e nos arquivos `TurmaRouter.js` dos projetos Apps Script (`automacao-transcricoes` e `medhelp-flashcards`). Se alguma pasta mudar um dia, basta rodar localmente `python3 medhelp/scripts/workers/common/setup_oauth_refresh_token.py` para remapear.

### 4.2 Pastas Públicas dos Alunos (Monitoradas pelo Catálogo do Site a cada 15 min)

Qualquer PDF que você jogar dentro destas pastas aparece automaticamente em `materiais.html` (arquivos/pastas começando com `_` ou `.` são ignorados automaticamente):

| Bloco no Portal | Pastas do Google Drive espelhadas |
| :--- | :--- |
| **Módulo de Dor - Tutoria** | `Problema 01`, `Problema 02`, `Problema 03` *(atualizar `medhelp-catalogo-drive/Config.js` quando abrir novos problemas/módulos)* |
| **Outros** | `Lacuna Zero`, `Conferências` |
| **Habilidades Médicas** | `Habilidades Cirúrgicas`, `Habilidades Clínicas`, `OSCE` |
| **TFC** | `TFC Clínico`, `TFC Cirúrgico` |

---

## 5. Resumo dos Gatilhos Automáticos (Relógios em Segundo Plano)

| Sistema | Rotina | Frequência | Papel |
| :--- | :--- | :--- | :--- |
| **Apps Script (`automacao-transcricoes`)** | `vigiarEntradaAudios` | A cada **10 min** | Detecta áudios/subpastas estabilizados há ≥ 5 min e aciona o GitHub Actions `transcribe_aulas` |
| **Apps Script (`automacao-transcricoes`)** | `processarNovasTranscricoes` | Webhook imediato + rede de segurança a cada **2h** | Transforma `.txt` em Resumo `.md` + YouTube e aciona webhook de Flashcards |
| **Apps Script (`medhelp-flashcards`)** | `processarFlashcardsDeResumos` | Webhook imediato + rede de segurança a cada **4h** | Gera Flashcards dos Resumos `.md` e aciona o GitHub Actions `gerar_pdf_premium` |
| **Apps Script (`medhelp-flashcards`)** | `processarFlashcardsDeTutoria` | Webhook imediato pós-`modo=gerar` + rede de segurança a cada **6h** | Lê `Tutoria - {TURMA}/saida` e gera o consolidado de Flashcards da Tutoria |
| **Apps Script (`medhelp-catalogo-drive`)** | Sincronizador do Catálogo | A cada **15 min** | Varre as pastas públicas do Drive e atualiza `materiais-data.json` no GitHub Pages |

---

## 6. Cola Rápida de Solução de Problemas

- **Joguei um áudio em `Entrada - UNDB` e nada aconteceu ainda:**
  - Espere ~15 min (5 min de estabilização + ciclo de 10 min do Vigia).
  - Se não quiser esperar, rode `Transcricao de Aulas` manualmente com `min_age_seconds: 0`.
  - Verifique se a subpasta realmente tem pelo menos 1 áudio (`> 0 bytes`) e se o nome não começa com `.` ou `_`.
- **O resumo `.md` foi gerado, mas o PDF Premium não apareceu:**
  - Confira o e-mail de relatório do `medhelp-flashcards`: se houve falha em algum card do lote, ele segura o `pdf_premium` de propósito para não arquivar o `.md` antes da hora. Assim que os flashcards passarem (ou rodando `PDF Premium` manualmente na aba Actions), o PDF é gerado.
- **Na Tutoria, o `preview` deu erro de página fora do limite ou texto errado:**
  - Abra `PREVIEW.md` na pasta da sessão no Drive, veja qual livro/página deu divergência, corrija o número no `offsets.json` (ou no `roteiro.md`) e rode `modo: preview` novamente.
- **Os notebooks do Colab ainda servem para algo?**
  - Os notebooks legados do Colab foram descontinuados e removidos no Item 46; toda a operação roda 100% via **GitHub Actions + Apps Script**.
