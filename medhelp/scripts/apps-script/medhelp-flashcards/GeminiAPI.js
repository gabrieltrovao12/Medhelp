// ============================================================
// INTEGRAÇÃO DE REDE COM O GEMINI API (V.L.A.E.G. Compliant)
// ============================================================

const GeminiAPI = {

  _buildUrl: function (model, apiKey) {
    return `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${apiKey}`;
  },

  _getSafetySettings: function () {
    return [
      { category: 'HARM_CATEGORY_HARASSMENT', threshold: 'BLOCK_NONE' },
      { category: 'HARM_CATEGORY_HATE_SPEECH', threshold: 'BLOCK_NONE' },
      { category: 'HARM_CATEGORY_SEXUALLY_EXPLICIT', threshold: 'BLOCK_NONE' },
      { category: 'HARM_CATEGORY_DANGEROUS_CONTENT', threshold: 'BLOCK_NONE' }
    ];
  },

  /**
   * Executa espera Exponential Backoff com Full Jitter respeitando o orçamento
   * global de tempo da execução. Retorna false caso o sleep estourasse o teto.
   *
   * @param {number} attempt
   * @param {number} globalStartTime
   * @param {number} maxExecutionTimeMs
   * @param {string} currentModel
   * @param {string} reasonLabel
   * @returns {boolean} true se dormiu e pode tentar novamente; false se deve escalar modelo
   */
  _aguardarBackoffComJitter: function (attempt, globalStartTime, maxExecutionTimeMs, currentModel, reasonLabel) {
    const BASE_DELAY_MS = 1000;
    const CAP_DELAY_MS = 60000;
    const tempCap = Math.min(CAP_DELAY_MS, BASE_DELAY_MS * Math.pow(2, attempt));
    const sleepMs = Math.random() * tempCap;

    if ((Date.now() - globalStartTime) + sleepMs >= maxExecutionTimeMs) {
      console.warn(`[MODEL CASCADE] Timeout iminente em backoff (${reasonLabel}) com "${currentModel}". Avançando.`);
      return false;
    }

    console.warn(`[${reasonLabel}] Modelo: ${currentModel} | Tentativa ${attempt}/${CONFIG.MAX_RETRIES} | Full Jitter: ${Math.round(sleepMs)}ms.`);
    Utilities.sleep(sleepMs);
    return true;
  },

  /**
   * Chamada iterativa com Exponential Backoff, Full Jitter, proteção de rede,
   * orçamento Wall-Clock compartilhado (tempoInicio) e Model Cascade.
   *
   * @param {Object} payload
   * @param {string} apiKey
   * @param {Object} [opts]
   * @param {number} [opts.tempoInicio] Timestamp (ms) de início do lote
   * @returns {{texto: string, modeloUtilizado: string}}
   */
  fetchWithRetry: function (payload, apiKey, opts) {
    opts = opts || {};
    const models = CONFIG.GEMINI_MODELS;
    const MAX_EXECUTION_TIME_MS = CONFIG.TEMPO_LIMITE_REDE_MS || 300000;
    const globalStartTime = opts.tempoInicio || Date.now();
    let lastError = null;

    for (let modelIdx = 0; modelIdx < models.length; modelIdx++) {
      const currentModel = models[modelIdx];
      const url = this._buildUrl(currentModel, apiKey);
      const options = {
        method: 'post',
        contentType: 'application/json',
        payload: JSON.stringify(payload),
        muteHttpExceptions: true
      };

      let attempt = 1;

      while (attempt <= CONFIG.MAX_RETRIES) {
        const elapsedMs = Date.now() - globalStartTime;
        if (elapsedMs >= MAX_EXECUTION_TIME_MS) {
          throw new Error(`Runtime Safety Timeout: Orçamento cronometrado (${elapsedMs}ms) excedeu o teto de ${MAX_EXECUTION_TIME_MS}ms. Último modelo: ${currentModel}.`);
        }

        let statusCode = 0;
        let responseText = '';
        let networkError = null;

        try {
          const response = UrlFetchApp.fetch(url, options);
          statusCode = response.getResponseCode();
          responseText = response.getContentText();
        } catch (fetchErr) {
          networkError = fetchErr;
        }

        if (networkError) {
          lastError = new Error(`Erro de rede em "${currentModel}": ${networkError.message}`);
          if (attempt >= CONFIG.MAX_RETRIES) {
            console.warn(`[REDE] Modelo "${currentModel}" esgotou ${CONFIG.MAX_RETRIES} tentativas (${networkError.message}).`);
            break;
          }
          if (!this._aguardarBackoffComJitter(attempt, globalStartTime, MAX_EXECUTION_TIME_MS, currentModel, `REDE: ${networkError.message}`)) {
            break;
          }
          attempt++;
          continue;
        }

        let jsonResponse;
        try {
          jsonResponse = JSON.parse(responseText);
        } catch (e) {
          jsonResponse = { error: { code: statusCode, message: responseText } };
        }

        const errorCode = (jsonResponse.error && jsonResponse.error.code) ? jsonResponse.error.code : statusCode;

        // --- Sucesso ---
        if (statusCode >= 200 && statusCode < 300) {
          const candidate = jsonResponse.candidates && jsonResponse.candidates[0];
          if (!candidate || !candidate.content || !candidate.content.parts || candidate.content.parts.length === 0) {
            const motivo = (jsonResponse.promptFeedback && jsonResponse.promptFeedback.blockReason) || (candidate && candidate.finishReason) || 'desconhecido';
            throw new Error(`Resposta vazia ou bloqueada (motivo: ${motivo}). Modelo: ${currentModel}`);
          }
          if (modelIdx > 0) {
            console.info(`[MODEL CASCADE] Sucesso com modelo de fallback: ${currentModel} (posição ${modelIdx + 1}/${models.length}).`);
          }
          return {
            texto: candidate.content.parts[0].text,
            modeloUtilizado: currentModel
          };
        }

        // --- Erros Fatais (payload ou credencial inválida) ---
        if (errorCode === 400 || errorCode === 401 || errorCode === 403) {
          throw new Error(`Erro Crítico [HTTP ${errorCode}]: Cancelamento imediato. Modelo: ${currentModel}. Detalhes: ${responseText.substring(0, 400)}`);
        }

        // --- Modelo não encontrado: avança imediatamente ---
        if (errorCode === 404) {
          console.warn(`[MODEL CASCADE] Modelo "${currentModel}" retornou 404. Avançando para o próximo.`);
          lastError = new Error(`Modelo "${currentModel}" não encontrado (404).`);
          break;
        }

        // --- Erros transientes (429, 5xx): backoff com Full Jitter ---
        if (errorCode === 429 || errorCode >= 500) {
          lastError = new Error(`HTTP ${errorCode} no modelo "${currentModel}": ${responseText.substring(0, 300)}`);

          if (attempt >= CONFIG.MAX_RETRIES) {
            console.warn(`[MODEL CASCADE] Modelo "${currentModel}" esgotou ${CONFIG.MAX_RETRIES} tentativas (HTTP ${errorCode}).`);
            break;
          }

          if (!this._aguardarBackoffComJitter(attempt, globalStartTime, MAX_EXECUTION_TIME_MS, currentModel, `HTTP ${errorCode}`)) {
            break;
          }
          attempt++;
        } else {
          lastError = new Error(`Erro não-transiente [HTTP ${errorCode}] no modelo "${currentModel}": ${responseText.substring(0, 300)}`);
          break;
        }
      }
    }

    throw new Error(`[MODEL CASCADE FALHA TOTAL] Todos os ${models.length} modelos falharam (${models.join(', ')}). Último erro: ${lastError ? lastError.message : 'desconhecido'}.`);
  },

  /**
   * Gera flashcards a partir de texto markdown de resumos usando system_instruction isolada.
   *
   * @param {string} textoBruto
   * @param {string} disciplina
   * @param {string} apiKey
   * @param {Object} [opts]
   * @returns {{texto: string, modeloUtilizado: string}}
   */
  gerarApenasTexto: function (textoBruto, disciplina, apiKey, opts) {
    const payload = {
      system_instruction: { parts: [{ text: PROMPTS.buildSystemPromptResumos(disciplina) }] },
      contents: [{ parts: [{ text: PROMPTS.buildUserPromptResumos(textoBruto) }] }],
      generationConfig: { temperature: 0.3, maxOutputTokens: 8192, topP: 0.9 },
      safetySettings: this._getSafetySettings()
    };
    return this.fetchWithRetry(payload, apiKey, opts);
  },

  /**
   * Gera flashcards a partir de extração em PDF de tutoria usando system_instruction isolada.
   *
   * @param {string} pdfBase64
   * @param {string} nomeArquivo
   * @param {number} limiteCards
   * @param {string} apiKey
   * @param {Object} [opts]
   * @returns {{texto: string, modeloUtilizado: string}}
   */
  gerarComPDF: function (pdfBase64, nomeArquivo, limiteCards, apiKey, opts) {
    const payload = {
      system_instruction: { parts: [{ text: PROMPTS.buildSystemPromptTutoria(nomeArquivo, limiteCards) }] },
      contents: [{
        parts: [
          { inline_data: { mime_type: 'application/pdf', data: pdfBase64 } },
          { text: PROMPTS.buildUserPromptTutoria(nomeArquivo) }
        ]
      }],
      generationConfig: { temperature: 0.3, maxOutputTokens: 8192, topP: 0.9 },
      safetySettings: this._getSafetySettings()
    };
    return this.fetchWithRetry(payload, apiKey, opts);
  }
};
