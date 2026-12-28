// ============================================================================
// VIGIA DE ENTRADA HÍBRIDA (DRIVE -> GITHUB ACTIONS `transcribe_aulas` — D6/D7/D9)
// ============================================================================
//
// Monitora periodicamente `Entrada - UNDB` e `Entrada - CEUMA` respeitando:
//   1. Convenção híbrida (D6): áudio solto na raiz OU subpasta com áudios/slides PDF.
//   2. Janela de estabilização >= 5 min sobre o arquivo ou sobre subpasta + todos os filhos.
//   3. Anti-tempestade de dispatches: hash SHA-256 do snapshot estabilizado com cooldown
//      de 20 min em ScriptProperties enquanto o runner do GitHub Actions trabalha.
// ============================================================================

const _EXTENSOES_AUDIO_VIGIA = [
  '.m4a', '.mp3', '.wav', '.ogg', '.opus', '.flac', '.aac', '.webm', '.mp4', '.mpeg', '.mpga'
];

/**
 * Verifica se o nome pertence a arquivo/pasta oculta ou temporária de sistema.
 * @param {string} nome
 * @returns {boolean}
 */
function _ehNomeOcultoOuTempVigia(nome) {
  const limpo = String(nome || '').trim();
  if (!limpo) return true;
  if (limpo.startsWith('.') || limpo.startsWith('_') || limpo.startsWith('~$')) return true;
  const lower = limpo.toLowerCase();
  return lower === 'thumbs.db' || lower === 'desktop.ini';
}

/**
 * Verifica se o nome possui extensão de áudio suportada pelo transcribe_worker.
 * @param {string} nome
 * @returns {boolean}
 */
function _ehArquivoAudioSuportadoVigia(nome) {
  const lower = String(nome || '').trim().toLowerCase();
  for (let i = 0; i < _EXTENSOES_AUDIO_VIGIA.length; i++) {
    if (lower.endsWith(_EXTENSOES_AUDIO_VIGIA[i])) return true;
  }
  return false;
}

/**
 * Calcula hash SHA-256 hexadecimal determinístico de uma string UTF-8.
 * @param {string} texto
 * @returns {string}
 */
function _calcularSha256HexVigia(texto) {
  const digest = Utilities.computeDigest(
    Utilities.DigestAlgorithm.SHA_256,
    texto,
    Utilities.Charset.UTF_8
  );
  return digest
    .map(b => ((b < 0 ? b + 256 : b).toString(16)).padStart(2, '0'))
    .join('');
}

/**
 * Resolve a pasta `Entrada - {TURMA}` usando:
 *   1. `turmaConfig.ID_PASTA_ENTRADA_AUDIOS` (se configurado em TurmaRouter.js)
 *   2. `ScriptProperties` (`ID_PASTA_ENTRADA_AUDIOS_{SIGLA}` ou cache descoberto)
 *   3. Descoberta automática na pasta-mãe (`Transcrições - {SIGLA}`) de `ID_PASTA_ENTRADA`
 *
 * @param {string} turmaId
 * @param {Object} turmaConfig
 * @returns {GoogleAppsScript.Drive.Folder|null}
 */
function resolverPastaEntradaAudios(turmaId, turmaConfig) {
  const props = PropertiesService.getScriptProperties();
  const propExplicita = String(props.getProperty(`ID_PASTA_ENTRADA_AUDIOS_${turmaId}`) || '').trim();
  const idRouter = String((turmaConfig && turmaConfig.ID_PASTA_ENTRADA_AUDIOS) || '').trim();
  const propCacheKey = `ID_PASTA_ENTRADA_AUDIOS_CACHE_${turmaId}`;
  const idCacheado = String(props.getProperty(propCacheKey) || '').trim();

  const candidatosId = [idRouter, propExplicita, idCacheado].filter(
    id => id && !id.includes('[PENDENTE]') && !id.startsWith('PREENCHER_')
  );

  for (let i = 0; i < candidatosId.length; i++) {
    try {
      const folder = obterPastaCacheada(candidatosId[i]);
      if (folder && !folder.isTrashed()) {
        return folder;
      }
    } catch (e) {
      if (candidatosId[i] === idCacheado) {
        props.deleteProperty(propCacheKey);
      }
      console.warn(`[VIGIA][${turmaId}] ID de pasta de entrada inválido (${candidatosId[i]}): ${e.message}`);
    }
  }

  // Fallback: auto-descoberta na pasta-mãe de ID_PASTA_ENTRADA (`Transcricoes_Medicina - {TURMA}`)
  if (!turmaConfig || !turmaConfig.ID_PASTA_ENTRADA) {
    return null;
  }

  try {
    const pastaTxt = obterPastaCacheada(turmaConfig.ID_PASTA_ENTRADA);
    const pais = pastaTxt.getParents();
    if (!pais.hasNext()) return null;

    const pastaBase = pais.next();
    const nomesCandidatos = [
      `Entrada - ${turmaId}`,
      `Entrada ${turmaId}`,
      `${turmaId} - Entrada`
    ];

    for (let j = 0; j < nomesCandidatos.length; j++) {
      const subIt = pastaBase.getFoldersByName(nomesCandidatos[j]);
      while (subIt.hasNext()) {
        const sub = subIt.next();
        if (!sub.isTrashed()) {
          props.setProperty(propCacheKey, sub.getId());
          return sub;
        }
      }
    }
  } catch (err) {
    console.warn(`[VIGIA][${turmaId}] Não foi possível auto-descobrir pasta de entrada: ${err.message}`);
  }

  return null;
}

