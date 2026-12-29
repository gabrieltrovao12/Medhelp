/**
 * Main.js
 * Orquestrador central que junta todas as peças: lê arquivos pendentes,
 * processa pela API Gemini, cria arquivos no destino e organiza o encerramento seguro.
 *
 * Resiliência (V.L.A.E.G.):
 *  - LockService contra execuções concorrentes (Trigger + Webhook)
 *  - Daisy-Chain Quota-Buster aos 4.5 min para retomar lotes pendentes em 1 min
 *  - Webhook doPost assíncrono com validação retrocompatível de WEBHOOK_SECRET
 */

const _TRIGGER_CONTINUACAO_HANDLER = 'continuarProcessamentoTranscricoes';

/**
 * Função principal acionada por Trigger Temporal ou agendada pelo Webhook (doPost).
 */
function processarNovasTranscricoes() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(CONFIG.LOCK_TIMEOUT_MS || 10000)) {
    console.warn('[LOCK] Outra instância de processarNovasTranscricoes já está em execução. Abortando esta chamada.');
    return;
  }

  try {
    _executarCicloTranscricoes();
  } finally {
    lock.releaseLock();
  }
}

/**
 * Entry point para triggers one-shot (Daisy-Chain e Webhook assíncrono).
 * Remove o próprio trigger temporário antes de rodar o pipeline.
 */
function continuarProcessamentoTranscricoes() {
  _limparTriggersTemporarios(_TRIGGER_CONTINUACAO_HANDLER);
  processarNovasTranscricoes();
}

/**
 * Executa o ciclo bi-turma protegido por LockService.
 */
function _executarCicloTranscricoes() {
  const tempoInicio = Date.now();

  const scriptProperties = PropertiesService.getScriptProperties();
  const apiKey = scriptProperties.getProperty('GEMINI_API_KEY');
  const apiKeyYoutube = scriptProperties.getProperty('YOUTUBE_API_KEY');

  if (!apiKey) {
    console.error('[FATAL] GEMINI_API_KEY não encontrada nas Propriedades do Script. Abortando fluxo.');
    return;
  }

  const turmasAtivas = getTurmasAtivas();
  console.log(`[TURMA_ROUTER] Turmas ativas neste ciclo: ${turmasAtivas.join(', ')}`);

  let processados = 0;
  let falhas      = 0;
  let quarentena  = 0;
  let atingiuTimeout = false;
  const turmasAfetadas = new Set();

  for (const turmaId of turmasAtivas) {
    if (Date.now() - tempoInicio > CONFIG.TEMPO_LIMITE_MS) {
      console.warn('[AVISO] Tempo limite de 4.5 min atingido antes de processar todas as turmas.');
      atingiuTimeout = true;
      break;
    }

    const turmaConfig = getConfigTurma(turmaId);
    const pastaEntrada = obterPastaCacheada(turmaConfig.ID_PASTA_ENTRADA);
    const listaArquivos = obterArquivosTextoPendentes(pastaEntrada);

    console.log(`\n[${turmaId}] ${listaArquivos.length} arquivo(s) .txt detectado(s) na pasta de entrada.`);

    for (let i = 0; i < listaArquivos.length; i++) {
      if (Date.now() - tempoInicio > CONFIG.TEMPO_LIMITE_MS) {
        console.warn(`[AVISO] Tempo limite atingido durante o lote de ${turmaId}. Encerrando com segurança.`);
        atingiuTimeout = true;
        break;
      }

      const arquivo = listaArquivos[i];
      const contexto = { apiKey, apiKeyYoutube, tempoInicio, turmaConfig, turmaId };
      const resultado = processarArquivoIndividual(arquivo, contexto);

      if (resultado === true) {
        processados++;
        turmasAfetadas.add(turmaId);
      } else if (resultado === null) {
        quarentena++;
      } else {
        falhas++;
        turmasAfetadas.add(turmaId);
      }

      // Pausa Preditiva (Throttling) apenas se houver próximo arquivo e orçamento de tempo
      if (i < listaArquivos.length - 1 && (Date.now() - tempoInicio + CONFIG.INTERVALO_ENTRE_ARQUIVOS_MS) < CONFIG.TEMPO_LIMITE_MS) {
        console.log(`[ESPERA] Aguardando ${CONFIG.INTERVALO_ENTRE_ARQUIVOS_MS / 1000}s para proteção de cota...`);
        Utilities.sleep(CONFIG.INTERVALO_ENTRE_ARQUIVOS_MS);
      }
    }

    if (atingiuTimeout) break;
  }

  console.log(`\n[FIM] Ciclo concluído. Processados: ${processados} | Falhas: ${falhas} | Quarentena: ${quarentena} | Timeout: ${atingiuTimeout}`);

  if (atingiuTimeout) {
    _agendarContinuacao(_TRIGGER_CONTINUACAO_HANDLER, CONFIG.DAISY_CHAIN_DELAY_MS || 60000);
  }

  if (processados > 0 || falhas > 0) {
    enviarNotificacaoEmail(processados, falhas, quarentena, Array.from(turmasAfetadas));
  }

  // Aciona o webhook assíncrono de flashcards se tivermos gerado novos resumos
  if (processados > 0) {
    acionarWebhookFlashcards();
  }
}

