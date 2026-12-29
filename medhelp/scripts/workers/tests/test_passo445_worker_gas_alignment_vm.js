#!/usr/bin/env node
/**
 * test_passo445_worker_gas_alignment_vm.js
 * Suíte de testes unitários em Node VM para o Passo 44.5 (Alinhamento Worker <-> Apps Script):
 *   1. `_getTutoriaPdfs` ignorando `* — Completo.pdf`, nomes ocultos/temporários e deduplicando
 *      de forma determinística sem acionar `ERRO_TAMANHO` nem Rollback Seguro.
 *   2. `NamingUtils.contarObjetivosNoNome` e `calcularLimiteFlashcardsTutoria` com separadores
 *      `+` e `/`, proteção contra datas `DD/MM` / `DD/MM/AAAA` e prevenção de falsos positivos.
 *   3. Cascata de modelos Gemini válida e alinhada nos dois `Config.js` (`medhelp-flashcards` e
 *      `automacao-transcricoes`) + validação do fallback iterativo em `GeminiAPI.js` e `GeminiClient.js`.
 */

'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const FLASHCARDS_GAS_DIR = path.resolve(__dirname, '../../apps-script/medhelp-flashcards');
const TRANSCRICOES_GAS_DIR = path.resolve(__dirname, '../../apps-script/automacao-transcricoes');

function makeIterator(items) {
  let idx = 0;
  return {
    hasNext: () => idx < items.length,
    next: () => items[idx++],
  };
}

function makeFakePdf({ id, name, sizeBytes = 1024 * 1024, mtimeMs = 1700005000000, trashed = false }) {
  return {
    getId: () => id,
    getName: () => name,
    getSize: () => sizeBytes,
    getLastUpdated: () => new Date(mtimeMs),
    getDateCreated: () => new Date(mtimeMs),
    isTrashed: () => trashed,
    getBlob: () => ({
      getBytes: () => Buffer.from(`%PDF-1.4 fake ${name}`),
    }),
  };
}

