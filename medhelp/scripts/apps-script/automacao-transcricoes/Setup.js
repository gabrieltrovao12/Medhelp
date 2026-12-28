// ============================================================================
// CONFIGURAÇÃO DE GATILHOS TEMPORAIS — AUTOMACAO TRANSCRICOES (FASE 2)
// ============================================================================

/**
 * Execute uma única vez no Editor do Apps Script para instalar/atualizar os
 * gatilhos periódicos sem duplicações:
 *   1. `vigiarEntradaAudios` a cada 10 minutos (dispara `transcribe_worker.py` via GitHub Actions)
 *   2. `processarNovasTranscricoes` a cada 2 horas (rede de segurança caso o webhook oscile)
 */
function setupTranscricoesTriggers() {
  const handlersGerenciados = new Set([
    'vigiarEntradaAudios',
    'processarNovasTranscricoes',
    'continuarProcessamentoTranscricoes'
  ]);

  const triggers = ScriptApp.getProjectTriggers();
  for (let i = 0; i < triggers.length; i++) {
    if (handlersGerenciados.has(triggers[i].getHandlerFunction())) {
      ScriptApp.deleteTrigger(triggers[i]);
    }
  }

  // Vigia leve das pastas de entrada híbridas (Entrada - UNDB / Entrada - CEUMA)
  ScriptApp.newTrigger('vigiarEntradaAudios')
    .timeBased()
    .everyMinutes(10)
    .create();

  // Rede de segurança para .txt pendentes caso o webhook HTTP tenha oscilado
  ScriptApp.newTrigger('processarNovasTranscricoes')
    .timeBased()
    .everyHours(2)
    .create();

  console.log('✅ Triggers configurados: vigiarEntradaAudios (10 min) e processarNovasTranscricoes (2h).');
}
