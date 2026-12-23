/**
 * Webhook.js
 * Ponto de entrada HTTP para o projeto Medhelp Flashcards.
 * Responde imediatamente e agenda o processamento via trigger assíncrono para
 * evitar timeout HTTP (~60s) quando chamado pelo automacao-transcricoes.
 */

/**
 * Valida token opcional de webhook (retrocompatível: só bloqueia se WEBHOOK_SECRET
 * estiver configurada nas ScriptProperties).
 *
 * @param {Object} e
 * @returns {boolean}
 */
function _validarTokenWebhookFlashcards(e) {
  const expectedSecret = PropertiesService.getScriptProperties().getProperty('WEBHOOK_SECRET');
  if (!expectedSecret) {
    console.warn('[SEGURANÇA] WEBHOOK_SECRET não configurada no medhelp-flashcards. Configure nas ScriptProperties para proteger o doPost.');
    return true;
  }

  let receivedToken = e && e.parameter && (e.parameter.token || e.parameter.secret);
  if (!receivedToken && e && e.postData && e.postData.contents) {
    try {
      const body = JSON.parse(e.postData.contents);
      receivedToken = body.token || body.secret;
    } catch (_) {
      // Corpo não-JSON
    }
  }

  return receivedToken === expectedSecret;
}

/**
 * Receptor de Webhook (HTTP POST).
 * Acionado diretamente pelo orquestrador automacao-transcricoes.
 *
 * @param {Object} e - Evento de post do Apps Script
 * @returns {GoogleAppsScript.Content.TextOutput} Resposta em formato JSON
 */
function doPost(e) {
  if (!_validarTokenWebhookFlashcards(e)) {
    console.warn('[WEBHOOK] Requisição rejeitada: token inválido ou ausente.');
    return ContentService.createTextOutput(JSON.stringify({
      status: 'erro',
      mensagem: 'Não autorizado.'
    })).setMimeType(ContentService.MimeType.JSON);
  }

  try {
    console.log('[WEBHOOK] Acionador autenticado. Agendando processamento assíncrono de Flashcards de Resumos...');
    _agendarTriggerFlashcards(_TRIGGER_CONTINUACAO_RESUMOS, CONFIG.WEBHOOK_ASYNC_DELAY_MS || 3000);

    return ContentService.createTextOutput(JSON.stringify({
      status: 'agendado',
      mensagem: 'Processamento de flashcards agendado com segurança.'
    })).setMimeType(ContentService.MimeType.JSON);

  } catch (err) {
    console.error(`[WEBHOOK ERRO FATAL] Falha ao agendar pipeline de Flashcards: ${err.message}`);

    return ContentService.createTextOutput(JSON.stringify({
      status: 'erro',
      mensagem: err.message
    })).setMimeType(ContentService.MimeType.JSON);
  }
}