function createFlashcardsContext(overrides = {}) {
  const props = Object.assign(
    { GEMINI_API_KEY: 'AIzaFakeFlashcardsKey445' },
    overrides.props || {}
  );
  const fetchCalls = [];
  const fetchQueue = (overrides.fetchResponses || []).slice();
  const sheetsLogs = [];
  const savedFiles = [];
  const notifications = [];
  const foldersById = overrides.foldersById || {};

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
    MimeType: { PLAIN_TEXT: 'text/plain' },
    PropertiesService: {
      getScriptProperties: () => ({
        getProperty: (k) => (Object.prototype.hasOwnProperty.call(props, k) ? props[k] : null),
      }),
    },
    Utilities: {
      sleep: () => {},
      base64Encode: (bytes) => Buffer.from(bytes).toString('base64'),
      formatDate: () => '29/12/2026 15:40',
    },
    Session: {
      getScriptTimeZone: () => 'America/Sao_Paulo',
      getEffectiveUser: () => ({ getEmail: () => 'monitor@medhelp.local' }),
    },
    MailApp: { sendEmail: () => {} },
    LockService: {
      getScriptLock: () => ({
        tryLock: () => true,
        releaseLock: () => {},
      }),
    },
    ScriptApp: {
      getProjectTriggers: () => [],
      deleteTrigger: () => {},
      newTrigger: () => ({
        timeBased: () => ({
          after: () => ({ create: () => {} }),
        }),
      }),
    },
    DriveApp: {
      getFolderById: (id) => {
        if (!foldersById[id]) {
          throw new Error(`Folder not found: ${id}`);
        }
        return foldersById[id];
      },
    },
    UrlFetchApp: {
      fetch: (url, options) => {
        fetchCalls.push({ url, options });
        const next = fetchQueue.length > 1 ? fetchQueue.shift() : fetchQueue[0];
        if (!next) {
          throw new Error('Unexpected UrlFetchApp.fetch call with empty queue');
        }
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
    'DriveUtils.js',
    'GeminiAPI.js',
    'Setup.js',
    'NotificationUtils.js',
    'Trigger_Tutoria.js',
  ];

  for (const fname of filesToLoad) {
    const code = fs.readFileSync(path.join(FLASHCARDS_GAS_DIR, fname), 'utf8');
    vm.runInContext(code, sandbox, { filename: fname });
  }

  sandbox.SheetsLogger = {
    registrar: (entry) => sheetsLogs.push(entry),
  };
  const notificationUtilsRef = vm.runInContext('NotificationUtils', sandbox);
  notificationUtilsRef.sendExecutionReport = (report) => notifications.push(report);

  const driveUtilsRef = vm.runInContext('DriveUtils', sandbox);
  const geminiApiRef = vm.runInContext('GeminiAPI', sandbox);

  if (overrides.stubSave !== false) {
    driveUtilsRef.checkArquivoExistente = () => null;
    driveUtilsRef.saveMarkdownToFolder = (nomeDestino, content, subpasta, metaHeader, idPasta, cat, opts) => {
      savedFiles.push({ nomeDestino, content, subpasta, metaHeader, idPasta, cat, opts });
      return { getId: () => `saved_${nomeDestino}` };
    };
  }

  return { sandbox, fetchCalls, sheetsLogs, savedFiles, notifications, driveUtilsRef, geminiApiRef };
}

function createTranscricoesContext(overrides = {}) {
  const fetchCalls = [];
  const fetchQueue = (overrides.fetchResponses || []).slice();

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
    Utilities: {
      sleep: () => {},
      formatDate: () => '29/12/2026',
    },
    Session: {
      getScriptTimeZone: () => 'America/Sao_Paulo',
    },
    PropertiesService: {
      getScriptProperties: () => ({
        getProperty: () => 'AIzaFakeTranscricoesKey445',
      }),
    },
    UrlFetchApp: {
      fetch: (url, options) => {
        fetchCalls.push({ url, options });
        const next = fetchQueue.length > 1 ? fetchQueue.shift() : fetchQueue[0];
        if (!next) {
          throw new Error('Unexpected UrlFetchApp.fetch call');
        }
        return {
          getResponseCode: () => next.code,
          getContentText: () => next.text || '',
        };
      },
    },
  };

  vm.createContext(sandbox);

  for (const fname of ['Config.js', 'GeminiClient.js']) {
    const code = fs.readFileSync(path.join(TRANSCRICOES_GAS_DIR, fname), 'utf8');
    vm.runInContext(code, sandbox, { filename: fname });
  }

  return { sandbox, fetchCalls };
}

