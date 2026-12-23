// ============================================================================
// MEDHELP — PUBLICADOR GITHUB CONTENTS API (IDEMPOTENTE + BACKOFF + UTF-8)
// ============================================================================

/**
 * Aguarda backoff exponencial com Full Jitter antes de nova tentativa de rede.
 * @param {number} tentativa (0-indexed)
 */
function _aguardarBackoffGitHub(tentativa) {
  const teto = CATALOGO_CONFIG.API_INITIAL_BACKOFF_MS * Math.pow(2, tentativa);
  const esperaMs = Math.max(400, Math.round(Math.random() * teto));
  Utilities.sleep(esperaMs);
}

/**
 * Constrói a URL da GitHub Contents API para o arquivo configurado.
 * @param {boolean} [incluirRef=false]
 * @returns {string}
 */
function _construirUrlGitHubContents(incluirRef) {
  const gh = CATALOGO_CONFIG.GITHUB;
  const encodedPath = gh.FILE_PATH.split('/').map(encodeURIComponent).join('/');
  const base = `https://api.github.com/repos/${encodeURIComponent(gh.OWNER)}/${encodeURIComponent(gh.REPO)}/contents/${encodedPath}`;
  return incluirRef ? `${base}?ref=${encodeURIComponent(gh.BRANCH)}` : base;
}

/**
 * Executa requisição HTTP contra a API do GitHub com Exponential Backoff em falhas transitórias.
 * @param {string} url
 * @param {Object} options
 * @param {string} token
 * @returns {{ code: number, bodyText: string }}
 */
function _requisitarGitHubComRetry(url, options, token) {
  const baseHeaders = {
    Authorization: `Bearer ${token}`,
    Accept: 'application/vnd.github+json',
    'X-GitHub-Api-Version': '2022-11-28',
    'User-Agent': 'Medhelp-Catalogo-AppsScript/1.0'
  };

  const reqOptions = Object.assign({}, options, {
    headers: Object.assign({}, baseHeaders, options.headers || {}),
    muteHttpExceptions: true
  });

  let ultimoErro = null;
  for (let tentativa = 0; tentativa <= CATALOGO_CONFIG.API_MAX_RETRIES; tentativa++) {
    try {
      const resp = UrlFetchApp.fetch(url, reqOptions);
      const code = resp.getResponseCode();
      const bodyText = resp.getContentText('UTF-8');

      const ehTransitorio = code === 429 || code === 500 || code === 502 || code === 503 || code === 504;
      if (!ehTransitorio || tentativa === CATALOGO_CONFIG.API_MAX_RETRIES) {
        return { code: code, bodyText: bodyText };
      }

      console.warn(`[GITHUB RETRY] HTTP ${code} na tentativa ${tentativa + 1}. Aguardando backoff...`);
    } catch (netErr) {
      ultimoErro = netErr;
      if (tentativa === CATALOGO_CONFIG.API_MAX_RETRIES) {
        throw new Error(`Falha de rede ao acessar GitHub API: ${netErr.message}`);
      }
      console.warn(`[GITHUB REDE] Exceção na tentativa ${tentativa + 1}: ${netErr.message}`);
    }
    _aguardarBackoffGitHub(tentativa);
  }

  throw ultimoErro || new Error('Falha inesperada na comunicação com GitHub API.');
}

/**
 * Consulta o arquivo atual no GitHub para obter o blob SHA e o hash lógico remoto (se existir).
 * @param {string} token
 * @returns {{ exists: boolean, sha: string|null, remoteHash: string|null }}
 */
