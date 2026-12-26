// ============================================================================
// MEDHELP — ORQUESTRADOR PRINCIPAL, TRIGGERS E DIAGNÓSTICO (LINK & GATILHO)
// ============================================================================

/**
 * Obtém o token Fine-Grained do GitHub salvo em ScriptProperties.
 * @returns {string}
 */
function _obterTokenGitHubObrigatorio() {
  const props = PropertiesService.getScriptProperties();
  const token = String(props.getProperty(CATALOGO_CONFIG.PROP_GITHUB_TOKEN) || '').trim();
  if (!token) {
    const err = new Error(
      'Propriedade GITHUB_TOKEN ausente em ScriptProperties.Configure em Configurações do Projeto > Propriedades do Script.'
    );
    err.code = 'MISSING_TOKEN';
    throw err;
  }
  return token;
}

/**
 * Envia alerta HTML editorial caso ocorra erro crítico (ex: token expirado ou pasta inacessível),
 * limitado a 1 envio a cada 12 horas para nunca gerar spam.
 * @param {Error} erro
 */
function _notificarErroComCooldown(erro) {
  try {
    const props = PropertiesService.getScriptProperties();
    const agora = Date.now();
    const ultimoEnvio = Number(props.getProperty(CATALOGO_CONFIG.PROP_LAST_ALERT_TS) || 0);

    if (agora - ultimoEnvio < CATALOGO_CONFIG.ALERT_COOLDOWN_MS) {
      console.warn('[ALERTA SUPRIMIDO] Cooldown de 12h ativo para alertas por e-mail.');
      return;
    }

    const emailDestino = Session.getEffectiveUser().getEmail();
    if (!emailDestino) return;

    const dataStr = Utilities.formatDate(new Date(), Session.getScriptTimeZone(), 'dd/MM/yyyy HH:mm');
    const mensagemSegura = String(erro && erro.message ? erro.message : erro)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');

    const htmlBody = `
      <div style="font-family:Inter,Arial,sans-serif;max-width:560px;margin:0 auto;border:1px solid #E3E7DF;border-radius:10px;overflow:hidden;color:#1F2D3A;background:#FFFFFF;">
        <div style="background:#9A5B25;color:#FFFFFF;padding:18px 24px;">
          <div style="font-size:11px;letter-spacing:0.8px;text-transform:uppercase;opacity:0.9;">Medhelp • Catálogo Espelhado do Drive</div>
          <h2 style="margin:6px 0 0;font-size:18px;font-weight:700;">Atenção na Sincronização Automática</h2>
        </div>
        <div style="padding:20px 24px;font-size:14px;line-height:1.55;">
          <p style="margin:0 0 12px;color:#5F6E7B;">Ocorrido em <strong>${dataStr}</strong>:</p>
          <div style="padding:12px 14px;background:#FCF6EF;border-left:3px solid #9A5B25;color:#8C4F1F;margin-bottom:14px;">
            ${mensagemSegura}
          </div>
          <p style="margin:0;font-size:13px;color:#5F6E7B;">
            O catálogo anterior em <code>${CATALOGO_CONFIG.GITHUB.FILE_PATH}</code> permaneceu intacto no ar. Verifique o <code>GITHUB_TOKEN</code> em Propriedades do Script ou execute <code>diagnosticarConexao()</code>.
          </p>
        </div>
      </div>`;

    MailApp.sendEmail({
      to: emailDestino,
      subject: '[Medhelp] Alerta na sincronização do Catálogo do Drive',
      body: `Falha na sincronização do Catálogo Medhelp (${dataStr}): ${erro.message || erro}`,
      htmlBody: htmlBody
    });

    props.setProperty(CATALOGO_CONFIG.PROP_LAST_ALERT_TS, String(agora));
  } catch (mailErr) {
    console.warn(`[EMAIL FALHOU] Não foi possível enviar alerta: ${mailErr.message}`);
  }
}

/**
 * Agenda retomada assíncrona em 1 minuto caso ocorra parada preventiva de 4.5 min (Daisy-Chain).
 */
function _agendarRetomadaOneShot() {
  try {
    const triggers = ScriptApp.getProjectTriggers();
    for (let i = 0; i < triggers.length; i++) {
      if (triggers[i].getHandlerFunction() === 'retomarSincronizacaoCatalogo') {
        ScriptApp.deleteTrigger(triggers[i]);
      }
    }
    ScriptApp.newTrigger('retomarSincronizacaoCatalogo')
      .timeBased()
      .after(60 * 1000)
      .create();
    console.warn('[DAISY-CHAIN] Retomada agendada para daqui a 60s.');
  } catch (e) {
    console.error(`[DAISY-CHAIN ERRO] ${e.message}`);
  }
}

/**
 * Handler one-shot de retomada automática.
 */
function retomarSincronizacaoCatalogo() {
  sincronizarCatalogoDrive();
}

/**
 * Rotina principal executada pelo trigger periódico (a cada 15 min).
 * Só realiza requisição ao GitHub quando o hash SHA-256 do Drive mudar.
 */
function sincronizarCatalogoDrive() {
  _executarFluxoSincronizacao(false);
}

