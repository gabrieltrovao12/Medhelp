// ============================================================================
// MEDHELP — VARREDURA RECURSIVA E DETERMINÍSTICA DO GOOGLE DRIVE
// ============================================================================

const MIME_GOOGLE_FOLDER = 'application/vnd.google-apps.folder';
const MIME_GOOGLE_SHORTCUT = 'application/vnd.google-apps.shortcut';
const MIME_GOOGLE_DOC = 'application/vnd.google-apps.document';
const MIME_GOOGLE_SLIDES = 'application/vnd.google-apps.presentation';
const MIME_GOOGLE_SHEETS = 'application/vnd.google-apps.spreadsheet';
const MIME_GOOGLE_FORM = 'application/vnd.google-apps.form';

const SINGLE_EXT_RE = /\.(pdf|pptx|ppt|docx|doc|xlsx|xls|csv|png|jpe?g|webp|gif|svg|apkg|zip|txt|md)$/i;
const CHAINED_EXT_RE = /(?:\.(?:pdf|pptx|ppt|docx|doc|xlsx|xls|csv|png|jpe?g|webp|gif|svg|apkg|zip|txt|md))+$/i;

/**
 * Normaliza texto para Unicode NFC (evita acentos decompostos NFD vindos do macOS/iPad).
 * @param {string} valor
 * @returns {string}
 */
function normalizarTextoNFC(valor) {
  const txt = String(valor || '').trim();
  return typeof txt.normalize === 'function' ? txt.normalize('NFC') : txt;
}

/**
 * Verifica se o tempo decorrido ultrapassou a janela segura de 4.5 minutos.
 * @param {number} tempoInicio
 */
function verificarJanelaTempo(tempoInicio) {
  if (Date.now() - tempoInicio >= CATALOGO_CONFIG.MAX_EXECUTION_MS) {
    const err = new Error('Janela preventiva de 4.5 min atingida durante varredura do Drive.');
    err.code = 'TIMEOUT_PREVENTIVO';
    throw err;
  }
}

/**
 * Retorna true caso o arquivo/pasta deva ser ocultado do catálogo público.
 * @param {string} nome
 * @returns {boolean}
 */
function deveIgnorarItem(nome) {
  const limpo = normalizarTextoNFC(nome);
  if (!limpo) return true;

  const lower = limpo.toLowerCase();
  for (let i = 0; i < CATALOGO_CONFIG.IGNORED_PREFIXES.length; i++) {
    if (lower.startsWith(CATALOGO_CONFIG.IGNORED_PREFIXES[i])) return true;
  }
  return CATALOGO_CONFIG.IGNORED_EXACT_NAMES.indexOf(lower) !== -1;
}

/**
 * Ordenação natural pt-BR (ex: "Problema 2" antes de "Problema 10").
 */
function compararNomesNatural(a, b) {
  return String(a.nome || '').localeCompare(String(b.nome || ''), 'pt-BR', {
    numeric: true,
    sensitivity: 'base'
  });
}

/**
 * Constrói URL canônica de pasta do Drive (sem /u/0/ ou /u/1/).
 * @param {string|null} folderId
 * @returns {string|null}
 */
function construirUrlPastaDrive(folderId) {
  return folderId ? `https://drive.google.com/drive/folders/${folderId}` : null;
}

/**
 * Extrai a extensão final real e limpa extensões encadeadas do título (ex: "Aula.docx.pdf" -> "Aula").
 * @param {string} nomeOriginal
 * @returns {{ nomeLimpo: string, extFinal: string }}
 */
function _extrairNomeSemExtensoes(nomeOriginal) {
  const rawName = normalizarTextoNFC(nomeOriginal || 'Arquivo') || 'Arquivo';
  const lastExtMatch = rawName.match(SINGLE_EXT_RE);
  const extFinal = lastExtMatch ? lastExtMatch[1].toUpperCase() : '';
  const semExtensoes = rawName.replace(CHAINED_EXT_RE, '').trim();
  return {
    nomeLimpo: semExtensoes || rawName,
    extFinal: extFinal
  };
}

