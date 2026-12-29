# Regras Específicas do Repositório — Medhelp

Complementa as regras globais de `~/.gemini/GEMINI.md` (Framework OCANES, Protocolo Zero, Ciclo V.L.A.E.G. e Self-Healing), definindo apenas as diretrizes exclusivas deste repositório para evitar duplicação de tokens no contexto.

## 1. Particularidades OCANES no Medhelp
- **Zero Personas:** Nos prompts de automação (`scripts/apps-script/automacao-transcricoes/`, `scripts/apps-script/medhelp-flashcards/` e `scripts/workers/`), **nunca** utilize simulação de papéis (ex.: *"Aja como um médico"*). Trate o LLM como compilador semântico determinístico.
- **Verdade Terrestre Estrita:** Slides, transcrições e PDFs fornecidos constituem o *ground truth* absoluto; proíba inferência criativa externa fora do escopo autorizado na Constituição (`gemini.md`).

## 2. Governança Spec-Driven (Protocolo Zero Local)
Antes de escrever ou alterar lógica operacional, mantenha alinhados os 4 documentos na raiz de `medhelp/`:
1. [`research.md`](file:///home/vvgfilhos/medhelp/research.md) — Especificação técnica (*o que* e *por que*) e plano arquitetural V.L.A.E.G. aprovados antes da implementação.
2. [`task.md`](file:///home/vvgfilhos/medhelp/task.md) — Decomposição em tarefas acionáveis e rastreamento de entregas.
3. [`system_log.md`](file:///home/vvgfilhos/medhelp/system_log.md) — Registro técnico de erros interceptados em laboratório, causa-raiz e reparos aplicados.
4. [`gemini.md`](file:///home/vvgfilhos/medhelp/gemini.md) — Constituição inegociável de regras de negócio, densidade de flashcards e UX do Medhelp.

## 3. Arquitetura e Estilo Específicos do Ecossistema
- **Credenciais (`Link`):** Valide `GEMINI_API_KEY`, `GITHUB_TOKEN` e tokens OAuth antes de codificar regras complexas; nunca exponha segredos em código versionado.
- **Separação de Camadas (`Arquitetura`):** Mantenha prompts OCANES e constantes de configuração isolados da lógica operacional entre Workers Cloud (`scripts/workers/`), utilitários Python (`scripts/python/`), Apps Script (`scripts/apps-script/`) e Portal Web (`portal/`).
- **Apresentação (`Estilo`):** Em e-mails HTML, PDFs, portal web e painéis do Obsidian, aplique diagramação editorial limpa, paleta institucional (`applying-brand-guidelines`) e links comerciais/acadêmicos verificados.

## 4. Política de Acesso a Arquivos (MCP vs Overgrive)
- **Regra de Ouro:** É terminantemente proibido utilizar a pasta local mapeada pelo Overgrive como padrão de busca no ambiente Medhelp.
- **Padrão de Busca:** Utilize **sempre** as ferramentas de MCP configuradas (como `gdrive` e `obsidian`) para interações e buscas.
- **Exceções Permitidas:** O uso da sincronização local (Overgrive) só está autorizado exclusivamente para os fluxos pessoais de **Flashcards** e **Fazedor de Questões** (agora em `~/pessoal`).
