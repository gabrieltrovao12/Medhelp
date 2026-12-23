// ============================================================
// UTILITÁRIOS DE NOMENCLATURA E REGEX
// ============================================================

const NamingUtils = {
  /**
   * Detecta a disciplina do arquivo usando fronteira de palavra (\b) para evitar
   * colisões de substring (ex: "ortopedia" não casa com "pedia"; "bronco*" não casa com "onco").
   *
   * @param {string} nomeArquivo
   * @returns {string}
   */
  detectarDisciplina: function(nomeArquivo) {
    const nomeLower = (nomeArquivo || '')
      .toLowerCase()
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '');

    for (const [keyword, disciplina] of Object.entries(CONFIG.DISCIPLINAS)) {
      const regex = new RegExp(`\\b${keyword}`);
      if (regex.test(nomeLower)) return disciplina;
    }
    return 'Medicina'; // Fallback
  },

  /**
   * Extrai o rótulo limpo do assunto para exibição direta nas pílulas "Assuntos"
   * do leitor nativo do portal (flashcards.html) e nos subtítulos H2 de Tutoria.
   *
   * @param {string} nomeOriginal
   * @returns {string}
   */
  extrairAssuntoLimpo: function(nomeOriginal) {
    const limpo = (nomeOriginal || '')
      .replace(/\.(md|pdf|txt)$/i, '')
      .replace(/^(UNDB|CEUMA)\s*-\s*/i, '')
      .replace(/^\d+\s*-\s*/, '')
      .replace(/\s*\(Resumo\)\s*/ig, ' ')
      .replace(/\s*\[Resumo\]\s*/ig, ' ')
      .replace(/\s*[-–—]\s*Flashcards\s*$/i, '')
      .replace(/_/g, ' ')
      .replace(/\s{2,}/g, ' ')
      .trim();

    return limpo || 'Geral';
  },

  /**
   * Gera nome padronizado de arquivo de flashcards, removendo prefixo de turma,
   * extensão original, numeração inicial e sufixos legados.
   *
   * @param {string} nomeOriginal
   * @returns {string}
   */
  gerarNomeFlashcardLimpo: function(nomeOriginal) {
    return `${this.extrairAssuntoLimpo(nomeOriginal)} - Flashcards.md`;
  },

  /**
   * Conta quantos objetivos estão representados no nome do PDF de tutoria
   * (separados por "/"), ignorando padrões de data como DD/MM ou DD/MM/AAAA.
   *
   * @param {string} nomeArquivo
   * @returns {number}
   */
  contarObjetivosNoNome: function(nomeArquivo) {
    const semDatas = (nomeArquivo || '').replace(/\b\d{1,2}\/\d{1,2}(?:\/\d{2,4})?\b/g, '');
    const barras = (semDatas.match(/\//g) || []).length;
    return barras + 1;
  },

  /**
   * Distribui proporcionalmente uma meta global de 55 flashcards entre os PDFs da tutoria.
   *
   * @param {string} nomeArquivo
   * @param {number} totalObjetivosGeral
   * @returns {number}
   */
  calcularLimiteFlashcardsTutoria: function(nomeArquivo, totalObjetivosGeral) {
    const nObjetivos = this.contarObjetivosNoNome(nomeArquivo);
    const divisor = totalObjetivosGeral > 0 ? totalObjetivosGeral : nObjetivos;
    return Math.max(5, Math.round((nObjetivos / divisor) * 55));
  },

  /**
   * Detecta a categoria do material com fronteira de palavra (\b) para evitar
   * falsos positivos como "Infarto Lacunar" -> "Lacuna Zero".
   * Alinhado às pastas do Drive e aos grupos do leitor nativo do portal.
   *
   * @param {string} nomeArquivo
   * @returns {string}
   */
  detectarCategoria: function(nomeArquivo) {
    const nomeLower = (nomeArquivo || '')
      .toLowerCase()
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .trim();

    if (/\btfc\b/.test(nomeLower))                                     return 'TFC';
    if (/\b(lhm|osce|habilidades?)\b/.test(nomeLower))                 return 'LHM';
    if (/\blacuna(\s+zero)?\b/.test(nomeLower))                        return 'Lacuna Zero';
    if (/\b(modular|conferencia|tutoria|tbl|problema)\b/.test(nomeLower)) return 'Conferência';
    return 'Geral';
  },

  /**
   * Mapeia a categoria interna do Drive para o grupo correspondente no leitor
   * web do portal (flashcards.html?grupo=...).
   *
   * @param {string} categoria
   * @returns {'TFC'|'LHM'|'Lacuna Zero'|'Modular'}
   */
  mapearGrupoPortal: function(categoria) {
    const cat = (categoria || '').trim();
    if (cat === 'TFC') return 'TFC';
    if (cat === 'LHM') return 'LHM';
    if (cat === 'Lacuna Zero' || cat === 'Lacuna') return 'Lacuna Zero';
    return 'Modular';
  }
};
