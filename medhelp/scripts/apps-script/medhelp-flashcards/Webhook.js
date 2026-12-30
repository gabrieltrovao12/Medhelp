/**
 * Webhook.js
 * Ponto de entrada HTTP (`doPost`) para o projeto Medhelp Flashcards.
 * Responde imediatamente (< 1s) e agenda o processamento via trigger one-shot assíncrono
 * para evitar timeout HTTP (~60s) quando acionado por:
 *   - `automacao-transcricoes` -> Flashcards de Resumos (`modo: "resumos"` ou omitido)
 *   - `tutoria_worker.py` (GitHub Actions) -> Flashcards de Tutoria (`modo: "tutoria"`)
 */

/**
 * Faz o parse seguro do corpo JSON de `doPost` sem levantar exceções.
 * @param {Object} e
 * @returns {Object}
 */
function _parseCorpoJsonWebhook(e) {
  if (e && e.postData && e.postData.contents) {
    try {
      const parsed = JSON.parse(e.postData.contents);
      if (parsed && typeof parsed === 'object') {
        return parsed;
      }
    } catch (_) {
      // Corpo não-JSON ou vazio
    }
  }
  return {};
}

/**
 * Valida token de webhook (retrocompatível: só bloqueia se WEBHOOK_SECRET
 * estiver configurada nas ScriptProperties).
 *
 * @param {Object} e
 * @param {Object} [parsedBody]
 * @returns {boolean}
 */
function _validarTokenWebhookFlashcards(e, parsedBody) {
  const expectedSecret = _getScriptPropertySafe('WEBHOOK_SECRET');
  if (!expectedSecret) {
    console.warn('[SEGURANÇA] WEBHOOK_SECRET não configurada no medhelp-flashcards. Configure nas ScriptProperties para proteger o doPost.');
    return true;
  }

  const body = parsedBody || _parseCorpoJsonWebhook(e);
  const receivedToken =
    (e && e.parameter && (e.parameter.token || e.parameter.secret)) ||
    body.token ||
    body.secret ||
    '';

  return receivedToken === expectedSecret;
}

/**
 * Extrai e normaliza o pipeline alvo (`resumos` | `tutoria` | `ambos`) e a turma opcional
 * a partir de query params ou JSON body, preservando retrocompatibilidade total com
 * chamadas legadas sem campo `modo` (default `resumos`).
 *
 * @param {Object} e
 * @param {Object} body
 * @returns {{pipeline: 'resumos'|'tutoria'|'ambos'|null, modoBruto: string, turma: string, origem: string}}
 */
function _resolverDestinoWebhookFlashcards(e, body) {
  const params = (e && e.parameter) ? e.parameter : {};
  const origem = String(params.origem || body.origem || '').trim();
  const rawModo = String(
    params.modo || params.pipeline || params.tipo ||
    body.modo || body.pipeline || body.tipo || ''
  ).trim().toLowerCase();

  let rawTurma = params.turma || body.turma || '';
  if (!rawTurma && Array.isArray(body.turmas) && body.turmas.length > 0) {
    rawTurma = body.turmas[0];
  }
  const turma = String(rawTurma || '').trim().toUpperCase();

  let pipeline = null;
  if (!rawModo) {
    pipeline = /tutoria/i.test(origem) ? 'tutoria' : 'resumos';
  } else if (rawModo === 'resumos' || rawModo === 'resumo') {
    pipeline = 'resumos';
  } else if (rawModo === 'tutoria' || rawModo === 'pbl') {
    pipeline = 'tutoria';
  } else if (rawModo === 'ambos' || rawModo === 'todos' || rawModo === 'all') {
    pipeline = 'ambos';
  }

  return {
    pipeline: pipeline,
    modoBruto: rawModo,
    turma: turma,
    origem: origem || 'desconhecida'
  };
}

/**
 * Executa o agendamento dos triggers one-shot correspondentes ao pipeline resolvido,
 * propagando erro se o Apps Script recusar a criação do gatilho (ex.: teto de 20 triggers).
 *
 * @param {{pipeline: 'resumos'|'tutoria'|'ambos', turma: string, origem: string}} destino
 * @returns {{turmaPriorizada: string|null}}
 */
