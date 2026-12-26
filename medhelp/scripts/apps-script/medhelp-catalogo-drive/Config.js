// ============================================================================
// MEDHELP — CATÁLOGO ESPELHADO DO GOOGLE DRIVE (CONFIGURAÇÃO CENTRAL)
// ============================================================================

const CATALOGO_CONFIG = {
  SCHEMA_VERSION: 1,

  // Limites defensivos de execução (teto GAS = 6 min; parada segura = 4.5 min)
  MAX_EXECUTION_MS: 270000,
  LOCK_TIMEOUT_MS: 10000,
  MAX_DEPTH: 4,
  SYNC_INTERVAL_MINUTES: 15,

  // Resiliência de rede (GitHub Contents API)
  API_MAX_RETRIES: 4,
  API_INITIAL_BACKOFF_MS: 1500,
  ALERT_COOLDOWN_MS: 12 * 60 * 60 * 1000, // Máximo 1 alerta de erro por 12h

  // Chaves no PropertiesService (ScriptProperties)
  PROP_GITHUB_TOKEN: 'GITHUB_TOKEN',
  PROP_LAST_HASH: 'LAST_CATALOGO_SHA256',
  PROP_LAST_ALERT_TS: 'LAST_ALERT_TIMESTAMP_MS',

  // Filtros de higiene (ignora rascunhos iniciados por '_' ou '.' e arquivos de sistema)
  IGNORED_PREFIXES: ['_', '.'],
  IGNORED_EXACT_NAMES: ['desktop.ini', 'thumbs.db', '.ds_store'],

  // Destino no GitHub Pages (único arquivo tocado pelo bot — zero conflito de Git)
  GITHUB: {
    OWNER: 'gabrieltrovao12',
    REPO: 'Medhelp',
    BRANCH: 'main',
    FILE_PATH: 'assets/data/materiais-data.json',
    COMMIT_MESSAGE: 'chore(catalogo): sincroniza catalogo espelhado do Google Drive',
    COMMITTER_NAME: 'Medhelp Sync Bot',
    COMMITTER_EMAIL: 'noreply@medhelp.local'
  },

  // Mapa canônico dos 4 blocos e 10 subpastas do Portal Medhelp (URLs limpas sem /u/0 ou /u/1)
  BLOCOS: [
    {
      id: 'tutoria',
      nome: 'Módulo de Dor - Tutoria',
      nomeCurto: 'Tutoria',
      driveId: '1GWZTVYpt8oQ4BLntAtYOxsG9Dg2zYomY',
      pastas: [
        { id: 'problema-01', nome: 'Problema 01', driveId: '1c_cHqCV4Q0wF8k5aufQU47ncHMsUwp9k' },
        { id: 'problema-02', nome: 'Problema 02', driveId: '1mg8umfNdWWpZTwkYMP9ETA18vgHTlXm2' },
        { id: 'problema-03', nome: 'Problema 03', driveId: '1JNGHigprmKrR9hHuS50o7XK7ZobQI1BU' }
      ]
    },
    {
      id: 'outros',
      nome: 'Outros',
      nomeCurto: 'Outros',
      driveId: null,
      pastas: [
        { id: 'lacuna-zero', nome: 'Lacuna Zero', driveId: '12ZfSkcVjI3fmtViUeesWdIJtRfbEYFFP' },
        { id: 'conferencias', nome: 'Conferências', driveId: '12d8cwaMFHzbPBJrMBJK4Mo1xfuLnOE0j' }
      ]
    },
    {
      id: 'habilidades',
      nome: 'Habilidades Médicas',
      nomeCurto: 'Habilidades',
      driveId: '1ODVau9hF6KDBduocEMdebzpuFm0Y7ah5',
      pastas: [
        { id: 'habilidades-cirurgicas', nome: 'Habilidades Cirúrgicas', driveId: '1C_rivnsGu00GaRl6dC_u3ehKF-oT8lQD' },
        { id: 'habilidades-clinicas', nome: 'Habilidades Clínicas', driveId: '1dRhQ5Db9x6SSXqRI_ebzk2oVQOaPfXeb' },
        { id: 'osce', nome: 'OSCE', driveId: '1hSHeViOuDporaY1QleBkXSJ92mc5bjbI' }
      ]
    },
    {
      id: 'tfc',
      nome: 'TFC',
      nomeCurto: 'TFC',
      driveId: '13STTVplklklH6uatjbZ1P4QhR4ZUcnC5',
      pastas: [
        { id: 'tfc-clinico', nome: 'TFC Clínico', driveId: '1jjRSQTT_9ckfCei8aHxarXfgOyx4RK4T' },
        { id: 'tfc-cirurgico', nome: 'TFC Cirúrgico', driveId: '1VLKk0h7w3zhwjhT4Qn4AzxfjKrPH4JLy' }
      ]
    }
  ]
};