/**
 * Trata documentos nativos do Google Workspace (Docs, Slides, Sheets) com exportação PDF direta.
 */
function _classificarGoogleWorkspaceNativo(fileId, nomeLimpo, mimeType) {
  const mapa = {};
  mapa[MIME_GOOGLE_DOC] = { slug: 'document', ext: 'DOC', categoria: 'doc' };
  mapa[MIME_GOOGLE_SLIDES] = { slug: 'presentation', ext: 'SLIDE', categoria: 'slide' };
  mapa[MIME_GOOGLE_SHEETS] = { slug: 'spreadsheets', ext: 'PLANILHA', categoria: 'planilha' };

  const spec = mapa[mimeType];
  if (!spec) return null;

  return {
    nomeLimpo: nomeLimpo,
    ext: spec.ext,
    categoria: spec.categoria,
    urlAbrir: `https://docs.google.com/${spec.slug}/d/${fileId}/view`,
    urlBaixar: `https://docs.google.com/${spec.slug}/d/${fileId}/export?format=pdf`
  };
}

/**
 * Classifica tipo visual, badge curto e URLs de Abrir / Baixar para um arquivo.
 * @param {string} fileId
 * @param {string} nomeOriginal
 * @param {string} mimeType
 * @returns {{ nomeLimpo: string, ext: string, categoria: string, urlAbrir: string, urlBaixar: string }}
 */
function classificarArquivoDrive(fileId, nomeOriginal, mimeType) {
  const extraido = _extrairNomeSemExtensoes(nomeOriginal);
  const nativo = _classificarGoogleWorkspaceNativo(fileId, extraido.nomeLimpo, mimeType);
  if (nativo) return nativo;

  const extRaw = extraido.extFinal;
  const mimeLower = String(mimeType || '').toLowerCase();
  let categoria = 'arquivo';
  let ext = extRaw || 'ARQ';

  if (mimeLower === 'application/pdf' || extRaw === 'PDF') {
    categoria = 'pdf';
    ext = 'PDF';
  } else if (mimeLower.startsWith('image/') || ['PNG', 'JPG', 'JPEG', 'WEBP', 'SVG'].indexOf(extRaw) !== -1) {
    categoria = 'imagem';
    ext = extRaw === 'JPEG' ? 'JPG' : (extRaw || 'IMG');
  } else if (mimeLower.indexOf('presentation') !== -1 || mimeLower.indexOf('powerpoint') !== -1 || extRaw === 'PPTX' || extRaw === 'PPT') {
    categoria = 'slide';
    ext = extRaw || 'SLIDE';
  } else if (mimeLower.indexOf('word') !== -1 || mimeLower.indexOf('document') !== -1 || extRaw === 'DOCX' || extRaw === 'DOC') {
    categoria = 'doc';
    ext = extRaw || 'DOC';
  } else if (mimeLower.indexOf('spreadsheet') !== -1 || mimeLower.indexOf('excel') !== -1 || ['XLSX', 'XLS', 'CSV'].indexOf(extRaw) !== -1) {
    categoria = 'planilha';
    ext = extRaw || 'XLSX';
  }

  return {
    nomeLimpo: extraido.nomeLimpo,
    ext: ext,
    categoria: categoria,
    urlAbrir: `https://drive.google.com/file/d/${fileId}/view`,
    urlBaixar: `https://drive.google.com/uc?export=download&id=${fileId}`
  };
}

/**
 * Converte um File do DriveApp em objeto serializável de metadados leves.
 * @param {GoogleAppsScript.Drive.File} fileObj
 * @param {string} [overrideName]
 * @returns {Object|null}
 */
