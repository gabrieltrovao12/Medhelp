// ============================================================
// GATILHO E LÓGICA DE NEGÓCIO: RESUMOS PARA FLASHCARDS
// ============================================================

const _TRIGGER_CONTINUACAO_RESUMOS = 'continuarFlashcardsDeResumos';

/**
 * Entry point protegido por LockService (acionado por Trigger Temporal ou Webhook assíncrono).
 * @param {{reagendarHandler?: string}} [opcoes]
 */
function processarFlashcardsDeResumos(opcoes) {
  executarComLock('processarFlashcardsDeResumos', _executarCicloFlashcardsResumos, opcoes);
}

/**
 * Entry point para triggers one-shot (Webhook assíncrono e Daisy-Chain Quota-Buster).
 */
function continuarFlashcardsDeResumos() {
  _limparTriggersFlashcards(_TRIGGER_CONTINUACAO_RESUMOS);
  processarFlashcardsDeResumos({ reagendarHandler: _TRIGGER_CONTINUACAO_RESUMOS });
}

/**
 * Executa o ciclo bi-turma de geração de flashcards a partir dos resumos .md.
 */
function _executarCicloFlashcardsResumos() {
  const tempoInicio = Date.now();
  console.log(`\n============================================================`);
  console.log(`[INÍCIO] Fluxo de Resumos -> Flashcards (bi-turma)`);

  const apiKey = CONFIG.getApiKey();
  if (!apiKey) {
    console.error('[FATAL] GEMINI_API_KEY não configurada.');
    return;
  }

  const turmasAtivas = getTurmasAtivas();
  console.log(`[TURMA_ROUTER] Turmas ativas: ${turmasAtivas.join(', ')}`);

  let sucesso = 0;
  let totalCardsGerados = 0;
  let falhas = 0;
  let pulados = 0;
  let quarentena = 0;
  let atingiuTimeout = false;
  const turmasAfetadas = new Set();
  const turmasProntasParaPdf = [];

  for (const turmaId of turmasAtivas) {
    if (Date.now() - tempoInicio > CONFIG.TEMPO_LIMITE_MS) {
      console.warn('[AVISO] Proteção de Tempo Limite (4.5 min) atingida antes de processar todas as turmas.');
      atingiuTimeout = true;
      break;
    }

    console.log(`\n[${turmaId}] Verificando resumos pendentes...`);
    const turmaConfig = getConfigTurma(turmaId);
    const arquivos = _getResumosPendentes(turmaConfig.ID_PASTA_ENTRADA_RESUMOS);

    if (arquivos.length === 0) {
      console.log(`[${turmaId}] Nenhum resumo .md recente nas últimas ${CONFIG.HORAS_RECENTES}h.`);
      continue;
    }

    console.log(`[${turmaId}] ${arquivos.length} resumo(s) encontrado(s). Processando lote...`);

    let sucessoTurma = 0;
    let puladosTurma = 0;
    let falhasTurma = 0;
    let abortouTurmaPorTimeout = false;

    for (let i = 0; i < arquivos.length; i++) {
      if (Date.now() - tempoInicio > CONFIG.TEMPO_LIMITE_MS) {
        console.warn(`[AVISO] Tempo limite atingido durante o lote de ${turmaId}.`);
        atingiuTimeout = true;
        abortouTurmaPorTimeout = true;
        break;
      }

      const resItem = _processarResumoUnico(arquivos[i], apiKey, tempoInicio, turmaId);
      if (resItem.status === 'SUCESSO') {
        sucesso++;
        sucessoTurma++;
        totalCardsGerados += resItem.cards;
        turmasAfetadas.add(turmaId);
      } else if (resItem.status === 'PULADO') {
        pulados++;
        puladosTurma++;
      } else if (resItem.status === 'QUARENTENA') {
        quarentena++;
      } else {
        falhas++;
        falhasTurma++;
        turmasAfetadas.add(turmaId);
      }

      // Throttling preditivo somente quando houve chamada real à API e resta próximo item + tempo
      const houveChamadaApi = (resItem.status === 'SUCESSO' || resItem.status === 'ERRO_API');
      if (houveChamadaApi && i < arquivos.length - 1 &&
          (Date.now() - tempoInicio + CONFIG.DELAY_ENTRE_ARQUIVOS_MS) < CONFIG.TEMPO_LIMITE_MS) {
        Utilities.sleep(CONFIG.DELAY_ENTRE_ARQUIVOS_MS);
      }
    }

    // Ordem sequencial D7: só libera geração de PDF + arquivamento do .md quando todos os
    // resumos válidos da turma já possuem flashcards gerados (zero falhas pendentes no lote)
    if (!abortouTurmaPorTimeout && falhasTurma === 0 && (sucessoTurma + puladosTurma) > 0) {
      turmasProntasParaPdf.push(turmaId);
    } else if (falhasTurma > 0) {
      console.warn(
        `[DISPATCH ADIADO][${turmaId}] ${falhasTurma} falha(s) na geração de flashcards. ` +
        'Disparo do PDF Premium adiado nesta turma para não arquivar .md pendente.'
      );
    }

    if (atingiuTimeout) break;
  }

  const duracao = Math.round((Date.now() - tempoInicio) / 1000);
  console.log(
    `[FIM] Concluído em ${duracao}s. Sucessos: ${sucesso} (${totalCardsGerados} cards) | ` +
    `Falhas: ${falhas} | Pulados: ${pulados} | Quarentena: ${quarentena} | Timeout: ${atingiuTimeout}`
  );
  console.log(`============================================================\n`);

  if (atingiuTimeout) {
    console.warn(
      '[DISPATCH ADIADO] Ciclo interrompido preventivamente aos 4.5 min (Daisy-Chain agendado). ' +
      'O disparo de gerar_pdf_premium ocorrerá ao concluir o lote residual.'
    );
    _agendarTriggerFlashcards(_TRIGGER_CONTINUACAO_RESUMOS, CONFIG.DAISY_CHAIN_DELAY_MS || 60000);
  } else if (turmasProntasParaPdf.length > 0 && typeof GitHubDispatch !== 'undefined') {
    GitHubDispatch.dispararPdfPremium(turmasProntasParaPdf, { tempoInicio: tempoInicio });
  }

  NotificationUtils.sendExecutionReport({
    moduleName: 'Resumos',
    successCount: sucesso,
    totalCards: totalCardsGerados,
    failureCount: falhas,
    quarantineCount: quarentena,
    duration: duracao,
    outputFolder: 'Flashcards_Prontos',
    turmas: Array.from(turmasAfetadas)
  });
}

