#!/usr/bin/env node
/**
 * test_item47_flashcards_webhook_routing_vm.js
 * Suíte de testes unitários em Node VM para o Item 47 (`medhelp-flashcards`):
 *   1. Retrocompatibilidade total de `doPost` para Resumos (`{ origem: 'automacao-transcricoes' }`).
 *   2. Roteamento `modo: "tutoria"` + priorização de `turma` (`TUTORIA_WEBHOOK_PRIORITY_TURMA`)
 *      colocando a turma acionada em 1º lugar na fila de `Trigger_Tutoria.js` e limpando ao final.
 *   3. Roteamento `modo: "ambos"`, rejeição de token inválido e rejeição de `modo` desconhecido.
 *   4. Auto-reagendamento defensivo (`60s`, até `MAX_LOCK_RETRIES = 5`) em `executarComLock` quando
 *      um trigger one-shot (`continuarFlashcardsDeTutoria` / `continuarFlashcardsDeResumos`) encontra
 *      o `ScriptLock` ocupado por outra rotina ativa.
 */

'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const FLASHCARDS_GAS_DIR = path.resolve(__dirname, '../../apps-script/medhelp-flashcards');

function createFullFlashcardsSandbox(overrides = {}) {
  const propsStore = Object.assign(
    {
      GEMINI_API_KEY: 'AIzaFakeItem47FlashcardsKey',
      WEBHOOK_SECRET: 'Item47SharedSecret',
    },
    overrides.props || {}
  );

  let lockAvailable = overrides.lockAvailable !== undefined ? Boolean(overrides.lockAvailable) : true;
  const scheduledTriggers = [];
  const activeTriggers = [];
  const turmasVisitadasTutoria = [];

  const sandbox = {
    console: {
      log: () => {},
      info: () => {},
      warn: () => {},
      error: () => {},
    },
    Date,
    Math,
    JSON,
    Set,
    Map,
    Array,
    Object,
    RegExp,
    String,
    Number,
    Boolean,
    Error,
    parseInt,
    encodeURIComponent,
    MimeType: { PLAIN_TEXT: 'text/plain' },
    ContentService: {
      MimeType: { JSON: 'application/json' },
      createTextOutput: (str) => {
        let mime = 'text/plain';
        const outObj = {
          setMimeType: (m) => {
            mime = m;
            return outObj;
          },
          getContent: () => str,
          getMimeType: () => mime,
        };
        return outObj;
      },
    },
    PropertiesService: {
      getScriptProperties: () => ({
        getProperty: (k) => (Object.prototype.hasOwnProperty.call(propsStore, k) ? propsStore[k] : null),
        setProperty: (k, v) => {
          propsStore[k] = String(v);
        },
        deleteProperty: (k) => {
          delete propsStore[k];
        },
      }),
    },
    Utilities: {
      sleep: () => {},
      base64Encode: (b) => Buffer.from(b).toString('base64'),
      formatDate: () => '29/12/2026 21:10',
    },
    Session: {
      getScriptTimeZone: () => 'America/Sao_Paulo',
      getEffectiveUser: () => ({ getEmail: () => 'monitor@medhelp.local' }),
    },
    MailApp: { sendEmail: () => {} },
    LockService: {
      getScriptLock: () => ({
        tryLock: () => lockAvailable,
        releaseLock: () => {},
      }),
    },
    ScriptApp: {
      getProjectTriggers: () => activeTriggers.slice(),
      deleteTrigger: (t) => {
        const idx = activeTriggers.indexOf(t);
        if (idx >= 0) activeTriggers.splice(idx, 1);
      },
      newTrigger: (handlerName) => ({
        timeBased: () => ({
          after: (delayMs) => ({
            create: () => {
              const trig = {
                handler: handlerName,
                delayMs: delayMs,
                getHandlerFunction: () => handlerName,
              };
              activeTriggers.push(trig);
              scheduledTriggers.push({ handler: handlerName, delayMs: delayMs });
              return trig;
            },
          }),
        }),
      }),
    },
    DriveApp: {
      getFolderById: () => ({
        getFilesByType: () => ({ hasNext: () => false, next: () => null }),
      }),
    },
    UrlFetchApp: {
      fetch: () => ({ getResponseCode: () => 200, getContentText: () => '{}' }),
    },
  };

  vm.createContext(sandbox);

  const filesToLoad = [
    'Config.js',
    'TurmaRouter.js',
    'NamingUtils.js',
    'MarkdownUtils.js',
    'DriveUtils.js',
    'GeminiAPI.js',
    'Setup.js',
    'NotificationUtils.js',
    'GitHubDispatch.js',
    'Trigger_Resumos.js',
    'Trigger_Tutoria.js',
    'Webhook.js',
  ];

  for (const fname of filesToLoad) {
    const code = fs.readFileSync(path.join(FLASHCARDS_GAS_DIR, fname), 'utf8');
    vm.runInContext(code, sandbox, { filename: fname });
  }

  sandbox.SheetsLogger = { registrar: () => {} };
  const notifRef = vm.runInContext('NotificationUtils', sandbox);
  notifRef.sendExecutionReport = () => {};

  // Intercepta _getTutoriaPdfs para inspecionar a ordem exata de varredura das turmas
  sandbox._getTutoriaPdfs = (turmaId) => {
    turmasVisitadasTutoria.push(turmaId);
    return { arquivos: [], totalObjetivosGeral: 0 };
  };

  return {
    sandbox,
    propsStore,
    scheduledTriggers,
    activeTriggers,
    turmasVisitadasTutoria,
    setLockAvailable: (val) => {
      lockAvailable = Boolean(val);
    },
  };
}