// ============================================================================
// BLOCO 1: `_getTutoriaPdfs` & Rollback Seguro com `* — Completo.pdf` > 18 MB
// ============================================================================
{
  const UNDB_TUTORIA_ID = '1woWImU-UQFDEEFPUBrOu9S1s7LJU16TB';
  const CEUMA_TUTORIA_ID = '1f6yaGoYPaBVgUsw5db08H79yu3ptPJkj';

  const pdfObj1Antigo = makeFakePdf({
    id: 'id_obj1_old',
    name: 'Objetivo 01.pdf',
    sizeBytes: 2 * 1024 * 1024,
    mtimeMs: 1700001000000,
  });
  const pdfObj1Recente = makeFakePdf({
    id: 'id_obj1_new',
    name: 'Objetivo 01.pdf',
    sizeBytes: 2 * 1024 * 1024,
    mtimeMs: 1700009000000,
  });
  const pdfObj34 = makeFakePdf({
    id: 'id_obj34',
    name: 'Objetivo 03+04.pdf',
    sizeBytes: 4 * 1024 * 1024,
    mtimeMs: 1700008000000,
  });
  const pdfCompletoTravessao = makeFakePdf({
    id: 'id_comp_emdash',
    name: 'Problema 04 — Completo.pdf',
    sizeBytes: 25 * 1024 * 1024, // > 18 MB!
  });
  const pdfCompletoHifen = makeFakePdf({
    id: 'id_comp_hyphen',
    name: 'Tutoria - Completo.pdf',
    sizeBytes: 22 * 1024 * 1024, // > 18 MB!
  });
  const pdfCompletoMeiaRisca = makeFakePdf({
    id: 'id_comp_endash',
    name: 'Problema 04 – completo.pdf',
    sizeBytes: 19 * 1024 * 1024, // > 18 MB!
  });
  const pdfOculto = makeFakePdf({ id: 'id_dot', name: '.DS_Store.pdf' });
  const pdfUnderscore = makeFakePdf({ id: 'id_under', name: '_rascunho_obj02.pdf' });
  const pdfTemp = makeFakePdf({ id: 'id_tmp', name: '~$Objetivo 01.pdf' });
  const pdfLixeira = makeFakePdf({ id: 'id_trash', name: 'Objetivo 02.pdf', trashed: true });

  const undbFolder = {
    getFilesByType: () =>
      makeIterator([
        pdfObj34,
        pdfCompletoTravessao,
        pdfObj1Antigo,
        pdfOculto,
        pdfCompletoHifen,
        pdfUnderscore,
        pdfTemp,
        pdfLixeira,
        pdfObj1Recente,
        pdfCompletoMeiaRisca,
      ]),
  };
  const ceumaFolder = {
    // Pasta contendo APENAS PDF consolidado > 18 MB e rascunho -> não deve gerar erro nem rollback
    getFilesByType: () =>
      makeIterator([
        makeFakePdf({
          id: 'id_ceuma_comp',
          name: 'Tutoria — Completo.pdf',
          sizeBytes: 28 * 1024 * 1024,
        }),
        makeFakePdf({ id: 'id_ceuma_draft', name: '_temp.pdf' }),
      ]),
  };

  const { sandbox, sheetsLogs, savedFiles, notifications, geminiApiRef } = createFlashcardsContext({
    foldersById: {
      [UNDB_TUTORIA_ID]: undbFolder,
      [CEUMA_TUTORIA_ID]: ceumaFolder,
    },
  });

  // 1a. Valida `_getTutoriaPdfs` isoladamente
  const resUndb = sandbox._getTutoriaPdfs('UNDB');
  assert.strictEqual(resUndb.arquivos.length, 2, 'Deve retornar apenas os 2 PDFs de objetivo válidos');
  assert.deepStrictEqual(
    Array.from(resUndb.arquivos, (f) => f.getName()),
    ['Objetivo 01.pdf', 'Objetivo 03+04.pdf'],
    'Ordem deve ser determinística e sem consolidados/ocultos'
  );
  assert.strictEqual(
    resUndb.arquivos[0].getId(),
    'id_obj1_new',
    'Deduplicação determinística deve reter a revisão mais recente do PDF duplicado'
  );
  assert.strictEqual(resUndb.totalObjetivosGeral, 3, 'Objetivo 01 (1) + Objetivo 03+04 (2) = 3 objetivos');

  const resCeuma = sandbox._getTutoriaPdfs('CEUMA');
  assert.strictEqual(resCeuma.arquivos.length, 0);
  assert.strictEqual(resCeuma.totalObjetivosGeral, 0);

  // 1b. Valida ciclo completo `processarFlashcardsDeTutoria`: ZERO ERRO_TAMANHO e ZERO Rollback Seguro!
  const limitesRecebidos = {};
  geminiApiRef.gerarComPDF = (_b64, nomeArquivo, limiteLocal) => {
    limitesRecebidos[nomeArquivo] = limiteLocal;
    return {
      texto: `Pergunta clínica de ${nomeArquivo}?\n?\n- **Resposta:** Conteúdo válido de \`${nomeArquivo}\`.`,
      modeloUtilizado: 'gemini-2.5-flash',
    };
  };

  sandbox.processarFlashcardsDeTutoria();

  assert.strictEqual(savedFiles.length, 1, 'Consolidado da UNDB deve ser salvo sem Rollback Seguro');
  assert.strictEqual(
    sheetsLogs.filter((l) => String(l.status).includes('ERRO_TAMANHO')).length,
    0,
    'Nenhum PDF * — Completo.pdf (> 18 MB) pode disparar ERRO_TAMANHO!'
  );
  assert.deepStrictEqual(
    limitesRecebidos,
    {
      'Objetivo 01.pdf': 18,      // Math.round((1 / 3) * 55)
      'Objetivo 03+04.pdf': 37,   // Math.round((2 / 3) * 55)
    },
    'Distribuição proporcional da meta de 55 cards deve respeitar 1 obj + 2 objs = 3'
  );
  assert.strictEqual(notifications.length, 1);
  assert.strictEqual(notifications[0].successCount, 1);
  assert.strictEqual(notifications[0].failureCount, 0);
}

