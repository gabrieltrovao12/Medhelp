#!/usr/bin/env node
/**
 * test_flashcards_dispatch_vm.js
 * Suíte de testes unitários em Node VM para validar o encadeamento sequencial D7
 * (`medhelp-flashcards` -> `repository_dispatch("gerar_pdf_premium")`).
 */

'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const GAS_DIR = path.resolve(__dirname, '../../apps-script/medhelp-flashcards');

function createGasContext(overrides = {}) {
  const props = Object.assign(
    {
      GEMINI_API_KEY: 'AIzaFakeTestKeyForVM',
      GITHUB_TOKEN: 'ghp_FakeGitHubPatForTesting1234567890',
    },
    overrides.props || {}
  );

  const fetchCalls = [];
  const triggersScheduled = [];
  let nowMs = overrides.initialNowMs || 1700000000000;
  const fetchQueue = (overrides.fetchResponses || [{ code: 204, text: '' }]).slice();

  const sandbox = {
    console: {
      log: () => {},
      warn: () => {},
      error: () => {},
    },
    Date: {
      now: () => {
        if (typeof overrides.onDateNow === 'function') {
          nowMs = overrides.onDateNow(nowMs);
        }
        return nowMs;
      },
    },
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
    encodeURIComponent,
    PropertiesService: {
      getScriptProperties: () => ({
        getProperty: (k) => (Object.prototype.hasOwnProperty.call(props, k) ? props[k] : null),
      }),
    },
    Utilities: {
      sleep: () => {},
      formatDate: () => '28/12/2026 13:45',
    },
    Session: {
      getScriptTimeZone: () => 'America/Sao_Paulo',
      getEffectiveUser: () => ({ getEmail: () => 'monitor@medhelp.local' }),
    },
    MailApp: {
      sendEmail: () => {},
    },
    LockService: {
      getScriptLock: () => ({
        tryLock: () => true,
        releaseLock: () => {},
      }),
    },
    ScriptApp: {
      getProjectTriggers: () => [],
      deleteTrigger: () => {},
      newTrigger: (handler) => ({
        timeBased: () => ({
          after: (ms) => ({
            create: () => triggersScheduled.push({ handler, ms }),
          }),
        }),
      }),
    },
    UrlFetchApp: {
      fetch: (url, options) => {
        fetchCalls.push({ url, options });
        const next = fetchQueue.length > 1 ? fetchQueue.shift() : fetchQueue[0];
        if (next.throwError) {
          throw new Error(next.throwError);
        }
        return {
          getResponseCode: () => next.code,
          getContentText: () => next.text || '',
        };
      },
    },
  };

  vm.createContext(sandbox);

  const filesToLoad = [
    'Config.js',
    'TurmaRouter.js',
    'NamingUtils.js',
    'MarkdownUtils.js',
    'Setup.js',
    'NotificationUtils.js',
    'GitHubDispatch.js',
    'Trigger_Resumos.js',
  ];

  for (const fname of filesToLoad) {
    const code = fs.readFileSync(path.join(GAS_DIR, fname), 'utf8');
    vm.runInContext(code, sandbox, { filename: fname });
  }

  // Stubs determinísticos de camadas internas de I/O (Drive/Sheets/Gemini) para testar a máquina de estados D7
  sandbox.SheetsLogger = { registrar: () => {} };
  sandbox._setNowMs = (v) => {
    nowMs = v;
  };

  return { sandbox, fetchCalls, triggersScheduled };
}

function makeFakeMdFile(name, folderId) {
  return {
    getName: () => name,
    getId: () => `file_${name}`,
    getParents: () => {
      let consumed = false;
      return {
        hasNext: () => !consumed,
        next: () => {
          consumed = true;
          return { getId: () => folderId };
        },
      };
    },
    getBlob: () => ({
      getDataAsString: () => '# Resumo valido com mais de cinquenta caracteres para passar na validacao de leitura.',
    }),
  };
}

// ----------------------------------------------------------------------------
// CENÁRIO 1: Caminho feliz bi-turma -> dispara repository_dispatch HTTP 204
// ----------------------------------------------------------------------------
{
  const { sandbox, fetchCalls, triggersScheduled } = createGasContext();
  const undbFolder = '1QnAfngespsRRQfEHouqcXq1x2MTxgPa6';
  const ceumaFolder = '1mU2kiF4kLiascykOTXL0Ul0L4qrDY6mT';

  sandbox._getResumosPendentes = (folderId) => {
    if (folderId === undbFolder) return [makeFakeMdFile('TFC - Asma (resumo).md', undbFolder)];
    if (folderId === ceumaFolder) return [makeFakeMdFile('CEUMA - LHM - Sutura (resumo).md', ceumaFolder)];
    return [];
  };
  sandbox._processarResumoUnico = () => ({ status: 'SUCESSO', cards: 12 });

  sandbox.processarFlashcardsDeResumos();

  assert.strictEqual(triggersScheduled.length, 0, 'Não deve agendar Daisy-Chain quando não houve timeout');
  assert.strictEqual(fetchCalls.length, 1, 'Deve disparar exatamente 1 repository_dispatch');
  assert.strictEqual(fetchCalls[0].url, 'https://api.github.com/repos/gabrieltrovao12/Medhelp/dispatches');

  const payload = JSON.parse(fetchCalls[0].options.payload);
  assert.strictEqual(payload.event_type, 'gerar_pdf_premium');
  assert.deepStrictEqual(payload.client_payload, {
    origem: 'medhelp-flashcards',
    turmas: ['UNDB', 'CEUMA'],
  });
  // Garantia D9: nenhuma propriedade sensível no client_payload
  assert.deepStrictEqual(Object.keys(payload.client_payload).sort(), ['origem', 'turmas']);
}