/**
 * Processa um único arquivo de transcrição.
 *
 * @param {GoogleAppsScript.Drive.File} arquivo
 * @param {Object} contexto
 * @returns {true|false|null} true=sucesso, false=falha real, null=arquivo em quarentena (mal nomeado)
 */
function processarArquivoIndividual(arquivo, contexto) {
  const { apiKey, apiKeyYoutube, tempoInicio, turmaConfig, turmaId } = contexto;
  const inicioArquivo = Date.now();
  const nomeOriginal = arquivo.getName().replace(/\.txt$/i, '');
  const parents = arquivo.getParents();
  const pastaOrigemId = parents.hasNext() ? parents.next().getId() : null;

  const turmaDetectada = detectarTurma(nomeOriginal, pastaOrigemId);
  if (turmaDetectada === 'QUARENTENA') {
    console.warn(`[QUARENTENA] Arquivo "${nomeOriginal}" ignorado. Sem turma reconhecível.`);
    SheetsLogger.registrar({ script: 'ResumosTranscricao', arquivo: nomeOriginal, disciplina: '—', status: 'TURMA_DESCONHECIDA', duracao: 0 });
    return null;
  }

  // Usa efetivamente a turma detectada pelo prefixo caso um arquivo de outra turma caia na pasta errada
  let turmaEfetiva = turmaId;
  let configEfetiva = turmaConfig;
  if (turmaDetectada !== turmaId) {
    const cfgDetectada = getConfigTurma(turmaDetectada);
    if (cfgDetectada) {
      console.warn(`[TURMA_ROUTER] Arquivo "${nomeOriginal}" encontrado na pasta de ${turmaId}, mas prefixo indica ${turmaDetectada}. Roteando para ${turmaDetectada}.`);
      turmaEfetiva = turmaDetectada;
      configEfetiva = cfgDetectada;
    }
  }

  const nomeLimpo = limparNomeArquivo(nomeOriginal);
  console.log(`\n[INÍCIO][${turmaEfetiva}] Processando: "${nomeOriginal}" → "${nomeLimpo}"`);

  let textoBruto;
  try {
    textoBruto = lerConteudoArquivo(arquivo);
  } catch (e) {
    console.error(`[ERRO][${turmaEfetiva}] Falha de I/O ao ler o arquivo "${nomeOriginal}": ${e.message}`);
    SheetsLogger.registrar({ script: 'ResumosTranscricao', arquivo: nomeOriginal, disciplina: 'Resumo', status: `ERRO_LEITURA [${turmaEfetiva}]`, duracao: 0 });
    return false;
  }

  const promptUsuario = construirPromptTranscricao(textoBruto, nomeOriginal);
  const respostaGemini = chamarGemini(promptUsuario, apiKey, SYSTEM_INSTRUCTION_TEORIA, {
    tempoInicio: tempoInicio,
    incluirMetadados: true
  });

  if (!respostaGemini || !respostaGemini.resultado) {
    console.error(`[FALHA][${turmaEfetiva}] API não retornou texto válido para "${nomeOriginal}". ` +
                  'O arquivo .txt permanece na pasta de entrada para próxima tentativa.');
    const duracaoFalha = Math.round((Date.now() - inicioArquivo) / 1000);
    SheetsLogger.registrar({ script: 'ResumosTranscricao', arquivo: nomeOriginal, disciplina: 'Resumo', status: `ERRO_API [${turmaEfetiva}]`, duracao: duracaoFalha });
    return false;
  }

  const resumoGerado = respostaGemini.resultado;
  const modeloUtilizado = respostaGemini.modeloUtilizado;

  try {
    const tituloLimpo = nomeLimpo.replace(/\s*\(Resumo\)\s*/gi, '').trim();
    const rodapeRevisao = construirLembreteFlashcards(configEfetiva);
    let corpoResumo = resumoGerado.trim();
    if (rodapeRevisao) {
      corpoResumo = `${corpoResumo}\n\n${rodapeRevisao}`;
    }
    let resumoFinal = `# ${tituloLimpo}\n\n${corpoResumo}`;

    // Só executa curadoria de vídeo se ainda houver margem segura no orçamento de tempo
    if (Date.now() - tempoInicio < CONFIG.TEMPO_LIMITE_MS) {
      const videoMd = YouTubeCurator.obterRecomendacaoDeVideo(tituloLimpo, apiKey, apiKeyYoutube, tempoInicio);
      if (videoMd) {
        resumoFinal = `# ${tituloLimpo}\n\n${videoMd}\n\n${corpoResumo}`;
      }
    } else {
      console.warn(`[YouTubeCurator] Tempo próximo do teto. Pulando curadoria de vídeo para "${tituloLimpo}".`);
    }

    salvarResumo(`${tituloLimpo} (resumo)`, resumoFinal, configEfetiva.ID_PASTA_RESUMOS);
    arquivarArquivo(arquivo, configEfetiva.ID_PASTA_ARQUIVADOS);
    excluirAudiosDaAula(textoBruto, nomeOriginal, configEfetiva.ID_PASTA_AUDIOS);

    const duracaoArquivo = Math.round((Date.now() - inicioArquivo) / 1000);
    console.log(`[SUCESSO][${turmaEfetiva}] "${tituloLimpo} (resumo).md" gerado via ${modeloUtilizado} em ${duracaoArquivo}s. Original arquivado.`);
    SheetsLogger.registrar({
      script: 'ResumosTranscricao',
      arquivo: nomeOriginal,
      disciplina: 'Resumo',
      status: `SUCESSO [${turmaEfetiva}]`,
      duracao: duracaoArquivo,
      modelo: modeloUtilizado
    });
    return true;

  } catch (e) {
    const duracaoErro = Math.round((Date.now() - inicioArquivo) / 1000);
    console.error(`[ERRO][${turmaEfetiva}] Falha de I/O ao salvar "${nomeLimpo}": ${e.message}. ` +
                  'O arquivo .txt permanece na pasta de entrada para tentativa futura.');
    SheetsLogger.registrar({
      script: 'ResumosTranscricao',
      arquivo: nomeOriginal,
      disciplina: 'Resumo',
      status: `ERRO_IO [${turmaEfetiva}]`,
      duracao: duracaoErro,
      modelo: modeloUtilizado
    });
    return false;
  }
}

