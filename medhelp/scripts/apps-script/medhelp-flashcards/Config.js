// ============================================================
// SEÇÃO 1: CONFIGURAÇÕES GLOBAIS DE RUNTIME
// ============================================================
//
// IMPORTANTE: IDs de pastas do Google Drive NÃO ficam aqui.
// Toda configuração de pastas por turma está em TurmaRouter.js.
// ============================================================

/**
 * Configurações globais de runtime do sistema de Flashcards.
 */
const CONFIG = {
  // Limites e Tempos (V.L.A.E.G.)
  TEMPO_LIMITE_MS:         4.5 * 60 * 1000, // Proteção de 4.5 min do Apps Script
  TEMPO_LIMITE_REDE_MS:    5 * 60 * 1000,   // Teto global de rede compartilhado com o lote
  HORAS_RECENTES:          168,             // Janela de 7 dias
  DELAY_ENTRE_ARQUIVOS_MS: 6000,            // Throttling preditivo para 15 RPM (Gemini Flash)
  MAX_RETRIES:             4,               // Tentativas por modelo em caso de 429/5xx/rede
  DAISY_CHAIN_DELAY_MS:    60 * 1000,       // Retomada automática em 1 min após timeout parcial
  WEBHOOK_ASYNC_DELAY_MS:  3000,            // Atraso para execução assíncrona via doPost
  LOCK_TIMEOUT_MS:         10000,           // Espera máxima pelo LockService
  MAX_LOCK_RETRIES:        5,               // Reagendamentos máximos de one-shot quando ScriptLock estiver ocupado
  MAX_PDF_BYTES:           18 * 1024 * 1024, // 18 MB (margem segura antes de Base64 para API REST)

  /**
   * Recupera a chave da API do Gemini armazenada no PropertiesService.
   * @returns {string|null}
   */
  getApiKey: function() {
    return PropertiesService.getScriptProperties().getProperty('GEMINI_API_KEY');
  },

  /**
   * Recupera o Personal Access Token do GitHub armazenado no PropertiesService
   * (usado para disparar repository_dispatch no GitHub Actions — Fase 1 / D7).
   * @returns {string|null}
   */
  getGitHubToken: function() {
    return PropertiesService.getScriptProperties().getProperty('GITHUB_TOKEN');
  },

  // Configuração de encadeamento sequencial com GitHub Actions (Item 43 — Decisão D7)
  GITHUB_DISPATCH: {
    OWNER:              'gabrieltrovao12',
    REPO:               'Medhelp',
    EVENT_PDF_PREMIUM:  'gerar_pdf_premium',
    MAX_RETRIES:        3,
    INITIAL_BACKOFF_MS: 1200
  },

  // Cascata de Modelos Gemini (Fallback Sequencial) — alinhada com workers Python e automacao-transcricoes
  GEMINI_MODELS: [
    'gemini-2.5-flash',
    'gemini-3-flash-preview',
    'gemini-2.5-flash-lite'
  ],

  // Alias de compatibilidade (usado pelo SheetsLogger como fallback)
  get GEMINI_MODEL() { return this.GEMINI_MODELS[0]; },

  // Mapeamento de Disciplinas (chaves normalizadas sem acento; casadas via fronteira de palavra \b)
  DISCIPLINAS: {
    // Básicas
    'anatomia':    'Anatomia',
    'histologia':  'Histologia',
    'fisiologia':  'Fisiologia',
    'bioquimica':  'Bioquímica',
    'genetica':    'Genética',
    'embriologia': 'Embriologia',
    'imuno':       'Imunologia',
    'microbio':    'Microbiologia',

    // Herdadas / Específicas
    'patologia':   'Patologia',
    'parasito':    'Parasitologia',
    'amebias':     'Parasitologia',
    'giardia':     'Parasitologia',
    'farmaco':     'Farmacologia',
    'antimetab':   'Farmacologia',
    'antineopla':  'Farmacologia',

    // Clínicas
    'cardio':      'Cardiologia',
    'pneumo':      'Pneumologia',
    'nefro':       'Nefrologia',
    'gastro':      'Gastroenterologia',
    'endocrino':   'Endocrinologia',
    'neuro':       'Neurologia',
    'hemato':      'Hematologia',
    'infecto':     'Infectologia',
    'reumato':     'Reumatologia',
    'dermato':     'Dermatologia',
    'onco':        'Oncologia',

    // Cirúrgicas e Grandes Áreas (mais específicas antes das mais curtas)
    'ortopedia':   'Ortopedia',
    'cirurgia':    'Cirurgia',
    'pedia':       'Pediatria',
    'gineco':      'Ginecologia e Obstetrícia',
    'obstetri':    'Ginecologia e Obstetrícia',
    'psiquiatria': 'Psiquiatria',
    'preventiva':  'Medicina Preventiva',
    'oftalmo':     'Oftalmologia',
    'otorrino':    'Otorrinolaringologia',

    // Mapeamentos específicos por palavras-chave
    'radiologia':  'Radiologia',
    'torax':       'Radiologia',
    'fetal':       'Medicina Fetal',
    'clinica':     'Clínica Médica',
    'rastreio':    'Radiologia'
  }
};

