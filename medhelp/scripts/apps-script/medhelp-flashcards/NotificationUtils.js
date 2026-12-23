// ============================================================
// UTILITÁRIO DE NOTIFICAÇÕES (E-MAIL HTML — V.L.A.E.G.)
// ============================================================

const NotificationUtils = {
  /**
   * Envia relatório HTML editorial de execução (sucessos e/ou falhas),
   * alinhado à identidade Verde Musgo do Portal Medhelp.
   *
   * @param {Object} params
   * @param {string} params.moduleName       - Ex: 'Resumos' ou 'Tutoria'
   * @param {number} params.successCount     - Quantidade de arquivos/lotes processados
   * @param {number} [params.totalCards=0]   - Total de flashcards válidos gerados
   * @param {number} [params.failureCount=0] - Quantidade de falhas
   * @param {number} [params.quarantineCount=0]
   * @param {number} params.duration         - Duração total do ciclo em segundos
   * @param {string} params.outputFolder     - Descrição da pasta de saída no Drive
   * @param {string[]} [params.turmas=[]]    - Turmas processadas
   */
  sendExecutionReport: function(params) {
    const successCount = params.successCount || 0;
    const totalCards = params.totalCards || 0;
    const failureCount = params.failureCount || 0;
    const quarantineCount = params.quarantineCount || 0;

    if (successCount <= 0 && failureCount <= 0) return;

    try {
      const moduleName = params.moduleName || 'Flashcards';
      const duration = params.duration || 0;
      const outputFolder = params.outputFolder || 'Flashcards_Prontos';
      const turmasStr = (params.turmas && params.turmas.length > 0) ? params.turmas.join(', ') : '—';
      const dataStr = Utilities.formatDate(new Date(), Session.getScriptTimeZone(), 'dd/MM/yyyy HH:mm');
      const cardsLabel = totalCards > 0 ? ` (${totalCards} cards)` : '';

      const assunto = failureCount > 0
        ? `[Medhelp] Flashcards (${moduleName}): ${successCount} OK${cardsLabel}, ${failureCount} falha(s)`
        : `[Medhelp] ${successCount} lote(s) de flashcards prontos (${moduleName})${cardsLabel}`;

      const corpoTexto = [
        `Relatório do ciclo de Flashcards (${moduleName}) — ${dataStr}`,
        `Turmas: ${turmasStr}`,
        `Arquivos/Lotes gerados: ${successCount}`,
        `Total de flashcards válidos: ${totalCards}`,
        `Falhas: ${failureCount}`,
        `Quarentena: ${quarantineCount}`,
        `Tempo total: ${duration}s`,
        `Destino: Drive → ${outputFolder}/ (prontos para curadoria no Portal Medhelp)`
      ].join('\n');

      const corTopo = failureCount > 0 ? '#9A5B25' : '#556B2F';
      const htmlBody = `
        <div style="font-family:Inter,Arial,sans-serif;max-width:560px;margin:0 auto;border:1px solid #E3E7DF;border-radius:10px;overflow:hidden;color:#1F2D3A;background:#FFFFFF;">
          <div style="background:${corTopo};color:#FFFFFF;padding:18px 24px;">
            <div style="font-size:11px;letter-spacing:0.8px;text-transform:uppercase;opacity:0.88;">Medhelp • Pipeline de Flashcards (${moduleName})</div>
            <h2 style="margin:6px 0 0;font-size:18px;font-weight:700;">Relatório de Execução</h2>
          </div>
          <div style="padding:20px 24px;">
            <p style="margin:0 0 14px;font-size:13px;color:#5F6E7B;">Concluído em <strong>${dataStr}</strong> (${duration}s) • Turmas: <strong>${turmasStr}</strong></p>
            <table style="width:100%;border-collapse:collapse;font-size:14px;">
              <tr style="border-bottom:1px solid #E3E7DF;">
                <td style="padding:10px 8px;">Arquivos / consolidados salvos</td>
                <td style="padding:10px 8px;text-align:right;font-weight:700;color:#556B2F;">${successCount}</td>
              </tr>
              ${totalCards > 0 ? `
              <tr style="border-bottom:1px solid #E3E7DF;background:#F8F9F6;">
                <td style="padding:10px 8px;">Flashcards válidos prontos para o Portal</td>
                <td style="padding:10px 8px;text-align:right;font-weight:700;color:#556B2F;">${totalCards}</td>
              </tr>` : ''}
              <tr style="border-bottom:1px solid #E3E7DF;">
                <td style="padding:10px 8px;">Falhas</td>
                <td style="padding:10px 8px;text-align:right;font-weight:700;color:${failureCount > 0 ? '#B91C1C' : '#5F6E7B'};">${failureCount}</td>
              </tr>
              <tr>
                <td style="padding:10px 8px;">Quarentena</td>
                <td style="padding:10px 8px;text-align:right;font-weight:700;color:#5F6E7B;">${quarantineCount}</td>
              </tr>
            </table>
            <p style="margin:14px 0 0;font-size:12px;color:#5F6E7B;">Destino no Drive: <strong>${outputFolder}/</strong> (formatados para o leitor nativo <code>flashcards.html</code>)</p>
            ${failureCount > 0 ? '<div style="margin-top:14px;padding:12px 14px;background:#FCF6EF;border-left:3px solid #9A5B25;font-size:13px;color:#8C4F1F;">Houve falha em um ou mais itens. Consulte a planilha de Log ou os registros do Apps Script.</div>' : ''}
          </div>
        </div>`;

      MailApp.sendEmail({
        to: Session.getEffectiveUser().getEmail(),
        subject: assunto,
        body: corpoTexto,
        htmlBody: htmlBody
      });
      console.log('[EMAIL] Notificação HTML enviada.');
    } catch (e) {
      console.warn(`[EMAIL] Falha ao enviar notificação: ${e.message}`);
    }
  },

  /**
   * Wrapper retrocompatível para chamadas antigas.
   */
  sendSuccessReport: function(moduleName, successCount, duration, outputFolder) {
    this.sendExecutionReport({
      moduleName: moduleName,
      successCount: successCount,
      failureCount: 0,
      duration: duration,
      outputFolder: outputFolder
    });
  }
};
