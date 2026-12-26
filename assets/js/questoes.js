// ==============================================================================
// MEDHELP QUESTÕES — SIMULADO 1-A-1 MINIMALISTA (CONSOME MedhelpStudyCore)
// ==============================================================================

(function () {
  'use strict';

  const core = window.MedhelpStudyCore;
  const STORAGE_PREFIX = 'medhelp_q_v1_';
  const LETTERS = ['A', 'B', 'C', 'D', 'E'];

  const POSITIONAL_RE =
    /\b(?:todas\s+as\s+(?:anteriores|alternativas|op[cç][oõ]es)|nenhuma\s+das\s+(?:anteriores|alternativas|op[cç][oõ]es)|apenas\s+as\s+alternativas\s+[a-e]|alternativas\s+[a-e]\s+e\s+[a-e])\b/i;

  const ROMAN_ITEM_RE = /^(I|II|III|IV|V|VI)[\.\)]\s+(.+)$/;
  const COMMAND_HINT_RE =
    /assinale|marque|indique|qual\s+a\s+conduta|qual\s+o\s+diagn[oó]stico|correta\s*:?$/i;

  core.initGA('Medhelp — Questões e Simulados');

  // ----------------------------------------------------------------------------
  // RENDERIZAÇÃO DO ENUNCIADO CLÍNICO E PROPOSIÇÕES ROMANAS (FUNÇÕES FOCADAS)
  // ----------------------------------------------------------------------------
  function isCommandParagraph(text, isLast) {
    if (!isLast) return false;
    return COMMAND_HINT_RE.test(text) || /^\*\*.+\*\*$/.test(text);
  }

  function buildRomanListHtml(items) {
    let html = '<ol class="roman-list">';
    for (let i = 0; i < items.length; i++) {
      html +=
        '<li class="roman-item">' +
        '<span class="roman-num">' +
        core.escapeHtml(items[i].num) +
        '.</span>' +
        '<span class="roman-text">' +
        core.renderInlineMarkdown(items[i].text) +
        '</span>' +
        '</li>';
    }
    return html + '</ol>';
  }

  function findLastNonEmptyLineIndex(lines) {
    for (let k = lines.length - 1; k >= 0; k--) {
      if (lines[k].trim()) return k;
    }
    return -1;
  }

  function renderStemMarkdown(rawStem) {
    const lines = String(rawStem || '').split('\n');
    const lastIdx = findLastNonEmptyLineIndex(lines);
    const blocks = [];
    let paraLines = [];
    let romanItems = [];

    function flushParagraph(isLast) {
      if (paraLines.length === 0) return;
      const joined = paraLines.join(' ').trim();
      paraLines = [];
      if (!joined) return;
      const cls = isCommandParagraph(joined, isLast) ? ' class="stem-command"' : '';
      blocks.push('<p' + cls + '>' + core.renderInlineMarkdown(joined) + '</p>');
    }

    function flushRoman() {
      if (romanItems.length === 0) return;
      blocks.push(buildRomanListHtml(romanItems));
      romanItems = [];
    }

    for (let i = 0; i < lines.length; i++) {
      const trimmed = lines[i].trim();
      if (!trimmed) {
        flushParagraph(false);
        flushRoman();
        continue;
      }

      const mRoman = trimmed.match(ROMAN_ITEM_RE);
      if (mRoman) {
        flushParagraph(false);
        romanItems.push({ num: mRoman[1], text: mRoman[2] });
      } else {
        flushRoman();
        paraLines.push(trimmed);
        if (i === lastIdx) flushParagraph(true);
      }
    }

    flushRoman();
    flushParagraph(true);
    return blocks.join('');
  }

  // ----------------------------------------------------------------------------
  // PERSISTÊNCIA LOCAL (localStorage) — { [questionId]: 'correct' | 'wrong' }
  // ----------------------------------------------------------------------------
  function loadResultsMap(groupId) {
    const parsed = core.readLocalJson(STORAGE_PREFIX + groupId, {});
    return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed : {};
  }

  function saveResultsMap(groupId, resultsMap) {
    core.writeLocalJson(STORAGE_PREFIX + groupId, resultsMap);
  }

  // ----------------------------------------------------------------------------
  // ESTADO & DOM
  // ----------------------------------------------------------------------------
  const state = {
    data: null,
    activeGroup: null,
    activeTopic: 'TODOS',
    results: {},
    queue: [],
    currentOptions: [],
    selectedIndex: -1,
    answered: false,
    retryMode: false,
    lockedGroup: false,
  };

  const els = {};
  let showToast = function () {};

  function cacheDom() {
    const ids = [
      'group-title',
      'question-counter',
      'btn-shuffle',
      'group-tabs',
      'topics-section',
      'topic-filters',
      'progress-bar-track',
      'progress-bar-fill',
      'question-stage',
      'question-card',
      'question-topic-subtle',
      'question-stem',
      'options-list',
      'feedback-box',
      'feedback-status',
      'feedback-justification',
      'btn-submit',
      'btn-next',
      'session-complete',
      'complete-score',
      'complete-title',
      'complete-summary',
      'btn-retry-wrong',
      'btn-complete-restart',
      'empty-group',
      'empty-group-title',
      'empty-group-msg',
      'load-error',
      'load-error-msg',
      'toast',
    ];
    for (let i = 0; i < ids.length; i++) {
      els[ids[i]] = document.getElementById(ids[i]);
    }
    showToast = core.createToast(els.toast);
  }

  async function loadQuestoesData() {
    if (window.MEDHELP_QUESTOES_DATA && Array.isArray(window.MEDHELP_QUESTOES_DATA.grupos)) {
      return window.MEDHELP_QUESTOES_DATA;
    }
    const resp = await fetch('assets/data/questoes-data.json', { cache: 'no-cache' });
    if (!resp.ok) {
      throw new Error('Erro HTTP ' + resp.status);
    }
    return resp.json();
  }

  // ----------------------------------------------------------------------------
  // PREPARAÇÃO DE ALTERNATIVAS E FILA
  // ----------------------------------------------------------------------------
  function shouldKeepFixedOptionOrder(question) {
    if (question.fixar_ordem_alternativas) return true;
    const alts = question.alternativas || [];
    for (let i = 0; i < alts.length; i++) {
      if (POSITIONAL_RE.test(alts[i].texto || '')) return true;
    }
    return false;
  }

  function buildPreparedOptions(question) {
    const pool = (question.alternativas || []).map(function (alt) {
      return {
        letraOriginal: alt.letra,
        texto: alt.texto,
        isCorreta: alt.letra === question.correta,
      };
    });

    if (!shouldKeepFixedOptionOrder(question)) {
      core.fisherYates(pool);
    }

    return pool.map(function (item, idx) {
      return {
        letraExibida: LETTERS[idx] || String(idx + 1),
        letraOriginal: item.letraOriginal,
        texto: item.texto,
        isCorreta: item.isCorreta,
      };
    });
  }

  function getFilteredQuestions() {
    if (!state.activeGroup) return [];
    if (state.activeTopic === 'TODOS') return state.activeGroup.questoes;
    return state.activeGroup.questoes.filter(function (q) {
      return q.tema === state.activeTopic;
    });
  }

  function rebuildQueue(shuffleQuestions) {
    state.queue = getFilteredQuestions().filter(function (q) {
      return !state.results[q.id];
    });
    if (shuffleQuestions) {
      core.fisherYates(state.queue);
    }
    state.retryMode = false;
    state.selectedIndex = -1;
    state.answered = false;
  }

  function renderTopicFilters() {
    if (!state.activeGroup) {
      els['topics-section'].classList.add('hidden');
      return;
    }
    core.renderTopicPills(
      els['topics-section'],
      els['topic-filters'],
      state.activeGroup.temas,
      state.activeGroup.questoes,
      state.activeTopic,
      function (selectedTopic) {
        state.activeTopic = selectedTopic;
        renderTopicFilters();
        rebuildQueue(false);
        renderQuestion();
        core.trackEvent('questao_filter_topic', {
          group_id: state.activeGroup.id,
          topic_name: selectedTopic,
        });
      }
    );
  }

  // ----------------------------------------------------------------------------
  // PROGRESSO, QUESTÃO E FEEDBACK
  // ----------------------------------------------------------------------------
  function updateProgress() {
    const filtered = getFilteredQuestions();
    const total = filtered.length;
    const answeredCount = filtered.filter(function (q) {
      return Boolean(state.results[q.id]);
    }).length;
    const pct = total > 0 ? Math.round((answeredCount / total) * 100) : 0;

    els['question-counter'].textContent =
      state.queue.length === 0
        ? total + ' / ' + total
        : Math.min(answeredCount + 1, total) + ' / ' + total;

    els['progress-bar-fill'].style.width = pct + '%';
    els['progress-bar-track'].setAttribute('aria-valuenow', String(pct));
  }

  function renderCompletionScreen() {
    els['question-stage'].classList.add('hidden');
    els['session-complete'].classList.remove('hidden');

    const filtered = getFilteredQuestions();
    const total = filtered.length;
    let correctCount = 0;
    let wrongCount = 0;

    for (let i = 0; i < filtered.length; i++) {
      const res = state.results[filtered[i].id];
      if (res === 'correct') correctCount++;
      else if (res === 'wrong') wrongCount++;
    }

    const pct = total > 0 ? Math.round((correctCount / total) * 100) : 0;
    const scope =
      state.activeTopic === 'TODOS' ? state.activeGroup.nome : state.activeTopic;

    els['complete-score'].textContent =
      correctCount + ' de ' + total + ' acertos (' + pct + '%)';

    if (wrongCount === 0) {
      els['complete-title'].textContent = 'Bloco dominado';
      els['complete-summary'].textContent =
        'Você acertou todas as ' + total + ' questões em ' + scope + '.';
      els['btn-retry-wrong'].classList.add('hidden');
    } else {
      els['complete-title'].textContent = 'Simulado concluído';
      els['complete-summary'].textContent =
        wrongCount === 1
          ? 'Restou 1 questão para revisar em ' + scope + '.'
          : 'Restaram ' + wrongCount + ' questões para revisar em ' + scope + '.';
      els['btn-retry-wrong'].textContent =
        wrongCount === 1
          ? 'Refazer só a que errei (1)'
          : 'Refazer só as que errei (' + wrongCount + ')';
      els['btn-retry-wrong'].classList.remove('hidden');
    }

    core.trackEvent('questao_session_complete', {
      group_id: state.activeGroup.id,
      topic_name: state.activeTopic,
      total_questions: total,
      correct_count: correctCount,
      wrong_count: wrongCount,
      accuracy_pct: pct,
    });
  }

  function renderOptionsDom() {
    const container = els['options-list'];
    container.textContent = '';

    for (let i = 0; i < state.currentOptions.length; i++) {
      const opt = state.currentOptions[i];
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'option-btn';
      btn.setAttribute('role', 'radio');
      btn.setAttribute('aria-checked', 'false');
      btn.dataset.index = String(i);

      const letterSpan = document.createElement('span');
      letterSpan.className = 'option-letter';
      letterSpan.textContent = opt.letraExibida;

      const textSpan = document.createElement('span');
      textSpan.className = 'option-text';
      textSpan.innerHTML = core.renderInlineMarkdown(opt.texto);

      btn.appendChild(letterSpan);
      btn.appendChild(textSpan);
      btn.addEventListener('click', function () {
        selectOption(i);
      });

      container.appendChild(btn);
    }
  }

  function renderQuestion() {
    updateProgress();

    if (state.queue.length === 0) {
      renderCompletionScreen();
      return;
    }

    els['empty-group'].classList.add('hidden');
    els['session-complete'].classList.add('hidden');
    els['question-stage'].classList.remove('hidden');

    const question = state.queue[0];
    state.currentOptions = buildPreparedOptions(question);
    state.selectedIndex = -1;
    state.answered = false;

    if (state.activeTopic === 'TODOS' && (state.activeGroup.temas || []).length > 1) {
      els['question-topic-subtle'].textContent = question.tema || '';
      els['question-topic-subtle'].classList.remove('hidden');
    } else {
      els['question-topic-subtle'].classList.add('hidden');
    }

    els['question-stem'].innerHTML = renderStemMarkdown(question.enunciado);
    renderOptionsDom();

    els['feedback-box'].classList.add('hidden');
    els['feedback-box'].classList.remove('is-correct', 'is-wrong');
    els['btn-submit'].disabled = true;
    els['btn-submit'].classList.remove('hidden');
    els['btn-next'].classList.add('hidden');
    els['btn-next'].textContent =
      state.queue.length === 1 ? 'Ver resultado' : 'Próxima questão';
  }

  function selectOption(index) {
    if (state.answered || index < 0 || index >= state.currentOptions.length) return;
    state.selectedIndex = index;

    const buttons = els['options-list'].querySelectorAll('.option-btn');
    for (let i = 0; i < buttons.length; i++) {
      const selected = i === index;
      buttons[i].classList.toggle('is-selected', selected);
      buttons[i].setAttribute('aria-checked', selected ? 'true' : 'false');
    }

    els['btn-submit'].disabled = false;
  }

  function applyAnsweredOptionClasses(hit) {
    const buttons = els['options-list'].querySelectorAll('.option-btn');
    for (let i = 0; i < buttons.length; i++) {
      const opt = state.currentOptions[i];
      buttons[i].disabled = true;
      buttons[i].classList.remove('is-selected');

      if (opt.isCorreta) {
        buttons[i].classList.add('is-correct');
      } else if (i === state.selectedIndex && !hit) {
        buttons[i].classList.add('is-wrong');
      } else {
        buttons[i].classList.add('is-muted');
      }
    }
  }

  function showAnswerFeedback(question, correctLetter, hit) {
    els['feedback-box'].classList.remove('hidden', 'is-correct', 'is-wrong');
    els['feedback-box'].classList.add(hit ? 'is-correct' : 'is-wrong');
    els['feedback-status'].textContent = hit
      ? 'Resposta correta · Alternativa ' + correctLetter
      : 'Resposta incorreta · Gabarito: Alternativa ' + correctLetter;
    els['feedback-justification'].innerHTML = core.renderInlineMarkdown(question.justificativa);

    els['btn-submit'].classList.add('hidden');
    els['btn-next'].classList.remove('hidden');
    els['btn-next'].textContent =
      state.queue.length === 1 ? 'Ver resultado' : 'Próxima questão';
  }

  function submitAnswer() {
    if (state.answered || state.selectedIndex < 0 || state.queue.length === 0) return;
    state.answered = true;

    const question = state.queue[0];
    const chosenOpt = state.currentOptions[state.selectedIndex];
    const correctOpt =
      state.currentOptions.find(function (o) {
        return o.isCorreta;
      }) || state.currentOptions[0];
    const hit = Boolean(chosenOpt && chosenOpt.isCorreta);

    state.results[question.id] = hit ? 'correct' : 'wrong';
    saveResultsMap(state.activeGroup.id, state.results);

    applyAnsweredOptionClasses(hit);
    showAnswerFeedback(question, correctOpt.letraExibida, hit);
    updateProgress();

    core.trackEvent('questao_answer', {
      group_id: state.activeGroup.id,
      topic_name: question.tema || 'Geral',
      question_id: question.id,
      result: hit ? 'correct' : 'wrong',
      retry_mode: state.retryMode ? 'true' : 'false',
    });
  }

  function advanceNext() {
    if (!state.answered || state.queue.length === 0) return;
    state.queue.shift();
    renderQuestion();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function retryWrongQuestions() {
    if (!state.activeGroup) return;
    const wrongQuestions = getFilteredQuestions().filter(function (q) {
      return state.results[q.id] === 'wrong';
    });
    if (wrongQuestions.length === 0) return;

    wrongQuestions.forEach(function (q) {
      delete state.results[q.id];
    });
    saveResultsMap(state.activeGroup.id, state.results);

    state.queue = wrongQuestions.slice();
    state.retryMode = true;
    state.selectedIndex = -1;
    state.answered = false;

    core.trackEvent('questao_retry_wrong', {
      group_id: state.activeGroup.id,
      topic_name: state.activeTopic,
      retry_count: wrongQuestions.length,
    });

    renderQuestion();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function restartCurrentFilter() {
    if (!state.activeGroup) return;
    getFilteredQuestions().forEach(function (q) {
      delete state.results[q.id];
    });
    saveResultsMap(state.activeGroup.id, state.results);
    rebuildQueue(false);
    renderQuestion();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function showEmptyRequestedGroup(groupSlug) {
    const label = core.GROUP_LABELS[groupSlug] || groupSlug;
    state.activeGroup = null;
    els['group-title'].textContent = label;
    document.title = label + ' — Questões Medhelp';
    els['question-counter'].textContent = '0 / 0';
    els['btn-shuffle'].classList.add('hidden');
    els['group-tabs'].classList.add('hidden');
    els['topics-section'].classList.add('hidden');
    els['progress-bar-track'].classList.add('hidden');
    els['question-stage'].classList.add('hidden');
    els['session-complete'].classList.add('hidden');

    els['empty-group-title'].textContent = 'Questões de ' + label + ' em breve';
    els['empty-group-msg'].textContent =
      'Este simulado será publicado próximo à avaliação de ' + label + '.';
    els['empty-group'].classList.remove('hidden');
  }

  function selectGroup(groupId) {
    const grupo =
      state.data.grupos.find(function (g) {
        return g.id === groupId;
      }) || null;

    if (!grupo) {
      showEmptyRequestedGroup(groupId);
      return;
    }

    els['btn-shuffle'].classList.remove('hidden');
    els['progress-bar-track'].classList.remove('hidden');
    els['empty-group'].classList.add('hidden');

    state.activeGroup = grupo;
    state.activeTopic = 'TODOS';
    state.results = loadResultsMap(grupo.id);

    els['group-title'].textContent = grupo.nome;
    document.title = grupo.nome + ' — Questões Medhelp';

    core.renderGroupTabs(
      els['group-tabs'],
      state.data.grupos,
      grupo.id,
      state.lockedGroup,
      selectGroup
    );
    renderTopicFilters();
    rebuildQueue(false);
    renderQuestion();

    core.trackEvent('questao_open_group', {
      group_id: grupo.id,
      group_name: grupo.nome,
      total_questions: grupo.questoes.length,
    });
  }

  // ----------------------------------------------------------------------------
  // EVENTOS & INIT
  // ----------------------------------------------------------------------------
  function bindEvents() {
    els['btn-shuffle'].addEventListener('click', function () {
      if (state.queue.length <= 1) return;
      core.fisherYates(state.queue);
      renderQuestion();
      showToast('Questões embaralhadas');
    });

    els['btn-submit'].addEventListener('click', submitAnswer);
    els['btn-next'].addEventListener('click', advanceNext);
    els['btn-retry-wrong'].addEventListener('click', retryWrongQuestions);
    els['btn-complete-restart'].addEventListener('click', restartCurrentFilter);

    document.addEventListener('keydown', function (e) {
      if (!state.activeGroup || state.queue.length === 0) return;
      const tag = (e.target && e.target.tagName) || '';
      if (tag === 'INPUT' || tag === 'TEXTAREA') return;

      const keyUpper = (e.key || '').toUpperCase();

      if (!state.answered) {
        const letterIdx = LETTERS.indexOf(keyUpper);
        if (letterIdx >= 0 && letterIdx < state.currentOptions.length) {
          e.preventDefault();
          selectOption(letterIdx);
          return;
        }
        const numIdx = ['1', '2', '3', '4', '5'].indexOf(e.key);
        if (numIdx >= 0 && numIdx < state.currentOptions.length) {
          e.preventDefault();
          selectOption(numIdx);
          return;
        }
        if (e.key === 'Enter' && state.selectedIndex >= 0) {
          e.preventDefault();
          submitAnswer();
        }
      } else if (e.key === 'Enter' || e.key === 'ArrowRight' || e.code === 'Space') {
        e.preventDefault();
        advanceNext();
      }
    });
  }

  async function init() {
    cacheDom();
    bindEvents();

    try {
      const data = await loadQuestoesData();
      if (!data || !Array.isArray(data.grupos) || data.grupos.length === 0) {
        throw new Error('Nenhum grupo de questões encontrado.');
      }
      state.data = data;

      const requested = core.getRequestedGroupParam();
      state.lockedGroup = Boolean(requested);
      selectGroup(requested || data.grupos[0].id);
    } catch (err) {
      console.error('[Medhelp Questões]', err);
      els['question-stage'].classList.add('hidden');
      els['topics-section'].classList.add('hidden');
      els['load-error'].classList.remove('hidden');
      els['load-error-msg'].textContent = err.message || 'Erro ao carregar questões.';
    }
  }

  document.addEventListener('DOMContentLoaded', init);
})();
