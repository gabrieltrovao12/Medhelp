// ==============================================================================
// MEDHELP FLASHCARDS — LEITOR DIRETO E MINIMALISTA (CONSOME MedhelpStudyCore)
// ==============================================================================

(function () {
  'use strict';

  const core = window.MedhelpStudyCore;
  const STORAGE_PREFIX = 'medhelp_fc_v1_';

  core.initGA('Medhelp — Flashcards');

  // ----------------------------------------------------------------------------
  // RENDERIZADOR DE RESPOSTAS EM LISTAS ANINHADAS
  // ----------------------------------------------------------------------------
  function renderNestedListHtml(items) {
    let ul = '<ul>';
    for (let i = 0; i < items.length; i++) {
      const item = items[i];
      ul += '<li>' + item.html;
      if (item.children.length > 0) {
        ul += '<ul>';
        for (let j = 0; j < item.children.length; j++) {
          ul += '<li>' + item.children[j] + '</li>';
        }
        ul += '</ul>';
      }
      ul += '</li>';
    }
    return ul + '</ul>';
  }

  function renderAnswerMarkdown(rawText) {
    const lines = String(rawText || '').split('\n');
    const blocks = [];
    let currentList = null;

    function flushList() {
      if (!currentList || currentList.length === 0) return;
      blocks.push(renderNestedListHtml(currentList));
      currentList = null;
    }

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      if (!line.trim()) continue;

      const subMatch = line.match(/^(\s{2,}|\t+)[-*•]\s+(.*)$/);
      const topMatch = !subMatch && line.match(/^[-*•]\s+(.*)$/);

      if (subMatch) {
        const html = core.renderInlineMarkdown(subMatch[2]);
        if (!currentList) {
          currentList = [{ html: html, children: [] }];
        } else {
          currentList[currentList.length - 1].children.push(html);
        }
      } else if (topMatch) {
        if (!currentList) currentList = [];
        currentList.push({ html: core.renderInlineMarkdown(topMatch[1]), children: [] });
      } else {
        flushList();
        blocks.push('<p>' + core.renderInlineMarkdown(line.trim()) + '</p>');
      }
    }

    flushList();
    return blocks.join('');
  }

  // ----------------------------------------------------------------------------
  // PERSISTÊNCIA LOCAL (localStorage)
  // ----------------------------------------------------------------------------
  function loadKnownSet(groupId) {
    const parsed = core.readLocalJson(STORAGE_PREFIX + groupId, []);
    return new Set(Array.isArray(parsed) ? parsed : []);
  }

  function saveKnownSet(groupId, knownSet) {
    core.writeLocalJson(STORAGE_PREFIX + groupId, Array.from(knownSet));
  }

  // ----------------------------------------------------------------------------
  // ESTADO & DOM
  // ----------------------------------------------------------------------------
  const state = {
    data: null,
    activeGroup: null,
    activeTopic: 'TODOS',
    knownIds: new Set(),
    queue: [],
    revealed: false,
    lockedGroup: false,
  };

  const els = {};
  let showToast = function () {};

  function cacheDom() {
    const ids = [
      'group-title',
      'card-counter',
      'btn-shuffle',
      'group-tabs',
      'topics-section',
      'topic-filters',
      'progress-bar-track',
      'progress-bar-fill',
      'card-stage',
      'flashcard',
      'card-topic-subtle',
      'card-question',
      'card-answer-wrap',
      'card-answer',
      'reveal-bar',
      'btn-reveal',
      'rating-bar',
      'btn-review',
      'btn-known',
      'session-complete',
      'complete-summary',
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

  async function loadFlashcardsData() {
    if (window.MEDHELP_FLASHCARDS_DATA && Array.isArray(window.MEDHELP_FLASHCARDS_DATA.grupos)) {
      return window.MEDHELP_FLASHCARDS_DATA;
    }
    const resp = await fetch('assets/data/flashcards-data.json', { cache: 'no-cache' });
    if (!resp.ok) {
      throw new Error('Erro HTTP ' + resp.status);
    }
    return resp.json();
  }

  // ----------------------------------------------------------------------------
  // LÓGICA DE FILA E RENDERIZAÇÃO
  // ----------------------------------------------------------------------------
  function getFilteredCards() {
    if (!state.activeGroup) return [];
    if (state.activeTopic === 'TODOS') return state.activeGroup.cards;
    return state.activeGroup.cards.filter(function (c) {
      return c.tema === state.activeTopic;
    });
  }

  function rebuildQueue(shuffleNow) {
    state.queue = getFilteredCards().filter(function (c) {
      return !state.knownIds.has(c.id);
    });
    if (shuffleNow) {
      core.fisherYates(state.queue);
    }
    state.revealed = false;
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
      state.activeGroup.cards,
      state.activeTopic,
      function (selectedTopic) {
        state.activeTopic = selectedTopic;
        renderTopicFilters();
        rebuildQueue(false);
        renderCard();
        core.trackEvent('flashcard_filter_topic', {
          group_id: state.activeGroup.id,
          topic_name: selectedTopic,
        });
      }
    );
  }

  function updateProgress() {
    const filtered = getFilteredCards();
    const total = filtered.length;
    const knownCount = filtered.filter(function (c) {
      return state.knownIds.has(c.id);
    }).length;
    const pct = total > 0 ? Math.round((knownCount / total) * 100) : 0;

    els['card-counter'].textContent =
      state.queue.length === 0
        ? total + ' / ' + total
        : Math.min(knownCount + 1, total) + ' / ' + total;

    els['progress-bar-fill'].style.width = pct + '%';
    els['progress-bar-track'].setAttribute('aria-valuenow', String(pct));
  }

  function renderCompletionScreen() {
    els['card-stage'].classList.add('hidden');
    els['session-complete'].classList.remove('hidden');

    const total = getFilteredCards().length;
    const scope =
      state.activeTopic === 'TODOS' ? state.activeGroup.nome : state.activeTopic;
    els['complete-summary'].textContent =
      total + ' cartões revisados em ' + scope + '.';

    core.trackEvent('flashcard_session_complete', {
      group_id: state.activeGroup.id,
      topic_name: state.activeTopic,
      total_cards: total,
    });
  }

  function renderCard() {
    updateProgress();

    if (state.queue.length === 0) {
      renderCompletionScreen();
      return;
    }

    els['empty-group'].classList.add('hidden');
    els['session-complete'].classList.add('hidden');
    els['card-stage'].classList.remove('hidden');

    const card = state.queue[0];

    if (state.activeTopic === 'TODOS' && (state.activeGroup.temas || []).length > 1) {
      els['card-topic-subtle'].textContent = card.tema || '';
      els['card-topic-subtle'].classList.remove('hidden');
    } else {
      els['card-topic-subtle'].classList.add('hidden');
    }

    els['card-question'].innerHTML = core.renderInlineMarkdown(card.pergunta);
    els['card-answer'].innerHTML = renderAnswerMarkdown(card.resposta);

    state.revealed = false;
    els['flashcard'].classList.remove('revealed');
    els['card-answer-wrap'].classList.add('hidden');
    els['reveal-bar'].classList.remove('hidden');
    els['rating-bar'].classList.add('hidden');
  }

  function revealCard() {
    if (state.revealed || state.queue.length === 0) return;
    state.revealed = true;

    els['flashcard'].classList.add('revealed');
    els['card-answer-wrap'].classList.remove('hidden');
    els['reveal-bar'].classList.add('hidden');
    els['rating-bar'].classList.remove('hidden');

    const card = state.queue[0];
    core.trackEvent('flashcard_reveal', {
      group_id: state.activeGroup.id,
      topic_name: card.tema || 'Geral',
    });
  }

  function rateCard(isKnown) {
    if (!state.revealed || state.queue.length === 0) return;
    const card = state.queue.shift();

    if (isKnown) {
      state.knownIds.add(card.id);
      saveKnownSet(state.activeGroup.id, state.knownIds);
    } else {
      const insertAt = Math.min(state.queue.length, 3);
      state.queue.splice(insertAt, 0, card);
      showToast('Voltou para a fila');
    }

    core.trackEvent('flashcard_rate', {
      group_id: state.activeGroup.id,
      topic_name: card.tema || 'Geral',
      rating: isKnown ? 'known' : 'review',
    });

    renderCard();
  }

  function restartCurrentFilter() {
    if (!state.activeGroup) return;
    getFilteredCards().forEach(function (c) {
      state.knownIds.delete(c.id);
    });
    saveKnownSet(state.activeGroup.id, state.knownIds);
    rebuildQueue(false);
    renderCard();
  }

  function showEmptyRequestedGroup(groupSlug) {
    const label = core.GROUP_LABELS[groupSlug] || groupSlug;
    state.activeGroup = null;
    els['group-title'].textContent = label;
    document.title = label + ' — Flashcards Medhelp';
    els['card-counter'].textContent = '0 / 0';
    els['btn-shuffle'].classList.add('hidden');
    els['group-tabs'].classList.add('hidden');
    els['topics-section'].classList.add('hidden');
    els['progress-bar-track'].classList.add('hidden');
    els['card-stage'].classList.add('hidden');
    els['session-complete'].classList.add('hidden');

    els['empty-group-title'].textContent = 'Flashcards de ' + label + ' em breve';
    els['empty-group-msg'].textContent =
      'Os cartões deste grupo serão liberados próximo à avaliação de ' + label + '.';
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
    state.knownIds = loadKnownSet(grupo.id);

    els['group-title'].textContent = grupo.nome;
    document.title = grupo.nome + ' — Flashcards Medhelp';

    core.renderGroupTabs(
      els['group-tabs'],
      state.data.grupos,
      grupo.id,
      state.lockedGroup,
      selectGroup
    );
    renderTopicFilters();
    rebuildQueue(false);
    renderCard();

    core.trackEvent('flashcard_open_group', {
      group_id: grupo.id,
      group_name: grupo.nome,
      total_cards: grupo.cards.length,
    });
  }

  // ----------------------------------------------------------------------------
  // EVENTOS & INIT
  // ----------------------------------------------------------------------------
  function shuffleActiveQueue() {
    if (state.queue.length <= 1) return;
    core.fisherYates(state.queue);
    renderCard();
    showToast('Cartões embaralhados');
  }

  function bindEvents() {
    els['btn-shuffle'].addEventListener('click', shuffleActiveQueue);

    els['btn-reveal'].addEventListener('click', function (e) {
      e.stopPropagation();
      revealCard();
    });

    els['flashcard'].addEventListener('click', function () {
      if (!state.revealed) {
        revealCard();
      }
    });

    els['btn-review'].addEventListener('click', function () {
      rateCard(false);
    });

    els['btn-known'].addEventListener('click', function () {
      rateCard(true);
    });

    els['btn-complete-restart'].addEventListener('click', restartCurrentFilter);

    document.addEventListener('keydown', function (e) {
      if (!state.activeGroup || state.queue.length === 0) return;
      const tag = (e.target && e.target.tagName) || '';
      if (tag === 'INPUT' || tag === 'TEXTAREA') return;

      if (e.code === 'Space' || e.key === 'Enter') {
        if (!state.revealed) {
          e.preventDefault();
          revealCard();
        }
      } else if (state.revealed && (e.key === 'ArrowLeft' || e.key === '1')) {
        e.preventDefault();
        rateCard(false);
      } else if (state.revealed && (e.key === 'ArrowRight' || e.key === '2')) {
        e.preventDefault();
        rateCard(true);
      } else if (e.key === 's' || e.key === 'S') {
        e.preventDefault();
        shuffleActiveQueue();
      }
    });
  }

  async function init() {
    cacheDom();
    bindEvents();

    try {
      const data = await loadFlashcardsData();
      if (!data || !Array.isArray(data.grupos) || data.grupos.length === 0) {
        throw new Error('Nenhum grupo de flashcards encontrado.');
      }
      state.data = data;

      const requested = core.getRequestedGroupParam();
      state.lockedGroup = Boolean(requested);
      selectGroup(requested || data.grupos[0].id);
    } catch (err) {
      console.error('[Medhelp Flashcards]', err);
      els['card-stage'].classList.add('hidden');
      els['topics-section'].classList.add('hidden');
      els['load-error'].classList.remove('hidden');
      els['load-error-msg'].textContent = err.message || 'Erro ao carregar cartões.';
    }
  }

  document.addEventListener('DOMContentLoaded', init);
})();
