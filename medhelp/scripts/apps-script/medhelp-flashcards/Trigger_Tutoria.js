// ============================================================
// GATILHO E LÓGICA DE NEGÓCIO: PDFs DE TUTORIA PARA FLASHCARDS (BI-TURMA)
// ============================================================

const _TRIGGER_CONTINUACAO_TUTORIA = 'continuarFlashcardsDeTutoria';
const _PROP_PRIORITY_TURMA_TUTORIA = 'TUTORIA_WEBHOOK_PRIORITY_TURMA';
const _REGEX_PDF_CONSOLIDADO_TUTORIA = /(?:—|–|-)\s*completo\.pdf$/i;
const _REGEX_PREFIXO_OCULTO_TUTORIA = /^(?:\.|_|~\$)/;

/**
 * Avalia se um PDF encontrado na pasta de Tutoria deve ser ignorado pelo pipeline
 * de flashcards (arquivos consolidados `* — Completo.pdf` ou nomes ocultos/temporários).
 *
 * @param {string} nomeArquivo
 * @returns {{ignorar: boolean, motivo: string}}
 */
function _deveIgnorarPdfTutoria(nomeArquivo) {
  const nome = String(nomeArquivo || '').normalize('NFC').trim();
  if (!nome) {
    return { ignorar: true, motivo: 'nome vazio' };
  }
  if (_REGEX_PREFIXO_OCULTO_TUTORIA.test(nome)) {
    return { ignorar: true, motivo: 'arquivo oculto ou temporário' };
  }
  if (_REGEX_PDF_CONSOLIDADO_TUTORIA.test(nome)) {
    return { ignorar: true, motivo: 'PDF consolidado (* — Completo.pdf)' };
  }
  return { ignorar: false, motivo: '' };
}

/**
 * Entry point protegido por LockService para geração de flashcards de Tutoria (bi-turma).
 * @param {{reagendarHandler?: string}} [opcoes]
 */
function processarFlashcardsDeTutoria(opcoes) {
  executarComLock('processarFlashcardsDeTutoria', _executarCicloFlashcardsTutoria, opcoes);
}

/**
 * Entry point para trigger one-shot (Webhook imediato pós-`modo=gerar` ou Daisy-Chain).
 */
function continuarFlashcardsDeTutoria() {
  _limparTriggersFlashcards(_TRIGGER_CONTINUACAO_TUTORIA);
  processarFlashcardsDeTutoria({ reagendarHandler: _TRIGGER_CONTINUACAO_TUTORIA });
}

/**
 * Executa o ciclo bi-turma de tutoria com gravação atômica (só substitui
 * o consolidado antigo se TODOS os PDFs do lote forem gerados sem erro nem timeout).
 */
