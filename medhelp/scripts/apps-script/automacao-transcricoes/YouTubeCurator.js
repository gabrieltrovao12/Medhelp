/**
 * YouTubeCurator.js
 * Módulo responsável por buscar vídeos na YouTube Data API v3 e realizar a curadoria com o Gemini.
 * Em caso de falha, ausência de chave ou rejeição OCANES, registra o log internamente e retorna null
 * para nunca poluir o resumo Markdown entregue aos alunos.
 */

const YouTubeCurator = {
  // Set em memória para evitar repetição de vídeos dentro da mesma execução
  videosUtilizadosNaSessao: new Set(),

  /**
   * Executa requisição GET com Exponential Backoff + Full Jitter para a YouTube Data API v3.
   *
   * @param {string} url
   * @returns {Object|null} JSON parseado ou null em caso de falha definitiva
   */
  _fetchJsonWithRetry: function(url) {
    const maxRetries = CONFIG.YOUTUBE_MAX_RETRIES || 3;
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
   * @param {number} [tempoInicio] - Timestamp de início do lote para respeitar teto de 5 min
   * @returns {string|null}
   */
  obterRecomendacaoDeVideo: function(tema, apiKeyGemini, apiKeyYoutube, tempoInicio) {
    if (!apiKeyYoutube) {
      console.warn('[YouTubeCurator] YOUTUBE_API_KEY não configurada nas propriedades do script. Pulando curadoria.');
      return null;
    }

    try {
      const videos = this.buscarVideosNoYouTube(tema, apiKeyYoutube);
      if (!videos || videos.length === 0) {
        console.log(`[YouTubeCurator] Nenhum vídeo elegível (>= 10 min) encontrado para: ${tema}`);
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

      const url = `https://www.youtube.com/watch?v=${videoValido.id}`;
      console.log(`[YouTubeCurator] Vídeo curado com sucesso: ${tituloSeguro} (${videoValido.id})`);
      return `> 🎥 **Aula Sugerida:** [${tituloSeguro}](${url})`;
    } catch (e) {
      console.error(`[YouTubeCurator] Erro interno durante curadoria para "${tema}": ${e.message}`);
      return null;
    }
  },

  /**
   * Converte string de duração ISO 8601 (ex: PT14M35S) em segundos totais.
   * @param {string} durationStr
   * @returns {number}
   */
  parseIsoDuration: function(durationStr) {
    if (!durationStr) return 0;
    const match = durationStr.match(/PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?/i);
    if (!match) return 0;
    const hours = parseInt(match[1] || 0, 10);
    const minutes = parseInt(match[2] || 0, 10);
    const seconds = parseInt(match[3] || 0, 10);
    return hours * 3600 + minutes * 60 + seconds;
  },

  /**
   * Busca vídeos na YouTube Data API v3 e filtra apenas aulas com >= 10 minutos (600s).
   * @param {string} tema
   * @param {string} apiKey
   * @returns {Array<{id: string, title: string, channel: string, description: string, duration: string}>}
   */
  buscarVideosNoYouTube: function(tema, apiKey) {
    const temaLimpo = String(tema || '')
      .replace(/^(TFC|LHM|Confer[eê]ncia|Lacuna\s+Zero|Lacuna|Tutoria)\s*-\s*/i, '')
      .trim() || tema;

    console.log(`[YouTubeCurator] Buscando no YouTube API para: ${temaLimpo}`);
    const query = encodeURIComponent(`${temaLimpo} medicina aula`);
    const searchUrl = `https://www.googleapis.com/youtube/v3/search?part=id&q=${query}&type=video&maxResults=10&key=${apiKey}&relevanceLanguage=pt&regionCode=BR`;

    const data = this._fetchJsonWithRetry(searchUrl);
    if (!data || !data.items || data.items.length === 0) return [];

    const videoIds = data.items.map(item => item.id && item.id.videoId).filter(Boolean);
    if (videoIds.length === 0) return [];

    const detailsUrl = `https://www.googleapis.com/youtube/v3/videos?part=contentDetails,snippet&id=${videoIds.join(',')}&key=${apiKey}`;
    const detailsData = this._fetchJsonWithRetry(detailsUrl);
    if (!detailsData || !detailsData.items) return [];

    const resultados = [];

    for (const item of detailsData.items) {
      const snippet = item.snippet || {};
      const contentDetails = item.contentDetails || {};
      const duracaoSegundos = this.parseIsoDuration(contentDetails.duration || '');

      if (this.videosUtilizadosNaSessao.has(item.id)) {
        console.log(`[YouTubeCurator] Descartando vídeo já utilizado na sessão (${item.id}): "${snippet.title}"`);
        continue;
      }

      if (duracaoSegundos < 600) {
        console.log(`[YouTubeCurator] Descartando vídeo curto (${Math.round(duracaoSegundos / 60)} min): "${snippet.title}"`);
        continue;
      }

      const mins = Math.floor(duracaoSegundos / 60);
      const secs = duracaoSegundos % 60;

      resultados.push({
        id: item.id,
        title: snippet.title || '',
        channel: snippet.channelTitle || '',
        description: (snippet.description || '').substring(0, 600),
        duration: `${mins} min ${secs} s`
      });

      if (resultados.length >= 5) break;
    }

    return resultados;
  },

  /**
   * Aciona a avaliação do Gemini em modo JSON seguindo estritamente o framework OCANES.
   */
  avaliarComLLM: function(tema, resultados, apiKeyGemini, tempoInicio) {
    let resultadosTxt = '';
    resultados.forEach((vid, i) => {
      resultadosTxt += `\nOpção ${i + 1}:\n- ID: ${vid.id}\n- Título: ${vid.title}\n- Canal: ${vid.channel}\n- Duração: ${vid.duration}\n- Descrição: ${vid.description}\n`;
    });

    const systemPrompt = `[O] - OBJETIVO:
Analisar metadados de vídeos candidatos do YouTube e selecionar exatamente 1 (um) vídeo em português brasileiro com rigor técnico-científico compatível com graduação em Medicina e residência médica, ou retornar "NENHUM" quando nenhum candidato atender aos critérios.

[C] - CONTEXTO:
A entrada contém o TEMA DA AULA e até 5 opções pré-filtradas (>= 10 minutos) retornadas pela YouTube Data API v3. Utilize exclusivamente os metadados fornecidos como verdade terrestre.

[A] - AÇÕES:
1. Identifique o núcleo clínico/fisiopatológico do TEMA DA AULA.
2. Avalie idioma, público-alvo, autoridade do canal (priorize cursinhos médicos como Estratégia MED, Medway, SanarFlix, Medcel, universidades ou ligas acadêmicas) e pertinência de cada opção.
3. Selecione o candidato de maior rigor científico e alinhamento direto com o tema.
4. Caso nenhum vídeo cumpra todas as normas, defina "video_escolhido_id" como "NENHUM" e "titulo_formatado" como "".

[N] - NORMAS:
1. REJEITE vídeos cujo título ou descrição não estejam em português brasileiro.
2. REJEITE vídeos voltados a pacientes leigos (ex: "sintomas de...", "como curar...", "dicas de saúde").
3. REJEITE vídeos com menos de 10 minutos, cortes fragmentados ou temas tangenciais.
4. PROIBIDO inventar ou alterar um ID que não conste literalmente na lista de opções.
5. Retorne exclusivamente JSON bruto, SEM blocos delimitadores markdown (\`\`\`json) e sem texto adicional.

[E] - EXEMPLOS:
Input: Tema "Hipertensão Portal" | Opção 1 (ID: abc123, Canal: Estratégia MED, Título: "Hipertensão Portal e Ascite - Aula Completa Residência", 42 min) | Opção 2 (ID: xyz999, Canal: Saúde em Dia, Título: "O que é barriga d'água? Sintomas", 12 min)
Output: {"video_escolhido_id": "abc123", "titulo_formatado": "Hipertensão Portal e Ascite — Estratégia MED"}

Input: Tema "Síndrome Nefrótica" | Opção 1 (ID: eng001, Canal: Osmosis, Título: "Nephrotic Syndrome pathophysiology", 14 min)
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