// ============================================================================
// BLOCO 2: `NamingUtils.contarObjetivosNoNome` e `calcularLimiteFlashcardsTutoria`
// ============================================================================
{
  const { sandbox } = createFlashcardsContext();
  const contar = (nome) => vm.runInContext(`NamingUtils.contarObjetivosNoNome(${JSON.stringify(nome)})`, sandbox);
  const limite = (nome, total) =>
    vm.runInContext(`NamingUtils.calcularLimiteFlashcardsTutoria(${JSON.stringify(nome)}, ${total})`, sandbox);

  const casosContagem = [
    ['Objetivo 01.pdf', 1],
    ['Objetivo 03+04.pdf', 2],
    ['Objetivo 01+02+03.pdf', 3],
    ['Objetivo 01 + 02 + 03.pdf', 3],
    ['Objetivo 1/2.pdf', 2],
    ['Objetivo 1 / 2.pdf', 2],
    ['Objetivo 01/02/03.pdf', 3],
    ['Objetivo 01/02+03.pdf', 3],
    ['Obj. 03+04 - Dor Neuropática.pdf', 2],
    ['Objetivo 01 + Objetivo 02.pdf', 2],
    ['Objetivo 03+04 - 12/05/2026.pdf', 2],
    ['Objetivo 1/2 - 12/05/2026.pdf', 2],
    ['Objetivo 01 - 12/05/2026.pdf', 1],
    ['Objetivo 01 - 12/05.pdf', 1],
    ['Tutoria 12/05/2026.pdf', 1],
    ['Tutoria 12/05.pdf', 1],
    ['03+04 - Dor Neuropatica.pdf', 2],
    ['01+02+03.pdf', 3],
    // Prevenção de falsos positivos fora de números/objetivos
    ['Gram+ e Gram-.pdf', 1],
    ['Na+/K+ ATPase.pdf', 1],
    ['Ca2+ e Mg2+.pdf', 1],
    ['Diabetes Tipo 1 + Complicações.pdf', 1],
    ['Objetivo 01 - Gram+ e Na+/K+ ATPase.pdf', 1],
    ['PA 120/80 mmHg.pdf', 1],
    ['', 1],
  ];

  for (const [nome, esperado] of casosContagem) {
    assert.strictEqual(
      contar(nome),
      esperado,
      `contarObjetivosNoNome(${JSON.stringify(nome)}) deveria retornar ${esperado}, retornou ${contar(nome)}`
    );
  }

  // Distribuição proporcional de 55 cards
  assert.strictEqual(limite('Objetivo 01.pdf', 4), 14);
  assert.strictEqual(limite('Objetivo 03+04.pdf', 4), 28);
  assert.strictEqual(limite('Objetivo 01+02+03.pdf', 4), 41);
  assert.strictEqual(limite('Objetivo 1/2.pdf', 4), 28);
  assert.strictEqual(limite('Tutoria 12/05/2026.pdf', 4), 14);
  // Piso mínimo de 5 cards
  assert.strictEqual(limite('Objetivo 01.pdf', 20), 5);
}