/**
 * Constrói o lembrete discreto e determinístico de revisão ativa nos Flashcards
 * da plataforma (custo zero de tokens LLM; link clicável apenas se configurado na turma).
 *
 * @param {Object|null} turmaConfig
 * @returns {string}
 */
function construirLembreteFlashcards(turmaConfig) {
  const url = turmaConfig && turmaConfig.URL_FLASHCARDS ? String(turmaConfig.URL_FLASHCARDS).trim() : '';
  if (url) {
    return `> **Revisão Ativa:** Consolide a memorização deste tema praticando nos [Flashcards da plataforma](${url}).`;
  }
  return '> **Revisão Ativa:** Consolide a memorização deste tema praticando nos **Flashcards da plataforma**.';
}

/**
 * Remove prefixos e formatações indesejadas do nome do arquivo, preservando a categoria no início.
 * Usa fronteiras de palavra (\b) para não mutilar termos médicos como "Infarto Lacunar".
 * Filtros suportados: TFC, LHM, Conferência, Lacuna Zero.
 *
 * @param {string} nomeOriginal
 * @returns {string}
 */
function limparNomeArquivo(nomeOriginal) {
  // Etapa 0: remove o prefixo de turma ("UNDB - " ou "CEUMA - ")
  const nomeBase = (nomeOriginal || '').replace(/^(UNDB|CEUMA)\s*-\s*/i, '').trim();

  // 1. Detecta categoria usando fronteiras de palavra (insensível a acentos)
  const nomeNorm = nomeBase
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '');

  let categoria = '';
  if (/\btfc\b/.test(nomeNorm))                               categoria = 'TFC';
  else if (/\blhm\b/.test(nomeNorm))                          categoria = 'LHM';
  else if (/\b(conferencia|tutoria)\b/.test(nomeNorm))        categoria = 'Conferência';
  else if (/\blacuna(\s+zero)?\b/.test(nomeNorm))             categoria = 'Lacuna Zero';

  // 2. Remove apenas os tokens de categoria como palavras inteiras e colchetes
  let resto = nomeBase
    .replace(/\bconfer[eê]ncia\b/gi, '')
    .replace(/\btutoria\b/gi, '')
    .replace(/\btfc\b/gi, '')
    .replace(/\blhm\b/gi, '')
    .replace(/\blacuna(\s+zero)?\b/gi, '')
    .replace(/[\[\]]/g, '')
    .replace(/\s{2,}/g, ' ')
    .trim();

  // 3. Remove numeração sequencial inicial (ex: "01 - ") e hifens órfãos
  resto = resto
    .replace(/^-\s*/, '')
    .replace(/^\d+\s*-\s*/, '')
    .replace(/^-\s*/, '')
    .replace(/\s*-\s*$/, '')
    .replace(/\s*-\s*-\s*/g, ' - ')
    .trim();

  // 4. Remonta no formato padronizado se houver categoria
  if (categoria) {
    return resto ? `${categoria} - ${resto}` : categoria;
  }
  return resto;
}