function obterEstadoArquivoGitHub(token) {
  const url = _construirUrlGitHubContents(true);
  const resp = _requisitarGitHubComRetry(url, { method: 'get' }, token);

  if (resp.code === 404) {
    return { exists: false, sha: null, remoteHash: null };
  }
  if (resp.code === 401 || resp.code === 403) {
    const authErr = new Error(`GitHub recusou autenticação (HTTP ${resp.code}). Verifique o GITHUB_TOKEN.`);
    authErr.code = 'GITHUB_AUTH_ERROR';
    throw authErr;
  }
  if (resp.code < 200 || resp.code >= 300) {
    throw new Error(`Erro ao ler estado remoto no GitHub (HTTP ${resp.code}): ${resp.bodyText.slice(0, 240)}`);
  }

  const parsed = JSON.parse(resp.bodyText);
  let remoteHash = null;
  if (parsed && parsed.content) {
    try {
      const cleanB64 = String(parsed.content).replace(/\s+/g, '');
      const jsonRemoto = Utilities.newBlob(Utilities.base64Decode(cleanB64)).getDataAsString('UTF-8');
      const objRemoto = JSON.parse(jsonRemoto);
      remoteHash = objRemoto && objRemoto.sincronizado ? (objRemoto.hash || null) : null;
    } catch (_) {
      remoteHash = null;
    }
  }

  return { exists: true, sha: parsed.sha || null, remoteHash: remoteHash };
}

/**
 * Monta o corpo JSON da operação PUT na GitHub Contents API.
 */
function _montarPayloadCommitGitHub(base64Content, estadoRemoto) {
  const gh = CATALOGO_CONFIG.GITHUB;
  const bodyPut = {
    message: gh.COMMIT_MESSAGE,
    content: base64Content,
    branch: gh.BRANCH,
    committer: {
      name: gh.COMMITTER_NAME,
      email: gh.COMMITTER_EMAIL
    }
  };
  if (estadoRemoto.exists && estadoRemoto.sha) {
    bodyPut.sha = estadoRemoto.sha;
  }
  return bodyPut;
}

/**
 * Envia requisição PUT de commit de arquivo na GitHub Contents API.
 */
function _enviarPutGitHub(putUrl, base64Content, estadoRemoto, token) {
  const bodyPut = _montarPayloadCommitGitHub(base64Content, estadoRemoto);
  return _requisitarGitHubComRetry(
    putUrl,
    {
      method: 'put',
      contentType: 'application/json; charset=utf-8',
      payload: JSON.stringify(bodyPut)
    },
    token
  );
}

/**
 * Publica `materiais-data.json` no GitHub Pages com suporte a retry automático em HTTP 409 (Conflict).
 *
 * @param {Object} payloadCatalogo
 * @param {string} token
 * @param {boolean} [forcar=false]
 * @returns {{ publicado: boolean, commitSha: string|null, motivo: string }}
 */
function publicarCatalogoNoGitHub(payloadCatalogo, token, forcar) {
  const jsonFinal = JSON.stringify(payloadCatalogo, null, 2) + '\n';
  const base64Content = Utilities.base64Encode(jsonFinal, Utilities.Charset.UTF_8);
  const putUrl = _construirUrlGitHubContents(false);

  for (let tentativa = 0; tentativa < 3; tentativa++) {
    const estadoRemoto = obterEstadoArquivoGitHub(token);

    if (!forcar && estadoRemoto.remoteHash && estadoRemoto.remoteHash === payloadCatalogo.hash) {
      return { publicado: false, commitSha: null, motivo: 'Hash remoto idêntico ao Drive (nenhum commit necessário).' };
    }

    const resp = _enviarPutGitHub(putUrl, base64Content, estadoRemoto, token);
    if (resp.code === 200 || resp.code === 201) {
      const resultado = JSON.parse(resp.bodyText);
      return {
        publicado: true,
        commitSha: resultado && resultado.commit ? resultado.commit.sha : null,
        motivo: 'Catálogo atualizado no GitHub Pages com sucesso.'
      };
    }

    if (resp.code === 409 && tentativa < 2) {
      console.warn('[GITHUB 409] Conflito de SHA detectado; recarregando SHA remoto...');
      _aguardarBackoffGitHub(tentativa);
      continue;
    }

    if (resp.code === 401 || resp.code === 403) {
      const authErr = new Error(`Permissão negada ao gravar no GitHub (HTTP ${resp.code}). Confira escopo de escrita do token.`);
      authErr.code = 'GITHUB_AUTH_ERROR';
      throw authErr;
    }

    throw new Error(`Falha ao gravar no GitHub (HTTP ${resp.code}): ${resp.bodyText.slice(0, 280)}`);
  }

  throw new Error('Não foi possível resolver conflito HTTP 409 após 3 tentativas.');
}