// ============================================================================
// BLOCO 3: Cascata de modelos Gemini nos dois `Config.js` + Fallback REST
// ============================================================================
{
  const EXPECTED_CASCADE = [
    'gemini-2.5-flash',
    'gemini-3-flash-preview',
    'gemini-2.5-flash-lite',
  ];
  const FORBIDDEN_MODELS = [
    'gemini-helium',
    'gemini-3.8-flash',
    'gemini-3.6-flash',
    'gemini-3.5-flash-lite',
  ];

  // 3a. medhelp-flashcards/Config.js + GeminiAPI.js
  const fcCtx = createFlashcardsContext({
    fetchResponses: [
      { code: 404, text: JSON.stringify({ error: { code: 404, message: 'Model not found' } }) },
      {
        code: 200,
        text: JSON.stringify({
          candidates: [{ content: { parts: [{ text: 'Pergunta?\n?\n- Resposta.' }] } }],
        }),
      },
    ],
  });

  const fcModels = JSON.parse(vm.runInContext('JSON.stringify(CONFIG.GEMINI_MODELS)', fcCtx.sandbox));
  const fcPrimary = vm.runInContext('CONFIG.GEMINI_MODEL', fcCtx.sandbox);
  assert.deepStrictEqual(fcModels, EXPECTED_CASCADE, 'medhelp-flashcards/Config.js deve usar cascata real alinhada');
  assert.strictEqual(fcPrimary, 'gemini-2.5-flash');
  for (const bad of FORBIDDEN_MODELS) {
    assert.ok(!fcModels.includes(bad), `Modelo inválido "${bad}" não pode constar em medhelp-flashcards/Config.js`);
  }

  const fcRes = vm.runInContext(
    'GeminiAPI.gerarApenasTexto("Resumo teste", "Clínica Médica", "AIzaFakeKey")',
    fcCtx.sandbox
  );
  assert.strictEqual(fcRes.modeloUtilizado, 'gemini-3-flash-preview');
  assert.strictEqual(fcCtx.fetchCalls.length, 2);
  assert.ok(fcCtx.fetchCalls[0].url.includes('/models/gemini-2.5-flash:generateContent'));
  assert.ok(fcCtx.fetchCalls[1].url.includes('/models/gemini-3-flash-preview:generateContent'));

  // 3b. automacao-transcricoes/Config.js + GeminiClient.js
  const trCtx = createTranscricoesContext({
    fetchResponses: [
      { code: 404, text: JSON.stringify({ error: { code: 404, message: 'Model not found' } }) },
      { code: 404, text: JSON.stringify({ error: { code: 404, message: 'Preview unavailable' } }) },
      {
        code: 200,
        text: JSON.stringify({
          candidates: [{ content: { parts: [{ text: '# Resumo gerado via fallback lite' }] } }],
        }),
      },
    ],
  });

  const trPrimary = vm.runInContext('CONFIG.MODELO_GEMINI', trCtx.sandbox);
  const trFallbacks = JSON.parse(vm.runInContext('JSON.stringify(CONFIG.MODELOS_FALLBACK)', trCtx.sandbox));
  const trAll = [trPrimary].concat(trFallbacks);

  assert.strictEqual(trPrimary, 'gemini-2.5-flash');
  assert.deepStrictEqual(trAll, EXPECTED_CASCADE, 'automacao-transcricoes/Config.js deve espelhar cascata real');
  assert.deepStrictEqual(trAll, fcModels, 'Os dois Config.js devem manter paridade 1:1 de modelos Gemini');
  for (const bad of FORBIDDEN_MODELS) {
    assert.ok(!trAll.includes(bad), `Modelo inválido "${bad}" não pode constar em automacao-transcricoes/Config.js`);
  }

  const trRes = vm.runInContext(
    'chamarGemini("Prompt teste", "AIzaFakeKey", "System OCANES", { incluirMetadados: true })',
    trCtx.sandbox
  );
  assert.strictEqual(trRes.modeloUtilizado, 'gemini-2.5-flash-lite');
  assert.strictEqual(trRes.resultado, '# Resumo gerado via fallback lite');
  assert.strictEqual(trCtx.fetchCalls.length, 3);
  assert.ok(trCtx.fetchCalls[0].url.includes('/models/gemini-2.5-flash:generateContent'));
  assert.ok(trCtx.fetchCalls[1].url.includes('/models/gemini-3-flash-preview:generateContent'));
  assert.ok(trCtx.fetchCalls[2].url.includes('/models/gemini-2.5-flash-lite:generateContent'));
}

console.log('✅ Todos os cenários do Passo 44.5 (Trigger_Tutoria + NamingUtils + Configs Gemini) passaram!');
