// ==============================================================================
// MEDHELP HOME — HIDRATAÇÃO DE CONTADORES REAIS (FLASHCARDS, QUESTÕES & DRIVE)
// ==============================================================================

(function () {
  'use strict';

  const CACHE_STORAGE_KEY = 'medhelp_materiais_cache_v1';
  const DATA_JSON_URL = 'materiais-data.json';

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

  function countNodeFiles(node) {
    if (!node) return 0;
    let count = Array.isArray(node.arquivos) ? node.arquivos.length : 0;
    const subs = Array.isArray(node.subpastas) ? node.subpastas : [];
    for (let i = 0; i < subs.length; i++) {
      count += countNodeFiles(subs[i]);
    }
    return count;
  }

  function countBlocoFiles(bloco) {
    if (!bloco) return 0;
    let total = Array.isArray(bloco.arquivosRaiz) ? bloco.arquivosRaiz.length : 0;
    const pastas = Array.isArray(bloco.pastas) ? bloco.pastas : [];
    for (let i = 0; i < pastas.length; i++) {
      total += countNodeFiles(pastas[i]);
    }
    return total;
  }

  function isValidSyncedCatalog(data) {
    return Boolean(data && data.sincronizado && Array.isArray(data.blocos) && data.blocos.length > 0);
  }

  function applyCatalogCounts(catalogo) {
    if (!isValidSyncedCatalog(catalogo)) return;

    const blocoTotals = {};
    const pastaTotals = {};

    for (let b = 0; b < catalogo.blocos.length; b++) {
      const bloco = catalogo.blocos[b];
      if (!bloco || !bloco.id) continue;
      blocoTotals[bloco.id] = countBlocoFiles(bloco);

      const pastas = Array.isArray(bloco.pastas) ? bloco.pastas : [];
      for (let p = 0; p < pastas.length; p++) {
        const pasta = pastas[p];
        if (!pasta || !pasta.id) continue;
        pastaTotals[bloco.id + '/' + pasta.id] = countNodeFiles(pasta);
      }
    }

    const blocoBadges = document.querySelectorAll('[data-bloco-count]');
    for (let i = 0; i < blocoBadges.length; i++) {
      const el = blocoBadges[i];
      const blocoId = el.getAttribute('data-bloco-count');
      const baseLabel = el.getAttribute('data-pastas-label') || '';
      if (Object.prototype.hasOwnProperty.call(blocoTotals, blocoId)) {
        const arqCount = blocoTotals[blocoId];
        el.textContent = baseLabel
          ? baseLabel + ' · ' + arqCount + ' arq.'
          : arqCount + ' arq.';
      }
    }

    const pastaBadges = document.querySelectorAll('[data-pasta-count]');
    for (let j = 0; j < pastaBadges.length; j++) {
      const el = pastaBadges[j];
      const key = el.getAttribute('data-pasta-count');
      if (Object.prototype.hasOwnProperty.call(pastaTotals, key)) {
        el.textContent = pastaTotals[key] + ' arq.';
      }
    }
  }

  function readCachedCatalog() {
    try {
      const raw = window.localStorage.getItem(CACHE_STORAGE_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch (_) {
      return null;
    }
  }

  function writeCachedCatalog(data) {
    try {
      window.localStorage.setItem(CACHE_STORAGE_KEY, JSON.stringify(data));
    } catch (_) {
      // Silencioso em modo privado restritivo
    }
  }

  function hydrateMateriaisCountsSWR() {
    const cached = readCachedCatalog();
    if (isValidSyncedCatalog(cached)) {
      applyCatalogCounts(cached);
    }

    if (typeof window.fetch !== 'function') return;

    const bucket5Min = Math.floor(Date.now() / 300000);
    window
      .fetch(DATA_JSON_URL + '?t=' + bucket5Min, { cache: 'no-cache' })
      .then(function (resp) {
        if (!resp.ok) throw new Error('HTTP ' + resp.status);
        return resp.json();
      })
      .then(function (fresh) {
        if (!fresh || !Array.isArray(fresh.blocos)) return;
        writeCachedCatalog(fresh);
        if (isValidSyncedCatalog(fresh)) {
          applyCatalogCounts(fresh);
        }
      })
      .catch(function () {
        // Silencioso em file:// ou offline sem cache: mantém rótulo limpo "N pastas"
      });
  }

  document.addEventListener('DOMContentLoaded', function () {
    hydrateFlashcardsCounts();
    hydrateQuestoesCounts();
    hydrateMateriaisCountsSWR();
  });
})();
