// ==============================================================================
// MEDHELP — CONFIGURAÇÃO DECLARATIVA DA CALCULADORA DE NOTAS (6º PERÍODO UNDB)
// ==============================================================================
// Regra Geral (Sistema Único de Avaliação — Arts. 9º e 16):
//   - Média Final = (N1 + N2 + N3) / 3 >= 7,0  (equivalente a N1 + N2 + N3 >= 21,0)
//   - Cada bloco (N1, N2, N3) vale de 0 a 10 pontos (soma dos itens * pesoBloco).
//   - Para ajustar em períodos futuros, basta editar os pesos/itens abaixo.

(function (globalScope) {
  'use strict';

  const MEDHELP_CALCULADORA_CONFIG = {
    storageKey: 'medhelp_calculadora_6p_v1',
    periodoLabel: '6º período · 2026.2',
    mediaAprovacao: 7.0,
    notaMinima: 0,
    notaMaxima: 10,

    disciplinas: [
      {
        id: 'modulo',
        nome: 'Módulo',
        tituloCompleto: 'Módulo (Modular + TFC)',
        resumoRegra: 'N1 Tutoria · N2 Prova Modular (50%) + TFC (50%) · N3 Longitudinal',
        blocos: [
          {
            id: 'n1',
            sigla: 'N1',
            titulo: 'Formativa',
            itens: [
              {
                id: 'mod_tutoria',
                nome: 'Tutoria',
                nomeCurto: 'Tutoria',
                pesoBloco: 1.0,
                isProva: false,
              },
            ],
          },
          {
            id: 'n2',
            sigla: 'N2',
            titulo: 'Somativa',
            itens: [
              {
                id: 'mod_prova_cognitiva',
                nome: 'Prova Cognitiva (Modular)',
                nomeCurto: 'Prova Modular',
                pesoBloco: 0.5,
                isProva: true,
              },
              {
                id: 'mod_prova_tfc',
                nome: 'Prova TFC',
                nomeCurto: 'Prova TFC',
                pesoBloco: 0.5,
                isProva: true,
              },
            ],
          },
          {
            id: 'n3',
            sigla: 'N3',
            titulo: 'Longitudinal',
            itens: [
              {
                id: 'mod_lacuna_zero',
                nome: 'Lacuna Zero',
                nomeCurto: 'Lacuna Zero',
                pesoBloco: 0.4,
                isProva: false,
              },
              {
                id: 'mod_mentoria',
                nome: 'Mentoria',
                nomeCurto: 'Mentoria',
                pesoBloco: 0.4,
                isProva: false,
              },
              {
                id: 'mod_conferencia',
                nome: 'Conferência',
                nomeCurto: 'Conferência',
                pesoBloco: 0.1,
                isProva: false,
              },
              {
                id: 'mod_tbl',
                nome: 'TBL',
                nomeCurto: 'TBL',
                pesoBloco: 0.1,
                isProva: false,
              },
            ],
          },
        ],
      },

      {
        id: 'lhm',
        nome: 'LHM',
        tituloCompleto: 'Habilidades Médicas (LHM)',
        resumoRegra: 'N1 OSCE · N2 Prova Cognitiva · N3 Prática Simulada, READ e Monitoradas',
        blocos: [
          {
            id: 'n1',
            sigla: 'N1',
            titulo: 'Formativa',
            itens: [
              {
                id: 'lhm_osce',
                nome: 'OSCE (Estações Práticas)',
                nomeCurto: 'OSCE',
                pesoBloco: 1.0,
                isProva: true,
              },
            ],
          },
          {
            id: 'n2',
            sigla: 'N2',
            titulo: 'Somativa',
            itens: [
              {
                id: 'lhm_prova_cognitiva',
                nome: 'Prova Cognitiva',
                nomeCurto: 'Prova Cognitiva',
                pesoBloco: 1.0,
                isProva: true,
              },
            ],
          },
          {
            id: 'n3',
            sigla: 'N3',
            titulo: 'Longitudinal',
            itens: [
              {
                id: 'lhm_pratica_simulada',
                nome: 'Prática Simulada',
                nomeCurto: 'Prática Simulada',
                pesoBloco: 0.25,
                isProva: false,
              },
              {
                id: 'lhm_read',
                nome: 'READ',
                nomeCurto: 'READ',
                pesoBloco: 0.25,
                isProva: false,
              },
              {
                id: 'lhm_praticas_monitoradas',
                nome: 'Práticas Monitoradas',
                nomeCurto: 'Práticas Monitoradas',
                pesoBloco: 0.5,
                isProva: false,
              },
            ],
          },
        ],
      },

      {
        id: 'iesc',
        nome: 'IESC',
        tituloCompleto: 'IESC',
        resumoRegra: 'N1 RCO · N2 Prova Institucional · N3 Dossiê de Problematização + Banner',
        blocos: [
          {
            id: 'n1',
            sigla: 'N1',
            titulo: 'Campo',
            itens: [
              {
                id: 'iesc_rco',
                nome: 'Registro de Campo Orientado (RCO)',
                nomeCurto: 'RCO',
                pesoBloco: 1.0,
                isProva: false,
              },
            ],
          },
          {
            id: 'n2',
            sigla: 'N2',
            titulo: 'Somativa',
            itens: [
              {
                id: 'iesc_prova_institucional',
                nome: 'Prova Institucional',
                nomeCurto: 'Prova Institucional',
                pesoBloco: 1.0,
                isProva: true,
              },
            ],
          },
          {
            id: 'n3',
            sigla: 'N3',
            titulo: 'Projeto',
            itens: [
              {
                id: 'iesc_dossie_banner',
                nome: 'Dossiê de Problematização + Banner',
                nomeCurto: 'Dossiê + Banner',
                pesoBloco: 1.0,
                isProva: false,
              },
            ],
          },
        ],
      },
    ],
  };

  if (typeof globalScope !== 'undefined') {
    globalScope.MEDHELP_CALCULADORA_CONFIG = MEDHELP_CALCULADORA_CONFIG;
  }
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = MEDHELP_CALCULADORA_CONFIG;
  }
})(typeof window !== 'undefined' ? window : globalThis);