/**
 * Inspeciona uma pasta `Entrada - {TURMA}` aplicando convenção híbrida (D6) e
 * janela de estabilização `>= 5 min`.
 *
 * @param {string} turmaId
 * @param {GoogleAppsScript.Drive.Folder} pastaEntrada
 * @param {number} agoraMs
 * @param {number} janelaEstabilizacaoMs
 * @returns {{ estabilizados: Array<Object>, aguardando: number, ignorados: number }}
 */
function inspecionarPastaEntradaTurma(turmaId, pastaEntrada, agoraMs, janelaEstabilizacaoMs) {
  const estabilizados = [];
  let aguardando = 0;
  let ignorados = 0;

  // 1. Áudios soltos na raiz
  const arqIt = pastaEntrada.getFiles();
  while (arqIt.hasNext()) {
    const arq = arqIt.next();
    if (arq.isTrashed()) continue;

    const nome = arq.getName();
    if (_ehNomeOcultoOuTempVigia(nome)) continue;

    if (_ehArquivoAudioSuportadoVigia(nome)) {
      const tamanho = arq.getSize();
      const modMs = arq.getLastUpdated().getTime();
      const idadeMs = Math.max(0, agoraMs - modMs);

      if (tamanho <= 0 || idadeMs < janelaEstabilizacaoMs) {
        aguardando++;
        continue;
      }

      estabilizados.push({
        turma: turmaId,
        tipo: 'audio_solto',
        id: arq.getId(),
        mtimeMs: modMs,
        audios: 1
      });
    } else {
      ignorados++;
    }
  }

  // 2. Subpastas compostas na raiz (2+ áudios e/ou PDF de slides)
  const subIt = pastaEntrada.getFolders();
  while (subIt.hasNext()) {
    const sub = subIt.next();
    if (sub.isTrashed()) continue;

    const nomeSub = sub.getName();
    if (_ehNomeOcultoOuTempVigia(nomeSub)) continue;

    let maxModMs = sub.getLastUpdated().getTime();
    let qtdAudios = 0;
    let temArquivoZeroBytes = false;

    const filhosIt = sub.getFiles();
    while (filhosIt.hasNext()) {
      const filho = filhosIt.next();
      if (filho.isTrashed()) continue;

      const nomeFilho = filho.getName();
      if (_ehNomeOcultoOuTempVigia(nomeFilho)) continue;

      const filhoModMs = filho.getLastUpdated().getTime();
      if (filhoModMs > maxModMs) {
        maxModMs = filhoModMs;
      }

      if (filho.getSize() <= 0) {
        temArquivoZeroBytes = true;
      }

      if (_ehArquivoAudioSuportadoVigia(nomeFilho)) {
        qtdAudios++;
      }
    }

    const idadeSubMs = Math.max(0, agoraMs - maxModMs);
    if (temArquivoZeroBytes || idadeSubMs < janelaEstabilizacaoMs) {
      aguardando++;
      continue;
    }

    if (qtdAudios === 0) {
      ignorados++;
      continue;
    }

    estabilizados.push({
      turma: turmaId,
      tipo: 'subpasta',
      id: sub.getId(),
      mtimeMs: maxModMs,
      audios: qtdAudios
    });
  }

  estabilizados.sort((a, b) => (a.id < b.id ? -1 : (a.id > b.id ? 1 : 0)));
  return { estabilizados, aguardando, ignorados };
}

/**
 * Gatilho periódico (a cada 10 min): verifica `Entrada - UNDB` e `Entrada - CEUMA`
 * e dispara `repository_dispatch` (`transcribe_aulas`) quando houver aulas estabilizadas.
 *
 * @param {Object} [opcoes]
 * @param {boolean} [opcoes.forcar=false] - Ignora o cooldown de 20 min do último snapshot
 * @param {number} [opcoes.agoraMs] - Timestamp de referência (injetável para testes unitários)
 * @returns {{ acao: string, turmasDisparadas: string[], totalEstabilizados: number, totalAguardando: number }}
 */