function _executarCicloFlashcardsTutoria() {
  const tempoInicio = Date.now();
  console.log(`\n============================================================`);
  console.log(`[INÍCIO] Fluxo de Tutoria -> Flashcards (bi-turma)`);

  const apiKey = CONFIG.getApiKey();
  if (!apiKey) {
    console.error('[FATAL] GEMINI_API_KEY não configurada.');
    return;
  }

  const turmasBase = getTurmasAtivasTutoria();
  const turmaPrioritaria = String(_getScriptPropertySafe(_PROP_PRIORITY_TURMA_TUTORIA) || '')
    .trim()
    .toUpperCase();
  const turmasTutoria = (turmaPrioritaria && turmasBase.includes(turmaPrioritaria))
    ? [turmaPrioritaria].concat(turmasBase.filter(sigla => sigla !== turmaPrioritaria))
    : turmasBase;

  if (turmaPrioritaria && turmasBase.includes(turmaPrioritaria)) {
    console.log(`[TURMA_ROUTER] Prioridade de webhook ativa para Tutoria: ${turmaPrioritaria} -> [${turmasTutoria.join(', ')}]`);
  } else {
    console.log(`[TURMA_ROUTER] Turmas com pasta de Tutoria ativa: ${turmasTutoria.join(', ')}`);
  }

  let totalLotesSalvos = 0;
  let totalCardsGerados = 0;
  let totalFalhas = 0;
  let atingiuTimeout = false;
  const turmasAfetadas = new Set();

  for (const turmaId of turmasTutoria) {
    if (Date.now() - tempoInicio > CONFIG.TEMPO_LIMITE_MS) {
      console.warn('[AVISO] Proteção de Tempo Limite (4.5 min) atingida antes de concluir todas as turmas de Tutoria.');
      atingiuTimeout = true;
      break;
    }

    const resultPdfs = _getTutoriaPdfs(turmaId);
    if (!resultPdfs || resultPdfs.arquivos.length === 0) {
      console.log(`[INFO][${turmaId}] Nenhum PDF de tutoria encontrado.`);
      continue;
    }

    const { arquivos, totalObjetivosGeral } = resultPdfs;
    console.log(`[INFO][${turmaId}] Encontrados ${arquivos.length} PDF(s) de Tutoria com ~${totalObjetivosGeral} objetivo(s).`);

    const nomeDestino = _gerarNomeDestinoTutoria(arquivos);
    const idPastaDestino = obterPastaSaidaFlashcard(turmaId, 'Tutoria');
    const dedup = _verificarDeduplicacao(arquivos, nomeDestino, idPastaDestino);

    if (!dedup.deveProcessar) {
      console.log(`[PULO][${turmaId}] O consolidado "${nomeDestino}" já existe e está atualizado.`);
      continue;
    }

    const resLote = _processarPdfsTutoria(arquivos, totalObjetivosGeral, apiKey, tempoInicio, turmaId);
    totalFalhas += resLote.falhas;
    if (resLote.atingiuTimeout) atingiuTimeout = true;

    // Garantia atômica: só salva e substitui o antigo se TODOS os PDFs do lote tiveram sucesso
    const loteCompleto = !resLote.atingiuTimeout && resLote.falhas === 0 && resLote.blocosConsolidados.length === arquivos.length;

    if (loteCompleto) {
      const salvo = _salvarConsolidadoTutoria(
        nomeDestino,
        resLote.blocosConsolidados,
        resLote.metaNomes,
        idPastaDestino,
        dedup.arquivoExistente,
        turmaId,
        resLote.totalCards
      );
      if (salvo) {
        totalLotesSalvos++;
        totalCardsGerados += resLote.totalCards;
        turmasAfetadas.add(turmaId);
      } else {
        totalFalhas++;
        turmasAfetadas.add(turmaId);
      }
    } else {
      turmasAfetadas.add(turmaId);
      console.warn(
        `[ROLLBACK SEGURO][${turmaId}] Lote incompleto (${resLote.blocosConsolidados.length}/${arquivos.length} PDFs, ` +
        `falhas=${resLote.falhas}, timeout=${resLote.atingiuTimeout}). Consolidado anterior preservado sem sobrescrita parcial.`
      );
    }

    if (atingiuTimeout) break;
  }

  const duracao = Math.round((Date.now() - tempoInicio) / 1000);
  console.log(`[FIM] Tutoria concluída em ${duracao}s. Consolidados salvos: ${totalLotesSalvos} (${totalCardsGerados} cards) | Falhas: ${totalFalhas} | Timeout: ${atingiuTimeout}`);
  console.log(`============================================================\n`);

  if (atingiuTimeout) {
    _agendarTriggerFlashcards(_TRIGGER_CONTINUACAO_TUTORIA, CONFIG.DAISY_CHAIN_DELAY_MS || 60000);
  } else if (turmaPrioritaria) {
    _deleteScriptPropertySafe(_PROP_PRIORITY_TURMA_TUTORIA);
  }

  NotificationUtils.sendExecutionReport({
    moduleName: 'Tutoria',
    successCount: totalLotesSalvos,
    totalCards: totalCardsGerados,
    failureCount: totalFalhas,
    duration: duracao,
    outputFolder: 'Tutoria',
    turmas: Array.from(turmasAfetadas)
  });
}

/**
 * Lê a pasta de tutoria de uma turma e retorna os PDFs válidos (ignorando
 * consolidados `* — Completo.pdf` e arquivos ocultos/temporários), deduplicados
 * e ordenados de forma determinística, junto ao total de objetivos.
 *
 * @param {string} turmaId
 * @returns {{arquivos: GoogleAppsScript.Drive.File[], totalObjetivosGeral: number}|null}
 */
