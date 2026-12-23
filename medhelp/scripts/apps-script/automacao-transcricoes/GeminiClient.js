/**
 * GeminiClient.js
 * Gerencia a comunicação com a API do Google Gemini com:
 *  - Loop iterativo de cascata de modelos (sem reset de relógio na troca de modelo)
 *  - Orçamento Wall-Clock compartilhado com o orquestrador (tempoInicio)
 *  - Exponential Backoff com Full Jitter para HTTP 429, 5xx e falhas de rede/DNS
 *  - safetySettings BLOCK_NONE para evitar falsos bloqueios em conteúdo médico
 */

/**
 * Configurações de segurança permissivas para conteúdo acadêmico médico
 * (psiquiatria, ginecologia/obstetrícia, urologia, trauma, toxicologia).
 * @returns {Array<{category: string, threshold: string}>}
 */
function getGeminiSafetySettings() {
  return [
    { category: 'HARM_CATEGORY_HARASSMENT',        threshold: 'BLOCK_NONE' },
    { category: 'HARM_CATEGORY_HATE_SPEECH',       threshold: 'BLOCK_NONE' },
    { category: 'HARM_CATEGORY_SEXUALLY_EXPLICIT', threshold: 'BLOCK_NONE' },
    { category: 'HARM_CATEGORY_DANGEROUS_CONTENT', threshold: 'BLOCK_NONE' }
  ];
}

/**
 * Executa a chamada HTTP à Gemini API de forma iterativa através da cadeia de modelos
 * (`CONFIG.MODELO_GEMINI` + `CONFIG.MODELOS_FALLBACK`), com Exponential Backoff + Full Jitter
 * para falhas transientes (HTTP 429, 500, 502, 503, 504 e exceções de rede do UrlFetchApp).
 *
 * @param {string} url Endpoint HTTP REST da API do Gemini (com modelo primário).
 * @param {Object} payload Configuração nativa JSON do prompt do LLM.
 * @param {Object} [opts]
 * @param {number} [opts.tempoInicio] Timestamp (ms) de início do lote para controle real de Wall-Clock.
 * @returns {{json: Object, modeloUtilizado: string}} Resposta JSON e modelo efetivo.
 */
