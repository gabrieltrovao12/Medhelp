#!/usr/bin/env node
/**
 * test_transcricoes_vigia_dispatch_vm.js
 * Suíte de testes unitários em Node VM para validar o Vigia de Entrada Híbrida (D6/D7/D9)
 * e o disparo `repository_dispatch("transcribe_aulas")` em `automacao-transcricoes`.
 */

'use strict';

const assert = require('assert');
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const GAS_DIR = path.resolve(__dirname, '../../apps-script/automacao-transcricoes');

function makeIterator(items) {
  let idx = 0;
  return {
    hasNext: () => idx < items.length,
    next: () => items[idx++],
  };
}

function makeFakeFile({ id, name, size = 4096, mtimeMs, trashed = false }) {
  return {
    getId: () => id,
    getName: () => name,
    getSize: () => size,
    getLastUpdated: () => new Date(mtimeMs),
    isTrashed: () => trashed,
  };
}

function makeFakeFolder({ id, name, mtimeMs = 1700000000000, files = [], subfolders = [], parents = [], trashed = false }) {
  return {
    getId: () => id,
    getName: () => name,
    getLastUpdated: () => new Date(mtimeMs),
    isTrashed: () => trashed,
    getFiles: () => makeIterator(files),
    getFolders: () => makeIterator(subfolders),
    getFoldersByName: (wanted) => makeIterator(subfolders.filter((f) => f.getName() === wanted)),
    getFilesByName: (wanted) => makeIterator(files.filter((f) => f.getName() === wanted)),
    getParents: () => makeIterator(parents),
  };
}