function _getTutoriaPdfs(turmaId) {
  const turmaConfig = getConfigTurma(turmaId);
  if (!turmaConfig || !turmaConfig.ID_PASTA_ENTRADA_TUTORIA) return null;

  let folder;
  try {
    folder = DriveUtils.obterPastaCacheada(turmaConfig.ID_PASTA_ENTRADA_TUTORIA);
  } catch (e) {
    console.error(`[ERRO][${turmaId}] Falha ao acessar pasta Tutoria: ${e.message}`);
    return null;
  }

  const iter = folder.getFilesByType('application/pdf');
  const arquivosUnicosMap = new Map();

  while (iter.hasNext()) {
    const f = iter.next();
    if (f.isTrashed()) continue;

    const nomeNormalizado = String(f.getName() || '').normalize('NFC').trim();
    const filtro = _deveIgnorarPdfTutoria(nomeNormalizado);
    if (filtro.ignorar) {
      console.log(`[IGNORADO][${turmaId}] "${nomeNormalizado || '(sem nome)'}" (${filtro.motivo}).`);
      continue;
    }

    const chave = nomeNormalizado.toLowerCase();
    const atualizadoMs = (typeof f.getLastUpdated === 'function' && f.getLastUpdated())
      ? f.getLastUpdated().getTime()
      : 0;
    const idAtual = typeof f.getId === 'function' ? String(f.getId() || '') : '';

    if (!arquivosUnicosMap.has(chave)) {
      arquivosUnicosMap.set(chave, { arquivo: f, nome: nomeNormalizado, atualizadoMs: atualizadoMs, id: idAtual });
    } else {
      const existente = arquivosUnicosMap.get(chave);
      const maisRecente = atualizadoMs > existente.atualizadoMs ||
        (atualizadoMs === existente.atualizadoMs && idAtual > existente.id);
      if (maisRecente) {
        arquivosUnicosMap.set(chave, { arquivo: f, nome: nomeNormalizado, atualizadoMs: atualizadoMs, id: idAtual });
      }
    }
  }

  const entradasOrdenadas = Array.from(arquivosUnicosMap.values()).sort((a, b) => {
    const cmp = a.nome.localeCompare(b.nome, 'pt-BR', { numeric: true, sensitivity: 'base' });
    if (cmp !== 0) return cmp;
    if (a.nome !== b.nome) return a.nome < b.nome ? -1 : 1;
    return a.id < b.id ? -1 : (a.id > b.id ? 1 : 0);
  });

  const arquivos = [];
  let totalObjetivosGeral = 0;
  for (const entrada of entradasOrdenadas) {
    arquivos.push(entrada.arquivo);
    totalObjetivosGeral += NamingUtils.contarObjetivosNoNome(entrada.nome);
  }

  return {
    arquivos: arquivos,
    totalObjetivosGeral: totalObjetivosGeral
  };
}

/**
 * Gera o nome consolidado do arquivo de saída da tutoria (ordenado para determinismo).
 * @param {GoogleAppsScript.Drive.File[]} arquivos
 * @returns {string}
 */