function _agendarPipelineWebhookFlashcards(destino) {
  const baseDelayMs = CONFIG.WEBHOOK_ASYNC_DELAY_MS || 3000;
  let turmaPriorizada = null;

  if ((destino.pipeline === 'tutoria' || destino.pipeline === 'ambos') && destino.turma) {
    if (typeof getConfigTurma === 'function' && getConfigTurma(destino.turma)) {
      _setScriptPropertySafe(_PROP_PRIORITY_TURMA_TUTORIA, destino.turma);
      turmaPriorizada = destino.turma;
    }
  }

  const planoTriggers = destino.pipeline === 'tutoria'
    ? [{ handler: _TRIGGER_CONTINUACAO_TUTORIA, delayMs: baseDelayMs }]
    : destino.pipeline === 'ambos'
      ? [
          { handler: _TRIGGER_CONTINUACAO_RESUMOS, delayMs: baseDelayMs },
          { handler: _TRIGGER_CONTINUACAO_TUTORIA, delayMs: CONFIG.DAISY_CHAIN_DELAY_MS || 60000 }
        ]
      : [{ handler: _TRIGGER_CONTINUACAO_RESUMOS, delayMs: baseDelayMs }];

  console.log(
    `[WEBHOOK] Acionador autenticado (origem=${destino.origem}, pipeline=${destino.pipeline}` +
    `${turmaPriorizada ? `, turma=${turmaPriorizada}` : ''}). Agendando gatilho(s) assíncrono(s)...`
  );

  for (const item of planoTriggers) {
    const agendado = _agendarTriggerFlashcards(item.handler, item.delayMs);
    if (!agendado) {
      throw new Error(`Não foi possível criar o trigger "${item.handler}" no Apps Script.`);
    }
  }

  return { turmaPriorizada: turmaPriorizada };
}

/**
 * Receptor de Webhook (HTTP POST).
 * Acionado pelo `automacao-transcricoes` (Resumos) ou pelo `tutoria_worker.py` (Tutoria PBL).
 *
 * @param {Object} e - Evento de post do Apps Script
 * @returns {GoogleAppsScript.Content.TextOutput} Resposta em formato JSON
 */
function doPost(e) {
  const body = _parseCorpoJsonWebhook(e);

  if (!_validarTokenWebhookFlashcards(e, body)) {
    console.warn('[WEBHOOK] Requisição rejeitada: token inválido ou ausente.');
    return ContentService.createTextOutput(JSON.stringify({
      status: 'erro',
      mensagem: 'Não autorizado.'
    })).setMimeType(ContentService.MimeType.JSON);
  }

  const destino = _resolverDestinoWebhookFlashcards(e, body);
  if (!destino.pipeline) {
    console.warn(`[WEBHOOK] Modo inválido recebido: "${destino.modoBruto}" (origem=${destino.origem}).`);
    return ContentService.createTextOutput(JSON.stringify({
      status: 'erro',
      mensagem: `Modo de webhook inválido: "${destino.modoBruto}". Use "resumos", "tutoria" ou "ambos".`
    })).setMimeType(ContentService.MimeType.JSON);
  }

  try {
    const { turmaPriorizada } = _agendarPipelineWebhookFlashcards(destino);
    const responsePayload = {
      status: 'agendado',
      pipeline: destino.pipeline,
      mensagem: `Processamento de flashcards (${destino.pipeline}) agendado com segurança.`
    };
    if (turmaPriorizada) {
      responsePayload.turma = turmaPriorizada;
    }

    return ContentService.createTextOutput(JSON.stringify(responsePayload))
      .setMimeType(ContentService.MimeType.JSON);

  } catch (err) {
    console.error(`[WEBHOOK ERRO FATAL] Falha ao agendar pipeline de Flashcards (${destino.pipeline}): ${err.message}`);

    return ContentService.createTextOutput(JSON.stringify({
      status: 'erro',
      mensagem: err.message
    })).setMimeType(ContentService.MimeType.JSON);
  }
}