/**
 * Envia um e-mail HTML editorial (padrão V.L.A.E.G.) com o relatório do lote processado.
 *
 * @param {number} processados
 * @param {number} falhas
 * @param {number} [quarentena=0]
 * @param {string[]} [turmas=[]]
 */
function enviarNotificacaoEmail(processados, falhas, quarentena, turmas) {
  try {
    const qtdQuarentena = quarentena || 0;
    const listaTurmas = (turmas && turmas.length > 0) ? turmas.join(', ') : '—';
    const dataStr = Utilities.formatDate(new Date(), Session.getScriptTimeZone(), 'dd/MM/yyyy HH:mm');

    const assunto = falhas > 0
      ? `[Medhelp ⚠️] Transcrições: ${processados} OK, ${falhas} FALHA(S)`
      : `[Medhelp ✅] Transcrições concluídas: ${processados} resumo(s) gerado(s)`;

    const corpoTexto = [
      `Relatório de Automação de Transcrições — ${dataStr}`,
      `Turmas: ${listaTurmas}`,
      `Processados com sucesso: ${processados}`,
      `Falhas: ${falhas}`,
      `Quarentena: ${qtdQuarentena}`,
      falhas > 0 ? 'Arquivos com falha permanecem na pasta de entrada para próxima tentativa.' : ''
    ].filter(Boolean).join('\n');

    const corDestaque = falhas > 0 ? '#B45309' : '#556B2F';
    const htmlBody = `
      <div style="font-family:Inter,Arial,sans-serif;max-width:560px;margin:0 auto;border:1px solid #E2E8F0;border-radius:8px;overflow:hidden;color:#1E293B;">
        <div style="background:#0F172A;color:#FFFFFF;padding:18px 24px;border-bottom:4px solid ${corDestaque};">
          <div style="font-size:12px;letter-spacing:1px;text-transform:uppercase;color:#94A3B8;">Medhelp • Pipeline de Transcrições</div>
          <h2 style="margin:6px 0 0;font-size:18px;font-weight:700;">Relatório de Execução</h2>
        </div>
        <div style="padding:20px 24px;background:#FFFFFF;">
          <p style="margin:0 0 14px;font-size:13px;color:#475569;">Ciclo finalizado em <strong>${dataStr}</strong> • Turmas: <strong>${listaTurmas}</strong></p>
          <table style="width:100%;border-collapse:collapse;font-size:14px;">
            <tr style="border-bottom:1px solid #E2E8F0;">
              <td style="padding:10px 8px;">✅ Processados com sucesso</td>
              <td style="padding:10px 8px;text-align:right;font-weight:700;color:#556B2F;">${processados}</td>
            </tr>
            <tr style="border-bottom:1px solid #E2E8F0;background:#F8FAFC;">
              <td style="padding:10px 8px;">❌ Falhas</td>
              <td style="padding:10px 8px;text-align:right;font-weight:700;color:${falhas > 0 ? '#DC2626' : '#64748B'};">${falhas}</td>
            </tr>
            <tr>
              <td style="padding:10px 8px;">⚠️ Quarentena (nome inválido)</td>
              <td style="padding:10px 8px;text-align:right;font-weight:700;color:#64748B;">${qtdQuarentena}</td>
            </tr>
          </table>
          ${falhas > 0 ? '<div style="margin-top:16px;padding:12px 14px;background:#FEF3C7;border-left:4px solid #D97706;font-size:13px;color:#92400E;">Arquivos com falha permaneceram na pasta de entrada para nova tentativa. Consulte o log no Apps Script ou a planilha de produção.</div>' : ''}
        </div>
      </div>`;

    MailApp.sendEmail({
      to: Session.getEffectiveUser().getEmail(),
      subject: assunto,
      body: corpoTexto,
      htmlBody: htmlBody
    });
    console.log('[EMAIL] Notificação HTML de relatório enviada.');
  } catch (e) {
    console.warn(`[EMAIL] Falha ao enviar notificação: ${e.message}`);
  }
}