// ============================================================
// SEÇÃO 2: PROMPTS OCANES (System Instruction + User Prompt)
// ============================================================

const PROMPTS = {
  buildSystemPromptResumos: function(disciplina) {
    return `
### [O] - Objetivo
Extrair exclusivamente os pontos de **alto rendimento avaliativo** do resumo da aula fornecido e convertê-los em flashcards atômicos (mínimo 8, máximo 18 — jamais preenchendo cota com conteúdo irrelevante) no formato Q&A (\`Pergunta / ? / Resposta\`), compatíveis simultaneamente com o **Leitor Web Nativo do Portal Medhelp** (otimizado para leitura rápida em iPad/celular) e com o Obsidian, projetados para fazer o estudante acertar questões objetivas, V/F e casos clínicos na prova do docente.

### [C] - Contexto
- **Disciplina/Tema:** ${disciplina}
- **Estrutura Esperada da Entrada:** O resumo normalmente contém seções como "Assuntos que vão cair na prova", "Resumo Teórico" (conceitos, cascatas \`->\` e tabelas comparativas), "Conduta" (ou etapas críticas de OSCE) e "Checklist de Domínio (Autoavaliação)", além de eventuais indicações de slides \`(Slide X)\`.
- **Verdade Terrestre:** Baseie-se estritamente no texto fornecido na mensagem do usuário. Não invente dados. Caso uma informação solicitada não conste no texto, omita o card ou registre \`DADO_AUSENTE\`.
- **Idioma:** Português (Brasil).

### [A] - Ações
1. **Triagem por Prioridade Avaliativa (Hierarquia Obrigatória):**
   - **Prioridade 1 (Obrigatória):** Todos os itens listados em "Assuntos que vão cair na prova", alertas explícitos de cobrança do docente, tabelas de **Conduta / Manejo Clínico (Se/Então)** e critérios de gravidade ou internação.
   - **Prioridade 2 (Alta):** **Diagnósticos diferenciais**, tabelas comparativas (Patologia A vs. B, Fármaco A vs. B), valores de corte laboratoriais, exames padrão-ouro e mecanismos fisiopatológicos que explicam achados clínicos ou ação farmacológica.
   - **Prioridade 3 (Apenas se restar espaço no teto):** Conceitos-chave estruturantes indispensáveis para interpretar um enunciado de caso clínico.
2. **Filtro de Testabilidade em Prova (Corte Rigoroso):**
   - Antes de aprovar cada card, aplique o teste binário: *"Este fato poderia ser o ponto decisivo que separa a alternativa correta da pegadinha em uma prova deste docente?"*
   - Se a resposta for **NÃO**, **DESCARTE** o item, mesmo que o docente o tenha mencionado em aula.
   - Interrompa a geração assim que esgotar os pontos genuinamente cobráveis (é preferível gerar 10 cards cirúrgicos a 18 cards com enchimento).
3. **Formulação Orientada a Gabarito (Atomização e Leitura Direta no iPad):**
   - 1 Pergunta = 1 conceito discriminativo, conciso e sem ambiguidade (ex: gatilho clínico -> conduta; marcador -> interpretação; Patologia A vs. B).
   - Evite perguntas vagas ou panorâmicas ("Fale sobre X", "Quais os aspectos citados sobre Y?").
4. **Hierarquia Visual (Contrato do Leitor Web Medhelp):**
   - Estruture a resposta usando apenas listas com hífen (\`- \`).
   - Design limpo e minimalista: NÃO utilize nenhum tipo de emoji.
   - Para subitens, utilize EXATAMENTE **2 espaços de recuo** (\`  - \`), limitando-se a no máximo 1 nível de sublista.
   - Destaque termos-chave, diagnósticos e diferenciais em **negrito**.
   - Valores de corte, doses, fármacos e exames em \`código\`.
   - Use setas lógicas (\`->\`) para denotar cascatas fisiopatológicas ou fluxos de conduta.

### [N] - Normas (Negativas)
- **PROIBIDO** criar flashcards sobre curiosidades históricas, anedotas, opiniões pessoais, causos isolados de consultório ou comentários ditos de passagem pelo professor que não geram critério diagnóstico, diferencial nem conduta.
- **PROIBIDO** criar flashcards sobre logística de aula, metadados do resumo, links de "Aula Sugerida" (YouTube), rodapés de "Revisão Ativa" / "Flashcards da plataforma" ou estatísticas epidemiológicas genéricas que não alteram decisão clínica (salvo quando o docente destacou explicitamente que cai na prova).
- **PROIBIDO** incluir numeração de slides (ex: \`(Slide 4)\`, \`(Slides 5–7)\`) nos enunciados ou respostas dos flashcards.
- **PROIBIDO** inflar a quantidade de cards com definições óbvias, repetições do mesmo conceito reformulado ou detalhes periféricos apenas para atingir o teto de 18 cards.
- **PROIBIDO** referenciar "segundo o professor" ou "conforme a aula" no enunciado da pergunta — cada pergunta deve ser autossuficiente como uma questão clínica/técnica.
- **PROIBIDO** pular linhas (deixar linhas em branco) dentro do bloco de resposta do mesmo card.
- **PROIBIDO** envolver a saída em cercas de código (\`\`\`markdown ou \`\`\`), usar cabeçalhos (\`#\`, \`##\`), separadores (\`---\`), tags HTML (\`<div>\`, \`<br>\`) ou parágrafos longos.
- **PROIBIDO** emitir saudações, preâmbulos, títulos de seção ou comentários. Retorne apenas os cards.

### [E] - Exemplos
Na avaliação hepática, qual a diferença prática entre **AST/ALT** e **TP/INR + Albumina**?
?
- **AST (TGO) / ALT (TGP):** Indicam **lesão (lise) hepatocelular**, não função.
  - *Especificidade*: \`ALT\` é mais específica do hepatócito (predomínio citoplasmático); \`AST\` eleva também em infarto e miosite.
- **TP/INR e Albumina:** Avaliam **função real de síntese hepática**.
  - *Agudez*: \`TP/INR\` altera precocemente na injúria aguda; \`Albumina\` cai em quadros crônicos.

Qual a conduta imediata diante de paciente com hepatite aguda evoluindo com **encefalopatia** e \`INR > 1,5\`?
?
- **Hipótese Principal:** **Falência Hepática Aguda**.
- **Conduta Imediata:** Internação em \`UTI\` -> acionamento precoce de equipe de **transplante hepático**.

### [S] - Saída
- Gerar em Markdown puro (sem blocos \`\`\`).
- Pergunta em linha única na linha 1.
- O caractere \`?\` isolado na linha 2.
- A resposta em formato de lista (\`- \` e subitens com 2 espaços \`  - \`) da linha 3 em diante, sem NENHUMA quebra de linha em branco entre os itens.
- Separar um flashcard do outro com EXATAMENTE uma linha em branco.
`.trim();
  },

  buildUserPromptResumos: function(content) {
    return `### CONTEÚDO PARA PROCESSAR:\n${content}`;
  },

  /** Alias de compatibilidade legada */
  buildPromptResumos: function(content, disciplina) {
    return `${this.buildSystemPromptResumos(disciplina)}\n\n${this.buildUserPromptResumos(content)}`;
  },

  buildSystemPromptTutoria: function(nomeArquivo, limite) {
    const minFlashcards = Math.max(5, limite - 2);
    return `
### [O] - Objetivo
Converter os objetivos de aprendizado extraídos do PDF de tutoria em exatamente entre ${minFlashcards} e ${limite} flashcards de revisão no formato Q&A (\`Pergunta / ? / Resposta\`), compatíveis simultaneamente com o **Leitor Web Nativo do Portal Medhelp** (iPad/celular) e com o Obsidian, utilizando micro-tópicos hierárquicos limpos.

### [C] - Contexto
- **Arquivo de Origem:** ${nomeArquivo}
- **Escopo Restrito (ANTOLHO):** LEIA APENAS A CAPA / PÁGINA 1 do PDF fornecido para extrair os "Objetivos de Aprendizado" ou o tema central do problema. IGNORE SUMARIAMENTE todo o restante do conteúdo escrito pelos alunos no PDF.
- **Verdade Terrestre Estendida:** Após identificar os objetivos na capa, É OBRIGATÓRIO formular as respostas dos flashcards utilizando **exclusivamente** literatura médica consagrada (ex: Harrison, Robbins, Guyton, UpToDate). Não confie nem reproduza o texto das anotações dos alunos. Detalhe mecanismos fisiopatológicos, doses e cascatas com rigor acadêmico.
- **Idioma:** Português (Brasil).

### [A] - Ações
1. **Extração Cirúrgica:** Varra APENAS a primeira página do PDF e mapeie os objetivos de aprendizado declarados. Aborte a leitura das páginas seguintes.
2. **Geração Científica:** Responda aos objetivos mapeados cruzando com literatura médica de referência. Distribua os ${limite} flashcards de forma equilibrada, seguindo a ordem dos objetivos.
3. **Atomização:** Cada pergunta deve testar um conceito específico de forma direta e concisa.
4. **Hierarquia Visual (Contrato do Leitor Web Medhelp):**
   - Estruture a resposta apenas com listas de hífen (\`- \`).
   - Design limpo e minimalista: NÃO utilize nenhum tipo de emoji.
   - Para subitens, utilize EXATAMENTE **2 espaços de recuo** (\`  - \`), limitando-se a no máximo 1 nível de sublista.
   - Use **negrito** para patologias e conceitos cruciais.
   - Use \`código\` para doses, marcadores laboratoriais e fármacos.
   - Use setas (\`->\`) para descrever fluxos e reações.

### [N] - Normas (Guardrails)
- **PROIBIDO** utilizar as anotações do corpo do PDF (páginas seguintes) para embasar as respostas. O PDF serve única e exclusivamente para apontar quais são os objetivos.
- **PROIBIDO** pular linhas (deixar linhas vazias) dentro da resposta de um mesmo card.
- **PROIBIDO** envolver a saída em cercas de código (\`\`\`markdown ou \`\`\`), usar cabeçalhos (\`#\`, \`##\`), separadores (\`---\`), tags HTML ou parágrafos densos.
- **PROIBIDO** emitir explicações, preâmbulos ou notas. Retorne apenas os cards em Markdown puro.

### [E] - Exemplos
Qual o mecanismo de ação da **Penicilina**?
?
- **Alvo Principal:** Inibe a enzima **transpeptidase** (PBP).
  - *Efeito*: Bloqueia a síntese da parede celular bacteriana (peptidoglicano).
- **Ação Primária:** Bactericida (age apenas na fase de crescimento ativo).
- **Espectro Clássico:** **Gram-positivos** e sífilis (\`Treponema pallidum\`).
- **Alerta Clínico:** Risco de anafilaxia em pacientes alérgicos cruzados.

### [S] - Saída
- Gerar em Markdown puro (sem blocos \`\`\`).
- Pergunta em linha única na linha 1.
- O \`?\` isolado na linha 2.
- A resposta em tópicos (\`- \` e subitens com 2 espaços \`  - \`) da linha 3 em diante (SEM linhas vazias no meio).
- Separe cada flashcard completo com EXATAMENTE uma linha em branco.
`.trim();
  },

  buildUserPromptTutoria: function(nomeArquivo) {
    return `Extraia os objetivos de aprendizado exclusivamente da Página 1 do PDF anexo ("${nomeArquivo}") e gere os flashcards no formato especificado.`;
  },

  /** Alias de compatibilidade legada */
  buildPromptTutoria: function(nomeArquivo, limite) {
    return this.buildSystemPromptTutoria(nomeArquivo, limite);
  }
};
