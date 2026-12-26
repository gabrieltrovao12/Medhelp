// ==============================================================================
// MEDHELP — MOTOR DA AGENDA SEMANAL (index.html) E MENSAL (agenda.html)
// ==============================================================================

(function (globalScope) {
  'use strict';

  const GA_MEASUREMENT_ID = 'G-ZRZ8CP11KF';

  const MESES = [
    'Janeiro',
    'Fevereiro',
    'Março',
    'Abril',
    'Maio',
    'Junho',
    'Julho',
    'Agosto',
    'Setembro',
    'Outubro',
    'Novembro',
    'Dezembro',
  ];

  const MESES_CURTOS = [
    'jan',
    'fev',
    'mar',
    'abr',
    'mai',
    'jun',
    'jul',
    'ago',
    'set',
    'out',
    'nov',
    'dez',
  ];

  const DIAS_SEMANA_CURTOS = ['Dom', 'Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb'];
  const COLUNAS_GRADE = ['Seg', 'Ter', 'Qua', 'Qui', 'Sex'];

  const TIPOS_META = {
    tutoria: { label: 'Tutoria', ordem: 1 },
    prova: { label: 'Prova', ordem: 2 },
    habilidades: { label: 'Habilidades / OSCE', ordem: 3 },
    simulado: { label: 'Simulado', ordem: 4 },
    iesc: { label: 'IESC', ordem: 5 },
    feriado: { label: 'Feriado', ordem: 6 },
    geral: { label: 'Geral', ordem: 7 },
  };

  // ----------------------------------------------------------------------------
  // UTILITÁRIOS DE DATA (100% HORÁRIO LOCAL — SEM BUG DE FUSO UTC-3)
  // ----------------------------------------------------------------------------
  function pad2(n) {
    return n < 10 ? '0' + n : String(n);
  }

  function parseLocalDate(isoStr) {
    if (typeof isoStr !== 'string') return null;
    const match = isoStr.trim().match(/^(\d{4})-(\d{2})-(\d{2})$/);
    if (!match) return null;

    const year = Number(match[1]);
    const month = Number(match[2]);
    const day = Number(match[3]);
    if (month < 1 || month > 12 || day < 1 || day > 31) return null;

    const date = new Date(year, month - 1, day, 12, 0, 0, 0);
    if (
      date.getFullYear() !== year ||
      date.getMonth() !== month - 1 ||
      date.getDate() !== day
    ) {
      return null;
    }
    return date;
  }

  function formatDateKey(date) {
    return (
      date.getFullYear() +
      '-' +
      pad2(date.getMonth() + 1) +
      '-' +
      pad2(date.getDate())
    );
  }

  function formatMonthKey(year, monthIndex) {
    return year + '-' + pad2(monthIndex + 1);
  }

  function normalizeReferenceDate(ref) {
    const base = ref instanceof Date && !Number.isNaN(ref.getTime()) ? ref : new Date();
    return new Date(base.getFullYear(), base.getMonth(), base.getDate(), 12, 0, 0, 0);
  }

  function addDaysLocal(date, days) {
    return new Date(date.getFullYear(), date.getMonth(), date.getDate() + days, 12, 0, 0, 0);
  }

  function diffDaysLocal(fromDate, toDate) {
    const start = normalizeReferenceDate(fromDate);
    const end = normalizeReferenceDate(toDate);
    return Math.round((end.getTime() - start.getTime()) / 86400000);
  }

  function formatShortRange(startDate, endDate) {
    const startDay = pad2(startDate.getDate());
    const endDay = pad2(endDate.getDate());
    const startMonth = MESES_CURTOS[startDate.getMonth()];
    const endMonth = MESES_CURTOS[endDate.getMonth()];

    if (startDate.getMonth() === endDate.getMonth()) {
      return startDay + ' a ' + endDay + ' ' + endMonth;
    }
    return startDay + ' ' + startMonth + ' a ' + endDay + ' ' + endMonth;
  }

  function formatDayShort(date) {
    return DIAS_SEMANA_CURTOS[date.getDay()] + ', ' + pad2(date.getDate());
  }

  function formatDayCompact(date) {
    return (
      DIAS_SEMANA_CURTOS[date.getDay()] +
      ' ' +
      pad2(date.getDate()) +
      '/' +
      pad2(date.getMonth() + 1)
    );
  }

  function formatNote(nota) {
    if (typeof nota !== 'string') return '';
    const trimmed = nota.trim();
    if (!trimmed) return '';
    if (trimmed.startsWith('(') && trimmed.endsWith(')')) {
      return trimmed;
    }
    return '(' + trimmed + ')';
  }

  function normalizeTipo(tipo) {
    if (typeof tipo !== 'string') return 'geral';
    const key = tipo.trim().toLowerCase();
    return Object.prototype.hasOwnProperty.call(TIPOS_META, key) ? key : 'geral';
  }

  // ----------------------------------------------------------------------------
  // NORMALIZAÇÃO E LÓGICA DE SEMANA / CALENDÁRIO
  // ----------------------------------------------------------------------------
  function normalizeEvents(rawEvents) {
    if (!Array.isArray(rawEvents)) return [];
    const list = [];

    for (let i = 0; i < rawEvents.length; i++) {
      const item = rawEvents[i];
      if (!item || typeof item !== 'object') continue;
      const date = parseLocalDate(item.data);
      const titulo = typeof item.titulo === 'string' ? item.titulo.trim() : '';
      if (!date || !titulo) continue;

      const tipo = normalizeTipo(item.tipo);
      const contagem =
        typeof item.contagem === 'boolean' ? item.contagem : tipo === 'prova';

      list.push({
        data: formatDateKey(date),
        date: date,
        year: date.getFullYear(),
        monthIndex: date.getMonth(),
        day: date.getDate(),
        dow: date.getDay(),
        monthKey: formatMonthKey(date.getFullYear(), date.getMonth()),
        titulo: titulo,
        tipo: tipo,
        contagem: contagem,
        nota: formatNote(item.nota),
        _idx: i,
      });
    }

    list.sort(function (a, b) {
      if (a.data !== b.data) return a.data < b.data ? -1 : 1;
      return a._idx - b._idx;
    });

    return list;
  }

  function normalizeReminders(rawReminders) {
    if (!Array.isArray(rawReminders)) return [];
    const out = [];
    for (let i = 0; i < rawReminders.length; i++) {
      const text = typeof rawReminders[i] === 'string' ? rawReminders[i].trim() : '';
      if (text) out.push(text);
    }
    return out;
  }

  function getNextExamCountdown(normalizedEvents, referenceDate) {
    if (!Array.isArray(normalizedEvents) || normalizedEvents.length === 0) {
      return null;
    }

    const ref = normalizeReferenceDate(referenceDate);
    const todayKey = formatDateKey(ref);

    let nextExam = null;
    for (let i = 0; i < normalizedEvents.length; i++) {
      const ev = normalizedEvents[i];
      if (ev && ev.contagem && ev.data >= todayKey) {
        nextExam = ev;
        break;
      }
    }

    if (!nextExam) return null;

    const daysLeft = diffDaysLocal(ref, nextExam.date);
    let countdownLabel;
    let urgency;

    if (daysLeft === 0) {
      countdownLabel = 'É hoje';
      urgency = 'hoje';
    } else if (daysLeft === 1) {
      countdownLabel = 'Amanhã';
      urgency = 'amanha';
    } else {
      countdownLabel = 'em ' + daysLeft + ' dias';
      urgency = daysLeft <= 7 ? 'proxima' : 'futura';
    }

    return {
      event: nextExam,
      titulo: nextExam.titulo,
      tipo: nextExam.tipo,
      nota: nextExam.nota,
      data: nextExam.data,
      dateLabel: formatDayCompact(nextExam.date),
      daysLeft: daysLeft,
      countdownLabel: countdownLabel,
      urgency: urgency,
    };
  }

  // Semana Segunda a Sexta; no sábado/domingo já antecipa a semana seguinte
  function getWeekRange(referenceDate) {
    const ref = normalizeReferenceDate(referenceDate);
    const dow = ref.getDay();

    let monday;
    let isAnticipated = false;

    if (dow === 0) {
      monday = addDaysLocal(ref, 1);
      isAnticipated = true;
    } else if (dow === 6) {
      monday = addDaysLocal(ref, 2);
      isAnticipated = true;
    } else {
      monday = addDaysLocal(ref, -(dow - 1));
    }

    const friday = addDaysLocal(monday, 4);
    return {
      start: monday,
      end: friday,
      startKey: formatDateKey(monday),
      endKey: formatDateKey(friday),
      isAnticipated: isAnticipated,
      periodLabel: formatShortRange(monday, friday),
    };
  }

  function getWeeklySummary(normalizedEvents, referenceDate) {
    const range = getWeekRange(referenceDate);
    const inWeek = normalizedEvents.filter(function (ev) {
      return ev.data >= range.startKey && ev.data <= range.endKey;
    });

    if (inWeek.length > 0) {
      return {
        mode: range.isAnticipated ? 'proxima-semana' : 'semana',
        heading: range.isAnticipated ? 'Próxima semana' : 'Esta semana',
        periodLabel: range.periodLabel,
        events: inWeek,
      };
    }

    const upcoming = normalizedEvents.filter(function (ev) {
      return ev.data >= range.startKey;
    });

    if (upcoming.length > 0) {
      const slice = upcoming.slice(0, 4);
      const firstDate = slice[0].date;
      const lastDate = slice[slice.length - 1].date;
      const fallbackPeriod =
        slice.length === 1
          ? formatDayCompact(firstDate)
          : formatShortRange(firstDate, lastDate);

      return {
        mode: 'proximos',
        heading: 'Próximos marcos',
        periodLabel: fallbackPeriod,
        events: slice,
      };
    }

    return {
      mode: 'vazio',
      heading: range.isAnticipated ? 'Próxima semana' : 'Esta semana',
      periodLabel: range.periodLabel,
      events: [],
    };
  }

  // Grade mensal Segunda a Sexta (5 colunas: 0=Seg .. 4=Sex)
  function buildMonthMatrix(year, monthIndex, eventsForMonth) {
    const byDate = {};
    const list = Array.isArray(eventsForMonth) ? eventsForMonth : [];

    for (let i = 0; i < list.length; i++) {
      const ev = list[i];
      if (!byDate[ev.data]) byDate[ev.data] = [];
      byDate[ev.data].push(ev);
    }

    const daysInMonth = new Date(year, monthIndex + 1, 0).getDate();
    const rows = [];
    const daysWithEvents = [];
    const weekendEvents = [];
    let currentRow = null;

    for (let day = 1; day <= daysInMonth; day++) {
      const date = new Date(year, monthIndex, day, 12, 0, 0, 0);
      const dow = date.getDay();
      const key = formatDateKey(date);
      const dayEvents = byDate[key] || [];

      if (dayEvents.length > 0) {
        daysWithEvents.push({
          day: day,
          date: date,
          dateKey: key,
          dow: dow,
          events: dayEvents,
        });
      }

      if (dow === 0 || dow === 6) {
        if (dayEvents.length > 0) {
          for (let j = 0; j < dayEvents.length; j++) {
            weekendEvents.push(dayEvents[j]);
          }
        }
        continue;
      }

      const col = dow - 1;
      if (!currentRow || col === 0) {
        currentRow = [null, null, null, null, null];
        rows.push(currentRow);
      }

      currentRow[col] = {
        day: day,
        date: date,
        dateKey: key,
        dow: dow,
        events: dayEvents,
      };
    }

    return {
      year: year,
      monthIndex: monthIndex,
      monthKey: formatMonthKey(year, monthIndex),
      label: MESES[monthIndex] + ' ' + year,
      rows: rows,
      daysWithEvents: daysWithEvents,
      weekendEvents: weekendEvents,
      sundayEvents: weekendEvents,
    };
  }

  function groupEventsByMonth(normalizedEvents) {
    const map = {};
    const keys = [];

    for (let i = 0; i < normalizedEvents.length; i++) {
      const ev = normalizedEvents[i];
      if (!map[ev.monthKey]) {
        map[ev.monthKey] = {
          year: ev.year,
          monthIndex: ev.monthIndex,
          monthKey: ev.monthKey,
          events: [],
        };
        keys.push(ev.monthKey);
      }
      map[ev.monthKey].events.push(ev);
    }

    keys.sort();
    return keys.map(function (k) {
      const bucket = map[k];
      return buildMonthMatrix(bucket.year, bucket.monthIndex, bucket.events);
    });
  }

  // Retorna apenas o mês atual (sempre presente no topo) + meses seguintes
  function getActiveMonths(normalizedEvents, referenceDate) {
    const ref = normalizeReferenceDate(referenceDate);
    const refYear = ref.getFullYear();
    const refMonth = ref.getMonth();
    const currentKey = formatMonthKey(refYear, refMonth);

    const allMonths = groupEventsByMonth(normalizedEvents);
    const upcoming = allMonths.filter(function (m) {
      return m.monthKey >= currentKey;
    });

    const hasCurrent = upcoming.some(function (m) {
      return m.monthKey === currentKey;
    });

    // Se houver eventos futuros mas o mês corrente estiver vazio, ainda exibe o mês atual em foco no topo
    if (!hasCurrent && upcoming.length > 0) {
      upcoming.unshift(buildMonthMatrix(refYear, refMonth, []));
    }

    return {
      currentKey: currentKey,
      months: upcoming,
    };
  }

  // ----------------------------------------------------------------------------
  // GA4 (APENAS NA agenda.html E NO CLIQUE DE ENTRADA DO index.html)
  // ----------------------------------------------------------------------------
  function initAgendaPageGA() {
    globalScope.dataLayer = globalScope.dataLayer || [];
    if (typeof globalScope.gtag !== 'function') {
      globalScope.gtag = function () {
        globalScope.dataLayer.push(arguments);
      };
    }
    try {
      globalScope.gtag('js', new Date());
      globalScope.gtag('config', GA_MEASUREMENT_ID, {
        page_title: 'Medhelp — Agenda',
        transport_type: 'beacon',
      });
    } catch (_) {
      // Silencioso caso bloqueado
    }
  }

  function trackGA(eventName, payload) {
    try {
      if (typeof globalScope.gtag === 'function') {
        globalScope.gtag(
          'event',
          eventName,
          Object.assign({ transport_type: 'beacon' }, payload || {})
        );
      }
    } catch (_) {
      // Silencioso caso bloqueado
    }
  }

  // ----------------------------------------------------------------------------
  // CONSTRUÇÃO SEGURA DE ELEMENTOS DOM
  // ----------------------------------------------------------------------------
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (typeof text === 'string') node.textContent = text;
    return node;
  }

  function createClockSvg() {
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('class', 'icon contagem-icone');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('aria-hidden', 'true');

    const circle = document.createElementNS(ns, 'circle');
    circle.setAttribute('cx', '12');
    circle.setAttribute('cy', '12');
    circle.setAttribute('r', '9');
    svg.appendChild(circle);

    const path = document.createElementNS(ns, 'path');
    path.setAttribute('d', 'M12 7v5l3 2');
    svg.appendChild(path);

    return svg;
  }

  function renderCountdownBanner(container, countdown) {
    if (!container) return;
    container.textContent = '';

    if (!countdown) {
      container.hidden = true;
      return;
    }

    container.hidden = false;
    const card = el(
      'div',
      'contagem-card is-' + countdown.urgency + ' is-tipo-' + countdown.tipo
    );

    const mainRow = el('div', 'contagem-principal');
    mainRow.appendChild(createClockSvg());

    const textCol = el('div', 'contagem-corpo');
    textCol.appendChild(el('span', 'contagem-titulo', countdown.titulo));

    const metaRow = el('span', 'contagem-meta');
    metaRow.appendChild(el('span', 'contagem-data', countdown.dateLabel));
    if (countdown.nota) {
      metaRow.appendChild(document.createTextNode(' '));
      metaRow.appendChild(el('span', 'contagem-nota', countdown.nota));
    }
    textCol.appendChild(metaRow);
    mainRow.appendChild(textCol);

    card.appendChild(mainRow);
    card.appendChild(el('span', 'contagem-pill', countdown.countdownLabel));
    container.appendChild(card);
  }

  function buildEventChip(ev) {
    const chip = el('div', 'ev-chip ev-' + ev.tipo);
    chip.appendChild(el('span', 'ev-titulo', ev.titulo));
    if (ev.nota) {
      chip.appendChild(el('span', 'ev-nota', ev.nota));
    }
    return chip;
  }

  function resolveWeeklyFocus(events, todayKey) {
    let dateKey = null;
    let kind = null;
    for (let i = 0; i < events.length; i++) {
      if (events[i].data === todayKey) {
        return { dateKey: todayKey, kind: 'hoje' };
      }
      if (!dateKey && events[i].data > todayKey) {
        dateKey = events[i].data;
        kind = 'proximo';
      }
    }
    return { dateKey: dateKey, kind: kind };
  }

  function buildWeeklyEventItem(ev, summaryMode, todayKey, focus, isFirstFocusItem) {
    let itemClass = 'semana-item';
    if (ev.data < todayKey) {
      itemClass += ' is-passado';
    } else if (focus.dateKey && ev.data === focus.dateKey) {
      itemClass += ' is-destaque is-' + focus.kind;
    }

    const li = el('li', itemClass);
    const dataLabel =
      summaryMode === 'proximos' ? formatDayCompact(ev.date) : formatDayShort(ev.date);

    li.appendChild(el('span', 'semana-data', dataLabel));
    li.appendChild(el('span', 'semana-dot ev-dot-' + ev.tipo));

    const textoWrap = el('span', 'semana-texto');
    textoWrap.appendChild(el('span', 'semana-titulo', ev.titulo));
    if (ev.nota) {
      textoWrap.appendChild(document.createTextNode(' '));
      textoWrap.appendChild(el('span', 'semana-nota', ev.nota));
    }
    li.appendChild(textoWrap);

    if (isFirstFocusItem) {
      li.appendChild(
        el('span', 'semana-foco-badge', focus.kind === 'hoje' ? 'Hoje' : 'Próximo')
      );
    }

    const tipoMeta = TIPOS_META[ev.tipo] || TIPOS_META.geral;
    li.appendChild(el('span', 'semana-tag ev-tag-' + ev.tipo, tipoMeta.label));
    return li;
  }

  // ----------------------------------------------------------------------------
  // RENDERIZAÇÃO 1: FAIXA SEMANAL NO index.html (COM LEMBRETES OPCIONAIS)
  // ----------------------------------------------------------------------------
  function renderWeeklyStrip(root, data, referenceDate) {
    const headingEl = root.querySelector('#agenda-semana-titulo');
    const periodEl = root.querySelector('#agenda-semana-periodo');
    const countdownEl = root.querySelector('#agenda-semana-contagem');
    const eventsEl = root.querySelector('#agenda-semana-eventos');
    const remindersWrap = root.querySelector('#agenda-semana-lembretes');
    const ctaEl = root.querySelector('.agenda-cta');

    if (ctaEl) {
      ctaEl.addEventListener('click', function () {
        trackGA('click_agenda_completa', {
          item_name: 'Ver agenda completa',
          content_type: 'agenda',
        });
      });
    }

    const events = normalizeEvents(data && data.eventos);
    const reminders = normalizeReminders(data && data.lembretes);
    const countdown = getNextExamCountdown(events, referenceDate);
    const summary = getWeeklySummary(events, referenceDate);
    const todayKey = formatDateKey(normalizeReferenceDate(referenceDate));

    renderCountdownBanner(countdownEl, countdown);

    if (headingEl) headingEl.textContent = summary.heading;
    if (periodEl) {
      periodEl.textContent = summary.periodLabel;
      periodEl.hidden = !summary.periodLabel;
    }

    if (eventsEl) {
      eventsEl.textContent = '';

      if (summary.events.length === 0) {
        eventsEl.appendChild(
          el('p', 'agenda-semana-vazio', 'Sem marcos programados para esta semana.')
        );
      } else {
        const focus = resolveWeeklyFocus(summary.events, todayKey);
        let focusBadgeRendered = false;
        const list = el('ul', 'semana-lista');

        for (let i = 0; i < summary.events.length; i++) {
          const ev = summary.events[i];
          const isFocus = Boolean(focus.dateKey && ev.data === focus.dateKey);
          const showFocusBadge = isFocus && !focusBadgeRendered;
          if (showFocusBadge) focusBadgeRendered = true;

          list.appendChild(
            buildWeeklyEventItem(ev, summary.mode, todayKey, focus, showFocusBadge)
          );
        }
        eventsEl.appendChild(list);
      }
    }

    // Lembretes só aparecem quando preenchidos em casos pontuais
    if (remindersWrap) {
      remindersWrap.textContent = '';
      if (reminders.length === 0) {
        remindersWrap.hidden = true;
      } else {
        remindersWrap.hidden = false;
        remindersWrap.appendChild(el('span', 'lembretes-label', 'Aviso'));
        const ul = el('ul', 'lembretes-lista');
        for (let i = 0; i < reminders.length; i++) {
          ul.appendChild(el('li', 'lembrete-item', reminders[i]));
        }
        remindersWrap.appendChild(ul);
      }
    }
  }

  // ----------------------------------------------------------------------------
  // RENDERIZAÇÃO 2: PÁGINA COMPLETA agenda.html (FUNÇÕES MODULARES < 50 LINHAS)
  // ----------------------------------------------------------------------------
  function renderMonthHeader(month, isCurrentMonth, headingId) {
    const head = el('div', 'mes-header');
    const headLeft = el('div', 'mes-header-esq');
    const h2 = el('h2', 'mes-titulo', month.label);
    h2.id = headingId;
    headLeft.appendChild(h2);

    if (isCurrentMonth) {
      headLeft.appendChild(el('span', 'mes-badge-atual', 'Mês atual'));
    }
    head.appendChild(headLeft);

    const total = month.daysWithEvents.reduce(function (acc, d) {
      return acc + d.events.length;
    }, 0);
    const countLabel =
      total === 0 ? 'Sem marcos' : total === 1 ? '1 marco' : total + ' marcos';
    head.appendChild(el('span', 'mes-contagem', countLabel));
    return head;
  }

  function renderMonthWeekendFooter(weekendEvents) {
    const box = el('div', 'mes-domingos');
    box.appendChild(el('span', 'mes-domingos-label', 'Fim de semana'));
    const list = el('div', 'mes-domingos-itens');

    for (let s = 0; s < weekendEvents.length; s++) {
      const ev = weekendEvents[s];
      const item = el('span', 'ev-chip ev-' + ev.tipo);
      item.appendChild(
        el(
          'span',
          'ev-titulo',
          DIAS_SEMANA_CURTOS[ev.dow] +
            ' ' +
            pad2(ev.day) +
            '/' +
            pad2(ev.monthIndex + 1) +
            ' — ' +
            ev.titulo
        )
      );
      if (ev.nota) {
        item.appendChild(el('span', 'ev-nota', ev.nota));
      }
      list.appendChild(item);
    }

    box.appendChild(list);
    return box;
  }

  function renderMonthDesktopGrid(month) {
    const gridWrap = el('div', 'mes-grade-wrap');
    const weekdaysRow = el('div', 'grade-cabecalho');
    weekdaysRow.setAttribute('aria-hidden', 'true');

    for (let c = 0; c < COLUNAS_GRADE.length; c++) {
      weekdaysRow.appendChild(el('div', 'grade-dia-semana', COLUNAS_GRADE[c]));
    }
    gridWrap.appendChild(weekdaysRow);

    const body = el('div', 'grade-corpo');
    for (let r = 0; r < month.rows.length; r++) {
      const row = month.rows[r];
      const rowEl = el('div', 'grade-linha');

      for (let c = 0; c < 5; c++) {
        const cellData = row[c];

        if (!cellData) {
          rowEl.appendChild(el('div', 'grade-celula is-vazia'));
          continue;
        }

        const cellClass =
          'grade-celula' + (cellData.events.length > 0 ? ' tem-evento' : '');
        const cell = el('div', cellClass);
        cell.appendChild(el('span', 'celula-numero', String(cellData.day)));

        if (cellData.events.length > 0) {
          const stack = el('div', 'celula-eventos');
          for (let e = 0; e < cellData.events.length; e++) {
            stack.appendChild(buildEventChip(cellData.events[e]));
          }
          cell.appendChild(stack);
        }

        rowEl.appendChild(cell);
      }
      body.appendChild(rowEl);
    }

    gridWrap.appendChild(body);
    if (month.weekendEvents.length > 0) {
      gridWrap.appendChild(renderMonthWeekendFooter(month.weekendEvents));
    }
    return gridWrap;
  }

  function renderMonthMobileList(month) {
    const mobileList = el('div', 'mes-lista-mobile');
    if (month.daysWithEvents.length === 0) {
      mobileList.appendChild(
        el('p', 'mes-vazio-mobile', 'Sem marcos registrados neste mês.')
      );
      return mobileList;
    }

    for (let i = 0; i < month.daysWithEvents.length; i++) {
      const dayEntry = month.daysWithEvents[i];
      const row = el('div', 'mobile-dia');
      row.appendChild(el('div', 'mobile-dia-data', formatDayShort(dayEntry.date)));

      const eventsCol = el('div', 'mobile-dia-eventos');
      for (let j = 0; j < dayEntry.events.length; j++) {
        eventsCol.appendChild(buildEventChip(dayEntry.events[j]));
      }
      row.appendChild(eventsCol);
      mobileList.appendChild(row);
    }
    return mobileList;
  }

  function renderMonthSection(month, isCurrentMonth) {
    const section = el(
      'section',
      'mes-bloco' + (isCurrentMonth ? ' is-mes-atual' : ' is-mes-seguinte')
    );
    const headingId = 'mes-' + month.monthKey;
    section.setAttribute('aria-labelledby', headingId);

    section.appendChild(renderMonthHeader(month, isCurrentMonth, headingId));
    section.appendChild(renderMonthDesktopGrid(month));
    section.appendChild(renderMonthMobileList(month));
    return section;
  }

  function renderLegend(container, visibleEvents) {
    if (!container) return;
    container.textContent = '';

    const used = {};
    for (let i = 0; i < visibleEvents.length; i++) {
      used[visibleEvents[i].tipo] = true;
    }

    const tipos = Object.keys(used).sort(function (a, b) {
      const oa = (TIPOS_META[a] && TIPOS_META[a].ordem) || 99;
      const ob = (TIPOS_META[b] && TIPOS_META[b].ordem) || 99;
      return oa - ob;
    });

    if (tipos.length === 0) {
      container.hidden = true;
      return;
    }

    container.hidden = false;
    for (let i = 0; i < tipos.length; i++) {
      const tipo = tipos[i];
      const item = el('span', 'legenda-item');
      item.appendChild(el('span', 'legenda-dot ev-dot-' + tipo));
      item.appendChild(document.createTextNode(TIPOS_META[tipo].label));
      container.appendChild(item);
    }
  }

  function renderAgendaPage(data, referenceDate) {
    const titleEl = document.getElementById('agenda-titulo');
    const subEl = document.getElementById('agenda-subtitulo');
    const countdownEl = document.getElementById('agenda-contagem');
    const legendEl = document.getElementById('agenda-legenda');
    const monthsContainer = document.getElementById('agenda-meses');

    if (titleEl && data && data.titulo) {
      titleEl.textContent = data.titulo;
      document.title = data.titulo + ' — Medhelp';
    }

    if (subEl) {
      if (data && data.subtitulo) {
        subEl.textContent = data.subtitulo;
        subEl.hidden = false;
      } else {
        subEl.hidden = true;
      }
    }

    const events = normalizeEvents(data && data.eventos);
    const countdown = getNextExamCountdown(events, referenceDate);
    renderCountdownBanner(countdownEl, countdown);
    const active = getActiveMonths(events, referenceDate);

    const visibleEvents = events.filter(function (ev) {
      return ev.monthKey >= active.currentKey;
    });
    renderLegend(legendEl, visibleEvents);

    if (!monthsContainer) return;
    monthsContainer.textContent = '';

    if (active.months.length === 0) {
      monthsContainer.appendChild(
        el('div', 'agenda-vazia', 'Nenhum marco registrado a partir deste mês.')
      );
      return;
    }

    let insertedUpcomingDivider = false;
    for (let i = 0; i < active.months.length; i++) {
      const month = active.months[i];
      const isCurrent = month.monthKey === active.currentKey;

      if (!isCurrent && !insertedUpcomingDivider && i > 0) {
        const divider = el('div', 'proximos-meses-divisor');
        divider.appendChild(el('span', 'proximos-meses-label', 'Próximos meses'));
        divider.appendChild(el('span', 'proximos-meses-linha'));
        monthsContainer.appendChild(divider);
        insertedUpcomingDivider = true;
      }

      monthsContainer.appendChild(renderMonthSection(month, isCurrent));
    }
  }

  // ----------------------------------------------------------------------------
  // INICIALIZAÇÃO AUTOMÁTICA NO BROWSER
  // ----------------------------------------------------------------------------
  function boot() {
    if (typeof document === 'undefined') return;

    const data = globalScope.MEDHELP_AGENDA_DATA || {
      titulo: 'Agenda',
      lembretes: [],
      eventos: [],
    };
    const now = new Date();

    const weeklyRoot = document.getElementById('agenda-semana');
    if (weeklyRoot) {
      try {
        renderWeeklyStrip(weeklyRoot, data, now);
      } catch (err) {
        console.error('[Medhelp Agenda - Semana]', err);
      }
    }

    const agendaRoot = document.getElementById('agenda-meses');
    if (agendaRoot) {
      initAgendaPageGA();
      try {
        renderAgendaPage(data, now);
      } catch (err) {
        console.error('[Medhelp Agenda - Mensal]', err);
      }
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
    parseLocalDate: parseLocalDate,
    diffDaysLocal: diffDaysLocal,
    formatDateKey: formatDateKey,
    formatMonthKey: formatMonthKey,
    formatShortRange: formatShortRange,
    formatNote: formatNote,
    normalizeTipo: normalizeTipo,
    normalizeEvents: normalizeEvents,
    normalizeReminders: normalizeReminders,
    getNextExamCountdown: getNextExamCountdown,
    getWeekRange: getWeekRange,
    getWeeklySummary: getWeeklySummary,
    buildMonthMatrix: buildMonthMatrix,
    groupEventsByMonth: groupEventsByMonth,
    getActiveMonths: getActiveMonths,
  };

  if (typeof globalScope !== 'undefined') {
    globalScope.MedhelpAgenda = api;
  }
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