/**
 * Valida token opcional de webhook (retrocompatível: só bloqueia se WEBHOOK_SECRET
 * estiver configurada nas ScriptProperties).
 *
 * @param {Object} e - Evento doPost
 * @returns {boolean}
 */
function _validarTokenWebhook(e) {
  const expectedSecret = PropertiesService.getScriptProperties().getProperty('WEBHOOK_SECRET');
  if (!expectedSecret) {
    console.warn('[SEGURANÇA] WEBHOOK_SECRET não configurada. Configure nas ScriptProperties para proteger o endpoint doPost.');
    return true;
  }

  let receivedToken = e && e.parameter && (e.parameter.token || e.parameter.secret);
  if (!receivedToken && e && e.postData && e.postData.contents) {
    try {
      const body = JSON.parse(e.postData.contents);
      receivedToken = body.token || body.secret;
    } catch (_) {
      // Corpo não-JSON — token ausente
    }
  }

  return receivedToken === expectedSecret;
}

/**
 * Remove triggers one-shot antigos para evitar acúmulo de gatilhos no projeto.
 * @param {string} handlerName
 */
function _limparTriggersTemporarios(handlerName) {
  try {
    const triggers = ScriptApp.getProjectTriggers();
    triggers.forEach(t => {
      if (t.getHandlerFunction() === handlerName) {
        ScriptApp.deleteTrigger(t);
      }
    });
  } catch (e) {
    console.warn(`[TRIGGER] Falha ao limpar triggers de ${handlerName}: ${e.message}`);
  }
}

