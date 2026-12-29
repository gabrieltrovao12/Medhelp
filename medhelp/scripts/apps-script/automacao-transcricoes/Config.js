/**
 * Config.js
 * Configurações GLOBAIS de runtime — modelos, timeouts, throttling e concorrência.
 *
 * IMPORTANTE: IDs de pastas do Google Drive NÃO ficam aqui.
 * Toda configuração de pastas por turma está em TurmaRouter.js.
 */

const CONFIG = {
  // Modelo primário do LLM (ID real da API REST v1beta — alinhado com workers Python e medhelp-flashcards)
  MODELO_GEMINI:        'gemini-2.5-flash',

  // Cadeia de fallback ordenada: ativada sequencialmente quando o modelo anterior
  // retorna 429/5xx após esgotar MAX_RETRIES, erro de rede ou falha com 404.
  MODELOS_FALLBACK:     ['gemini-3-flash-preview', 'gemini-2.5-flash-lite'],

  // Trava de segurança: GAS mata scripts após 6 min. Usamos 4.5 min no orquestrador.
  TEMPO_LIMITE_MS:      4.5 * 60 * 1000,

  // Teto global para operações de rede (Gemini Backoff), contabilizado a partir
  // do início da execução (tempoInicio compartilhado do lote).
  TEMPO_LIMITE_REDE_MS: 5 * 60 * 1000,

  // Pausa Preditiva (Throttling): Evita erro 429 estourando limites RPM.
  INTERVALO_ENTRE_ARQUIVOS_MS: 6000,

  // Exponential Backoff: Tentativas máximas POR MODELO antes de escalar para o fallback
  MAX_RETRIES:          4,

  // Tentativas máximas para chamadas à YouTube Data API v3
  YOUTUBE_MAX_RETRIES:  3,

  // Atraso defensivo ao agendar execução assíncrona via webhook (doPost) para sync do Drive
  PAUSA_WEBHOOK_SYNC_MS: 5000,

  // Atraso do Daisy-Chain Quota-Buster para retomar lote interrompido aos 4.5 min
  DAISY_CHAIN_DELAY_MS: 60 * 1000,

  // Tempo máximo de espera para adquirir o LockService contra execuções concorrentes
  LOCK_TIMEOUT_MS:      10000,

  // Configuração de disparo do transcribe_worker.py no GitHub Actions (Fase 2 — Item 43)
  GITHUB_DISPATCH: {
    OWNER:              'gabrieltrovao12',
    REPO:               'Medhelp',
    EVENT_TRANSCRIBE:   'transcribe_aulas',
    MAX_RETRIES:        3,
    INITIAL_BACKOFF_MS: 1200,
  },

  // Vigia das pastas híbridas de entrada (Entrada - UNDB / Entrada - CEUMA)
  VIGIA_ENTRADA: {
    JANELA_ESTABILIZACAO_MS: 5 * 60 * 1000,   // >= 5 min desde último upload/modificação (proteção 4G)
    DISPATCH_COOLDOWN_MS:    20 * 60 * 1000,  // 20 min de anti-duplicação sobre o mesmo snapshot estabilizado
    LOCK_TIMEOUT_MS:         4000,
    PROP_LAST_HASH:          'VIGIA_LAST_DISPATCH_HASH',
    PROP_LAST_TS:            'VIGIA_LAST_DISPATCH_TS',
  },
};