function createVigiaContext(overrides = {}) {
  const propsStore = Object.assign(
    {
      GEMINI_API_KEY: 'AIzaFakeTestKeyForVM',
      GITHUB_TOKEN: 'ghp_FakeGitHubPatForVigia1234567890',
    },
    overrides.props || {}
  );

  const foldersById = overrides.foldersById || {};
  const fetchCalls = [];
  const fetchQueue = (overrides.fetchResponses || [{ code: 204, text: '' }]).slice();
  const createdTriggers = [];
  const deletedTriggers = [];
  const existingTriggers = (overrides.existingTriggers || []).slice();

  let nowMs = overrides.initialNowMs || 1700001000000;

  const sandbox = {
    console: {
      log: () => {},
      warn: () => {},
      error: () => {},
    },
    Date: Object.assign(
      function(...args) {
        return new Date(...args);
      },
      {
        now: () => nowMs,
        UTC: Date.UTC,
      }
    ),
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
      Charset: { UTF_8: 'UTF-8' },
      DigestAlgorithm: { SHA_256: 'SHA_256' },
      computeDigest: (_alg, text) => {
        const buf = crypto.createHash('sha256').update(String(text), 'utf8').digest();
        // GAS retorna signed bytes (-128..127)
        return Array.from(buf).map((b) => (b >= 128 ? b - 256 : b));
      },
      sleep: () => {},
      formatDate: () => '28/12/2026 15:45',
    },
    LockService: {
      getScriptLock: () => ({
        tryLock: () => (overrides.lockAvailable !== undefined ? overrides.lockAvailable : true),
        releaseLock: () => {},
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
    ScriptApp: {
      getProjectTriggers: () => existingTriggers,
      deleteTrigger: (t) => deletedTriggers.push(t.getHandlerFunction()),
      newTrigger: (handler) => ({
        timeBased: () => ({
          everyMinutes: (m) => ({
            create: () => createdTriggers.push({ handler, everyMinutes: m }),
          }),
          everyHours: (h) => ({
            create: () => createdTriggers.push({ handler, everyHours: h }),
          }),
          after: (ms) => ({
            create: () => createdTriggers.push({ handler, afterMs: ms }),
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
    'DriveManager.js',
    'GitHubDispatch.js',
    'VigiaEntrada.js',
    'Setup.js',
  ];

  for (const fname of filesToLoad) {
    const code = fs.readFileSync(path.join(GAS_DIR, fname), 'utf8');
    vm.runInContext(code, sandbox, { filename: fname });
  }

  return {
    sandbox,
    propsStore,
    fetchCalls,
    createdTriggers,
    deletedTriggers,
    setNowMs: (v) => {
      nowMs = v;
    },
  };
}

function buildStandardFolders({ undbFiles = [], undbSubfolders = [], ceumaFiles = [], ceumaSubfolders = [], nowMs }) {
  const undbEntrada = makeFakeFolder({
    id: 'folder_entrada_undb',
    name: 'Entrada - UNDB',
    mtimeMs: nowMs - 3600000,
    files: undbFiles,
    subfolders: undbSubfolders,
  });
  const undbBase = makeFakeFolder({
    id: 'folder_base_undb',
    name: 'Transcrições - UNDB',
    subfolders: [undbEntrada],
  });
  const undbTxt = makeFakeFolder({
    id: '1qRBLRtpsNRUDiOn99mg2wA5qhwLvRJIh',
    name: 'Transcricoes_Medicina - UNDB',
    parents: [undbBase],
  });

  const ceumaEntrada = makeFakeFolder({
    id: 'folder_entrada_ceuma',
    name: 'Entrada - CEUMA',
    mtimeMs: nowMs - 3600000,
    files: ceumaFiles,
    subfolders: ceumaSubfolders,
  });
  const ceumaBase = makeFakeFolder({
    id: 'folder_base_ceuma',
    name: 'Transcrições - CEUMA',
    subfolders: [ceumaEntrada],
  });
  const ceumaTxt = makeFakeFolder({
    id: '1M8aiwpKDCvdsf5Sfo-QqiQ_XfmqbjJBF',
    name: 'Transcricoes_Medicina - CEUMA',
    parents: [ceumaBase],
  });

  return {
    folder_entrada_undb: undbEntrada,
    folder_base_undb: undbBase,
    '1qRBLRtpsNRUDiOn99mg2wA5qhwLvRJIh': undbTxt,
    folder_entrada_ceuma: ceumaEntrada,
    folder_base_ceuma: ceumaBase,
    '1M8aiwpKDCvdsf5Sfo-QqiQ_XfmqbjJBF': ceumaTxt,
  };
}

const NOW = 1700010000000;

// ----------------------------------------------------------------------------
// CENÁRIO 1: Pastas vazias -> ZERO disparos
// ----------------------------------------------------------------------------
{
  const foldersById = buildStandardFolders({ nowMs: NOW });
  const ctx = createVigiaContext({ initialNowMs: NOW, foldersById });
  const res = ctx.sandbox.vigiarEntradaAudios({ agoraMs: NOW });
  assert.strictEqual(res.acao, 'fila_vazia');
  assert.strictEqual(ctx.fetchCalls.length, 0);
}

// ----------------------------------------------------------------------------
// CENÁRIO 2: Upload em andamento (< 5 min no arquivo solto OU em 1 filho da subpasta) -> retém sem disparar
// ----------------------------------------------------------------------------
{
  const foldersById = buildStandardFolders({
    nowMs: NOW,
    undbFiles: [
      makeFakeFile({ id: 'aud_recent', name: 'TFC - Asma.m4a', mtimeMs: NOW - 2 * 60 * 1000 }), // 2 min (< 5 min)
    ],
    ceumaSubfolders: [
      makeFakeFolder({
        id: 'sub_uploading',
        name: 'CEUMA - LHM - Trauma',
        mtimeMs: NOW - 15 * 60 * 1000,
        files: [
          makeFakeFile({ id: 'p1', name: 'parte1.m4a', mtimeMs: NOW - 14 * 60 * 1000 }),
          makeFakeFile({ id: 'p2', name: 'parte2.m4a', mtimeMs: NOW - 90 * 1000 }), // 1.5 min (< 5 min)
        ],
      }),
    ],
  });
  const ctx = createVigiaContext({ initialNowMs: NOW, foldersById });
  const res = ctx.sandbox.vigiarEntradaAudios({ agoraMs: NOW });
  assert.strictEqual(res.acao, 'aguardando_estabilizacao');
  assert.strictEqual(res.totalAguardando, 2);
  assert.strictEqual(ctx.fetchCalls.length, 0);
}

// ----------------------------------------------------------------------------
// CENÁRIO 3: Estabilizados bi-turma (áudio solto UNDB + subpasta CEUMA) + Cooldown Anti-Tempestade + D9
// ----------------------------------------------------------------------------
{
  const undbFiles = [
    makeFakeFile({ id: 'aud_ok_1', name: 'TFC - InsuficienciaCardiaca.m4a', mtimeMs: NOW - 8 * 60 * 1000 }),
  ];
  const ceumaSubfolders = [
    makeFakeFolder({
      id: 'sub_ok_1',
      name: 'CEUMA - LHM - Sutura',
      mtimeMs: NOW - 12 * 60 * 1000,
      files: [
        makeFakeFile({ id: 'cp1', name: 'p1.m4a', mtimeMs: NOW - 11 * 60 * 1000 }),
        makeFakeFile({ id: 'cs1', name: 'slides.pdf', mtimeMs: NOW - 10 * 60 * 1000 }),
      ],
    }),
  ];
  const foldersById = buildStandardFolders({ nowMs: NOW, undbFiles, ceumaSubfolders });
  const ctx = createVigiaContext({ initialNowMs: NOW, foldersById });

  // 1ª execução -> dispara repository_dispatch HTTP 204
  const r1 = ctx.sandbox.vigiarEntradaAudios({ agoraMs: NOW });
  assert.strictEqual(r1.acao, 'disparado');
  assert.deepStrictEqual(Array.from(r1.turmasDisparadas), ['UNDB', 'CEUMA']);
  assert.strictEqual(ctx.fetchCalls.length, 1);

  const sentPayload = JSON.parse(ctx.fetchCalls[0].options.payload);
  assert.strictEqual(sentPayload.event_type, 'transcribe_aulas');
  assert.deepStrictEqual(sentPayload.client_payload, {
    origem: 'automacao-transcricoes-vigia',
    turmas: ['UNDB', 'CEUMA'],
  });
  // Garantia D9: apenas `origem` e `turmas`
  assert.deepStrictEqual(Object.keys(sentPayload.client_payload).sort(), ['origem', 'turmas']);

  // 2ª execução 5 minutos depois com o MESMO snapshot -> bloqueia tempestade via cooldown
  const r2 = ctx.sandbox.vigiarEntradaAudios({ agoraMs: NOW + 5 * 60 * 1000 });
  assert.strictEqual(r2.acao, 'cooldown_ativo');
  assert.strictEqual(ctx.fetchCalls.length, 1);

  // Botão manual `forcarDisparoTranscricaoEntrada` -> fura o cooldown imediatamente
  const rForce = ctx.sandbox.forcarDisparoTranscricaoEntrada();
  assert.strictEqual(rForce.acao, 'disparado');
  assert.strictEqual(ctx.fetchCalls.length, 2);

  // Chegada de novo áudio estabilizado -> muda hash SHA-256 e dispara imediatamente sem esperar 20 min!
  undbFiles.push(makeFakeFile({ id: 'aud_ok_2', name: 'TFC - DPOC.m4a', mtimeMs: NOW - 6 * 60 * 1000 }));
  const rNew = ctx.sandbox.vigiarEntradaAudios({ agoraMs: NOW + 6 * 60 * 1000 });
  assert.strictEqual(rNew.acao, 'disparado');
  assert.strictEqual(ctx.fetchCalls.length, 3);
}

// ----------------------------------------------------------------------------
// CENÁRIO 4: Subpasta só com PDF (0 áudios) e itens ocultos `_Arquivados` / `.DS_Store` -> ignorados
// ----------------------------------------------------------------------------
{
  const foldersById = buildStandardFolders({
    nowMs: NOW,
    undbFiles: [
      makeFakeFile({ id: 'ds', name: '.DS_Store', mtimeMs: NOW - 3600000 }),
      makeFakeFile({ id: 'pdf_loose', name: 'SlideSolto.pdf', mtimeMs: NOW - 3600000 }),
    ],
    undbSubfolders: [
      makeFakeFolder({
        id: 'hidden_sub',
        name: '_Arquivados',
        mtimeMs: NOW - 3600000,
        files: [makeFakeFile({ id: 'old_aud', name: 'velho.m4a', mtimeMs: NOW - 3600000 })],
      }),
      makeFakeFolder({
        id: 'pdf_only_sub',
        name: 'Aula Sem Audio Ainda',
        mtimeMs: NOW - 3600000,
        files: [makeFakeFile({ id: 's1', name: 'slides.pdf', mtimeMs: NOW - 3600000 })],
      }),
    ],
  });
  const ctx = createVigiaContext({ initialNowMs: NOW, foldersById });
  const res = ctx.sandbox.vigiarEntradaAudios({ agoraMs: NOW });
  assert.strictEqual(res.acao, 'fila_vazia');
  assert.strictEqual(ctx.fetchCalls.length, 0);
}

// ----------------------------------------------------------------------------
// CENÁRIO 5: Retry HTTP 502 -> 204 e não gravação de hash quando dispatch falha (auto-retry no ciclo seguinte)
// ----------------------------------------------------------------------------
{
  const foldersById = buildStandardFolders({
    nowMs: NOW,
    undbFiles: [makeFakeFile({ id: 'a1', name: 'LHM - ExameFisico.m4a', mtimeMs: NOW - 600000 })],
  });

  // Falha persistente 500 -> NÃO deve travar cooldown
  const ctxFail = createVigiaContext({
    initialNowMs: NOW,
    foldersById,
    fetchResponses: [{ code: 500, text: 'Internal Error' }],
  });
  const rFail = ctxFail.sandbox.vigiarEntradaAudios({ agoraMs: NOW });
  assert.strictEqual(rFail.acao, 'falha_dispatch');
  assert.strictEqual(ctxFail.propsStore.VIGIA_LAST_DISPATCH_HASH, undefined);

  // Retry transiente 502 -> 429 -> 204 -> sucesso
  const ctxRetry = createVigiaContext({
    initialNowMs: NOW,
    foldersById,
    fetchResponses: [
      { code: 502, text: 'Bad Gateway' },
      { code: 429, text: 'Rate limited' },
      { code: 204, text: '' },
    ],
  });
  const rOk = ctxRetry.sandbox.vigiarEntradaAudios({ agoraMs: NOW });
  assert.strictEqual(rOk.acao, 'disparado');
  assert.strictEqual(ctxRetry.fetchCalls.length, 3);
  assert.ok(ctxRetry.propsStore.VIGIA_LAST_DISPATCH_HASH);
}

// ----------------------------------------------------------------------------
// CENÁRIO 6: setupTranscricoesTriggers limpa gatilhos antigos e instala vigia 10m + fallback 2h
// ----------------------------------------------------------------------------
{
  const ctx = createVigiaContext({
    existingTriggers: [
      { getHandlerFunction: () => 'vigiarEntradaAudios' },
      { getHandlerFunction: () => 'continuarProcessamentoTranscricoes' },
      { getHandlerFunction: () => 'triggerNaoRelacionado' },
    ],
  });
  ctx.sandbox.setupTranscricoesTriggers();
  assert.deepStrictEqual(ctx.deletedTriggers, ['vigiarEntradaAudios', 'continuarProcessamentoTranscricoes']);
  assert.deepStrictEqual(ctx.createdTriggers, [
    { handler: 'vigiarEntradaAudios', everyMinutes: 10 },
    { handler: 'processarNovasTranscricoes', everyHours: 2 },
  ]);
}

console.log('✅ Todos os 6 cenários do Vigia Híbrido + GitHubDispatch (automacao-transcricoes) passaram!');