function makePostEvent(payloadObj, queryParams = {}) {
  return {
    parameter: queryParams,
    postData: {
      type: 'application/json',
      contents: JSON.stringify(payloadObj),
    },
  };
}

// ============================================================================
// CENÁRIO 1: Retrocompatibilidade com automacao-transcricoes (sem campo `modo`)
// ============================================================================
{
  const ctx = createFullFlashcardsSandbox();
  const out = ctx.sandbox.doPost(
    makePostEvent({ origem: 'automacao-transcricoes', token: 'Item47SharedSecret' })
  );
  const body = JSON.parse(out.getContent());

  assert.strictEqual(body.status, 'agendado');
  assert.strictEqual(body.pipeline, 'resumos');
  assert.strictEqual(ctx.scheduledTriggers.length, 1);
  assert.strictEqual(ctx.scheduledTriggers[0].handler, 'continuarFlashcardsDeResumos');
  assert.strictEqual(ctx.scheduledTriggers[0].delayMs, 3000);
}

// ============================================================================
// CENÁRIO 2: Roteamento `modo: "tutoria"` + Priorização da Turma CEUMA em 1º lugar
// ============================================================================
{
  const ctx = createFullFlashcardsSandbox();
  const out = ctx.sandbox.doPost(
    makePostEvent({
      origem: 'github-actions-tutoria',
      modo: 'tutoria',
      turma: 'ceuma',
      token: 'Item47SharedSecret',
    })
  );
  const body = JSON.parse(out.getContent());

  assert.strictEqual(body.status, 'agendado');
  assert.strictEqual(body.pipeline, 'tutoria');
  assert.strictEqual(body.turma, 'CEUMA');
  assert.strictEqual(ctx.propsStore.TUTORIA_WEBHOOK_PRIORITY_TURMA, 'CEUMA');
  assert.strictEqual(ctx.scheduledTriggers.length, 1);
  assert.strictEqual(ctx.scheduledTriggers[0].handler, 'continuarFlashcardsDeTutoria');

  // Quando o trigger one-shot dispara, CEUMA deve ser varrida ANTES de UNDB, e a flag é limpa ao final!
  ctx.sandbox.continuarFlashcardsDeTutoria();
  assert.deepStrictEqual(ctx.turmasVisitadasTutoria, ['CEUMA', 'UNDB']);
  assert.strictEqual(ctx.propsStore.TUTORIA_WEBHOOK_PRIORITY_TURMA, undefined);
}

// ============================================================================
// CENÁRIO 3: Roteamento `modo: "ambos"`, rejeição de token e modo inválido
// ============================================================================
{
  const ctx = createFullFlashcardsSandbox();

  // Token inválido -> rejeitado
  const badAuth = JSON.parse(
    ctx.sandbox.doPost(makePostEvent({ modo: 'tutoria', token: 'TokenErrado' })).getContent()
  );
  assert.strictEqual(badAuth.status, 'erro');
  assert.strictEqual(ctx.scheduledTriggers.length, 0);

  // Modo desconhecido -> rejeitado
  const badMode = JSON.parse(
    ctx.sandbox
      .doPost(makePostEvent({ modo: 'modo_inexistente', token: 'Item47SharedSecret' }))
      .getContent()
  );
  assert.strictEqual(badMode.status, 'erro');
  assert.strictEqual(ctx.scheduledTriggers.length, 0);

  // Modo "ambos" -> agenda Resumos (3s) e Tutoria (60s)
  const bothOut = JSON.parse(
    ctx.sandbox
      .doPost(makePostEvent({ modo: 'ambos', turma: 'UNDB', token: 'Item47SharedSecret' }))
      .getContent()
  );
  assert.strictEqual(bothOut.status, 'agendado');
  assert.strictEqual(bothOut.pipeline, 'ambos');
  assert.strictEqual(ctx.scheduledTriggers.length, 2);
  assert.strictEqual(ctx.scheduledTriggers[0].handler, 'continuarFlashcardsDeResumos');
  assert.strictEqual(ctx.scheduledTriggers[1].handler, 'continuarFlashcardsDeTutoria');
}

