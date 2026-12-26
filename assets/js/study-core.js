// ==============================================================================
// MEDHELP STUDY CORE — NÚCLEO COMPARTILHADO (FLASHCARDS & QUESTÕES)
// ==============================================================================

(function (globalScope) {
  'use strict';

  const GA_MEASUREMENT_ID = 'G-ZRZ8CP11KF';

  const GROUP_LABELS = {
    modular: 'Modular',
    tfc: 'TFC',
    lhm: 'LHM',
    'lacuna-zero': 'Lacuna Zero',
  };

  // ----------------------------------------------------------------------------
  // GOOGLE ANALYTICS 4 (BEACON)
  // ----------------------------------------------------------------------------
  function initGA(pageTitle) {
    globalScope.dataLayer = globalScope.dataLayer || [];
    if (typeof globalScope.gtag !== 'function') {
      globalScope.gtag = function () {
        globalScope.dataLayer.push(arguments);
      };
    }
    try {
      globalScope.gtag('js', new Date());
      globalScope.gtag('config', GA_MEASUREMENT_ID, {
        page_title: pageTitle,
        transport_type: 'beacon',
      });
    } catch (_) {
      // Silencioso caso bloqueador intercepte GA4
    }
  }

  function trackEvent(eventName, params) {
    try {
      if (typeof globalScope.gtag === 'function') {
        globalScope.gtag(
          'event',
          eventName,
          Object.assign({ transport_type: 'beacon' }, params || {})
        );
      }
    } catch (_) {
      // Silencioso caso GA4 esteja indisponível
    }
  }

  // ----------------------------------------------------------------------------
  // SANITIZAÇÃO E MARKDOWN INLINE (XSS-SAFE + SUPORTE A *ITÁLICO* ENTRE ASPAS)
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
    html = html.replace(
      /(^|[\s(\[«]|&quot;|&#39;)\*([^*\n]+)\*(?=[\s).,;:!?\]»]|&quot;|&#39;|$)/g,
      '$1<em>$2</em>'
    );
    html = html.replace(/(?:-&gt;|→)/g, '<span class="md-arrow" aria-hidden="true">→</span>');

    html = html.replace(/@@CODE_(\d+)@@/g, function (_, idx) {
      return codeTokens[Number(idx)] || '';
    });

    return html;
  }

  // ----------------------------------------------------------------------------
  // UTILITÁRIOS GERAIS (SHUFFLE, STORAGE, URL PARAMS & TOAST)
  // ----------------------------------------------------------------------------
  function fisherYates(arr) {
    for (let i = arr.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      const tmp = arr[i];
      arr[i] = arr[j];
      arr[j] = tmp;
    }
    return arr;
  }

  function readLocalJson(key, fallback) {
    try {
      const raw = globalScope.localStorage.getItem(key);
      if (!raw) return fallback;
      return JSON.parse(raw);
    } catch (_) {
      return fallback;
    }
  }

  function writeLocalJson(key, value) {
    try {
      globalScope.localStorage.setItem(key, JSON.stringify(value));
    } catch (_) {
      // Silencioso em modo privado restritivo
    }
  }

  function getRequestedGroupParam() {
    const params = new URLSearchParams(globalScope.location.search);
    return params.get('grupo') || params.get('deck') || null;
  }

  function createToast(toastEl) {
    let timer = null;
    return function showToast(msg) {
      if (!toastEl) return;
      toastEl.textContent = msg;
      toastEl.classList.add('visible');
      clearTimeout(timer);
      timer = setTimeout(function () {
        toastEl.classList.remove('visible');
      }, 1800);
    };
  }

  // ----------------------------------------------------------------------------
  // COMPONENTES DOM COMPARTILHADOS (ABAS DE GRUPO E PÍLULAS DE ASSUNTO SEM innerHTML)
  // ----------------------------------------------------------------------------
  function renderGroupTabs(containerEl, grupos, activeGroupId, lockedGroup, onSelectGroup) {
    if (!containerEl) return;
    if (lockedGroup || !Array.isArray(grupos) || grupos.length <= 1) {
      containerEl.classList.add('hidden');
      return;
    }

    containerEl.classList.remove('hidden');
    containerEl.textContent = '';

    for (let i = 0; i < grupos.length; i++) {
      const g = grupos[i];
      const btn = document.createElement('button');
      btn.type = 'button';
      const isActive = activeGroupId === g.id;
      btn.className = 'group-tab' + (isActive ? ' ativo' : '');
      btn.setAttribute('aria-pressed', isActive ? 'true' : 'false');
      btn.textContent = g.nome;
      btn.addEventListener('click', function () {
        if (activeGroupId === g.id) return;
        onSelectGroup(g.id);
      });
      containerEl.appendChild(btn);
    }
  }

  function renderTopicPills(sectionEl, containerEl, temas, records, activeTopic, onSelectTopic) {
    if (!sectionEl || !containerEl) return;
    const list = Array.isArray(temas) ? temas : [];
    if (list.length <= 1) {
      sectionEl.classList.add('hidden');
      return;
    }

    sectionEl.classList.remove('hidden');
    containerEl.textContent = '';

    const counts = {};
    for (let i = 0; i < records.length; i++) {
      const t = records[i].tema;
      counts[t] = (counts[t] || 0) + 1;
    }

    const items = [{ key: 'TODOS', label: 'Todos', count: records.length }];
    for (let i = 0; i < list.length; i++) {
      items.push({
        key: list[i],
        label: list[i],
        count: counts[list[i]] || 0,
      });
    }

    for (let i = 0; i < items.length; i++) {
      const item = items[i];
      const isActive = activeTopic === item.key;

      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'topic-pill' + (isActive ? ' ativo' : '');
      btn.setAttribute('aria-pressed', isActive ? 'true' : 'false');
      btn.appendChild(document.createTextNode(item.label));

      const countSpan = document.createElement('span');
      countSpan.className = 'pill-count';
      countSpan.textContent = String(item.count);
      btn.appendChild(countSpan);

      btn.addEventListener('click', function () {
        if (activeTopic === item.key) return;
        onSelectTopic(item.key);
      });

      containerEl.appendChild(btn);
    }
  }

  const api = {
    GA_MEASUREMENT_ID: GA_MEASUREMENT_ID,
    GROUP_LABELS: GROUP_LABELS,
    initGA: initGA,
    trackEvent: trackEvent,
    escapeHtml: escapeHtml,
    renderInlineMarkdown: renderInlineMarkdown,
    fisherYates: fisherYates,
    readLocalJson: readLocalJson,
    writeLocalJson: writeLocalJson,
    getRequestedGroupParam: getRequestedGroupParam,
    createToast: createToast,
    renderGroupTabs: renderGroupTabs,
    renderTopicPills: renderTopicPills,
  };

  globalScope.MedhelpStudyCore = api;
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