function fetchGeminiWithResilience(url, payload, opts) {
  opts = opts || {};
  const globalStartTime = opts.tempoInicio || Date.now();
  const MAX_EXECUTION_TIME_MS = CONFIG.TEMPO_LIMITE_REDE_MS || 300000;
  const BASE_DELAY_MS = 1000;
  const CAP_DELAY_MS = 60000;
  const maxRetries = CONFIG.MAX_RETRIES || 4;

  const modelos = [CONFIG.MODELO_GEMINI].concat(CONFIG.MODELOS_FALLBACK || []);
  const options = {
    method: 'post',
    contentType: 'application/json',
    payload: JSON.stringify(payload),
    muteHttpExceptions: true
  };

  let lastError = null;

  for (let modelIdx = 0; modelIdx < modelos.length; modelIdx++) {
    const modeloAtivo = modelos[modelIdx];
    const activeUrl = url.replace(/models\/[^:]+:/, `models/${modeloAtivo}:`);

    if (modelIdx > 0) {
      console.log(`[FALLBACK ${modelIdx}/${modelos.length - 1}] Escalando para: ${modeloAtivo}`);
    }

    let attempt = 1;

    while (attempt <= maxRetries) {
      const elapsedBefore = Date.now() - globalStartTime;
      if (elapsedBefore >= MAX_EXECUTION_TIME_MS) {
        throw new Error(`Runtime Safety Timeout: Orçamento cronometrado (${elapsedBefore}ms) atingiu o teto de ${MAX_EXECUTION_TIME_MS}ms. Último modelo: ${modeloAtivo}.`);
      }

      let statusCode = 0;
      let responseText = '';
      let networkError = null;

      try {
        const response = UrlFetchApp.fetch(activeUrl, options);
        statusCode = response.getResponseCode();
        responseText = response.getContentText();
      } catch (fetchErr) {
        networkError = fetchErr;
      }

      // Falha de rede / DNS / socket timeout do UrlFetchApp — tratar como transiente
      if (networkError) {
        lastError = new Error(`Erro de rede em "${modeloAtivo}": ${networkError.message}`);
        if (attempt >= maxRetries) {
          console.warn(`[REDE] ${maxRetries} tentativas esgotadas em "${modeloAtivo}" (${networkError.message}).`);
          break; // Próximo modelo
        }

        const tempCap = Math.min(CAP_DELAY_MS, BASE_DELAY_MS * Math.pow(2, attempt));
        const sleepMs = Math.random() * tempCap;
        if ((Date.now() - globalStartTime) + sleepMs >= MAX_EXECUTION_TIME_MS) {
          console.warn(`[TIMEOUT IMINENTE] Sem orçamento para backoff de rede em "${modeloAtivo}".`);
          break;
        }

        console.warn(`[REDE] Falha transitória em "${modeloAtivo}" (Tentativa ${attempt}/${maxRetries}): ${networkError.message}. Jitter ${Math.round(sleepMs)}ms.`);
        Utilities.sleep(sleepMs);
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

      if (statusCode >= 200 && statusCode < 300) {
        if (modelIdx > 0) {
          console.log(`[FALLBACK] Sucesso via modelo alternativo: ${modeloAtivo}`);
        }
        return { json: jsonResponse, modeloUtilizado: modeloAtivo };
      }

      // Erros fatais de payload ou autenticação — aborta imediatamente
      if (errorCode === 400 || errorCode === 401 || errorCode === 403) {
        throw new Error(`Erro Crítico [HTTP ${errorCode}] em "${modeloAtivo}": Cancelamento imediato. Detalhes: ${responseText.substring(0, 400)}`);
      }

      // Modelo indisponível — pula imediatamente para o próximo da cascata
      if (errorCode === 404) {
        console.warn(`[MODELO INDISPONÍVEL] "${modeloAtivo}" retornou HTTP 404. Escalando imediatamente.`);
        lastError = new Error(`HTTP 404 em "${modeloAtivo}": ${responseText.substring(0, 300)}`);
        break;
      }

      // Erros transientes: 429 (cota) e 5xx (500, 502, 503, 504)
      if (errorCode === 429 || errorCode >= 500) {
        lastError = new Error(`HTTP ${errorCode} em "${modeloAtivo}": ${responseText.substring(0, 300)}`);

        if (attempt >= maxRetries) {
          console.warn(`[BACKOFF] ${maxRetries} tentativas esgotadas em "${modeloAtivo}" (HTTP ${errorCode}).`);
          break; // Próximo modelo
        }

        const tempCap = Math.min(CAP_DELAY_MS, BASE_DELAY_MS * Math.pow(2, attempt));
        const sleepMs = Math.random() * tempCap; // Full Jitter
        const elapsedMs = Date.now() - globalStartTime;

        if (elapsedMs + sleepMs >= MAX_EXECUTION_TIME_MS) {
          console.warn(`[TIMEOUT IMINENTE] Sleep de ${Math.round(sleepMs)}ms excederia orçamento global. Pulando para próximo modelo.`);
          break;
        }

        console.log(`[HTTP ${errorCode}] Rejeição em "${modeloAtivo}". Tentativa ${attempt}/${maxRetries}: Full Jitter ${Math.round(sleepMs)}ms.`);
        Utilities.sleep(sleepMs);
        attempt++;
      } else {
        throw new Error(`Erro não-transiente [HTTP ${errorCode}] em "${modeloAtivo}": ${responseText.substring(0, 400)}`);
      }
    }
  }

  throw new Error(`[ESGOTAMENTO TOTAL] Todos os ${modelos.length} modelos falharam (${modelos.join(', ')}). Último erro: ${lastError ? lastError.message : 'desconhecido'}`);
}

/**
 * Remove cercas de código Markdown (ex: ```json ... ```) defensivamente antes do JSON.parse.
 * @param {string} rawText
 * @returns {string}
 */
function limparCercasJson(rawText) {
  return String(rawText || '')
    .trim()
    .replace(/^```(?:json)?\s*/i, '')
    .replace(/\s*```$/i, '')
    .trim();
}

/**
 * Monta o prompt de usuário padrão para transcrições (usado pelo Main.js).
 *
 * @param {string} texto       - Conteúdo bruto do arquivo de transcrição
 * @param {string} nomeArquivo - Nome do arquivo (sem extensão)
 * @returns {string} Prompt formatado
 */
function construirPromptTranscricao(texto, nomeArquivo) {
  const dataHoje = Utilities.formatDate(new Date(), Session.getScriptTimeZone(), 'dd/MM/yyyy');
  return `**NOME DO ARQUIVO:** ${nomeArquivo}\n**DATA:** ${dataHoje}\n\n**ARQUIVO BRUTO PARA PROCESSAMENTO:**\n\n${texto}`;
}

/**
 * Interface unificada para chamadas ao Gemini — retorna texto bruto, JSON parseado
 * ou objeto `{ resultado, modeloUtilizado }` quando `opts.incluirMetadados` for true.
 *
 * @param {string} promptUsuario    - Prompt do usuário já montado
 * @param {string} apiKey           - Chave da API Gemini
 * @param {string} systemInstruction - System instruction (OCANES)
 * @param {Object} [opts]           - Opções opcionais
 * @param {'text'|'json'} [opts.formato='text']        - 'text' retorna string, 'json' retorna objeto
 * @param {number} [opts.temperatura=0.2]              - Temperatura do LLM
 * @param {number} [opts.tempoInicio]                  - Timestamp (ms) de início do lote
 * @param {boolean} [opts.incluirMetadados=false]      - Se true, retorna `{ resultado, modeloUtilizado }`
 * @returns {string|Object|null} Resultado ou null em caso de falha
 */
function chamarGemini(promptUsuario, apiKey, systemInstruction, opts) {
  opts = opts || {};
  const formato          = opts.formato || 'text';
  const temperatura      = opts.temperatura !== undefined ? opts.temperatura : 0.2;
  const incluirMetadados = Boolean(opts.incluirMetadados);

  const url = `https://generativelanguage.googleapis.com/v1beta/models/${CONFIG.MODELO_GEMINI}:generateContent?key=${apiKey}`;

  const generationConfig = { temperature: temperatura };
  if (formato === 'json') {
    generationConfig.response_mime_type = 'application/json';
  }

  const payload = {
    system_instruction: { parts: [{ text: systemInstruction }] },
    contents: [{ parts: [{ text: promptUsuario }] }],
    generationConfig: generationConfig,
    safetySettings: getGeminiSafetySettings()
  };

  try {
    const { json, modeloUtilizado } = fetchGeminiWithResilience(url, payload, { tempoInicio: opts.tempoInicio });
    const candidate = json.candidates && json.candidates[0];

    if (!candidate || !candidate.content || !candidate.content.parts || candidate.content.parts.length === 0) {
      const motivo = (json.promptFeedback && json.promptFeedback.blockReason) || (candidate && candidate.finishReason) || 'desconhecido';
      console.error(`[ERRO] Candidato inválido ou vazio (modelo: ${modeloUtilizado}, motivo: ${motivo}).`);
      return null;
    }

    const textoResultado = candidate.content.parts[0].text;
    const resultado = formato === 'json' ? JSON.parse(limparCercasJson(textoResultado)) : textoResultado;

    if (incluirMetadados) {
      return { resultado, modeloUtilizado };
    }
    return resultado;
  } catch (e) {
    console.error(`[ERRO] Falha na chamada Gemini: ${e.message}`);
    return null;
  }
}

function testarConexaoAPI() {
  const scriptProperties = PropertiesService.getScriptProperties();
  const apiKey = scriptProperties.getProperty('GEMINI_API_KEY');
  if (!apiKey) {
    console.error('[TESTE] GEMINI_API_KEY não encontrada nas Properties do script.');
    return;
  }

  const textoTeste = `**TRANSCRIÇÃO_DA_AULA_EM_TEXTO_BRUTO:**
Então, pessoal, hoje vamos falar sobre hipertensão portal. Isso vai cair na prova, prestem atenção.
A hipertensão portal causa aumento da pressão hidrostática, levando à ascite.

**CONTEÚDO_DOS_SLIDES_EM_TEXTO:**
Slide 1 - Hipertensão Portal: Aumento da pressão no sistema venoso portal (>10 mmHg).
Consequências: ascite, varizes esofágicas, esplenomegalia.`;

  console.log('[TESTE] Enviando prompt de diagnóstico...');
  const promptTeste = construirPromptTranscricao(textoTeste, 'TESTE_DIAGNOSTICO');
  const resposta = chamarGemini(promptTeste, apiKey, SYSTEM_INSTRUCTION_TEORIA, { incluirMetadados: true });

  if (resposta && resposta.resultado) {
    console.log(`[TESTE] Conexão bem-sucedida via ${resposta.modeloUtilizado}. Resposta truncada:`);
    console.log(resposta.resultado.substring(0, 500));
  } else {
    console.error('[TESTE] Falha na conexão. Verifique a API key e os modelos configurados no Config.js.');
  }
}