function vigiarEntradaAudios(opcoes) {
  const opts = opcoes || {};
  const vigiaCfg = CONFIG.VIGIA_ENTRADA || {};
  const lock = LockService.getScriptLock();

  if (!lock.tryLock(vigiaCfg.LOCK_TIMEOUT_MS || 4000)) {
    console.log('[VIGIA LOCK] Outra rotina está em execução. Varredura adiada para o próximo ciclo.');
    return {
      acao: 'lock_ocupado',
      turmasDisparadas: [],
      totalEstabilizados: 0,
      totalAguardando: 0
    };
  }

  try {
    const tempoInicio = Date.now();
    const agoraMs = typeof opts.agoraMs === 'number' ? opts.agoraMs : tempoInicio;
    const janelaMs = typeof vigiaCfg.JANELA_ESTABILIZACAO_MS === 'number'
      ? vigiaCfg.JANELA_ESTABILIZACAO_MS
      : 5 * 60 * 1000;
    const cooldownMs = typeof vigiaCfg.DISPATCH_COOLDOWN_MS === 'number'
      ? vigiaCfg.DISPATCH_COOLDOWN_MS
      : 20 * 60 * 1000;

    const props = PropertiesService.getScriptProperties();
    const propHashKey = vigiaCfg.PROP_LAST_HASH || 'VIGIA_LAST_DISPATCH_HASH';
    const propTsKey = vigiaCfg.PROP_LAST_TS || 'VIGIA_LAST_DISPATCH_TS';

    const turmasAtivas = getTurmasAtivas();
    const turmasElegiveis = [];
    const todosEstabilizados = [];
    let totalAguardando = 0;

    for (let i = 0; i < turmasAtivas.length; i++) {
      if (Date.now() - tempoInicio > CONFIG.TEMPO_LIMITE_MS) {
        console.warn('[VIGIA] Tempo limite preventivo atingido durante inspeção.');
        break;
      }

      const turmaId = turmasAtivas[i];
      const turmaConfig = getConfigTurma(turmaId);
      const pastaEntrada = resolverPastaEntradaAudios(turmaId, turmaConfig);

      if (!pastaEntrada) {
        continue;
      }

      const resumo = inspecionarPastaEntradaTurma(turmaId, pastaEntrada, agoraMs, janelaMs);
      totalAguardando += resumo.aguardando;

      if (resumo.estabilizados.length > 0) {
        turmasElegiveis.push(turmaId);
        for (let k = 0; k < resumo.estabilizados.length; k++) {
          todosEstabilizados.push(resumo.estabilizados[k]);
        }
      }
    }

    if (todosEstabilizados.length === 0) {
      if (totalAguardando === 0 && props.getProperty(propHashKey)) {
        props.deleteProperty(propHashKey);
        props.deleteProperty(propTsKey);
      }
      console.log(`[VIGIA] Nenhuma aula estabilizada pronta (aguardando_estabilizacao=${totalAguardando}).`);
      return {
        acao: totalAguardando > 0 ? 'aguardando_estabilizacao' : 'fila_vazia',
        turmasDisparadas: [],
        totalEstabilizados: 0,
        totalAguardando: totalAguardando
      };
    }

    const snapshotSerializado = JSON.stringify(
      todosEstabilizados.map(it => `${it.turma}:${it.id}:${it.mtimeMs}:${it.audios}`)
    );
    const snapshotHash = _calcularSha256HexVigia(snapshotSerializado);
    const ultimoHash = String(props.getProperty(propHashKey) || '');
    const ultimoTs = Number(props.getProperty(propTsKey) || 0);

    if (!opts.forcar && ultimoHash === snapshotHash && (agoraMs - ultimoTs) < cooldownMs) {
      const decorridoSeg = Math.round((agoraMs - ultimoTs) / 1000);
      console.log(
        `[VIGIA COOLDOWN] Snapshot já disparado há ${decorridoSeg}s ` +
        `(${todosEstabilizados.length} aula(s) em ${turmasElegiveis.join(', ')}). Aguardando conclusão do GitHub Actions.`
      );
      return {
        acao: 'cooldown_ativo',
        turmasDisparadas: [],
        totalEstabilizados: todosEstabilizados.length,
        totalAguardando: totalAguardando
      };
    }

    const respDispatch = GitHubDispatch.dispararTranscribeAulas(turmasElegiveis, { tempoInicio });
    if (respDispatch.disparado) {
      props.setProperty(propHashKey, snapshotHash);
      props.setProperty(propTsKey, String(agoraMs));
      return {
        acao: 'disparado',
        turmasDisparadas: turmasElegiveis,
        totalEstabilizados: todosEstabilizados.length,
        totalAguardando: totalAguardando
      };
    }

    return {
      acao: 'falha_dispatch',
      turmasDisparadas: [],
      totalEstabilizados: todosEstabilizados.length,
      totalAguardando: totalAguardando
    };
  } finally {
    lock.releaseLock();
  }
}

/**
 * Utilitário manual no Editor do Apps Script: força o disparo imediato do
 * `transcribe_aulas` ignorando o cooldown do snapshot anterior.
 */
function forcarDisparoTranscricaoEntrada() {
  return vigiarEntradaAudios({ forcar: true });
}
