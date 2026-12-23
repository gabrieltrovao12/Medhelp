// ============================================================
// CONFIGURAÇÃO E ORQUESTRAÇÃO DE GATILHOS (TRIGGERS & LOCK)
// ============================================================

/**
 * Executa uma rotina protegida por LockService contra concorrência.
 *
 * @param {string} nomeRotina
 * @param {Function} callback
 */
function executarComLock(nomeRotina, callback) {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(CONFIG.LOCK_TIMEOUT_MS || 10000)) {
    console.warn(`[LOCK] Outra instância de ${nomeRotina} já está ativa. Abortando.`);
    return;
  }

  try {
    callback();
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
 */
function _agendarTriggerFlashcards(handlerName, delayMs) {
  try {
    _limparTriggersFlashcards(handlerName);
    ScriptApp.newTrigger(handlerName)
      .timeBased()
      .after(Math.max(1000, delayMs))
      .create();
    console.log(`[TRIGGER] Execução "${handlerName}" agendada para daqui a ${Math.round(delayMs / 1000)}s.`);
  } catch (e) {
    console.error(`[TRIGGER ERRO] Falha ao agendar "${handlerName}": ${e.message}`);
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