/**
 * Agenda uma execução one-shot assíncrona (usado por doPost e Daisy-Chain Quota-Buster).
 * @param {string} handlerName
 * @param {number} delayMs
 */
function _agendarContinuacao(handlerName, delayMs) {
  try {
    _limparTriggersTemporarios(handlerName);
    ScriptApp.newTrigger(handlerName)
      .timeBased()
      .after(Math.max(1000, delayMs))
      .create();
    console.log(`[TRIGGER] Execução "${handlerName}" agendada para daqui a ${Math.round(delayMs / 1000)}s.`);
  } catch (e) {
    console.error(`[TRIGGER ERRO] Falha ao agendar "${handlerName}": ${e.message}`);
  }
}

/**
 * Receptor de Webhook (HTTP POST).
 * Acionado pelo Google Colab quando a transcrição Whisper termina.
 * Responde imediatamente e agenda o pipeline via trigger assíncrono para evitar timeout HTTP.
 *
 * @param {Object} e - Evento de post do Apps Script
 * @returns {GoogleAppsScript.Content.TextOutput} Resposta em formato JSON
 */
function doPost(e) {
  if (!_validarTokenWebhook(e)) {
    console.warn('[WEBHOOK] Requisição rejeitada: token inválido ou ausente.');
    return ContentService.createTextOutput(JSON.stringify({
      status: 'erro',
      mensagem: 'Não autorizado.'
    })).setMimeType(ContentService.MimeType.JSON);
  }

  try {
    console.log('[WEBHOOK] Acionador autenticado. Agendando processamento assíncrono...');
    _agendarContinuacao(_TRIGGER_CONTINUACAO_HANDLER, CONFIG.PAUSA_WEBHOOK_SYNC_MS || 5000);

    return ContentService.createTextOutput(JSON.stringify({
      status: 'agendado',
      mensagem: 'Processamento de transcrições agendado com segurança.'
    })).setMimeType(ContentService.MimeType.JSON);

  } catch (err) {
    console.error(`[WEBHOOK ERRO FATAL] Falha ao agendar pipeline: ${err.message}`);

    return ContentService.createTextOutput(JSON.stringify({
      status: 'erro',
      mensagem: err.message
    })).setMimeType(ContentService.MimeType.JSON);
  }
}

/**
 * Aciona o webhook assíncrono do projeto Medhelp Flashcards para iniciar
 * a geração automática dos flashcards a partir dos novos resumos.
 */
function acionarWebhookFlashcards() {
  const props = PropertiesService.getScriptProperties();
  const url = props.getProperty('WEBHOOK_FLASHCARDS_URL');

  if (!url) {
    console.warn('[AVISO] WEBHOOK_FLASHCARDS_URL não configurada nas Propriedades do Script. Ignorando acionamento do Flashcards.');
    return;
  }

  try {
    console.log('[WEBHOOK OUT] Acionando pipeline assíncrono de Flashcards...');

    const secret = props.getProperty('WEBHOOK_FLASHCARDS_SECRET') || props.getProperty('WEBHOOK_SECRET') || '';
    const bodyPayload = { origem: 'automacao-transcricoes' };
    if (secret) bodyPayload.token = secret;

    const options = {
      method: 'post',
      contentType: 'application/json',
      payload: JSON.stringify(bodyPayload),
      muteHttpExceptions: true
    };

    const response = UrlFetchApp.fetch(url, options);
    console.log(`[WEBHOOK OUT] Resposta Flashcards (HTTP ${response.getResponseCode()}): ${response.getContentText()}`);
  } catch (e) {
    console.error(`[WEBHOOK OUT ERRO] Falha ao acionar o webhook do Flashcards: ${e.message}`);
  }
}