function extrairMetadadosArquivo(fileObj, overrideName) {
  const mimeType = fileObj.getMimeType();
  if (mimeType === MIME_GOOGLE_FORM || mimeType === MIME_GOOGLE_FOLDER) return null;

  const nomeOriginal = normalizarTextoNFC(overrideName || fileObj.getName() || '');
  if (deveIgnorarItem(nomeOriginal)) return null;

  const fileId = fileObj.getId();
  const info = classificarArquivoDrive(fileId, nomeOriginal, mimeType);
  const tamanhoBytes = Number(fileObj.getSize() || 0);
  const isNativeGoogle = mimeType.indexOf('application/vnd.google-apps.') === 0;

  if (!isNativeGoogle && tamanhoBytes === 0) {
    console.warn(`[AVISO ARQUIVO 0 BYTES] "${nomeOriginal}" (${fileId}) está com 0 bytes no Drive.`);
  }

  const updatedDate = fileObj.getLastUpdated();
  return {
    id: fileId,
    nome: info.nomeLimpo,
    nomeOriginal: nomeOriginal,
    ext: info.ext,
    categoria: info.categoria,
    tamanhoBytes: tamanhoBytes,
    atualizadoEm: updatedDate ? updatedDate.toISOString() : null,
    urlAbrir: info.urlAbrir,
    urlBaixar: info.urlBaixar
  };
}

/**
 * Coleta arquivos diretos e atalhos da pasta atual.
 */
function _coletarArquivosDaPasta(folder, depth, visitedMap, tempoInicio, incluirSubpastas, arquivos, subpastas) {
  const filesIt = folder.getFiles();
  while (filesIt.hasNext()) {
    verificarJanelaTempo(tempoInicio);
    const item = filesIt.next();
    if (item.isTrashed() || deveIgnorarItem(item.getName())) continue;

    if (item.getMimeType() === MIME_GOOGLE_SHORTCUT) {
      _processarAtalhoDrive(item, depth, visitedMap, tempoInicio, incluirSubpastas, arquivos, subpastas);
      continue;
    }

    const meta = extrairMetadadosArquivo(item);
    if (meta) arquivos.push(meta);
  }
}

/**
 * Coleta subpastas filhas recursivamente respeitando MAX_DEPTH e proteção anti-ciclo.
 */
function _coletarSubpastasFilhas(folder, depth, visitedMap, tempoInicio, subpastas) {
  const foldersIt = folder.getFolders();
  while (foldersIt.hasNext()) {
    verificarJanelaTempo(tempoInicio);
    const sub = foldersIt.next();
    const subId = sub.getId();
    const subNome = normalizarTextoNFC(sub.getName() || '');
    if (sub.isTrashed() || deveIgnorarItem(subNome) || visitedMap[subId]) continue;

    const resultadoSub = escanearNodoPasta(subId, depth + 1, visitedMap, tempoInicio, true);
    subpastas.push({
      id: subId,
      nome: subNome,
      driveId: subId,
      driveUrl: construirUrlPastaDrive(subId),
      totalArquivos: resultadoSub.totalArquivos,
      arquivos: resultadoSub.arquivos,
      subpastas: resultadoSub.subpastas
    });
  }
}

/**
 * Escaneia arquivos diretos (e opcionalmente subpastas recursivas) de uma pasta do Drive.
 */
function escanearNodoPasta(folderId, depth, visitedMap, tempoInicio, incluirSubpastas) {
  verificarJanelaTempo(tempoInicio);

  const folder = DriveApp.getFolderById(folderId);
  const nextVisited = Object.assign({}, visitedMap);
  nextVisited[folderId] = true;

  const arquivos = [];
  const subpastas = [];

  _coletarArquivosDaPasta(folder, depth, nextVisited, tempoInicio, incluirSubpastas, arquivos, subpastas);

  if (incluirSubpastas && depth < CATALOGO_CONFIG.MAX_DEPTH) {
    _coletarSubpastasFilhas(folder, depth, nextVisited, tempoInicio, subpastas);
  }

  arquivos.sort(compararNomesNatural);
  subpastas.sort(compararNomesNatural);

  let totalArquivos = arquivos.length;
  for (let i = 0; i < subpastas.length; i++) {
    totalArquivos += subpastas[i].totalArquivos;
  }

  return { arquivos: arquivos, subpastas: subpastas, totalArquivos: totalArquivos };
}

/**
 * Resolve atalhos do Google Drive sem risco de loop cíclico ou quebra por alvo removido.
 */
