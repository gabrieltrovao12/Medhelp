/**
 * YouTubeCurator.js
 * Módulo responsável por buscar vídeos na YouTube Data API v3 em 2 camadas
 * (Tier 1 Whitelist de canais médicos consolidados + Tier 2 Fallback) e realizar
 * a curadoria com o Gemini (OCANES).
 * Em caso de falha, ausência de chave ou rejeição OCANES, registra o log internamente
 * e retorna null para nunca poluir o resumo Markdown entregue aos alunos.
 */

const YouTubeCurator = {
  // Set em memória para evitar repetição de vídeos dentro da mesma execução
  videosUtilizadosNaSessao: new Set(),

  // Parâmetros unificados de duração (alinhados com Orquestrador_Hibrido.ipynb)
  DURACAO_MIN_SEG: 480,       // 8 minutos (exclui cortes/shorts)
  DURACAO_PREF_MAX_SEG: 5400, // 90 minutos (teto preferencial para evitar lives extensas)
  MAX_CANDIDATOS_TIER1: 5,
  MAX_CANDIDATOS_TIER2: 3,
  MAX_CANDIDATOS_FALLBACK_PURO: 5,

  // Whitelist curada (Tier 1): grandes cursinhos médicos BR + universidades/hospitais de referência
  // Aplicada sobre o nome do canal normalizado (lowercase e sem acentos) com fronteiras de palavra.
  WHITELIST_CANAL_REGEX: [
    /\bestrategia\s*med\b/,
    /\bmedway\b/,
    /\bsanar(?:\s*flix|\s*med|\s*residencia|\s*saude)?\b/,
    /\bmedcel\b/,
    /\bjaleko\b/,
    /\bmedcof\b/,
    /\beu\s*medico\s*residente\b|\beumedicoresidente\b/,
    /\bafya\b/,
    /\bmedcurso\b/,
    /\bmedgrupo\b/,
    /\baristo\b/,
    /\brevisamed\b/,
    /\b(?:fm)?usp\b|\bunivesp\b|\buniversidade\s+de\s+sao\s+paulo\b|\bhcfmusp\b/,
    /\bunifesp\b|\bepm\b|\bescola\s+paulista\s+de\s+medicina\b/,
    /\bufmg\b/,
    /\bufrj\b|\bhucff\b/,
    /\b(?:hospital\s+israelita\s+)?albert\s+einstein\b|\b(?:ensino|faculdade|saude|instituto)\s+einstein\b|\beinstein\s+(?:ensino|saude|medicina)\b/,
    /\bsirio[\s-]*libanes\b/
  ],

  // Query OR enxuta para Busca 2 (Reforço condicional quando Busca 1 não retorna nenhum Tier 1)
  QUERY_REFORCO_CANAIS: '("Estratégia MED"|"Medway"|"SanarFlix"|"Medcel"|"Jaleko"|"MedCof"|"Afya")',

  TERMOS_PROIBIDOS: [
    'música', 'musica', 'clipe', 'official video',
    'video oficial', 'karaoke', 'paródia', 'parodia', 'rick astley'
  ],

  ENGLISH_TERMS: [
    'pathology', 'pathophysiology', 'surgery', 'lecture', 'overview', 'treatment of',
    'management of', 'diagnosis of', 'journal', 'usmle', 'role in', 'review of',
    'case report', 'clinical trial', 'definition', 'understanding', 'mechanism of',
    'syndrome', 'explained', 'clinical features', 'symptoms and', 'causes of',
    'pharmacology', 'anatomy of', 'physiology of', 'disease', 'disorder', 'guidelines'
  ],

  PT_INDICATORS: [
    'aula', 'medicina', 'resumo', 'fisiopatologia', 'tratamento', 'diagnostico',
    'diagnóstico', 'doença', 'doenca', 'síndrome', 'sindrome', 'sanar', 'jaleko',
    'estrategia', 'estratégia', 'medway', 'afya', 'medcel', 'clínica', 'clinica',
    'farmacologia', 'anatomia', 'fisiologia', 'patologia', 'revisão', 'revisao'
  ],

  /**
   * Normaliza texto removendo diacríticos e convertendo para minúsculas.
   * @param {string} texto
   * @returns {string}
   */
  _normalizarTexto: function(texto) {
    return String(texto || '')
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase()
      .trim();
  },

  /**
   * Verifica se o canal pertence à Whitelist curada (Tier 1).
   * @param {string} nomeCanal
   * @returns {boolean}
   */
  _ehCanalWhitelist: function(nomeCanal) {
    const norm = this._normalizarTexto(nomeCanal);
    if (!norm) return false;
    return this.WHITELIST_CANAL_REGEX.some(rx => rx.test(norm));
  },

  /**
   * Heurística rápida para descartar títulos em inglês antes da chamada ao Gemini.
   * @param {string} titulo
   * @returns {boolean}
   */
  _ehTituloEmIngles: function(titulo) {
    const tLower = String(titulo || '').toLowerCase();
    if (this.PT_INDICATORS.some(pt => tLower.indexOf(pt) !== -1)) {
      return false;
    }
    return this.ENGLISH_TERMS.some(eng => tLower.indexOf(eng) !== -1);
  },

  /**
   * Executa requisição GET com Exponential Backoff + Full Jitter para a YouTube Data API v3.
   *
   * @param {string} url
   * @returns {Object|null} JSON parseado ou null em caso de falha definitiva
   */
  _fetchJsonWithRetry: function(url) {
    const maxRetries = (typeof CONFIG !== 'undefined' && CONFIG.YOUTUBE_MAX_RETRIES) || 3;
    const BASE_DELAY_MS = 1000;

    for (let attempt = 1; attempt <= maxRetries; attempt++) {
      try {
        const response = UrlFetchApp.fetch(url, { muteHttpExceptions: true });
        const code = response.getResponseCode();
        const text = response.getContentText();

        if (code === 200) {
          return JSON.parse(text);
        }

        if (code === 429 || code >= 500) {
          if (attempt < maxRetries) {
            const sleepMs = Math.random() * (BASE_DELAY_MS * Math.pow(2, attempt));
            console.warn(`[YouTubeCurator] HTTP ${code} (tentativa ${attempt}/${maxRetries}). Aguardando ${Math.round(sleepMs)}ms...`);
            Utilities.sleep(sleepMs);
            continue;
          }
        }

        console.error(`[YouTubeCurator] Erro na YouTube API (HTTP ${code}): ${text.substring(0, 300)}`);
        return null;
      } catch (e) {
        if (attempt < maxRetries) {
          const sleepMs = Math.random() * (BASE_DELAY_MS * Math.pow(2, attempt));
          console.warn(`[YouTubeCurator] Erro de rede (tentativa ${attempt}/${maxRetries}): ${e.message}. Aguardando ${Math.round(sleepMs)}ms...`);
          Utilities.sleep(sleepMs);
        } else {
          console.error(`[YouTubeCurator] Falha de rede definitiva na YouTube API: ${e.message}`);
          return null;
        }
      }
    }
    return null;
  },

  /**
   * Orquestra a busca e curadoria de vídeo.
   * Retorna string Markdown da aula sugerida ou null se não houver recomendação válida.
   *
   * @param {string} tema
   * @param {string} apiKeyGemini
   * @param {string|null} apiKeyYoutube
   * @param {number} [tempoInicio] - Timestamp de início do lote para respeitar teto de 4.5 min
   * @returns {string|null}
   */
  obterRecomendacaoDeVideo: function(tema, apiKeyGemini, apiKeyYoutube, tempoInicio) {
    if (!apiKeyYoutube) {
      console.warn('[YouTubeCurator] YOUTUBE_API_KEY não configurada nas propriedades do script. Pulando curadoria.');
      return null;
    }

    try {
      const videos = this.buscarVideosNoYouTube(tema, apiKeyYoutube, tempoInicio);
      if (!videos || videos.length === 0) {
        console.log(`[YouTubeCurator] Nenhum vídeo elegível (>= 8 min) encontrado para: ${tema}`);
        return null;
      }

      const curadoria = this.avaliarComLLM(tema, videos, apiKeyGemini, tempoInicio);

      if (!curadoria || !curadoria.video_escolhido_id || curadoria.video_escolhido_id === 'NENHUM') {
        console.log(`[YouTubeCurator] Nenhum vídeo aprovado pela curadoria OCANES para: ${tema}`);
        return null;
      }

      // Validação anti-alucinação: garante que o ID retornado pertence estritamente aos candidatos
      const videoValido = videos.find(v => v.id === curadoria.video_escolhido_id);
      if (!videoValido) {
        console.warn(`[YouTubeCurator] ID "${curadoria.video_escolhido_id}" não consta na lista de candidatos. Recomendação descartada.`);
        return null;
      }

      this.videosUtilizadosNaSessao.add(videoValido.id);

      const tituloSeguro = String(curadoria.titulo_formatado || videoValido.title)
        .replace(/[\r\n]+/g, ' ')
        .replace(/[\[\]]/g, '')
        .trim();

      const tierTag = videoValido.tier === 1 ? 'Tier 1 - Whitelist' : 'Tier 2 - Fallback';
      const url = `https://www.youtube.com/watch?v=${videoValido.id}`;
      console.log(`[YouTubeCurator] Vídeo curado com sucesso [${tierTag}]: ${tituloSeguro} (${videoValido.channel}, ${videoValido.duration}, ${videoValido.id})`);
      return `> 🎥 **Aula Sugerida:** [${tituloSeguro}](${url})`;
    } catch (e) {
      console.error(`[YouTubeCurator] Erro interno durante curadoria para "${tema}": ${e.message}`);
      return null;
    }
  },

  /**
   * Converte string de duração ISO 8601 (ex: PT14M35S ou P1DT2H) em segundos totais.
   * @param {string} durationStr
   * @returns {number}
   */
  parseIsoDuration: function(durationStr) {
    if (!durationStr) return 0;
    const match = durationStr.match(/P(?:(\d+)D)?T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?/i);
    if (!match) return 0;
    const days = parseInt(match[1] || 0, 10);
    const hours = parseInt(match[2] || 0, 10);
    const minutes = parseInt(match[3] || 0, 10);
    const seconds = parseInt(match[4] || 0, 10);
    return days * 86400 + hours * 3600 + minutes * 60 + seconds;
  },

  /**
   * Executa uma busca na YouTube Data API v3 + consulta detalhes e aplica filtros unificados.
   *
   * @param {string} queryStr
   * @param {number} maxResults
   * @param {string} apiKey
   * @param {Set<string>} idsVistos
   * @returns {Array<Object>}
   */
  _executarBuscaYouTube: function(queryStr, maxResults, apiKey, idsVistos) {
    const query = encodeURIComponent(queryStr);
    const searchUrl = `https://www.googleapis.com/youtube/v3/search?part=id&q=${query}&type=video&maxResults=${maxResults}&key=${apiKey}&relevanceLanguage=pt&regionCode=BR`;

    const data = this._fetchJsonWithRetry(searchUrl);
    if (!data || !data.items || data.items.length === 0) return [];

    const videoIds = [];
    for (const item of data.items) {
      const vidId = item && item.id && item.id.videoId;
      if (!vidId || idsVistos.has(vidId) || this.videosUtilizadosNaSessao.has(vidId)) {
        continue;
      }
      idsVistos.add(vidId);
      videoIds.push(vidId);
    }

    if (videoIds.length === 0) return [];

    const detailsUrl = `https://www.googleapis.com/youtube/v3/videos?part=contentDetails,snippet&id=${videoIds.join(',')}&key=${apiKey}`;
    const detailsData = this._fetchJsonWithRetry(detailsUrl);
    if (!detailsData || !detailsData.items) return [];

    const filtrados = [];

    for (const item of detailsData.items) {
      const snippet = item.snippet || {};
      const contentDetails = item.contentDetails || {};
      const title = snippet.title || '';
      const tLower = title.toLowerCase();

      if (this.TERMOS_PROIBIDOS.some(p => tLower.indexOf(p) !== -1) || this._ehTituloEmIngles(title)) {
        continue;
      }

      const duracaoSegundos = this.parseIsoDuration(contentDetails.duration || '');
      if (duracaoSegundos < this.DURACAO_MIN_SEG) {
        continue;
      }

      const channel = snippet.channelTitle || '';
      const mins = Math.floor(duracaoSegundos / 60);
      const secs = duracaoSegundos % 60;
      const tier = this._ehCanalWhitelist(channel) ? 1 : 2;

      filtrados.push({
        id: item.id,
        title: title,
        channel: channel,
        description: (snippet.description || '').substring(0, 600),
        duration: `${mins} min ${secs} s`,
        duration_mins: mins,
        duration_secs: duracaoSegundos,
        tier: tier,
        acima_teto_pref: duracaoSegundos > this.DURACAO_PREF_MAX_SEG
      });
    }

    return filtrados;
  },

  /**
   * Ordena candidatos priorizando faixa preferencial (8–90 min) antes de > 90 min
   * e monta o pool rotulado (até 5 Tier 1 + até 3 Tier 2, ou até 5 Tier 2 se Tier 1 vazio).
   *
   * @param {Array<Object>} tier1
   * @param {Array<Object>} tier2
   * @returns {Array<Object>}
   */
  _selecionarPoolCuradoria: function(tier1, tier2) {
    const ordenarPorTetoPref = (lista) => {
      const dentro = lista.filter(v => !v.acima_teto_pref);
      const acima = lista.filter(v => v.acima_teto_pref);
      return dentro.concat(acima);
    };

    const t1Ordenado = ordenarPorTetoPref(tier1);
    const t2Ordenado = ordenarPorTetoPref(tier2);

    if (t1Ordenado.length > 0) {
      return t1Ordenado
        .slice(0, this.MAX_CANDIDATOS_TIER1)
        .concat(t2Ordenado.slice(0, this.MAX_CANDIDATOS_TIER2));
    }

    return t2Ordenado.slice(0, this.MAX_CANDIDATOS_FALLBACK_PURO);
  },

  /**
   * Busca vídeos na YouTube Data API v3 em 2 camadas:
   * - Busca 1 (ampla, maxResults=25): separa em Tier 1 (Whitelist) e Tier 2 (Fallback).
   * - Busca 2 (reforço condicional, maxResults=10): dispara apenas se Tier 1 vier vazio
   *   e houver folga no tempo limite do Apps Script.
   *
   * @param {string} tema
   * @param {string} apiKey
   * @param {number} [tempoInicio]
   * @returns {Array<Object>}
   */
  buscarVideosNoYouTube: function(tema, apiKey, tempoInicio) {
    const temaLimpo = String(tema || '')
      .replace(/^(TFC|LHM|Confer[eê]ncia|Lacuna\s+Zero|Lacuna|Tutoria)\s*-\s*/i, '')
      .trim() || tema;

    console.log(`[YouTubeCurator] Busca 1 (ampla) na YouTube API para: ${temaLimpo}`);
    const idsVistos = new Set();

    const lote1 = this._executarBuscaYouTube(`${temaLimpo} medicina aula`, 25, apiKey, idsVistos);
    const tier1 = lote1.filter(v => v.tier === 1);
    const tier2 = lote1.filter(v => v.tier === 2);

    if (tier1.length === 0) {
      const limiteMs = (typeof CONFIG !== 'undefined' && CONFIG.TEMPO_LIMITE_MS) || (4.5 * 60 * 1000);
      const margemSegurancaMs = 30000;
      const temFolgaTempo = !tempoInicio || ((Date.now() - tempoInicio) < (limiteMs - margemSegurancaMs));

      if (temFolgaTempo) {
        console.log(`[YouTubeCurator] Nenhum canal Tier 1 na Busca 1. Disparando Busca 2 (reforço Whitelist) para: ${temaLimpo}`);
        const lote2 = this._executarBuscaYouTube(`${temaLimpo} ${this.QUERY_REFORCO_CANAIS}`, 10, apiKey, idsVistos);
        for (const v of lote2) {
          if (v.tier === 1) {
            tier1.push(v);
          } else {
            tier2.push(v);
          }
        }
      } else {
        console.warn('[YouTubeCurator] Sem folga de tempo GAS para Busca 2 de reforço; seguindo com candidatos Tier 2.');
      }
    }

    const pool = this._selecionarPoolCuradoria(tier1, tier2);
    console.log(`[YouTubeCurator] Pool montado: ${pool.filter(v => v.tier === 1).length} Tier 1 (Whitelist) + ${pool.filter(v => v.tier === 2).length} Tier 2 (Fallback).`);
    return pool;
  },

  /**
   * Aciona a avaliação do Gemini em modo JSON seguindo estritamente o framework OCANES.
   */
  avaliarComLLM: function(tema, resultados, apiKeyGemini, tempoInicio) {
    let resultadosTxt = '';
    resultados.forEach((vid, i) => {
      const tierLabel = vid.tier === 1 ? 'TIER 1 - CANAL PRIORITÁRIO' : 'TIER 2 - CANAL FALLBACK';
      const duracaoObs = vid.acima_teto_pref ? `${vid.duration} (acima do teto preferencial de 90 min — live/aula longa)` : vid.duration;
      resultadosTxt += `\nOpção ${i + 1} [${tierLabel}]:\n- ID: ${vid.id}\n- Título: ${vid.title}\n- Canal: ${vid.channel}\n- Duração: ${duracaoObs}\n- Descrição: ${vid.description}\n`;
    });

    const systemPrompt = `[O] - OBJETIVO:
Analisar metadados de vídeos candidatos do YouTube rotulados por tier de autoridade e selecionar exatamente 1 (um) vídeo em português brasileiro com rigor técnico-científico compatível com graduação em Medicina e residência médica, ou retornar "NENHUM" quando nenhum candidato atender aos critérios.

[C] - CONTEXTO:
A entrada contém o TEMA DA AULA e até 8 opções pré-filtradas (>= 8 minutos) retornadas pela YouTube Data API v3, classificadas como [TIER 1 - CANAL PRIORITÁRIO] (cursinhos médicos consolidados e universidades/hospitais de referência) ou [TIER 2 - CANAL FALLBACK] (outros canais). Utilize exclusivamente os metadados fornecidos como verdade terrestre.

[A] - AÇÕES:
1. Identifique o núcleo clínico/fisiopatológico do TEMA DA AULA.
2. Avalie primeiro as opções [TIER 1 - CANAL PRIORITÁRIO]: escolha obrigatoriamente uma opção [TIER 1] sempre que ela cobrir diretamente o núcleo do tema com rigor médico (preferindo durações entre 8 e 90 min frente a lives extensas > 90 min, salvo se apenas a longa cobrir adequadamente o tema).
3. Válvula de escape para [TIER 2 - CANAL FALLBACK]: selecione uma opção [TIER 2] SOMENTE se não houver nenhuma opção [TIER 1] na lista OU se todas as opções [TIER 1] forem tangenciais, genéricas demais ou inadequadas para o núcleo do tema, desde que o vídeo [TIER 2] tenha rigor técnico-científico para estudantes de Medicina.
4. Caso nenhuma opção cumpra todas as normas, defina "video_escolhido_id" como "NENHUM" e "titulo_formatado" como "".

[N] - NORMAS:
1. REJEITE vídeos cujo título ou descrição não estejam em português brasileiro.
2. REJEITE vídeos voltados a pacientes leigos (ex: "sintomas de...", "como curar...", "dicas de saúde").
3. REJEITE vídeos com menos de 8 minutos, cortes fragmentados ou temas tangenciais.
4. PROIBIDO inventar ou alterar um ID que não conste literalmente na lista de opções.
5. Retorne exclusivamente JSON bruto, SEM blocos delimitadores markdown (\`\`\`json) e sem texto adicional.

[E] - EXEMPLOS:
Input: Tema "Hipertensão Portal" | Opção 1 [TIER 1 - CANAL PRIORITÁRIO] (ID: abc123, Canal: Estratégia MED, Título: "Hipertensão Portal e Ascite - Aula Completa Residência", 42 min) | Opção 2 [TIER 2 - CANAL FALLBACK] (ID: xyz999, Canal: MedResumo BR, Título: "Hipertensão Portal Fisiopatologia", 18 min)
Output: {"video_escolhido_id": "abc123", "titulo_formatado": "Hipertensão Portal e Ascite — Estratégia MED"}

Input: Tema "Síndrome Nefrótica" | Opção 1 [TIER 2 - CANAL FALLBACK] (ID: eng001, Canal: Osmosis, Título: "Nephrotic Syndrome pathophysiology", 14 min)
Output: {"video_escolhido_id": "NENHUM", "titulo_formatado": ""}

[S] - SAÍDA:
Objeto JSON estrito com chaves "video_escolhido_id" (string) e "titulo_formatado" (string).`;

    const userPrompt = `Tema da Aula/Objetivo: ${tema}\n\nAvalie e escolha a melhor opção entre os vídeos abaixo:\n${resultadosTxt}`;

    console.log(`[YouTubeCurator] Avaliando ${resultados.length} opção(ões) via LLM (Gemini)...`);
    return chamarGemini(userPrompt, apiKeyGemini, systemPrompt, {
      formato: 'json',
      temperatura: 0.0,
      tempoInicio: tempoInicio
    });
  }
};