function _gerarNomeDestinoTutoria(arquivos) {
  const nomesOrdenados = arquivos
    .map(f => f.getName().replace(/\.pdf$/i, '').replace(/\//g, '-'))
    .sort();
  return NamingUtils.gerarNomeFlashcardLimpo(`Tutoria - ${nomesOrdenados.join(' + ')}`);
}

/**
 * Verifica se o consolidado já existe e se está atualizado.
 * NÃO exclui o arquivo existente aqui — a substituição só acontece após o novo lote completar.
 *
 * @param {GoogleAppsScript.Drive.File[]} arquivos
 * @param {string} nomeDestino
 * @param {string} idPastaDestino
 * @returns {{deveProcessar: boolean, arquivoExistente: GoogleAppsScript.Drive.File|null}}
 */
function _verificarDeduplicacao(arquivos, nomeDestino, idPastaDestino) {
  const arquivoExistente = DriveUtils.checkArquivoExistente(nomeDestino, 'Tutoria', 'Tutoria', idPastaDestino);
  if (arquivoExistente) {
    const dataCards = Math.max(arquivoExistente.getDateCreated().getTime(), arquivoExistente.getLastUpdated().getTime());
    const pdfAtualizado = arquivos.some(f => f.getLastUpdated().getTime() > dataCards);

    if (!pdfAtualizado) {
      return { deveProcessar: false, arquivoExistente: arquivoExistente };
    }

    console.log(`[INFO] Mudança detectada nos PDFs. Consolidado "${nomeDestino}" será regenerado com substituição atômica.`);
  }
  return { deveProcessar: true, arquivoExistente: arquivoExistente };
}

/**
 * Processa um único PDF de tutoria: valida tamanho, extrai Base64, chama Gemini e
 * higieniza/valida os cards gerados, retornando o bloco H2 limpo (sem emoji) pronto
 * para virar pílula de "Assuntos" no leitor nativo do portal.
 *
 * @param {GoogleAppsScript.Drive.File} arquivo
 * @param {number} totalObjetivosGeral
 * @param {string} apiKey
 * @param {number} tempoInicio
 * @param {string} turmaId
 * @returns {{ok: boolean, bloco: string, metaNome: string, cards: number}}
 */
function _processarPdfTutoriaUnico(arquivo, totalObjetivosGeral, apiKey, tempoInicio, turmaId) {
  const inicioArquivo = Date.now();
  const nomeOriginal = arquivo.getName();
  const limiteLocal = NamingUtils.calcularLimiteFlashcardsTutoria(nomeOriginal, totalObjetivosGeral);
  const maxBytes = CONFIG.MAX_PDF_BYTES || (18 * 1024 * 1024);

  console.log(`\n[LENDO][${turmaId}] PDF Tutoria: "${nomeOriginal}" -> Meta: ${limiteLocal} cards`);

  const tamanhoBytes = arquivo.getSize();
  if (tamanhoBytes > maxBytes) {
    const mb = (tamanhoBytes / (1024 * 1024)).toFixed(1);
    console.error(`[ERRO][${turmaId}] PDF "${nomeOriginal}" excede o limite seguro (${mb} MB > ${(maxBytes / (1024 * 1024)).toFixed(0)} MB). Pulando.`);
    SheetsLogger.registrar({ script: 'Tutoria', arquivo: nomeOriginal, disciplina: 'Tutoria', status: `ERRO_TAMANHO [${turmaId}]`, duracao: 0 });
    return { ok: false, bloco: '', metaNome: '', cards: 0 };
  }

  let pdfBase64 = '';
  try {
    pdfBase64 = Utilities.base64Encode(arquivo.getBlob().getBytes());
  } catch (e) {
    console.error(`[ERRO][${turmaId}] Falha ao ler/codificar PDF "${nomeOriginal}": ${e.message}`);
    SheetsLogger.registrar({ script: 'Tutoria', arquivo: nomeOriginal, disciplina: 'Tutoria', status: `ERRO_LEITURA [${turmaId}]`, duracao: 0 });
    return { ok: false, bloco: '', metaNome: '', cards: 0 };
  }

  let resposta;
  try {
    resposta = GeminiAPI.gerarComPDF(pdfBase64, nomeOriginal, limiteLocal, apiKey, { tempoInicio: tempoInicio });
  } catch (e) {
    const duracaoErro = Math.round((Date.now() - inicioArquivo) / 1000);
    console.error(`[ERRO_API][${turmaId}] Falha no Gemini para "${nomeOriginal}": ${e.message}`);
    SheetsLogger.registrar({ script: 'Tutoria', arquivo: nomeOriginal, disciplina: 'Tutoria', status: `ERRO_API [${turmaId}]`, duracao: duracaoErro });
    return { ok: false, bloco: '', metaNome: '', cards: 0 };
  }

  const markdownLimpo = MarkdownUtils.higienizarFlashcards(resposta.texto);
  const cardsValidos = MarkdownUtils.contarCardsValidos(markdownLimpo);
  const duracaoArquivo = Math.round((Date.now() - inicioArquivo) / 1000);

  if (cardsValidos === 0) {
    console.error(`[ERRO_FORMATO][${turmaId}] Modelo ${resposta.modeloUtilizado} retornou 0 cards válidos para "${nomeOriginal}".`);
    SheetsLogger.registrar({
      script: 'Tutoria',
      arquivo: nomeOriginal,
      disciplina: 'Tutoria',
      status: `ERRO_FORMATO [${turmaId}]`,
      duracao: duracaoArquivo,
      modelo: resposta.modeloUtilizado
    });
    return { ok: false, bloco: '', metaNome: '', cards: 0 };
  }

  const tituloAssunto = NamingUtils.extrairAssuntoLimpo(nomeOriginal);
  console.log(`[SUCESSO][${turmaId}] "${nomeOriginal}" -> Assunto "${tituloAssunto}" (${cardsValidos} cards) via ${resposta.modeloUtilizado} em ${duracaoArquivo}s.`);
  SheetsLogger.registrar({
    script: 'Tutoria',
    arquivo: nomeOriginal,
    disciplina: 'Tutoria',
    status: `SUCESSO [${turmaId}] (${cardsValidos} cards)`,
    duracao: duracaoArquivo,
    modelo: resposta.modeloUtilizado
  });

  return {
    ok: true,
    bloco: `## ${tituloAssunto}\n\n${markdownLimpo}`,
    metaNome: `> - ${nomeOriginal}`,
    cards: cardsValidos
  };
}

/**
 * Processa o lote de PDFs da tutoria com guarda de timeout e throttling preditivo.
 *
 * @param {GoogleAppsScript.Drive.File[]} arquivos
 * @param {number} totalObjetivosGeral
 * @param {string} apiKey
 * @param {number} tempoInicio
 * @param {string} turmaId
 * @returns {{blocosConsolidados: string[], metaNomes: string[], totalCards: number, falhas: number, atingiuTimeout: boolean}}
 */
function _processarPdfsTutoria(arquivos, totalObjetivosGeral, apiKey, tempoInicio, turmaId) {
  const blocosConsolidados = [];
  const metaNomes = [];
  let totalCards = 0;
  let falhas = 0;
  let atingiuTimeout = false;

  for (let i = 0; i < arquivos.length; i++) {
    if (Date.now() - tempoInicio > CONFIG.TEMPO_LIMITE_MS) {
      console.warn(`[AVISO][${turmaId}] Proteção de Tempo Limite (4.5 min) atingida durante lote de tutoria.`);
      atingiuTimeout = true;
      break;
    }

    const item = _processarPdfTutoriaUnico(arquivos[i], totalObjetivosGeral, apiKey, tempoInicio, turmaId);
    if (item.ok) {
      blocosConsolidados.push(item.bloco);
      metaNomes.push(item.metaNome);
      totalCards += item.cards;
    } else {
      falhas++;
    }

    if (i < arquivos.length - 1 &&
        (Date.now() - tempoInicio + CONFIG.DELAY_ENTRE_ARQUIVOS_MS) < CONFIG.TEMPO_LIMITE_MS) {
      Utilities.sleep(CONFIG.DELAY_ENTRE_ARQUIVOS_MS);
    }
  }

  return { blocosConsolidados, metaNomes, totalCards, falhas, atingiuTimeout };
}

/**
 * Salva o consolidado final e só envia o arquivo antigo para a lixeira se um novo arquivo
 * separado tiver sido criado com sucesso.
 *
 * @param {string} nomeDestino
 * @param {string[]} blocosConsolidados
 * @param {string[]} metaNomes
 * @param {string} idPastaDestino
 * @param {GoogleAppsScript.Drive.File|null} arquivoAnterior
 * @param {string} turmaId
 * @param {number} totalCards
 * @returns {boolean}
 */
function _salvarConsolidadoTutoria(nomeDestino, blocosConsolidados, metaNomes, idPastaDestino, arquivoAnterior, turmaId, totalCards) {
  try {
    const conteudoFinal = blocosConsolidados.join('\n\n---\n\n');
    const metaDataHeader = `> **Fontes Originais:**\n${metaNomes.join('\n')}`;

    const arquivoSalvo = DriveUtils.saveMarkdownToFolder(
      nomeDestino,
      conteudoFinal,
      'Tutoria',
      metaDataHeader,
      idPastaDestino,
      'Tutoria',
      { totalCards: totalCards }
    );

    if (arquivoAnterior && arquivoSalvo && arquivoAnterior.getId() !== arquivoSalvo.getId()) {
      try {
        arquivoAnterior.setTrashed(true);
      } catch (trashErr) {
        console.warn(`[DRIVE][${turmaId}] Falha ao remover consolidado legado: ${trashErr.message}`);
      }
    }

    console.log(`\n[SUCESSO GLOBAL][${turmaId}] Consolidado "${nomeDestino}" salvo (${totalCards} cards).`);
    return true;
  } catch (e) {
    console.error(`[ERRO][${turmaId}] Falha ao salvar consolidado no Drive: ${e.message}`);
    return false;
  }
}
