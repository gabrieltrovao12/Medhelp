// ==============================================================================
// MEDHELP FLASHCARDS — LEITOR DIRETO E MINIMALISTA
// ==============================================================================

(function () {
  'use strict';

  const GA_MEASUREMENT_ID = 'G-ZRZ8CP11KF';
  const STORAGE_PREFIX = 'medhelp_fc_v1_';

  // ----------------------------------------------------------------------------
  // GA4 (transport_type: 'beacon')
  // ----------------------------------------------------------------------------
  window.dataLayer = window.dataLayer || [];
  function gtag() {
    window.dataLayer.push(arguments);
  }
  gtag('js', new Date());
  gtag('config', GA_MEASUREMENT_ID, {
    page_title: 'Medhelp — Flashcards',
    transport_type: 'beacon',
  });

  function trackEvent(eventName, params) {
    try {
      gtag('event', eventName, Object.assign({ transport_type: 'beacon' }, params || {}));
    } catch (_) {
      // Ignora caso GA4 esteja bloqueado
    }
  }

  // ----------------------------------------------------------------------------
  // RENDERIZADOR MARKDOWN SEGURO (XSS-SAFE)
  // ----------------------------------------------------------------------------
  function escapeHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function renderInlineMarkdown(text) {
    let html = escapeHtml(text);

    const codeTokens = [];
    html = html.replace(/`([^`]+)`/g, function (_, codeContent) {
      const idx = codeTokens.length;
      codeTokens.push('<code>' + codeContent + '</code>');
      return '@@CODE_' + idx + '@@';
    });

    html = html.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    html = html.replace(/(^|[\s(])\*([^*\n]+)\*(?=[\s).,;:!?]|$)/g, '$1<em>$2</em>');
    html = html.replace(/(?:-&gt;|→)/g, '<span class="md-arrow" aria-hidden="true">→</span>');

    html = html.replace(/@@CODE_(\d+)@@/g, function (_, idx) {
      return codeTokens[Number(idx)] || '';
    });

    return html;
  }

  function renderAnswerMarkdown(rawText) {
    const lines = String(rawText || '').split('\n');
    const blocks = [];
    let currentList = null;

    function flushList() {
      if (!currentList || currentList.length === 0) return;
      let ul = '<ul>';
      for (let i = 0; i < currentList.length; i++) {
        const item = currentList[i];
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
      ul += '</ul>';
      blocks.push(ul);
      currentList = null;
    }

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      if (!line.trim()) continue;

      const subMatch = line.match(/^(\s{2,}|\t+)[-*•]\s+(.*)$/);
      const topMatch = !subMatch && line.match(/^[-*•]\s+(.*)$/);

      if (subMatch) {
        if (!currentList) {
          currentList = [{ html: renderInlineMarkdown(subMatch[2]), children: [] }];
        } else {
          currentList[currentList.length - 1].children.push(
            renderInlineMarkdown(subMatch[2])
          );
        }
      } else if (topMatch) {
        if (!currentList) currentList = [];
        currentList.push({ html: renderInlineMarkdown(topMatch[1]), children: [] });
      } else {
        flushList();
        blocks.push('<p>' + renderInlineMarkdown(line.trim()) + '</p>');
      }
    }

    flushList();
    return blocks.join('');
  }

  // ----------------------------------------------------------------------------
  // PERSISTÊNCIA LOCAL (localStorage)
  // ----------------------------------------------------------------------------
  function loadKnownSet(groupId) {
    try {
      const raw = window.localStorage.getItem(STORAGE_PREFIX + groupId);
      if (!raw) return new Set();
      const parsed = JSON.parse(raw);
      return new Set(Array.isArray(parsed) ? parsed : []);
    } catch (_) {
      return new Set();
    }
  }

  function saveKnownSet(groupId, knownSet) {
    try {
      window.localStorage.setItem(
        STORAGE_PREFIX + groupId,
        JSON.stringify(Array.from(knownSet))
      );
    } catch (_) {
      // Silencioso em modo privado restritivo
    }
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
      'load-error',
      'load-error-msg',
      'toast',
    ];
    for (let i = 0; i < ids.length; i++) {
      els[ids[i]] = document.getElementById(ids[i]);
    }
  }

  let toastTimer = null;
  function showToast(msg) {
    if (!els.toast) return;
    els.toast.textContent = msg;
    els.toast.classList.add('visible');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      els.toast.classList.remove('visible');
    }, 1800);
  }

  // ----------------------------------------------------------------------------
  // CARREGAMENTO DE DADOS
  // ----------------------------------------------------------------------------
  async function loadFlashcardsData() {
    if (window.MEDHELP_FLASHCARDS_DATA && Array.isArray(window.MEDHELP_FLASHCARDS_DATA.grupos)) {
      return window.MEDHELP_FLASHCARDS_DATA;
    }
    const resp = await fetch('flashcards-data.json', { cache: 'no-cache' });
    if (!resp.ok) {
      throw new Error('Erro HTTP ' + resp.status);
    }
    return resp.json();
  }

  function getRequestedGroupParam() {
    const params = new URLSearchParams(window.location.search);
    return params.get('grupo') || params.get('deck') || null;
  }

  // ----------------------------------------------------------------------------
  // LÓGICA DE FILA E RENDERIZAÇÃO
  // ----------------------------------------------------------------------------
  function fisherYates(arr) {
    for (let i = arr.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      const tmp = arr[i];
      arr[i] = arr[j];
      arr[j] = tmp;
    }
  }

  function getFilteredCards() {
    if (!state.activeGroup) return [];
    if (state.activeTopic === 'TODOS') return state.activeGroup.cards;
    return state.activeGroup.cards.filter(function (c) {
      return c.tema === state.activeTopic;
    });
  }

  function rebuildQueue(shuffleNow) {
    const cards = getFilteredCards();
    state.queue = cards.filter(function (c) {
      return !state.knownIds.has(c.id);
    });
    if (shuffleNow) {
      fisherYates(state.queue);
    }
    state.revealed = false;
  }

  function renderGroupTabs() {
    const grupos = state.data.grupos;
    if (state.lockedGroup || grupos.length <= 1) {
      els['group-tabs'].classList.add('hidden');
      return;
    }

    els['group-tabs'].classList.remove('hidden');
    els['group-tabs'].innerHTML = '';

    for (let i = 0; i < grupos.length; i++) {
      const g = grupos[i];
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'group-tab' + (state.activeGroup.id === g.id ? ' ativo' : '');
      btn.textContent = g.nome;
      btn.addEventListener('click', function () {
        if (state.activeGroup.id === g.id) return;
        selectGroup(g.id);
      });
      els['group-tabs'].appendChild(btn);
    }
  }

  function renderTopicFilters() {
    const temas = state.activeGroup.temas || [];
    if (temas.length <= 1) {
      els['topics-section'].classList.add('hidden');
      return;
    }

    els['topics-section'].classList.remove('hidden');
    const container = els['topic-filters'];
    container.innerHTML = '';

    const counts = {};
    state.activeGroup.cards.forEach(function (c) {
      counts[c.tema] = (counts[c.tema] || 0) + 1;
    });

    const items = [{ key: 'TODOS', label: 'Todos', count: state.activeGroup.cards.length }];
    for (let i = 0; i < temas.length; i++) {
      items.push({
        key: temas[i],
        label: temas[i],
        count: counts[temas[i]] || 0,
      });
    }

    for (let i = 0; i < items.length; i++) {
      const item = items[i];
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'topic-pill' + (state.activeTopic === item.key ? ' ativo' : '');
      btn.setAttribute('role', 'tab');
      btn.setAttribute('aria-selected', state.activeTopic === item.key ? 'true' : 'false');
      btn.innerHTML =
        escapeHtml(item.label) + '<span class="pill-count">' + item.count + '</span>';

      btn.addEventListener('click', function () {
        if (state.activeTopic === item.key) return;
        state.activeTopic = item.key;
        renderTopicFilters();
        rebuildQueue(false);
        renderCard();
        trackEvent('flashcard_filter_topic', {
          group_id: state.activeGroup.id,
          topic_name: item.key,
        });
      });

      container.appendChild(btn);
    }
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

  function renderCard() {
    updateProgress();

    if (state.queue.length === 0) {
      els['card-stage'].classList.add('hidden');
      els['session-complete'].classList.remove('hidden');

      const total = getFilteredCards().length;
      const scope =
        state.activeTopic === 'TODOS'
          ? state.activeGroup.nome
          : state.activeTopic;
      els['complete-summary'].textContent =
        total + ' cartões revisados em ' + scope + '.';

      trackEvent('flashcard_session_complete', {
        group_id: state.activeGroup.id,
        topic_name: state.activeTopic,
        total_cards: total,
      });
      return;
    }

    els['session-complete'].classList.add('hidden');
    els['card-stage'].classList.remove('hidden');

    const card = state.queue[0];

    // Só mostra o nome do assunto em texto discreto quando o filtro estiver em "Todos"
    if (state.activeTopic === 'TODOS' && (state.activeGroup.temas || []).length > 1) {
      els['card-topic-subtle'].textContent = card.tema || '';
      els['card-topic-subtle'].classList.remove('hidden');
    } else {
      els['card-topic-subtle'].classList.add('hidden');
    }

    els['card-question'].innerHTML = renderInlineMarkdown(card.pergunta);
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
    trackEvent('flashcard_reveal', {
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

    trackEvent('flashcard_rate', {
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

  function selectGroup(groupId) {
    const grupo =
      state.data.grupos.find(function (g) {
        return g.id === groupId;
      }) || state.data.grupos[0];

    state.activeGroup = grupo;
    state.activeTopic = 'TODOS';
    state.knownIds = loadKnownSet(grupo.id);

    els['group-title'].textContent = grupo.nome;
    document.title = grupo.nome + ' — Flashcards Medhelp';

    renderGroupTabs();
    renderTopicFilters();
    rebuildQueue(false);
    renderCard();

    trackEvent('flashcard_open_group', {
      group_id: grupo.id,
      group_name: grupo.nome,
      total_cards: grupo.cards.length,
    });
  }

  // ----------------------------------------------------------------------------
  // EVENTOS
  // ----------------------------------------------------------------------------
  function bindEvents() {
    els['btn-shuffle'].addEventListener('click', function () {
      if (state.queue.length <= 1) return;
      fisherYates(state.queue);
      renderCard();
      showToast('Cartões embaralhados');
    });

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

    // Atalhos silenciosos para teclado (desktop / iPad com teclado)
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
        if (state.queue.length > 1) {
          fisherYates(state.queue);
          renderCard();
          showToast('Cartões embaralhados');
        }
      }
    });
  }

  // ----------------------------------------------------------------------------
  // INIT
  // ----------------------------------------------------------------------------
  async function init() {
    cacheDom();
    bindEvents();

    try {
      const data = await loadFlashcardsData();
      if (!data || !Array.isArray(data.grupos) || data.grupos.length === 0) {
        throw new Error('Nenhum grupo de flashcards encontrado.');
      }
      state.data = data;

      const requested = getRequestedGroupParam();
      state.lockedGroup = Boolean(
        requested &&
          data.grupos.some(function (g) {
            return g.id === requested;
          })
      );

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
