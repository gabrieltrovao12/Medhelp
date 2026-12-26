// ==============================================================================
// MEDHELP HOME — CONTADORES DE PRÁTICA ATIVA & ACORDEÃO MOBILE (FLASHCARDS/QUESTÕES)
// ==============================================================================

(function () {
  'use strict';

  const MOBILE_PRACTICE_QUERY = '(max-width: 620px)';

  function formatUnit(count, singular, plural) {
    return count === 1 ? '1 ' + singular : count + ' ' + plural;
  }

  function applyPracticeSlot(el, count, singular, plural) {
    if (!el) return;
    if (count > 0) {
      el.textContent = formatUnit(count, singular, plural);
      el.classList.remove('is-soon');
    } else {
      el.textContent = 'Em breve';
      el.classList.add('is-soon');
    }
  }

  function hydrateFlashcardsCounts() {
    const data = window.MEDHELP_FLASHCARDS_DATA;
    if (!data || !Array.isArray(data.grupos)) return;

    const byGroup = {};
    let total = 0;

    for (let i = 0; i < data.grupos.length; i++) {
      const g = data.grupos[i];
      if (!g || !g.id) continue;
      const len = Array.isArray(g.cards) ? g.cards.length : Number(g.total_cards || 0);
      byGroup[g.id] = len;
      total += len;
    }

    const slots = document.querySelectorAll('[data-fc-count]');
    for (let j = 0; j < slots.length; j++) {
      const groupId = slots[j].getAttribute('data-fc-count');
      const count = Object.prototype.hasOwnProperty.call(byGroup, groupId) ? byGroup[groupId] : 0;
      applyPracticeSlot(slots[j], count, 'card', 'cards');
    }

    const totalBadge = document.querySelector('[data-total-kind="flashcards"]');
    if (totalBadge && total > 0) {
      totalBadge.textContent = formatUnit(total, 'card', 'cards');
      totalBadge.hidden = false;
    }
  }

  function hydrateQuestoesCounts() {
    const data = window.MEDHELP_QUESTOES_DATA;
    if (!data || !Array.isArray(data.grupos)) return;

    const byGroup = {};
    let total = 0;

    for (let i = 0; i < data.grupos.length; i++) {
      const g = data.grupos[i];
      if (!g || !g.id) continue;
      const len = Array.isArray(g.questoes) ? g.questoes.length : Number(g.total_questoes || 0);
      byGroup[g.id] = len;
      total += len;
    }

    const slots = document.querySelectorAll('[data-q-count]');
    for (let j = 0; j < slots.length; j++) {
      const groupId = slots[j].getAttribute('data-q-count');
      const count = Object.prototype.hasOwnProperty.call(byGroup, groupId) ? byGroup[groupId] : 0;
      applyPracticeSlot(slots[j], count, 'questão', 'questões');
    }

    const totalBadge = document.querySelector('[data-total-kind="questoes"]');
    if (totalBadge && total > 0) {
      totalBadge.textContent = formatUnit(total, 'questão', 'questões');
      totalBadge.hidden = false;
    }
  }

  function setupPracticeAccordions() {
    const practiceDetails = document.querySelectorAll('details.pasta-pratica');
    if (practiceDetails.length === 0 || typeof window.matchMedia !== 'function') return;

    const mq = window.matchMedia(MOBILE_PRACTICE_QUERY);

    function syncOpenState(isMobile) {
      for (let i = 0; i < practiceDetails.length; i++) {
        practiceDetails[i].open = !isMobile;
      }
    }

    // Desktop (> 620px): mantém sempre aberto; Celular (<= 620px): abre/fecha como acordeão
    for (let i = 0; i < practiceDetails.length; i++) {
      const summary = practiceDetails[i].querySelector('summary');
      if (!summary) continue;
      summary.addEventListener('click', function (ev) {
        if (!mq.matches) {
          ev.preventDefault();
        }
      });
    }

    syncOpenState(mq.matches);

    const onViewportChange = function (ev) {
      syncOpenState(Boolean(ev.matches));
    };

    if (typeof mq.addEventListener === 'function') {
      mq.addEventListener('change', onViewportChange);
    } else if (typeof mq.addListener === 'function') {
      mq.addListener(onViewportChange);
    }
  }

  document.addEventListener('DOMContentLoaded', function () {
    hydrateFlashcardsCounts();
    hydrateQuestoesCounts();
    setupPracticeAccordions();
  });
})();