// ============================================================================
// CENÁRIO 4: Auto-Reagendamento sob Contenção de ScriptLock (Self-Healing)
// ============================================================================
{
  const ctx = createFullFlashcardsSandbox({ lockAvailable: false });

  // Chamada periódica normal (relógio de 6h, sem reagendarHandler) com lock ocupado -> apenas aborta sem agendar one-shot
  ctx.sandbox.processarFlashcardsDeTutoria();
  assert.strictEqual(ctx.scheduledTriggers.length, 0);

  // Chamada one-shot de webhook com lock ocupado -> auto-reagenda em 60s (tentativas 1 e 2)
  ctx.sandbox.continuarFlashcardsDeTutoria();
  assert.strictEqual(ctx.scheduledTriggers.length, 1);
  assert.strictEqual(ctx.scheduledTriggers[0].handler, 'continuarFlashcardsDeTutoria');
  assert.strictEqual(ctx.scheduledTriggers[0].delayMs, 60000);
  assert.strictEqual(ctx.propsStore.LOCK_RETRY_continuarFlashcardsDeTutoria, '1');

  ctx.sandbox.continuarFlashcardsDeTutoria();
  assert.strictEqual(ctx.scheduledTriggers.length, 2);
  assert.strictEqual(ctx.propsStore.LOCK_RETRY_continuarFlashcardsDeTutoria, '2');

  // Na 3ª tentativa, a outra rotina terminou e liberou o ScriptLock -> executa e zera o contador!
  ctx.setLockAvailable(true);
  ctx.sandbox.continuarFlashcardsDeTutoria();
  assert.deepStrictEqual(ctx.turmasVisitadasTutoria, ['UNDB', 'CEUMA']);
  assert.strictEqual(ctx.propsStore.LOCK_RETRY_continuarFlashcardsDeTutoria, undefined);

  // Teste de teto anti-loop infinito (MAX_LOCK_RETRIES = 5)
  ctx.setLockAvailable(false);
  const beforeCount = ctx.scheduledTriggers.length;
  for (let i = 1; i <= 5; i++) {
    ctx.sandbox.continuarFlashcardsDeTutoria();
    assert.strictEqual(ctx.propsStore.LOCK_RETRY_continuarFlashcardsDeTutoria, String(i));
  }
  assert.strictEqual(ctx.scheduledTriggers.length - beforeCount, 5);

  // 6ª tentativa consecutiva com lock preso -> para de reagendar e limpa a propriedade
  ctx.sandbox.continuarFlashcardsDeTutoria();
  assert.strictEqual(ctx.scheduledTriggers.length - beforeCount, 5);
  assert.strictEqual(ctx.propsStore.LOCK_RETRY_continuarFlashcardsDeTutoria, undefined);
}

// ============================================================================
// CENÁRIO 5: Falha em ScriptApp.newTrigger propaga `status: "erro"` no doPost
//            + Invariante de manifesto `appsscript.json` com bloco `webapp`
// ============================================================================
{
  const ctx = createFullFlashcardsSandbox();
  ctx.sandbox.ScriptApp.newTrigger = () => {
    throw new Error('Limite de 20 triggers atingido');
  };
  const failResp = JSON.parse(
    ctx.sandbox
      .doPost(makePostEvent({ modo: 'tutoria', turma: 'UNDB', token: 'Item47SharedSecret' }))
      .getContent()
  );
  assert.strictEqual(failResp.status, 'erro');
  assert.ok(failResp.mensagem.includes('continuarFlashcardsDeTutoria'));

  // Trava anti-regressão P0: appsscript.json DEVE manter webapp.access=ANYONE_ANONYMOUS
  for (const gasProject of ['medhelp-flashcards', 'automacao-transcricoes']) {
    const manifestPath = path.resolve(__dirname, `../../apps-script/${gasProject}/appsscript.json`);
    const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8'));
    assert.ok(manifest.webapp, `${gasProject}/appsscript.json precisa do bloco "webapp"`);
    assert.strictEqual(manifest.webapp.executeAs, 'USER_DEPLOYING');
    assert.strictEqual(manifest.webapp.access, 'ANYONE_ANONYMOUS');
  }
}

console.log('✅ test_item47_flashcards_webhook_routing_vm.js: 5/5 cenários aprovados!');