// ----------------------------------------------------------------------------
// CENÁRIO 2: Self-Healing (flashcards já existem -> PULADO, mas .md ainda está em Resumos_Prontos)
// ----------------------------------------------------------------------------
{
  const { sandbox, fetchCalls } = createGasContext();
  const undbFolder = '1QnAfngespsRRQfEHouqcXq1x2MTxgPa6';

  sandbox._getResumosPendentes = (folderId) =>
    folderId === undbFolder ? [makeFakeMdFile('TFC - JaTemCard (resumo).md', undbFolder)] : [];
  sandbox._processarResumoUnico = () => ({ status: 'PULADO', cards: 0 });

  sandbox.processarFlashcardsDeResumos();

  assert.strictEqual(fetchCalls.length, 1, 'Deve re-disparar gerar_pdf_premium para destravar .md retido');
  const payload = JSON.parse(fetchCalls[0].options.payload);
  assert.deepStrictEqual(payload.client_payload.turmas, ['UNDB']);
}

// ----------------------------------------------------------------------------
// CENÁRIO 3: Pasta vazia -> ZERO disparos desnecessários no GitHub Actions
// ----------------------------------------------------------------------------
{
  const { sandbox, fetchCalls } = createGasContext();
  sandbox._getResumosPendentes = () => [];

  sandbox.processarFlashcardsDeResumos();
  assert.strictEqual(fetchCalls.length, 0, 'Não deve acionar GitHub Actions quando não há .md pendentes');
}

// ----------------------------------------------------------------------------
// CENÁRIO 4: Proteção anti-corrida Daisy-Chain (atingiuTimeout = true -> NÃO dispara antes da perna final)
// ----------------------------------------------------------------------------
{
  let calls = 0;
  const { sandbox, fetchCalls, triggersScheduled } = createGasContext({
    onDateNow: (curr) => {
      calls++;
      // Após iniciar o loop do 2º item, simula estouro de 4.5 min (270.000 ms)
      if (calls >= 4) return curr + 300000;
      return curr;
    },
  });
  const undbFolder = '1QnAfngespsRRQfEHouqcXq1x2MTxgPa6';
  sandbox._getResumosPendentes = (folderId) =>
    folderId === undbFolder
      ? [makeFakeMdFile('Aula1.md', undbFolder), makeFakeMdFile('Aula2.md', undbFolder)]
      : [];
  sandbox._processarResumoUnico = () => ({ status: 'SUCESSO', cards: 10 });

  sandbox.processarFlashcardsDeResumos();

  assert.strictEqual(triggersScheduled.length, 1, 'Deve agendar trigger Daisy-Chain');
  assert.strictEqual(
    fetchCalls.length,
    0,
    'PROIBIDO disparar gerar_pdf_premium durante timeout parcial (corrida D7 contra lote residual)!'
  );
}

// ----------------------------------------------------------------------------
// CENÁRIO 5: Isolamento por turma em falha parcial (UNDB com ERRO_API retém .md; CEUMA sem falhas dispara)
// ----------------------------------------------------------------------------
{
  const { sandbox, fetchCalls } = createGasContext();
  const undbFolder = '1QnAfngespsRRQfEHouqcXq1x2MTxgPa6';
  const ceumaFolder = '1mU2kiF4kLiascykOTXL0Ul0L4qrDY6mT';

  sandbox._getResumosPendentes = (folderId) => {
    if (folderId === undbFolder) {
      return [makeFakeMdFile('UNDB_OK.md', undbFolder), makeFakeMdFile('UNDB_FALHA.md', undbFolder)];
    }
    if (folderId === ceumaFolder) {
      return [makeFakeMdFile('CEUMA_OK.md', ceumaFolder)];
    }
    return [];
  };
  sandbox._processarResumoUnico = (arq) => {
    if (arq.getName() === 'UNDB_FALHA.md') return { status: 'ERRO_API', cards: 0 };
    return { status: 'SUCESSO', cards: 11 };
  };

  sandbox.processarFlashcardsDeResumos();

  assert.strictEqual(fetchCalls.length, 1);
  const payload = JSON.parse(fetchCalls[0].options.payload);
  assert.deepStrictEqual(
    payload.client_payload.turmas,
    ['CEUMA'],
    'Apenas CEUMA (0 falhas) pode arquivar/gerar PDF; UNDB deve reter os .md até o retry do flashcard!'
  );
}

// ----------------------------------------------------------------------------
// CENÁRIO 6: Retry exponencial em HTTP 503 -> HTTP 204 e fallback limpo sem GITHUB_TOKEN
// ----------------------------------------------------------------------------
{
  const { sandbox, fetchCalls } = createGasContext({
    fetchResponses: [
      { code: 503, text: 'Service Unavailable' },
      { code: 429, text: 'Rate limit' },
      { code: 204, text: '' },
    ],
  });
  const res = vm.runInContext('GitHubDispatch.dispararPdfPremium(["UNDB"])', sandbox);
  assert.strictEqual(res.disparado, true);
  assert.strictEqual(res.statusHttp, 204);
  assert.strictEqual(fetchCalls.length, 3);

  const semToken = createGasContext({ props: { GITHUB_TOKEN: '' } });
  const resSemToken = vm.runInContext('GitHubDispatch.dispararPdfPremium(["UNDB"])', semToken.sandbox);
  assert.strictEqual(resSemToken.disparado, false);
  assert.strictEqual(semToken.fetchCalls.length, 0);
}

console.log('✅ Todos os 6 cenários da máquina de estados D7 (GitHubDispatch + Trigger_Resumos) passaram!');
