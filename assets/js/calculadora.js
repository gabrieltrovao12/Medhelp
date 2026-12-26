// ==============================================================================
// MEDHELP — MOTOR ALGÉBRICO E INTERFACE DA CALCULADORA DE NOTAS (100% LOCAL)
// ==============================================================================
// Privacidade estrita: todas as notas permanecem exclusivamente no localStorage
// do dispositivo do aluno (com fallback em memória). Nenhum valor numérico é
// enviado para servidor ou Google Analytics.

(function (globalScope) {
  'use strict';

  const GA_MEASUREMENT_ID = 'G-ZRZ8CP11KF';
  const EPS = 1e-9;

  // ----------------------------------------------------------------------------
  // PARSER E FORMATAÇÃO NUMÉRICA (PT-BR)
  // ----------------------------------------------------------------------------
  function parseGradeInput(raw, minGrade, maxGrade) {
    const min = typeof minGrade === 'number' ? minGrade : 0;
    const max = typeof maxGrade === 'number' ? maxGrade : 10;

    if (raw === null || typeof raw === 'undefined') {
      return { status: 'empty', value: null };
    }

    const str = String(raw).trim();
    if (!str) {
      return { status: 'empty', value: null };
    }

    const normalized = str.replace(',', '.');
    if (!/^[+-]?(?:\d+\.?\d*|\.\d+)$/.test(normalized)) {
      return { status: 'invalid', value: null, reason: 'Digite apenas números (ex.: 7,5).' };
    }

    const num = Number(normalized);
    if (!Number.isFinite(num)) {
      return { status: 'invalid', value: null, reason: 'Valor inválido.' };
    }

    if (num < min - EPS || num > max + EPS) {
      return {
        status: 'out_of_range',
        value: Math.min(max, Math.max(min, num)),
        rawNumber: num,
        reason: 'Use uma nota de ' + min + ' a ' + max + '.',
      };
    }

    const clamped = Math.min(max, Math.max(min, num));
    return { status: 'valid', value: clamped };
  }

  function formatPtBrNumber(num, forceCeiling) {
    if (typeof num !== 'number' || !Number.isFinite(num)) return '—';
    const clean = Math.max(0, num);
    const rounded = forceCeiling
      ? Math.ceil((clean - EPS) * 100) / 100
      : Math.round(clean * 100) / 100;

    const intPart = Math.round(rounded * 100);
    if (intPart % 10 === 0) {
      return (intPart / 100).toFixed(1).replace('.', ',');
    }
    return (intPart / 100).toFixed(2).replace('.', ',');
  }

  function formatWeightPercent(pesoBloco) {
    const pct = Math.round(Number(pesoBloco || 0) * 100);
    return pct + '%';
  }

  // ----------------------------------------------------------------------------
  // SOLVER LINEAR ALGÉBRICO: MF = (N1 + N2 + N3) / 3 >= mediaAprovacao
  // ----------------------------------------------------------------------------
  function evaluateDiscipline(disciplina, valuesMap, config) {
    const blocos = Array.isArray(disciplina && disciplina.blocos) ? disciplina.blocos : [];
    const blockCount = blocos.length || 3;
    const passingAvg =
      config && typeof config.mediaAprovacao === 'number' ? config.mediaAprovacao : 7.0;
    const minGrade = config && typeof config.notaMinima === 'number' ? config.notaMinima : 0;
    const maxGrade = config && typeof config.notaMaxima === 'number' ? config.notaMaxima : 10;

    const targetSum = passingAvg * blockCount;
    const maxPossibleTotalSum = maxGrade * blockCount;
    const map = valuesMap && typeof valuesMap === 'object' ? valuesMap : {};

    let currentSum = 0;
    let emptyWeightSum = 0;
    let filledCount = 0;
    let totalItemsCount = 0;
    let hasInvalid = false;

    const emptyItems = [];
    const blockSummaries = [];

    for (let b = 0; b < blocos.length; b++) {
      const bloco = blocos[b];
      const itens = Array.isArray(bloco.itens) ? bloco.itens : [];
      let blockSum = 0;
      let blockFilledWeight = 0;
      let blockEmptyCount = 0;

      for (let i = 0; i < itens.length; i++) {
        const item = itens[i];
        const peso = Number(item.pesoBloco || 0);
        const parsed = parseGradeInput(map[item.id], minGrade, maxGrade);
        totalItemsCount += 1;

        if (parsed.status === 'valid') {
          blockSum += peso * parsed.value;
          blockFilledWeight += peso;
          currentSum += peso * parsed.value;
          filledCount += 1;
        } else if (parsed.status === 'out_of_range' || parsed.status === 'invalid') {
          hasInvalid = true;
          emptyWeightSum += peso;
          blockEmptyCount += 1;
          emptyItems.push(item);
        } else {
          emptyWeightSum += peso;
          blockEmptyCount += 1;
          emptyItems.push(item);
        }
      }

      blockSummaries.push({
        id: bloco.id,
        sigla: bloco.sigla,
        value: blockSum,
        filledWeight: blockFilledWeight,
        isComplete: blockEmptyCount === 0 && itens.length > 0,
        isEmpty: blockFilledWeight === 0,
      });
    }

    const guaranteedAverage = currentSum / blockCount;
    const maxReachableSum = currentSum + maxGrade * emptyWeightSum;
    const maxReachableAverage = maxReachableSum / blockCount;
    const missingSum = Math.max(0, targetSum - currentSum);

    if (hasInvalid) {
      return {
        mode: 'invalido',
        tone: 'neutro',
        badgeText: 'Revise',
        headline: 'Corrija o campo destacado para calcular sua nota',
        detail: 'Cada avaliação aceita valores entre 0 e 10 (ex.: 7,5).',
        guaranteedAverage: guaranteedAverage,
        maxReachableAverage: maxReachableAverage,
        currentSum: currentSum,
        targetSum: targetSum,
        requiredGrade: null,
        emptyItems: emptyItems,
        filledCount: filledCount,
        totalItemsCount: totalItemsCount,
        blockSummaries: blockSummaries,
      };
    }

    if (filledCount === 0) {
      return {
        mode: 'vazio',
        tone: 'neutro',
        badgeText: formatPtBrNumber(passingAvg, false),
        badgeLegend: 'média mínima',
        headline: 'Preencha suas notas formativas para ver quanto falta na prova',
        detail: '',
        guaranteedAverage: 0,
        maxReachableAverage: maxGrade,
        currentSum: 0,
        targetSum: targetSum,
        requiredGrade: passingAvg,
        emptyItems: emptyItems,
        filledCount: 0,
        totalItemsCount: totalItemsCount,
        blockSummaries: blockSummaries,
      };
    }

    // Todas as avaliações preenchidas
    if (emptyItems.length === 0 || emptyWeightSum <= EPS) {
      const passed = currentSum + EPS >= targetSum;
      const avgLabel = formatPtBrNumber(guaranteedAverage, false);

      if (passed) {
        return {
          mode: 'completo_aprovado',
          tone: 'aprovado',
          badgeText: 'MF ' + avgLabel,
          headline: 'Média final ' + avgLabel + ' — aprovado direto!',
          detail:
            'Soma N1 + N2 + N3 = ' +
            formatPtBrNumber(currentSum, false) +
            ' pts (mínimo ' +
            formatPtBrNumber(targetSum, false) +
            ' pts).',
          guaranteedAverage: guaranteedAverage,
          maxReachableAverage: guaranteedAverage,
          currentSum: currentSum,
          targetSum: targetSum,
          requiredGrade: 0,
          emptyItems: [],
          filledCount: filledCount,
          totalItemsCount: totalItemsCount,
          blockSummaries: blockSummaries,
        };
      }

      const deficit = targetSum - currentSum;
      return {
        mode: 'completo_abaixo',
        tone: 'alerta',
        badgeText: 'MF ' + avgLabel,
        headline: 'Média final ' + avgLabel + ' — abaixo de ' + formatPtBrNumber(passingAvg, false),
        detail:
          'Soma N1 + N2 + N3 = ' +
          formatPtBrNumber(currentSum, false) +
          ' pts (faltaram ' +
          formatPtBrNumber(deficit, true) +
          ' pts na soma para ' +
          formatPtBrNumber(targetSum, false) +
          ').',
        guaranteedAverage: guaranteedAverage,
        maxReachableAverage: guaranteedAverage,
        currentSum: currentSum,
        targetSum: targetSum,
        requiredGrade: null,
        emptyItems: [],
        filledCount: filledCount,
        totalItemsCount: totalItemsCount,
        blockSummaries: blockSummaries,
      };
    }

    // Já atingiu >= 21,0 mesmo com campos em branco
    if (currentSum + EPS >= targetSum) {
      const minAvgLabel = formatPtBrNumber(guaranteedAverage, false);
      return {
        mode: 'ja_aprovado',
        tone: 'aprovado',
        badgeText: 'Já passou',
        headline: 'Aprovação direta garantida (média mínima ' + minAvgLabel + ')',
        detail:
          'Mesmo zerando o que falta, sua soma atual já é ' +
          formatPtBrNumber(currentSum, false) +
          ' ≥ ' +
          formatPtBrNumber(targetSum, false) +
          ' pts.',
        guaranteedAverage: guaranteedAverage,
        maxReachableAverage: maxReachableAverage,
        currentSum: currentSum,
        targetSum: targetSum,
        requiredGrade: 0,
        emptyItems: emptyItems,
        filledCount: filledCount,
        totalItemsCount: totalItemsCount,
        blockSummaries: blockSummaries,
      };
    }

    // Mesmo tirando 10 em tudo que falta não alcança 21,0
    if (maxReachableSum + EPS < targetSum) {
      const maxAvgLabel = formatPtBrNumber(maxReachableAverage, false);
      const deficitMax = targetSum - maxReachableSum;
      return {
        mode: 'impossivel_direto',
        tone: 'alerta',
        badgeText: 'Máx. ' + maxAvgLabel,
        headline:
          'Não alcança ' +
          formatPtBrNumber(passingAvg, false) +
          ' direto (média máxima possível: ' +
          maxAvgLabel +
          ')',
        detail:
          'Mesmo tirando 10,0 no que falta, a soma chega a ' +
          formatPtBrNumber(maxReachableSum, false) +
          ' de ' +
          formatPtBrNumber(targetSum, false) +
          ' pts (faltam ' +
          formatPtBrNumber(deficitMax, true) +
          ' pts).',
        guaranteedAverage: guaranteedAverage,
        maxReachableAverage: maxReachableAverage,
        currentSum: currentSum,
        targetSum: targetSum,
        requiredGrade: missingSum / emptyWeightSum,
        emptyItems: emptyItems,
        filledCount: filledCount,
        totalItemsCount: totalItemsCount,
        blockSummaries: blockSummaries,
      };
    }

    // Caso principal: 0 < nota necessária <= 10
    const requiredBalanced = missingSum / emptyWeightSum;
    const reqLabel = formatPtBrNumber(requiredBalanced, true);

    if (emptyItems.length === 1) {
      const targetItem = emptyItems[0];
      const itemLabel = targetItem.nomeCurto || targetItem.nome;
      return {
        mode: 'precisa_unica',
        tone: 'foco',
        badgeText: reqLabel,
        headline: 'Você precisa tirar ' + reqLabel + ' em ' + itemLabel,
        detail:
          'Soma atual: ' +
          formatPtBrNumber(currentSum, false) +
          ' pts · faltam ' +
          formatPtBrNumber(missingSum, true) +
          ' pts para fechar ' +
          formatPtBrNumber(targetSum, false) +
          ' (média ' +
          formatPtBrNumber(passingAvg, false) +
          ').',
        guaranteedAverage: guaranteedAverage,
        maxReachableAverage: maxReachableAverage,
        currentSum: currentSum,
        targetSum: targetSum,
        requiredGrade: requiredBalanced,
        emptyItems: emptyItems,
        filledCount: filledCount,
        totalItemsCount: totalItemsCount,
        blockSummaries: blockSummaries,
      };
    }

    if (emptyItems.length === 2) {
      const labelA = emptyItems[0].nomeCurto || emptyItems[0].nome;
      const labelB = emptyItems[1].nomeCurto || emptyItems[1].nome;
      return {
        mode: 'precisa_dupla',
        tone: 'foco',
        badgeText: reqLabel,
        headline: 'Você precisa de ' + reqLabel + ' em cada: ' + labelA + ' e ' + labelB,
        detail:
          'Se já fez uma das duas, preencha-a abaixo para ver exatamente quanto falta na outra.',
        guaranteedAverage: guaranteedAverage,
        maxReachableAverage: maxReachableAverage,
        currentSum: currentSum,
        targetSum: targetSum,
        requiredGrade: requiredBalanced,
        emptyItems: emptyItems,
        filledCount: filledCount,
        totalItemsCount: totalItemsCount,
        blockSummaries: blockSummaries,
      };
    }

    const hasPendingFormativas = emptyItems.some(function (it) {
      return !it.isProva;
    });

    return {
      mode: 'precisa_multipla',
      tone: 'foco',
      badgeText: reqLabel,
      headline:
        'Média necessária de ' +
        reqLabel +
        ' nas ' +
        emptyItems.length +
        ' avaliações em branco',
      detail: hasPendingFormativas
        ? 'Preencha as demais notas formativas/longitudinais para isolar apenas a nota da prova.'
        : 'Soma atual: ' +
          formatPtBrNumber(currentSum, false) +
          ' de ' +
          formatPtBrNumber(targetSum, false) +
          ' pts necessários.',
      guaranteedAverage: guaranteedAverage,
      maxReachableAverage: maxReachableAverage,
      currentSum: currentSum,
      targetSum: targetSum,
      requiredGrade: requiredBalanced,
      emptyItems: emptyItems,
      filledCount: filledCount,
      totalItemsCount: totalItemsCount,
      blockSummaries: blockSummaries,
    };
  }

  // ----------------------------------------------------------------------------
  // PERSISTÊNCIA SEGURA EM LOCALSTORAGE (FALLBACK EM MEMÓRIA)
  // ----------------------------------------------------------------------------
  function createSafeStore(storageKey) {
    let memoryFallback = { activeTab: 'modulo', values: {} };
    let storageAvailable = true;

    function load() {
      try {
        if (!globalScope.localStorage) {
          storageAvailable = false;
          return memoryFallback;
        }
        const raw = globalScope.localStorage.getItem(storageKey);
        if (!raw) return memoryFallback;
        const parsed = JSON.parse(raw);
        if (!parsed || typeof parsed !== 'object') return memoryFallback;

        memoryFallback = {
          activeTab: typeof parsed.activeTab === 'string' ? parsed.activeTab : 'modulo',
          values:
            parsed.values && typeof parsed.values === 'object' ? parsed.values : {},
        };
        return memoryFallback;
      } catch (_) {
        storageAvailable = false;
        return memoryFallback;
      }
    }

    function save(nextState) {
      memoryFallback = nextState;
      try {
        if (globalScope.localStorage) {
          globalScope.localStorage.setItem(storageKey, JSON.stringify(nextState));
        }
      } catch (_) {
        storageAvailable = false;
      }
    }

    return {
      load: load,
      save: save,
      isPersistent: function () {
        return storageAvailable;
      },
    };
  }

  // ----------------------------------------------------------------------------
  // GA4 (APENAS NAVEGAÇÃO DE PÁGINA E ABA — ZERO ENVIO DE NOTAS)
  // ----------------------------------------------------------------------------
  function initCalculadoraGA() {
    globalScope.dataLayer = globalScope.dataLayer || [];
    if (typeof globalScope.gtag !== 'function') {
      globalScope.gtag = function () {
        globalScope.dataLayer.push(arguments);
      };
    }
    try {
      globalScope.gtag('js', new Date());
      globalScope.gtag('config', GA_MEASUREMENT_ID, {
        page_title: 'Medhelp — Calculadora de Notas',
        transport_type: 'beacon',
      });
    } catch (_) {
      // Silencioso caso bloqueado
    }
  }

  function trackNavigationOnly(eventName, disciplineId) {
    try {
      if (typeof globalScope.gtag === 'function') {
        globalScope.gtag('event', eventName, {
          disciplina_id: String(disciplineId || ''),
          content_type: 'calculadora_notas',
          transport_type: 'beacon',
        });
      }
    } catch (_) {
      // Silencioso
    }
  }

  // ----------------------------------------------------------------------------
  // CONSTRUÇÃO SEGURA DE ELEMENTOS DOM (ZERO innerHTML)
  // ----------------------------------------------------------------------------
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (typeof text === 'string') node.textContent = text;
    return node;
  }

  function resolveInitialTab(config, savedTab) {
    const list = (config && config.disciplinas) || [];
    const validIds = {};
    for (let i = 0; i < list.length; i++) {
      validIds[list[i].id] = true;
    }

    try {
      if (globalScope.location && globalScope.location.search) {
        const params = new URLSearchParams(globalScope.location.search);
        const fromUrl = (params.get('disciplina') || '').trim().toLowerCase();
        if (validIds[fromUrl]) return fromUrl;
      }
    } catch (_) {
      // Ignora erro de URLSearchParams
    }

    if (savedTab && validIds[savedTab]) return savedTab;
    return list.length > 0 ? list[0].id : 'modulo';
  }

  function syncUrlDiscipline(disciplineId) {
    try {
      if (
        globalScope.history &&
        typeof globalScope.history.replaceState === 'function' &&
        globalScope.location
      ) {
        const url = new URL(globalScope.location.href);
        url.searchParams.set('disciplina', disciplineId);
        globalScope.history.replaceState(null, '', url.pathname + url.search);
      }
    } catch (_) {
      // Ignora em file:// ou ambientes restritos
    }
  }

  // ----------------------------------------------------------------------------
  // CONTROLLER DE UI NO BROWSER
  // ----------------------------------------------------------------------------
  function mountCalculadoraApp(config) {
    const tabsRoot = document.getElementById('calc-tabs');
    const verdictRoot = document.getElementById('calc-veredito');
    const formRoot = document.getElementById('calc-blocos');
    const metaTitleEl = document.getElementById('calc-disciplina-titulo');
    const clearBtn = document.getElementById('btn-limpar-disciplina');
    const periodoBadge = document.getElementById('calc-periodo-badge');

    if (!tabsRoot || !verdictRoot || !formRoot || !config) return;

    if (periodoBadge && config.periodoLabel) {
      periodoBadge.textContent = config.periodoLabel;
    }

    const store = createSafeStore(config.storageKey || 'medhelp_calculadora_6p_v1');
    const state = store.load();
    state.activeTab = resolveInitialTab(config, state.activeTab);

    const tabStatusEls = {};
    const tabButtons = {};
    const blockBadgeEls = {};

    function getActiveDiscipline() {
      for (let i = 0; i < config.disciplinas.length; i++) {
        if (config.disciplinas[i].id === state.activeTab) {
          return config.disciplinas[i];
        }
      }
      return config.disciplinas[0];
    }

    function updateTabsIndicators() {
      for (let i = 0; i < config.disciplinas.length; i++) {
        const disc = config.disciplinas[i];
        const btn = tabButtons[disc.id];
        const pill = tabStatusEls[disc.id];
        const isSelected = disc.id === state.activeTab;

        if (btn) {
          btn.classList.toggle('is-active', isSelected);
          btn.setAttribute('aria-selected', isSelected ? 'true' : 'false');
          btn.tabIndex = isSelected ? 0 : -1;
        }

        if (pill) {
          const ev = evaluateDiscipline(disc, state.values, config);
          if (ev.filledCount === 0) {
            pill.textContent = '';
            pill.hidden = true;
          } else if (ev.mode === 'completo_aprovado' || ev.mode === 'completo_abaixo') {
            pill.textContent = formatPtBrNumber(ev.guaranteedAverage, false);
            pill.hidden = false;
          } else if (ev.mode === 'ja_aprovado') {
            pill.textContent = '7+';
            pill.hidden = false;
          } else {
            pill.textContent = ev.filledCount + '/' + ev.totalItemsCount;
            pill.hidden = false;
          }
        }
      }
    }

    function updateVerdictAndBlockHeaders() {
      const disc = getActiveDiscipline();
      const result = evaluateDiscipline(disc, state.values, config);

      verdictRoot.className = 'veredito-card tom-' + result.tone;
      verdictRoot.textContent = '';

      const badge = el('div', 'veredito-selo');
      badge.appendChild(el('span', 'veredito-selo-valor', result.badgeText));
      const legendText =
        result.badgeLegend ||
        (result.mode === 'precisa_unica' ||
        result.mode === 'precisa_dupla' ||
        result.mode === 'precisa_multipla'
          ? 'nota necessária'
          : '');
      if (legendText) {
        badge.appendChild(el('span', 'veredito-selo-legenda', legendText));
      }

      const copy = el('div', 'veredito-texto');
      copy.appendChild(el('h2', 'veredito-titulo', result.headline));
      if (result.detail) {
        copy.appendChild(el('p', 'veredito-detalhe', result.detail));
      }

      verdictRoot.appendChild(copy);
      verdictRoot.appendChild(badge);

      for (let i = 0; i < result.blockSummaries.length; i++) {
        const bs = result.blockSummaries[i];
        const slot = blockBadgeEls[bs.id];
        if (!slot) continue;

        if (bs.isEmpty) {
          slot.textContent = '';
          slot.hidden = true;
          slot.className = 'bloco-parcial is-vazio';
        } else if (bs.isComplete) {
          slot.textContent = bs.sigla + ': ' + formatPtBrNumber(bs.value, false);
          slot.hidden = false;
          slot.className = 'bloco-parcial is-fechado';
        } else {
          slot.textContent = 'Parcial: ' + formatPtBrNumber(bs.value, false);
          slot.hidden = false;
          slot.className = 'bloco-parcial is-parcial';
        }
      }

      if (clearBtn) {
        clearBtn.disabled = result.filledCount === 0 && result.mode !== 'invalido';
      }

      updateTabsIndicators();
    }

    function renderActiveDisciplineBlocks() {
      const disc = getActiveDiscipline();
      if (metaTitleEl) metaTitleEl.textContent = disc.tituloCompleto;

      formRoot.textContent = '';
      Object.keys(blockBadgeEls).forEach(function (k) {
        delete blockBadgeEls[k];
      });

      for (let b = 0; b < disc.blocos.length; b++) {
        const bloco = disc.blocos[b];
        const section = el('section', 'bloco-card');
        const headingId = 'bloco-head-' + disc.id + '-' + bloco.id;
        section.setAttribute('aria-labelledby', headingId);

        const head = el('div', 'bloco-header');
        const titleWrap = el('div', 'bloco-titulo-wrap');
        titleWrap.appendChild(el('span', 'bloco-sigla', bloco.sigla));
        const h3 = el('h3', 'bloco-nome', bloco.titulo);
        h3.id = headingId;
        titleWrap.appendChild(h3);
        head.appendChild(titleWrap);

        const partialBadge = el('span', 'bloco-parcial is-vazio', '');
        partialBadge.hidden = true;
        blockBadgeEls[bloco.id] = partialBadge;
        head.appendChild(partialBadge);
        section.appendChild(head);

        const list = el('div', 'campos-lista');

        for (let i = 0; i < bloco.itens.length; i++) {
          const item = bloco.itens[i];
          const inputId = 'campo-' + item.id;
          const errId = 'erro-' + item.id;

          const row = el('div', 'campo-linha' + (item.isProva ? ' is-prova' : ''));

          const labelCol = el('div', 'campo-info');
          const labelEl = el('label', 'campo-label', item.nome);
          labelEl.setAttribute('for', inputId);
          labelCol.appendChild(labelEl);

          const tagsWrap = el('div', 'campo-tags');
          tagsWrap.appendChild(
            el('span', 'campo-peso', formatWeightPercent(item.pesoBloco) + ' da ' + bloco.sigla)
          );
          if (item.isProva) {
            tagsWrap.appendChild(el('span', 'campo-tag-prova', 'Avaliação'));
          }
          labelCol.appendChild(tagsWrap);

          const errorMsg = el('span', 'campo-erro');
          errorMsg.id = errId;
          errorMsg.hidden = true;
          labelCol.appendChild(errorMsg);

          const controlCol = el('div', 'campo-controle');
          const input = document.createElement('input');
          input.type = 'text';
          input.inputMode = 'decimal';
          input.autocomplete = 'off';
          input.spellcheck = false;
          input.id = inputId;
          input.className = 'campo-input';
          input.placeholder = '—';
          input.maxLength = 6;
          input.setAttribute('aria-describedby', errId);
          input.value =
            typeof state.values[item.id] === 'string' ? state.values[item.id] : '';

          const syncFieldValidity = function (rawVal, clampOnBlur) {
            const parsed = parseGradeInput(rawVal, config.notaMinima, config.notaMaxima);
            if (parsed.status === 'out_of_range' && clampOnBlur) {
              const fixed = formatPtBrNumber(parsed.value, false);
              input.value = fixed;
              state.values[item.id] = fixed;
              input.classList.remove('is-invalido');
              input.removeAttribute('aria-invalid');
              errorMsg.hidden = true;
            } else if (parsed.status === 'invalid' || parsed.status === 'out_of_range') {
              input.classList.add('is-invalido');
              input.setAttribute('aria-invalid', 'true');
              errorMsg.textContent = parsed.reason;
              errorMsg.hidden = false;
            } else {
              input.classList.remove('is-invalido');
              input.removeAttribute('aria-invalid');
              errorMsg.hidden = true;
            }
          };

          syncFieldValidity(input.value, false);

          input.addEventListener('input', function () {
            const val = input.value;
            if (val.trim() === '') {
              delete state.values[item.id];
            } else {
              state.values[item.id] = val;
            }
            syncFieldValidity(val, false);
            store.save(state);
            updateVerdictAndBlockHeaders();
          });

          input.addEventListener('blur', function () {
            const val = input.value;
            if (val.trim() === '') {
              input.value = '';
              delete state.values[item.id];
              syncFieldValidity('', false);
            } else {
              syncFieldValidity(val, true);
              const afterCheck = parseGradeInput(
                input.value,
                config.notaMinima,
                config.notaMaxima
              );
              if (afterCheck.status === 'valid') {
                const formatted = formatPtBrNumber(afterCheck.value, false);
                input.value = formatted;
                state.values[item.id] = formatted;
              }
            }
            store.save(state);
            updateVerdictAndBlockHeaders();
          });

          controlCol.appendChild(input);
          row.appendChild(labelCol);
          row.appendChild(controlCol);
          list.appendChild(row);
        }

        section.appendChild(list);
        formRoot.appendChild(section);
      }

      updateVerdictAndBlockHeaders();
    }

    function selectTab(disciplineId, focusTab) {
      if (state.activeTab === disciplineId) return;
      state.activeTab = disciplineId;
      store.save(state);
      syncUrlDiscipline(disciplineId);
      renderActiveDisciplineBlocks();
      if (focusTab && tabButtons[disciplineId]) {
        tabButtons[disciplineId].focus();
      }
      trackNavigationOnly('calculadora_trocar_disciplina', disciplineId);
    }

    // Construção das abas segmentadas (acessíveis por setas Esquerda/Direita)
    tabsRoot.textContent = '';
    for (let i = 0; i < config.disciplinas.length; i++) {
      (function (index) {
        const disc = config.disciplinas[index];
        const btn = el('button', 'calc-tab');
        btn.type = 'button';
        btn.id = 'tab-' + disc.id;
        btn.setAttribute('role', 'tab');
        btn.setAttribute('aria-controls', 'calc-painel');

        btn.appendChild(el('span', 'calc-tab-nome', disc.nome));
        const pill = el('span', 'calc-tab-status');
        pill.hidden = true;
        btn.appendChild(pill);

        tabButtons[disc.id] = btn;
        tabStatusEls[disc.id] = pill;

        btn.addEventListener('click', function () {
          selectTab(disc.id, false);
        });

        btn.addEventListener('keydown', function (ev) {
          const total = config.disciplinas.length;
          if (ev.key === 'ArrowRight') {
            ev.preventDefault();
            const next = config.disciplinas[(index + 1) % total];
            selectTab(next.id, true);
          } else if (ev.key === 'ArrowLeft') {
            ev.preventDefault();
            const prev = config.disciplinas[(index - 1 + total) % total];
            selectTab(prev.id, true);
          }
        });

        tabsRoot.appendChild(btn);
      })(i);
    }

    if (clearBtn) {
      clearBtn.addEventListener('click', function () {
        const disc = getActiveDiscipline();
        for (let b = 0; b < disc.blocos.length; b++) {
          const itens = disc.blocos[b].itens;
          for (let j = 0; j < itens.length; j++) {
            delete state.values[itens[j].id];
          }
        }
        store.save(state);
        renderActiveDisciplineBlocks();
        trackNavigationOnly('calculadora_limpar_disciplina', disc.id);
      });
    }

    renderActiveDisciplineBlocks();
  }

  function boot() {
    if (typeof document === 'undefined') return;
    const root = document.getElementById('calc-blocos');
    if (!root) return;

    initCalculadoraGA();
    try {
      mountCalculadoraApp(globalScope.MEDHELP_CALCULADORA_CONFIG);
    } catch (err) {
      console.error('[Medhelp Calculadora]', err);
    }
  }

  if (typeof document !== 'undefined') {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', boot);
    } else {
      boot();
    }
  }

  const api = {
    parseGradeInput: parseGradeInput,
    formatPtBrNumber: formatPtBrNumber,
    formatWeightPercent: formatWeightPercent,
    evaluateDiscipline: evaluateDiscipline,
    createSafeStore: createSafeStore,
  };

  if (typeof globalScope !== 'undefined') {
    globalScope.MedhelpCalculadora = api;
  }
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