/**
 * Filtra e retorna arquivos Markdown únicos da pasta de entrada de uma turma.
 *
 * @param {string} idPastaEntrada - ID da pasta de resumos da turma
 * @returns {GoogleAppsScript.Drive.File[]}
 */
function _getResumosPendentes(idPastaEntrada) {
  const arquivosBrutos = DriveUtils.getArquivosRecentes(idPastaEntrada);
  const arquivosUnicosMap = new Map();

  arquivosBrutos.forEach(f => {
    if (f.getName().toLowerCase().endsWith('.md') && !arquivosUnicosMap.has(f.getName())) {
      arquivosUnicosMap.set(f.getName(), f);
    }
  });

  return Array.from(arquivosUnicosMap.values());
}

/**
 * Processa um único arquivo de resumo com isolamento de exceções, sanitização Markdown
 * e validação de contagem de cards para o leitor web nativo.
 *
 * @param {GoogleAppsScript.Drive.File} arquivo
 * @param {string} apiKey
 * @param {number} tempoInicio
 * @param {string} turmaId
 * @returns {{status: 'SUCESSO'|'PULADO'|'QUARENTENA'|'ERRO'|'ERRO_API', cards: number}}
 */
function _processarResumoUnico(arquivo, apiKey, tempoInicio, turmaId) {
  const inicioArquivo = Date.now();
  const nomeOriginal = arquivo.getName();
  const parents = arquivo.getParents();
  const pastaOrigemId = parents.hasNext() ? parents.next().getId() : null;

  const turmaDetectada = detectarTurma(nomeOriginal, pastaOrigemId);
  if (turmaDetectada === 'QUARENTENA') {
    console.warn(`[QUARENTENA][${turmaId}] Arquivo "${nomeOriginal}" sem turma reconhecível. Ignorando.`);
    SheetsLogger.registrar({ script: 'Resumos', arquivo: nomeOriginal, disciplina: '—', status: 'TURMA_DESCONHECIDA', duracao: 0 });
    return { status: 'QUARENTENA', cards: 0 };
  }

  const turmaEfetiva = (turmaDetectada !== turmaId && getConfigTurma(turmaDetectada)) ? turmaDetectada : turmaId;
  if (turmaEfetiva !== turmaId) {
    console.warn(`[TURMA_ROUTER] "${nomeOriginal}" encontrado em ${turmaId}, roteando para ${turmaEfetiva}.`);
  }

  const disciplina = NamingUtils.detectarDisciplina(nomeOriginal);
  const nomeDestino = NamingUtils.gerarNomeFlashcardLimpo(nomeOriginal);
  const categoria = NamingUtils.detectarCategoria(nomeOriginal);
  const grupoPortal = NamingUtils.mapearGrupoPortal(categoria);
  const idPastaSaida = obterPastaSaidaFlashcard(turmaEfetiva, categoria);

  console.log(`\n[LENDO][${turmaEfetiva}] "${nomeOriginal}" -> Destino: "${nomeDestino}" | Grupo: "${grupoPortal}" | Disc: "${disciplina}"`);

  if (DriveUtils.checkArquivoExistente(nomeDestino, disciplina, categoria, idPastaSaida)) {
    console.log(`[PULO][${turmaEfetiva}] Flashcard "${nomeDestino}" já existe. Ignorando.`);
    return { status: 'PULADO', cards: 0 };
  }

  let texto = '';
  try {
    texto = arquivo.getBlob().getDataAsString('UTF-8');
    if (texto.trim().length < 50) throw new Error('Conteúdo insuficiente (< 50 caracteres)');
  } catch (e) {
    console.error(`[ERRO][${turmaEfetiva}] Falha ao extrair texto de "${nomeOriginal}": ${e.message}`);
    SheetsLogger.registrar({ script: 'Resumos', arquivo: nomeOriginal, disciplina, status: `ERRO_LEITURA [${turmaEfetiva}]`, duracao: 0 });
    return { status: 'ERRO', cards: 0 };
  }

  let resposta;
  try {
    resposta = GeminiAPI.gerarApenasTexto(texto, disciplina, apiKey, { tempoInicio: tempoInicio });
  } catch (e) {
    const duracaoErro = Math.round((Date.now() - inicioArquivo) / 1000);
    console.error(`[ERRO_API][${turmaEfetiva}] Falha no Gemini para "${nomeOriginal}": ${e.message}`);
    SheetsLogger.registrar({ script: 'Resumos', arquivo: nomeOriginal, disciplina, status: `ERRO_API [${turmaEfetiva}]`, duracao: duracaoErro });
    return { status: 'ERRO_API', cards: 0 };
  }

  const markdownLimpo = MarkdownUtils.higienizarFlashcards(resposta.texto);
  const totalCards = MarkdownUtils.contarCardsValidos(markdownLimpo);

  if (totalCards === 0) {
    const duracaoFmt = Math.round((Date.now() - inicioArquivo) / 1000);
    console.error(`[ERRO_FORMATO][${turmaEfetiva}] Modelo ${resposta.modeloUtilizado} não retornou cards válidos (Pergunta/?/Resposta) para "${nomeOriginal}".`);
    SheetsLogger.registrar({
      script: 'Resumos',
      arquivo: nomeOriginal,
      disciplina,
      status: `ERRO_FORMATO [${turmaEfetiva}]`,
      duracao: duracaoFmt,
      modelo: resposta.modeloUtilizado
    });
    return { status: 'ERRO_API', cards: 0 };
  }

  try {
    const metaData = `> **Fonte Original:** ${nomeOriginal}`;
    DriveUtils.saveMarkdownToFolder(nomeDestino, markdownLimpo, disciplina, metaData, idPastaSaida, categoria, { totalCards: totalCards });
    const duracaoArquivo = Math.round((Date.now() - inicioArquivo) / 1000);
    console.log(`[SUCESSO][${turmaEfetiva}] Salvo "${nomeDestino}" (${totalCards} cards) via ${resposta.modeloUtilizado} em ${duracaoArquivo}s.`);
    SheetsLogger.registrar({
      script: 'Resumos',
      arquivo: nomeDestino,
      disciplina,
      status: `SUCESSO [${turmaEfetiva}] (${totalCards} cards)`,
      duracao: duracaoArquivo,
      modelo: resposta.modeloUtilizado
    });
    return { status: 'SUCESSO', cards: totalCards };
  } catch (e) {
    const duracaoErro = Math.round((Date.now() - inicioArquivo) / 1000);
    console.error(`[ERRO_IO][${turmaEfetiva}] Falha ao salvar "${nomeDestino}" no Drive: ${e.message}`);
    SheetsLogger.registrar({
      script: 'Resumos',
      arquivo: nomeDestino,
      disciplina,
      status: `ERRO_IO [${turmaEfetiva}]`,
      duracao: duracaoErro,
      modelo: resposta.modeloUtilizado
    });
    return { status: 'ERRO_API', cards: 0 };
  }
}
