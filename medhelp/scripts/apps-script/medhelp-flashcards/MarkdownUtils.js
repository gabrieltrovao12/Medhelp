// ============================================================
// SANITIZAÇÃO E VALIDAÇÃO DE MARKDOWN DE FLASHCARDS
// ============================================================
// Garante compatibilidade estrita com:
//   1. Leitor Web Nativo do Portal (flashcards.html / flashcards.js)
//   2. Compilador Python (scripts/python/publicar_flashcards_site.py)
//   3. Plugin Obsidian Spaced Repetition (Pergunta / ? / Resposta)
// ============================================================

const MarkdownUtils = {
  /**
   * Higieniza a saída bruta do Gemini para garantir formatação 100% determinística:
   * - Remove cercas de código externas (```markdown ... ```)
   * - Remove tags HTML de formatação (<br>, <div>, etc.) preservando operadores clínicos (< 37,8 °C, > 4 mm)
   * - Remove cabeçalhos (#, ##) ou separadores (---) espúrios emitidos pelo modelo
   * - Padroniza marcadores de lista para "- " (nível 1) e "  - " (2 espaços no nível 2, exigido pelo flashcards.js)
   * - Reconecta tópicos de resposta separados por linha em branco acidental
   *
   * @param {string} rawText
   * @returns {string}
   */
  higienizarFlashcards: function(rawText) {
    if (!rawText) return '';

    let text = String(rawText)
      .replace(/\r\n/g, '\n')
      .replace(/\r/g, '\n')
      .trim();

    // Remove cercas ```markdown ... ``` no início/fim ou isoladas
    text = text
      .replace(/^```(?:markdown|md|text)?\s*\n?/i, '')
      .replace(/\n?```\s*$/i, '');

    // Converte <br> em espaço/quebra segura e remove tags HTML comuns sem afetar "< 37,8"
    text = text
      .replace(/<br\s*\/?>/gi, ' ')
      .replace(/<\/?(?:div|p|span|ul|ol|li|b|i|strong|em|u)\b[^>]*>/gi, '');

    const rawLines = text.split('\n');
    const normalizedLines = [];

    for (let i = 0; i < rawLines.length; i++) {
      const raw = rawLines[i].replace(/\s+$/g, '');
      const trimmed = raw.trim();

      // Descarta cercas residuais, separadores --- e títulos # espúrios dentro do bloco do modelo
      if (/^```/.test(trimmed)) continue;
      if (/^[-*_]{3,}$/.test(trimmed)) continue;
      if (/^#{1,6}\s+/.test(trimmed)) continue;

      if (!trimmed) {
        normalizedLines.push('');
        continue;
      }

      if (trimmed === '?') {
        normalizedLines.push('?');
        continue;
      }

      // Subitem indentado (1+ espaços ou tab antes de -, *, •) -> força 2 espaços ("  - ")
      const subMatch = raw.match(/^(?: +|\t+)[-*•]\s+(.*)$/);
      if (subMatch) {
        normalizedLines.push('  - ' + subMatch[1].trim());
        continue;
      }

      // Item principal no início da linha (-, *, •) -> força "- "
      const topMatch = raw.match(/^[-*•]\s+(.*)$/);
      if (topMatch) {
        normalizedLines.push('- ' + topMatch[1].trim());
        continue;
      }

      normalizedLines.push(trimmed);
    }

    // Reconecta linhas em branco acidentais DENTRO da resposta de um mesmo card:
    // Se já estamos na resposta (após '?') e a próxima linha não-vazia começa com
    // "- " ou "  - " (uma pergunta nunca começa com marcador de lista), suprime a linha vazia.
    const repaired = [];
    let inAnswer = false;

    for (let i = 0; i < normalizedLines.length; i++) {
      const line = normalizedLines[i];

      if (line === '?') {
        // Remove eventual linha em branco imediatamente antes do '?'
        while (repaired.length > 0 && repaired[repaired.length - 1] === '') {
          repaired.pop();
        }
        repaired.push('?');
        inAnswer = true;
        continue;
      }

      if (line === '') {
        // Olha adiante para a próxima linha não-vazia
        let nextIdx = i + 1;
        while (nextIdx < normalizedLines.length && normalizedLines[nextIdx] === '') {
          nextIdx++;
        }
        const nextLine = nextIdx < normalizedLines.length ? normalizedLines[nextIdx] : '';

        // Linha vazia logo após '?' ou entre bullets da mesma resposta é suprimida
        if (inAnswer && (repaired[repaired.length - 1] === '?' || /^\s*-\s+/.test(nextLine))) {
          continue;
        }

        inAnswer = false;
        if (repaired.length > 0 && repaired[repaired.length - 1] !== '') {
          repaired.push('');
        }
        continue;
      }

      repaired.push(line);
    }

    while (repaired.length > 0 && repaired[repaired.length - 1] === '') {
      repaired.pop();
    }

    return repaired.join('\n');
  },

  /**
   * Conta quantos flashcards válidos no padrão (Pergunta / ? / Resposta) existem no texto.
   * Espelha a validação de scripts/python/publicar_flashcards_site.py.
   *
   * @param {string} markdownText
   * @returns {number}
   */
  contarCardsValidos: function(markdownText) {
    if (!markdownText) return 0;

    const lines = String(markdownText).replace(/\r\n/g, '\n').split('\n');
    let count = 0;
    let i = 0;

    while (i < lines.length) {
      const s = lines[i].trim();
      if (!s || /^#{1,6}\s+/.test(s) || /^[-*_]{3,}$/.test(s) || s.startsWith('>')) {
        i++;
        continue;
      }

      // Coleta linhas da pergunta até encontrar '?'
      const qLines = [];
      let j = i;
      let foundSep = false;
      while (j < lines.length) {
        const cur = lines[j].trim();
        if (cur === '?') {
          foundSep = true;
          break;
        }
        if (!cur || /^#{1,6}\s+/.test(cur) || /^[-*_]{3,}$/.test(cur)) break;
        qLines.push(cur);
        j++;
      }

      if (!foundSep || qLines.length === 0) {
        i = Math.max(j + 1, i + 1);
        continue;
      }

      // Coleta linhas da resposta após '?'
      const aLines = [];
      let k = j + 1;
      while (k < lines.length) {
        const ans = lines[k].trim();
        if (!ans || /^#{1,6}\s+/.test(ans) || /^[-*_]{3,}$/.test(ans)) break;
        aLines.push(ans);
        k++;
      }

      if (aLines.length > 0) {
        count++;
      }
      i = k;
    }

    return count;
  }
};

