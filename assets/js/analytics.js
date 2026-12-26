// ==============================================================================
// MEDHELP — GOOGLE ANALYTICS 4 (GA4) TRACKING DO PORTAL PRINCIPAL
// ==============================================================================

(function () {
  'use strict';

  const GA_MEASUREMENT_ID = 'G-ZRZ8CP11KF';

  window.dataLayer = window.dataLayer || [];
  function gtag() {
    window.dataLayer.push(arguments);
  }
  window.gtag = gtag;

  gtag('js', new Date());
  gtag('config', GA_MEASUREMENT_ID, {
    page_title: 'Portal Medhelp — Materiais de Apoio',
    transport_type: 'beacon',
  });

  const isDebug =
    window.location.hostname === 'localhost' ||
    window.location.hostname === '127.0.0.1' ||
    window.location.protocol === 'file:';

  function logGAEvent(eventName, payload) {
    if (isDebug) {
      console.log(
        '%c[GA4 Medhelp] %c' + eventName,
        'color: #556B2F; font-weight: bold;',
        'color: #1F2D3A;',
        payload
      );
    }
  }

  function extractText(parent, selector, fallback) {
    const el = parent ? parent.querySelector(selector) : null;
    const text = el ? el.textContent.replace(/\s+/g, ' ').trim() : '';
    return text || fallback;
  }

  document.addEventListener('DOMContentLoaded', function () {
    // 1. Cliques em Cabeçalhos / Pastas Principais
    const headers = document.querySelectorAll('a.pasta-header[href]');
    headers.forEach(function (header) {
      header.addEventListener('click', function () {
        const url = header.getAttribute('href');
        if (!url) return;

        const pastaNome = extractText(header, '.pasta-nome', 'Desconhecido');
        const payload = {
          item_name: pastaNome,
          link_url: url,
          content_type: 'pasta_principal',
          tipo_material: pastaNome,
          url_destino: url,
          transport_type: 'beacon',
        };

        gtag('event', 'click_pasta_principal', payload);
        logGAEvent('click_pasta_principal', payload);
      });
    });

    // 2. Cliques em Subitens (Pastas do Drive, Flashcards e Questões)
    const subItems = document.querySelectorAll('a.sub-item[href]');
    subItems.forEach(function (item) {
      item.addEventListener('click', function () {
        const url = item.getAttribute('href');
        if (!url) return;

        const blocoPai = item.closest('.pasta-bloco');
        const categoriaPai = extractText(blocoPai, '.pasta-nome', 'Geral');
        const subNome = extractText(item, '.sub-nome', 'Item');

        const payload = {
          item_name: subNome,
          item_category: categoriaPai,
          link_url: url,
          content_type: 'material_estudo',
          categoria_pai: categoriaPai,
          nome_item: subNome,
          url_destino: url,
          transport_type: 'beacon',
        };

        gtag('event', 'click_sub_item', payload);
        logGAEvent('click_sub_item', payload);
      });
    });

    // 3. Clique no atalho da Calculadora de Notas na sidebar
    const calcCta = document.getElementById('cta-calculadora-home');
    if (calcCta) {
      calcCta.addEventListener('click', function () {
        const url = calcCta.getAttribute('href') || 'calculadora.html';
        const payload = {
          item_name: 'Calculadora de Notas',
          link_url: url,
          content_type: 'utilitario_academico',
          url_destino: url,
          transport_type: 'beacon',
        };
        gtag('event', 'click_calculadora_home', payload);
        logGAEvent('click_calculadora_home', payload);
      });
    }
  });
})();