function _processarAtalhoDrive(shortcutItem, depth, visitedMap, tempoInicio, incluirSubpastas, arquivos, subpastas) {
  try {
    const targetId = shortcutItem.getTargetId();
    const targetMime = shortcutItem.getTargetMimeType();
    const shortcutName = normalizarTextoNFC(shortcutItem.getName() || '');
    if (!targetId || deveIgnorarItem(shortcutName)) return;

    if (targetMime === MIME_GOOGLE_FOLDER) {
      if (!incluirSubpastas || depth >= CATALOGO_CONFIG.MAX_DEPTH || visitedMap[targetId]) return;
      const resultadoSub = escanearNodoPasta(targetId, depth + 1, visitedMap, tempoInicio, true);
      subpastas.push({
        id: targetId,
        nome: shortcutName,
        driveId: targetId,
        driveUrl: construirUrlPastaDrive(targetId),
        totalArquivos: resultadoSub.totalArquivos,
        arquivos: resultadoSub.arquivos,
        subpastas: resultadoSub.subpastas
      });
      return;
    }

    const targetFile = DriveApp.getFileById(targetId);
    if (targetFile.isTrashed()) return;
    const meta = extrairMetadadosArquivo(targetFile, shortcutName);
    if (meta) arquivos.push(meta);
  } catch (e) {
    console.warn(`[ATALHO IGNORADO] "${shortcutItem.getName()}": ${e.message}`);
  }
}

/**
 * Calcula hash SHA-256 hexadecimal determinístico em UTF-8.
 * @param {string} texto
 * @returns {string}
 */
function calcularSha256Hex(texto) {
  const digest = Utilities.computeDigest(
    Utilities.DigestAlgorithm.SHA_256,
    texto,
    Utilities.Charset.UTF_8
  );
  const hexParts = [];
  for (let i = 0; i < digest.length; i++) {
    const byteVal = digest[i] < 0 ? digest[i] + 256 : digest[i];
    hexParts.push((byteVal < 16 ? '0' : '') + byteVal.toString(16));
  }
  return hexParts.join('');
}

/**
 * Executa a varredura completa dos 4 blocos configurados.
 * Qualquer falha de acesso a uma pasta aborta a publicação para nunca gravar catálogo parcial.
 */
function escanearCatalogoCompleto(tempoInicio) {
  const blocosResultado = [];
  let totalGlobal = 0;

  for (let b = 0; b < CATALOGO_CONFIG.BLOCOS.length; b++) {
    verificarJanelaTempo(tempoInicio);
    const blocoCfg = CATALOGO_CONFIG.BLOCOS[b];

    let arquivosRaiz = [];
    if (blocoCfg.driveId) {
      const raizScan = escanearNodoPasta(blocoCfg.driveId, 0, {}, tempoInicio, false);
      arquivosRaiz = raizScan.arquivos;
      totalGlobal += arquivosRaiz.length;
    }

    const pastasResultado = [];
    for (let p = 0; p < blocoCfg.pastas.length; p++) {
      const pastaCfg = blocoCfg.pastas[p];
      const nodo = escanearNodoPasta(pastaCfg.driveId, 1, {}, tempoInicio, true);
      totalGlobal += nodo.totalArquivos;

      pastasResultado.push({
        id: pastaCfg.id,
        nome: pastaCfg.nome,
        driveId: pastaCfg.driveId,
        driveUrl: construirUrlPastaDrive(pastaCfg.driveId),
        totalArquivos: nodo.totalArquivos,
        arquivos: nodo.arquivos,
        subpastas: nodo.subpastas
      });
    }

    blocosResultado.push({
      id: blocoCfg.id,
      nome: blocoCfg.nome,
      nomeCurto: blocoCfg.nomeCurto,
      driveId: blocoCfg.driveId,
      driveUrl: construirUrlPastaDrive(blocoCfg.driveId),
      arquivosRaiz: arquivosRaiz,
      pastas: pastasResultado
    });
  }

  return {
    blocos: blocosResultado,
    totalArquivos: totalGlobal,
    hash: calcularSha256Hex(JSON.stringify(blocosResultado))
  };
}
