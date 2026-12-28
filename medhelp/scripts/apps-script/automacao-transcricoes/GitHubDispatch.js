// ============================================================================
// AUTOMACAO TRANSCRICOES — DISPARADOR GITHUB ACTIONS (REPOSITORY_DISPATCH — FASE 2)
// ============================================================================
//
// Aciona `.github/workflows/transcribe_aulas.yml` (`transcribe_worker.py`) quando o
// Vigia detecta aulas estabilizadas (>= 5 min) em `Entrada - UNDB` / `Entrada - CEUMA`.
//
// Blindagem para repositório público (Decisão D9):
//   `client_payload` transmite exclusivamente `{ origem, turmas }`, sem jamais
//   enviar nomes de arquivos, IDs de pastas do Google Drive ou dados clínicos.
// ============================================================================

const GitHubDispatch = {
  /**
   * Obtém o Personal Access Token do GitHub salvo nas ScriptProperties.
   * @returns {string}
   */
  _obterGitHubToken: function() {
    const props = PropertiesService.getScriptProperties();
    return String(props.getProperty('GITHUB_TOKEN') || '').trim();
  },

  /**
   * Constrói a URL do endpoint `dispatches` da GitHub REST API.
   * @returns {string}
   */
  _construirUrlDispatches: function() {
    const gh = CONFIG.GITHUB_DISPATCH;
    return `https://api.github.com/repos/${encodeURIComponent(gh.OWNER)}/${encodeURIComponent(gh.REPO)}/dispatches`;
  },

  /**
   * Exponential Backoff com Full Jitter respeitando o orçamento de tempo do GAS.
   *
   * @param {number} tentativa (0-indexed)
   * @param {number|null} tempoInicio
   * @returns {boolean}
   */
  _aguardarBackoff: function(tentativa, tempoInicio) {
    const gh = CONFIG.GITHUB_DISPATCH;
    const tetoMs = (gh.INITIAL_BACKOFF_MS || 1200) * Math.pow(2, tentativa);
    const esperaMs = Math.max(350, Math.round(Math.random() * tetoMs));

    if (tempoInicio && (Date.now() - tempoInicio + esperaMs) > CONFIG.TEMPO_LIMITE_REDE_MS) {
      return false;
    }

    Utilities.sleep(esperaMs);
    return true;
  },

  /**
   * Dispara `repository_dispatch` (`transcribe_aulas`) para as turmas com aulas
   * estabilizadas aguardando transcrição.
   *
   * @param {string[]} turmasElegiveis - Ex.: ['UNDB'] ou ['UNDB', 'CEUMA']
   * @param {Object} [opcoes]
   * @param {number} [opcoes.tempoInicio]
   * @returns {{ disparado: boolean, statusHttp: number|null, motivo: string }}
   */
  dispararTranscribeAulas: function(turmasElegiveis, opcoes) {
    const listaTurmas = Array.isArray(turmasElegiveis)
      ? Array.from(new Set(turmasElegiveis.filter(Boolean)))
      : [];

    if (listaTurmas.length === 0) {
      return {
        disparado: false,
        statusHttp: null,
        motivo: 'Nenhuma turma com aulas estabilizadas para transcrever.'
      };
    }

    const token = this._obterGitHubToken();
    if (!token) {
      console.warn(
        '[GITHUB DISPATCH AVISO] GITHUB_TOKEN não configurado nas ScriptProperties do automacao-transcricoes. ' +
        'Configure o token (Contents: Read & Write em gabrieltrovao12/Medhelp) para ativar o disparo automático.'
      );
      return {
        disparado: false,
        statusHttp: null,
        motivo: 'GITHUB_TOKEN ausente nas ScriptProperties.'
      };
    }

    const gh = CONFIG.GITHUB_DISPATCH;
    const maxRetries = typeof gh.MAX_RETRIES === 'number' ? gh.MAX_RETRIES : 3;
    const tempoInicio = opcoes && opcoes.tempoInicio ? opcoes.tempoInicio : null;
    const url = this._construirUrlDispatches();

    const bodyPayload = {
      event_type: gh.EVENT_TRANSCRIBE || 'transcribe_aulas',
      client_payload: {
        origem: 'automacao-transcricoes-vigia',
        turmas: listaTurmas
      }
    };

    const reqOptions = {
      method: 'post',
      contentType: 'application/json; charset=utf-8',
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28',
        'User-Agent': 'Medhelp-Transcricoes-AppsScript/2.0'
      },
      payload: JSON.stringify(bodyPayload),
      muteHttpExceptions: true
    };

    for (let tentativa = 0; tentativa <= maxRetries; tentativa++) {
      try {
        const resp = UrlFetchApp.fetch(url, reqOptions);
        const code = resp.getResponseCode();

        if (code === 204 || (code >= 200 && code < 300)) {
          console.log(
            `[GITHUB DISPATCH] Evento "${bodyPayload.event_type}" disparado com sucesso ` +
            `(HTTP ${code}) para turma(s): ${listaTurmas.join(', ')}.`
          );
          return {
            disparado: true,
            statusHttp: code,
            motivo: 'Dispatch aceito pelo GitHub Actions.'
          };
        }

        if (code === 401 || code === 403 || code === 404) {
          console.error(
            `[GITHUB DISPATCH ERRO] GitHub recusou o dispatch (HTTP ${code}). ` +
            'Verifique se o GITHUB_TOKEN possui escopo Contents: Read & Write em gabrieltrovao12/Medhelp.'
          );
          return {
            disparado: false,
            statusHttp: code,
            motivo: `Permissão/repositório recusado pelo GitHub (HTTP ${code}).`
          };
        }

        const ehTransitorio = (code === 429 || code === 500 || code === 502 || code === 503 || code === 504);
        if (!ehTransitorio || tentativa === maxRetries) {
          const snippet = (resp.getContentText('UTF-8') || '').slice(0, 180);
          console.error(`[GITHUB DISPATCH ERRO] Falha HTTP ${code} ao acionar transcribe_aulas: ${snippet}`);
          return {
            disparado: false,
            statusHttp: code,
            motivo: `HTTP ${code}`
          };
        }

        console.warn(`[GITHUB DISPATCH RETRY] HTTP ${code} na tentativa ${tentativa + 1}/${maxRetries + 1}.`);
      } catch (netErr) {
        if (tentativa === maxRetries) {
          console.error(`[GITHUB DISPATCH ERRO] Exceção de rede após ${maxRetries + 1} tentativas: ${netErr.message}`);
          return {
            disparado: false,
            statusHttp: null,
            motivo: netErr.message
          };
        }
        console.warn(`[GITHUB DISPATCH REDE] Exceção na tentativa ${tentativa + 1}: ${netErr.message}`);
      }

      if (!this._aguardarBackoff(tentativa, tempoInicio)) {
        console.warn('[GITHUB DISPATCH AVISO] Orçamento de tempo esgotado para novas tentativas.');
        break;
      }
    }

    return {
      disparado: false,
      statusHttp: null,
      motivo: 'Tentativas de dispatch esgotadas.'
    };
  }
};
