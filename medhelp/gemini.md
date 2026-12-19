# Constituição e Regras de Negócio (Medhelp)

Este documento é a **Constituição** do ecossistema Medhelp. Ele contém os princípios inegociáveis de governança, padrões de qualidade, experiência do usuário (UX) e as regras rígidas de negócio. O agente deve referenciar e seguir estes preceitos antes de qualquer implementação.

## Princípios Constitucionais
1. **Verdade Terrestre Inflexível**: A IA não deve inventar dados ou condutas médicas. Qualquer lacuna deve ser preenchida com um retorno determinístico de `"DADO_AUSENTE"` ou `"INFORMAÇÃO_INEXISTENTE"`.
2. **Defensividade Sistêmica (Self-Healing)**: O código deve ser construído prevendo falhas. É obrigatório o uso de `try/catch` e estratégias de *Exponential Backoff* (ou fallback dinâmico de modelo) para cotas de API.
3. **Experiência do Usuário (UX)**: A saída final visual (emails, cards, PDFs premium, painéis) deve apresentar fluidez de navegação, espaçamentos consistentes e formatação editorial premium.

---

## Fábrica de Flashcards por Subagentes

### 1. Parâmetros e Densidade
- **Target Quantitativo**: 55 a 60 flashcards por problema, cobrindo exaustivamente todos os objetivos de aprendizagem.
- **Distribuição de Importância**: Ajustar a densidade de flashcards por objetivo conforme a relevância clínica e incidência em prova de cada subtema.

### 2. Mapeamento de Arquivos Locais (Obsidian)
- **Vault Obsidian Base**: `/home/vvgfilhos/Gdrive/Obsidian/Faculdade de Medicina1`
- **Subpasta de Saída**: `📈Negócio/Flashcards`
- **Convenção de Nomenclatura**: `Problema XX - <Tema Principal> - Flashcards.md` (os lotes específicos de cada módulo são rastreados em [`task.md`](file:///home/vvgfilhos/medhelp/task.md)).

### 3. Diretrizes de Coesão e Alinhamento
- As respostas dos flashcards devem conter **Verdade Terrestre Estendida** (referências consagradas incorporadas com detalhes de dosagens, mecanismos fisiopatológicos e condutas completas).
- Manter conformidade absoluta com o plugin **Obsidian Spaced Repetition** (linha `?` como delimitador, pergunta na linha superior, resposta em tópicos nas linhas seguintes, sem linhas em branco no corpo de um mesmo card e um pulo de linha simples entre cards).

### 4. Estrutura de Diretórios e Versionamento
- **Projetos Pessoais**: Todos os scripts, estudos e projetos pessoais (análises em R/DATASUS, faculdade, infraestrutura local) estão unificados e versionados dentro de `~/medhelp/pessoal`. Esta decisão arquitetural evita conflitos de sincronização do Overgrive, centralizando backup e versionamento diretamente no GitHub do Medhelp.
