// ============================================================
// CONFIGURAÇÃO E ORQUESTRAÇÃO DE GATILHOS (TRIGGERS & LOCK)
// ============================================================

/**
 * Lê uma propriedade de ScriptProperties de forma defensiva.
 * @param {string} key
 * @returns {string|null}
 */
function _getScriptPropertySafe(key) {
  try {
    const props = PropertiesService.getScriptProperties();
    if (props && typeof props.getProperty === 'function') {
      return props.getProperty(key);
    }
  } catch (e) {
    console.warn(`[PROPS] Falha ao ler propriedade "${key}": ${e.message}`);
  }
  return null;
}

/**
 * Grava uma propriedade em ScriptProperties de forma defensiva (compatível com mocks leves).
 * @param {string} key
 * @param {string} value
 */
function _setScriptPropertySafe(key, value) {
  try {
    const props = PropertiesService.getScriptProperties();
    if (props && typeof props.setProperty === 'function') {
      props.setProperty(key, String(value));
    }
  } catch (e) {
    console.warn(`[PROPS] Falha ao gravar propriedade "${key}": ${e.message}`);
  }
}

/**
 * Remove uma propriedade de ScriptProperties de forma defensiva (compatível com mocks leves).
 * @param {string} key
 */
function _deleteScriptPropertySafe(key) {
  try {
    const props = PropertiesService.getScriptProperties();
    if (props && typeof props.deleteProperty === 'function') {
      props.deleteProperty(key);
    }
  } catch (e) {
    console.warn(`[PROPS] Falha ao remover propriedade "${key}": ${e.message}`);
  }
}

/**
 * Executa uma rotina protegida por LockService contra concorrência.
 * Quando acionada por um trigger one-shot (`opcoes.reagendarHandler`), reagenda
 * automaticamente a execução em `DAISY_CHAIN_DELAY_MS` (60s) caso outra rotina do
 * projeto esteja segurando o `ScriptLock`, evitando perda silenciosa de webhooks.
 *
 * @param {string} nomeRotina
 * @param {Function} callback
 * @param {{reagendarHandler?: string}} [opcoes]
 * @returns {boolean} true se executou o callback; false se abortou/reagendou por lock ocupado
 */
function executarComLock(nomeRotina, callback, opcoes) {
  const opts = opcoes || {};
  const reagendarHandler = opts.reagendarHandler ? String(opts.reagendarHandler).trim() : '';
  const retryPropKey = reagendarHandler ? `LOCK_RETRY_${reagendarHandler}` : '';

  const lock = LockService.getScriptLock();
  if (!lock.tryLock(CONFIG.LOCK_TIMEOUT_MS || 10000)) {
    if (reagendarHandler) {
      const tentativasAtuais = parseInt(_getScriptPropertySafe(retryPropKey) || '0', 10) || 0;
      const maxRetries = CONFIG.MAX_LOCK_RETRIES || 5;

      if (tentativasAtuais < maxRetries) {
        const proximaTentativa = tentativasAtuais + 1;
        const delayMs = CONFIG.DAISY_CHAIN_DELAY_MS || 60000;
        _setScriptPropertySafe(retryPropKey, String(proximaTentativa));
        _agendarTriggerFlashcards(reagendarHandler, delayMs);
        console.warn(
          `[LOCK] ScriptLock ocupado ao iniciar ${nomeRotina}. ` +
          `Auto-reagendado "${reagendarHandler}" para ${Math.round(delayMs / 1000)}s ` +
          `(tentativa ${proximaTentativa}/${maxRetries}).`
        );
      } else {
        _deleteScriptPropertySafe(retryPropKey);
        console.error(
          `[LOCK] ScriptLock permaneceu ocupado após ${maxRetries} tentativas para "${reagendarHandler}". ` +
          'Deferindo para o próximo gatilho periódico.'
        );
      }
    } else {
      console.warn(`[LOCK] Outra instância já está ativa ao chamar ${nomeRotina}. Abortando.`);
    }
    return false;
  }

  if (retryPropKey) {
    _deleteScriptPropertySafe(retryPropKey);
  }

  try {
    callback();
    return true;
  } finally {
    lock.releaseLock();
  }
}

/**
 * Remove triggers one-shot antigos do handler informado.
 * @param {string} handlerName
 */
function _limparTriggersFlashcards(handlerName) {
  try {
    ScriptApp.getProjectTriggers().forEach(t => {
      if (t.getHandlerFunction() === handlerName) {
        ScriptApp.deleteTrigger(t);
      }
    });
  } catch (e) {
    console.warn(`[TRIGGER] Falha ao limpar triggers de ${handlerName}: ${e.message}`);
  }
}

/**
 * Agenda trigger one-shot assíncrono (Daisy-Chain Quota-Buster ou Webhook).
 * @param {string} handlerName
 * @param {number} delayMs
 * @returns {boolean} true se o trigger foi criado com sucesso; false em caso de erro
 */
function _agendarTriggerFlashcards(handlerName, delayMs) {
  try {
    _limparTriggersFlashcards(handlerName);
    ScriptApp.newTrigger(handlerName)
      .timeBased()
      .after(Math.max(1000, delayMs))
      .create();
    console.log(`[TRIGGER] Execução "${handlerName}" agendada para daqui a ${Math.round(delayMs / 1000)}s.`);
    return true;
  } catch (e) {
    console.error(`[TRIGGER ERRO] Falha ao agendar "${handlerName}": ${e.message}`);
    return false;
  }
}

/**
 * Executa uma única vez para configurar os gatilhos temporais do projeto de Flashcards.
 * Substitui triggers antigos (incluindo one-shots órfãos) para evitar duplicações.
 */
function setupFlashcardsTriggers() {
  const handlersGerenciados = new Set([
    'processarFlashcardsDeResumos',
    'processarFlashcardsDeTutoria',
    'continuarFlashcardsDeResumos',
    'continuarFlashcardsDeTutoria'
  ]);

  const triggers = ScriptApp.getProjectTriggers();
  for (let i = 0; i < triggers.length; i++) {
    if (handlersGerenciados.has(triggers[i].getHandlerFunction())) {
      ScriptApp.deleteTrigger(triggers[i]);
    }
  }

  // Cria trigger para Resumos: roda a cada 4 horas
  ScriptApp.newTrigger('processarFlashcardsDeResumos')
    .timeBased()
    .everyHours(4)
    .create();

  // Cria trigger para Tutoria: roda a cada 6 horas
  ScriptApp.newTrigger('processarFlashcardsDeTutoria')
    .timeBased()
    .everyHours(6)
    .create();

  console.log('✅ Triggers configurados com sucesso! Resumos a cada 4h e Tutoria a cada 6h.');
}
