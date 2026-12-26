// ==============================================================================
// MEDHELP — DADOS DA AGENDA ACADÊMICA (FONTE ÚNICA: index.html + agenda.html)
// ==============================================================================
// Como atualizar:
//   - Datas sempre no formato 'YYYY-MM-DD' (parseadas em horário local).
//   - Tipos suportados: 'tutoria', 'prova', 'habilidades', 'simulado', 'iesc', 'feriado', 'geral'.
//   - Campo opcional 'nota': texto curto complementar (ex.: 'provável data').
//   - Campo opcional 'contagem': true para incluir na contagem regressiva de provas (ex.: OSCE),
//     ou false para ocultar uma prova específica. Todo tipo 'prova' já entra por padrão.
//   - 'lembretes': manter vazio [] por padrão; preencher apenas em avisos pontuais
//     (ex.: ['Levar jaleco e estetoscópio para Habilidades na quinta.']) — aparece só na faixa do index.html.

(function (globalScope) {
  'use strict';

  const MEDHELP_AGENDA_DATA = {
    titulo: 'Agenda — 2026.2',
    subtitulo: 'Módulo de Dor',
    atualizadoEm: '2026-12-23',

    // Avisos pontuais da semana no index.html (deixar [] quando não houver aviso específico)
    lembretes: [],

    // Marcos datados (100% somente leitura)
    eventos: [
      // --- Dezembro 2026 ---
      {
        data: '2026-12-07',
        titulo: 'Abertura do Problema 02',
        tipo: 'tutoria',
      },
      {
        data: '2026-12-10',
        titulo: 'IESC — Atividade de Campo',
        tipo: 'iesc',
      },
      {
        data: '2026-12-14',
        titulo: 'Fechamento do Problema 02',
        tipo: 'tutoria',
      },
      {
        data: '2026-12-17',
        titulo: 'Habilidades Cirúrgicas — Sutura',
        tipo: 'habilidades',
      },
      {
        data: '2026-12-21',
        titulo: 'Abertura do Problema 03',
        tipo: 'tutoria',
      },
      {
        data: '2026-12-22',
        titulo: 'IESC — Discussão de Caso',
        tipo: 'iesc',
      },
      {
        data: '2026-12-24',
        titulo: 'Habilidades Clínicas — Exame Neurológico',
        tipo: 'habilidades',
      },
      {
        data: '2026-12-25',
        titulo: 'Natal',
        tipo: 'feriado',
      },
      {
        data: '2026-12-26',
        titulo: 'Simulado Lacuna Zero 02',
        tipo: 'simulado',
        nota: 'provável data',
      },
      {
        data: '2026-12-28',
        titulo: 'Fechamento do Problema 03',
        tipo: 'tutoria',
      },

      // --- Janeiro e Fevereiro 2027 ---
      {
        data: '2027-01-01',
        titulo: 'Confraternização Universal',
        tipo: 'feriado',
      },
      {
        data: '2027-01-07',
        titulo: 'Prova Modular — Módulo de Dor',
        tipo: 'prova',
      },
      {
        data: '2027-01-12',
        titulo: 'Prova de TFC Clínico e Cirúrgico',
        tipo: 'prova',
        nota: 'provável data',
      },
      {
        data: '2027-01-15',
        titulo: 'OSCE — Estações Práticas',
        tipo: 'habilidades',
        contagem: true,
      },
      {
        data: '2027-01-19',
        titulo: 'Entrega do RCO — IESC',
        tipo: 'iesc',
      },
      {
        data: '2027-01-23',
        titulo: 'Simulado Lacuna Zero — Revisão',
        tipo: 'simulado',
      },
      {
        data: '2027-02-02',
        titulo: 'Abertura do Módulo Seguinte',
        tipo: 'tutoria',
        nota: 'provável data',
      },
      {
        data: '2027-02-11',
        titulo: 'Habilidades — Revisão Integrada',
        tipo: 'habilidades',
      },
    ],
  };

  if (typeof globalScope !== 'undefined') {
    globalScope.MEDHELP_AGENDA_DATA = MEDHELP_AGENDA_DATA;
  }
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = MEDHELP_AGENDA_DATA;
  }
})(typeof window !== 'undefined' ? window : globalThis);