/**
 * Botão manual no editor do Apps Script para forçar atualização imediata no GitHub Pages.
 */
function forcarSincronizacaoCatalogo() {
  _executarFluxoSincronizacao(true);
}

/**
 * Núcleo protegido por LockService para varredura e publicação atômica.
 * @param {boolean} forcarPublicacao
 */
function _executarFluxoSincronizacao(forcarPublicacao) {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(CATALOGO_CONFIG.LOCK_TIMEOUT_MS)) {
    console.warn('[LOCK] Sincronização já em andamento em outra execução. Abortando.');
    return;
  }

  const tempoInicio = Date.now();
  try {
    const token = _obterTokenGitHubObrigatorio();
    const props = PropertiesService.getScriptProperties();
    const ultimoHashLocal = props.getProperty(CATALOGO_CONFIG.PROP_LAST_HASH) || '';

    const scan = escanearCatalogoCompleto(tempoInicio);

    if (!forcarPublicacao && ultimoHashLocal === scan.hash) {
      const duracaoSkip = ((Date.now() - tempoInicio) / 1000).toFixed(1);
      console.log(`[SKIP] Sem mudanças no Drive (${scan.totalArquivos} arquivos, hash ${scan.hash.slice(0, 10)} inalterado em ${duracaoSkip}s).`);
      return;
    }

    const payload = {
      versao: CATALOGO_CONFIG.SCHEMA_VERSION,
      sincronizado: true,
      geradoEm: new Date().toISOString(),
      hash: scan.hash,
      totalArquivos: scan.totalArquivos,
      blocos: scan.blocos
    };

    const resGitHub = publicarCatalogoNoGitHub(payload, token, forcarPublicacao);
    props.setProperty(CATALOGO_CONFIG.PROP_LAST_HASH, scan.hash);

    const duracaoTotal = ((Date.now() - tempoInicio) / 1000).toFixed(1);
    console.log(
      `[OK] ${resGitHub.motivo} Arquivos: ${scan.totalArquivos} | Hash: ${scan.hash.slice(0, 10)} | Commit: ${resGitHub.commitSha || '—'} | Tempo: ${duracaoTotal}s`
    );
  } catch (erro) {
    console.error(`[ERRO SYNC] ${erro.message}`);
    if (erro && erro.code === 'TIMEOUT_PREVENTIVO') {
      _agendarRetomadaOneShot();
      return;
    }
    _notificarErroComCooldown(erro);
    throw erro;
  } finally {
    lock.releaseLock();
  }
}

/**
 * Etapa LINK (V.L.A.E.G.): valida acesso às 13 pastas do Drive e ao repositório GitHub
 * antes de instalar o trigger automático.
 */
function diagnosticarConexao() {
  console.log('=== DIAGNÓSTICO DE LINK — CATÁLOGO MEDHELP ===');
  let pastasOk = 0;

  for (let b = 0; b < CATALOGO_CONFIG.BLOCOS.length; b++) {
    const bloco = CATALOGO_CONFIG.BLOCOS[b];
    if (bloco.driveId) {
      const f = DriveApp.getFolderById(bloco.driveId);
      console.log(`[DRIVE OK] Raiz "${bloco.nome}" -> "${f.getName()}" (${bloco.driveId})`);
      pastasOk++;
    }
    for (let p = 0; p < bloco.pastas.length; p++) {
      const sub = bloco.pastas[p];
      const sf = DriveApp.getFolderById(sub.driveId);
      console.log(`[DRIVE OK] Subpasta "${sub.nome}" -> "${sf.getName()}" (${sub.driveId})`);
      pastasOk++;
    }
  }

  const token = _obterTokenGitHubObrigatorio();
  const estadoRemoto = obterEstadoArquivoGitHub(token);
  console.log(
    `[GITHUB OK] Repositório ${CATALOGO_CONFIG.GITHUB.OWNER}/${CATALOGO_CONFIG.GITHUB.REPO} acessível. Arquivo existente: ${estadoRemoto.exists} (SHA: ${estadoRemoto.sha || 'novo'})`
  );
  console.log(`=== DIAGNÓSTICO CONCLUÍDO: ${pastasOk} pastas verificadas + GitHub OK ===`);
}

/**
 * Configura o trigger periódico oficial (a cada 15 minutos), limpando duplicatas anteriores.
 */
function instalarTriggerCatalogo() {
  const gerenciados = ['sincronizarCatalogoDrive', 'retomarSincronizacaoCatalogo'];
  const triggers = ScriptApp.getProjectTriggers();

  for (let i = 0; i < triggers.length; i++) {
    if (gerenciados.indexOf(triggers[i].getHandlerFunction()) !== -1) {
      ScriptApp.deleteTrigger(triggers[i]);
    }
  }

  ScriptApp.newTrigger('sincronizarCatalogoDrive')
    .timeBased()
    .everyMinutes(CATALOGO_CONFIG.SYNC_INTERVAL_MINUTES)
    .create();

  console.log(`Trigger configurado: sincronizarCatalogoDrive a cada ${CATALOGO_CONFIG.SYNC_INTERVAL_MINUTES} minutos.`);
}
