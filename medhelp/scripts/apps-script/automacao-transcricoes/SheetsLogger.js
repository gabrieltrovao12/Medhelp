// ============================================================
// LOGGER DE PRODUÇÃO — GOOGLE SHEETS
// ============================================================
// Para ativar: configure a propriedade de script 'SHEETS_LOG_ID'
// (PropertiesService.getScriptProperties) com o ID da planilha.
// Colunas (9): Data | Hora | Semana | Script | Arquivo | Disciplina | Status | Duração (s) | Modelo
// ============================================================

const SheetsLogger = {
  _sheetCache: null,

  /**
   * Obtém (e mantém em cache durante a execução) a aba 'Log' da planilha de controle.
   * @returns {GoogleAppsScript.Spreadsheet.Sheet|null}
   */
  _obterAbaLog: function() {
    if (this._sheetCache) return this._sheetCache;

    const sheetId = PropertiesService.getScriptProperties().getProperty('SHEETS_LOG_ID');
    if (!sheetId) return null;

    const ss = SpreadsheetApp.openById(sheetId);
    const sheet = ss.getSheetByName('Log') || ss.insertSheet('Log');

    if (sheet.getLastRow() === 0) {
      sheet.appendRow(['Data', 'Hora', 'Semana', 'Script', 'Arquivo', 'Disciplina', 'Status', 'Duração (s)', 'Modelo']);
      sheet.getRange(1, 1, 1, 9).setFontWeight('bold').setBackground('#4A90D9').setFontColor('#FFFFFF');
      sheet.setFrozenRows(1);
    }

    this._sheetCache = sheet;
    return sheet;
  },

  /**
   * Registra uma linha de produção na planilha de controle.
   * Falha silenciosamente — nunca interrompe o pipeline principal.
   *
   * @param {Object} dados
   * @param {string} dados.script     - ex: "ResumosTranscricao"
   * @param {string} dados.arquivo    - nome do arquivo processado
   * @param {string} dados.disciplina - disciplina ou tipo detectado
   * @param {string} dados.status     - ex: "SUCESSO [UNDB]", "ERRO_API [UNDB]"
   * @param {number} dados.duracao    - tempo de processamento do arquivo em segundos
   * @param {string} [dados.modelo]   - modelo Gemini efetivamente utilizado (incluindo fallback)
   */
  registrar: function(dados) {
    try {
      const sheet = this._obterAbaLog();
      if (!sheet) return; // Sem planilha configurada — ignora silenciosamente

      const agora = new Date();
      const tz    = Session.getScriptTimeZone();
      const data  = Utilities.formatDate(agora, tz, 'dd/MM/yyyy');
      const hora  = Utilities.formatDate(agora, tz, 'HH:mm:ss');
      const semanaStr = calcularSemanaISO(agora);

      sheet.appendRow([
        data,
        hora,
        semanaStr,
        dados.script     || '—',
        dados.arquivo    || '—',
        dados.disciplina || '—',
        dados.status     || '—',
        dados.duracao    || 0,
        dados.modelo     || CONFIG.MODELO_GEMINI || '—'
      ]);

    } catch (e) {
      this._sheetCache = null; // Invalida cache em caso de falha transitória
      console.warn(`[SHEETS] Falha ao registrar log: ${e.message}`);
    }
  }
};

/**
 * Calcula a semana ISO 8601 de uma data (ex: "2026-W39").
 * @param {Date} data
 * @returns {string}
 */
function calcularSemanaISO(data) {
  const d = new Date(Date.UTC(data.getFullYear(), data.getMonth(), data.getDate()));
  const dayNum = d.getUTCDay() || 7;
  d.setUTCDate(d.getUTCDate() + 4 - dayNum);
  const yearStart = new Date(Date.UTC(d.getUTCFullYear(), 0, 1));
  const weekNo = Math.ceil((((d - yearStart) / 86400000) + 1) / 7);
  return `${d.getUTCFullYear()}-W${weekNo.toString().padStart(2, '0')}`;
}
