// ==============================================================================
// MEDHELP MATERIAIS — CATÁLOGO HÍBRIDO INTELIGENTE (EXPLORER + MONOCROMÁTICO)
// ==============================================================================

(function () {
  'use strict';

  const Core = window.MedhelpStudyCore;
  const CACHE_STORAGE_KEY = 'medhelp_materiais_cache_v1';
  const DATA_JSON_URL = 'materiais-data.json';
  const NEW_FILE_WINDOW_MS = 7 * 24 * 60 * 60 * 1000;
  const SEARCH_MIN_FILES = 5;
  const MOBILE_MAX_WIDTH_QUERY = '(max-width: 820px)';
  const ARCHIVED_FOLDER_RE = /\b(antig[oa]s?|arquivad[oa]s?|anteriores|legad[oa]s?)\b/i;
  const CHAINED_EXT_CLEAN_RE = /(?:\.(?:pdf|pptx|ppt|docx|doc|xlsx|xls|csv|png|jpe?g|webp|gif|svg|apkg|zip|txt|md))+$/i;

  const ICON_PATHS = {
    FOLDER: ['M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z'],
    LAYERS: ['m12 2 10 5-10 5L2 7l10-5Z', 'm2 12 10 5 10-5', 'm2 17 10 5 10-5'],
    OPEN_EXT: ['M15 3h6v6', 'M10 14 21 3', 'M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6'],
    DOWNLOAD: ['M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4', 'M7 10l5 5 5-5', 'M12 15V3'],
    CHEVRON: ['m9 18 6-6-6-6'],
    ARROW_RIGHT: ['M5 12h14', 'm13 5 7 7-7 7']
  };

  // Mapa canônico de fallback (garante navegação funcional mesmo offline ou em file://)
  const FALLBACK_CATALOGO = {
    versao: 1,
    sincronizado: false,
    geradoEm: null,
    hash: 'bootstrap',
    totalArquivos: 0,
    blocos: [
      {
        id: 'tutoria',
        nome: 'Módulo de Dor - Tutoria',
        nomeCurto: 'Tutoria',
        driveId: '1GWZTVYpt8oQ4BLntAtYOxsG9Dg2zYomY',
        driveUrl: 'https://drive.google.com/drive/folders/1GWZTVYpt8oQ4BLntAtYOxsG9Dg2zYomY',
        arquivosRaiz: [],
        pastas: [
          { id: 'problema-01', nome: 'Problema 01', driveId: '1c_cHqCV4Q0wF8k5aufQU47ncHMsUwp9k', driveUrl: 'https://drive.google.com/drive/folders/1c_cHqCV4Q0wF8k5aufQU47ncHMsUwp9k', totalArquivos: 0, arquivos: [], subpastas: [] },
          { id: 'problema-02', nome: 'Problema 02', driveId: '1mg8umfNdWWpZTwkYMP9ETA18vgHTlXm2', driveUrl: 'https://drive.google.com/drive/folders/1mg8umfNdWWpZTwkYMP9ETA18vgHTlXm2', totalArquivos: 0, arquivos: [], subpastas: [] },
          { id: 'problema-03', nome: 'Problema 03', driveId: '1JNGHigprmKrR9hHuS50o7XK7ZobQI1BU', driveUrl: 'https://drive.google.com/drive/folders/1JNGHigprmKrR9hHuS50o7XK7ZobQI1BU', totalArquivos: 0, arquivos: [], subpastas: [] }
        ]
      },
      {
        id: 'outros',
        nome: 'Outros',
        nomeCurto: 'Outros',
        driveId: null,
        driveUrl: null,
        arquivosRaiz: [],
        pastas: [
          { id: 'lacuna-zero', nome: 'Lacuna Zero', driveId: '12ZfSkcVjI3fmtViUeesWdIJtRfbEYFFP', driveUrl: 'https://drive.google.com/drive/folders/12ZfSkcVjI3fmtViUeesWdIJtRfbEYFFP', totalArquivos: 0, arquivos: [], subpastas: [] },
          { id: 'conferencias', nome: 'Conferências', driveId: '12d8cwaMFHzbPBJrMBJK4Mo1xfuLnOE0j', driveUrl: 'https://drive.google.com/drive/folders/12d8cwaMFHzbPBJrMBJK4Mo1xfuLnOE0j', totalArquivos: 0, arquivos: [], subpastas: [] }
        ]
      },
      {
        id: 'habilidades',
        nome: 'Habilidades Médicas',
        nomeCurto: 'Habilidades',
        driveId: '1ODVau9hF6KDBduocEMdebzpuFm0Y7ah5',
        driveUrl: 'https://drive.google.com/drive/folders/1ODVau9hF6KDBduocEMdebzpuFm0Y7ah5',
        arquivosRaiz: [],
        pastas: [
          { id: 'habilidades-cirurgicas', nome: 'Habilidades Cirúrgicas', driveId: '1C_rivnsGu00GaRl6dC_u3ehKF-oT8lQD', driveUrl: 'https://drive.google.com/drive/folders/1C_rivnsGu00GaRl6dC_u3ehKF-oT8lQD', totalArquivos: 0, arquivos: [], subpastas: [] },
          { id: 'habilidades-clinicas', nome: 'Habilidades Clínicas', driveId: '1dRhQ5Db9x6SSXqRI_ebzk2oVQOaPfXeb', driveUrl: 'https://drive.google.com/drive/folders/1dRhQ5Db9x6SSXqRI_ebzk2oVQOaPfXeb', totalArquivos: 0, arquivos: [], subpastas: [] },
          { id: 'osce', nome: 'OSCE', driveId: '1hSHeViOuDporaY1QleBkXSJ92mc5bjbI', driveUrl: 'https://drive.google.com/drive/folders/1hSHeViOuDporaY1QleBkXSJ92mc5bjbI', totalArquivos: 0, arquivos: [], subpastas: [] }
        ]
      },
      {
        id: 'tfc',
        nome: 'TFC',
        nomeCurto: 'TFC',
        driveId: '13STTVplklklH6uatjbZ1P4QhR4ZUcnC5',
        driveUrl: 'https://drive.google.com/drive/folders/13STTVplklklH6uatjbZ1P4QhR4ZUcnC5',
        arquivosRaiz: [],
        pastas: [
          { id: 'tfc-clinico', nome: 'TFC Clínico', driveId: '1jjRSQTT_9ckfCei8aHxarXfgOyx4RK4T', driveUrl: 'https://drive.google.com/drive/folders/1jjRSQTT_9ckfCei8aHxarXfgOyx4RK4T', totalArquivos: 0, arquivos: [], subpastas: [] },
          { id: 'tfc-cirurgico', nome: 'TFC Cirúrgico', driveId: '1VLKk0h7w3zhwjhT4Qn4AzxfjKrPH4JLy', driveUrl: 'https://drive.google.com/drive/folders/1VLKk0h7w3zhwjhT4Qn4AzxfjKrPH4JLy', totalArquivos: 0, arquivos: [], subpastas: [] }
        ]
      }
    ]
  };

  const state = {
    catalogo: null,
    activeBlocoId: null,
    activeNodeId: 'TODOS',
    lockedBloco: false,
    searchQuery: '',
    isMobileViewport: false
  };

  const els = {};

  // ----------------------------------------------------------------------------
  // UTILITÁRIOS PUROS DE TEXTO, ÍCONES E HIERARQUIA DE NÓS
  // ----------------------------------------------------------------------------
  function createSvgIcon(paths, extraClass) {
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('class', 'icon' + (extraClass ? ' ' + extraClass : ''));

    for (let i = 0; i < paths.length; i++) {
      const p = document.createElementNS(ns, 'path');
      p.setAttribute('d', paths[i]);
      svg.appendChild(p);
    }
    return svg;
  }

  function cleanDisplayTitle(rawTitle) {
    const txt = String(rawTitle || 'Arquivo').trim();
    const nfc = typeof txt.normalize === 'function' ? txt.normalize('NFC') : txt;
    return nfc.replace(CHAINED_EXT_CLEAN_RE, '').trim() || nfc;
  }

  function isArchivedFolder(node) {
    return ARCHIVED_FOLDER_RE.test(String((node && node.nome) || ''));
  }

  function orderSubfolders(subpastas) {
    const list = Array.isArray(subpastas) ? subpastas.slice() : [];
    const regular = [];
    const archived = [];
    for (let i = 0; i < list.length; i++) {
      if (isArchivedFolder(list[i])) {
        archived.push(list[i]);
      } else {
        regular.push(list[i]);
      }
    }
    return regular.concat(archived);
  }

  function isRecentFile(isoStr) {
    if (!isoStr) return false;
    const ts = new Date(isoStr).getTime();
    if (Number.isNaN(ts)) return false;
    const diff = Date.now() - ts;
    return diff >= -60000 && diff <= NEW_FILE_WINDOW_MS;
  }

  function normalizeSearchText(str) {
    return String(str || '')
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase()
      .trim();
  }

  function isValidCatalog(data) {
    return Boolean(data && Array.isArray(data.blocos) && data.blocos.length > 0);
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

  function getNodeId(node) {
    return String((node && (node.id || node.driveId || node.nome)) || '');
  }

  function searchSubtreePath(node, targetId, trail) {
    const currentId = getNodeId(node);
    const nextTrail = trail.concat([node]);
    if (currentId === targetId) {
      return nextTrail;
    }
    const subs = Array.isArray(node.subpastas) ? node.subpastas : [];
    for (let i = 0; i < subs.length; i++) {
      const hit = searchSubtreePath(subs[i], targetId, nextTrail);
      if (hit) return hit;
    }
    return null;
  }

  function findNodePath(bloco, targetId) {
    if (!bloco || !targetId || targetId === 'TODOS') return null;
    const pastas = Array.isArray(bloco.pastas) ? bloco.pastas : [];
    for (let i = 0; i < pastas.length; i++) {
      const trail = searchSubtreePath(pastas[i], targetId, []);
      if (trail) {
        return {
          node: trail[trail.length - 1],
          trail: trail,
          topPasta: trail[0]
        };
      }
    }
    return null;
  }

  function findBlockContainingNode(blocos, targetId) {
    for (let b = 0; b < blocos.length; b++) {
      const hit = findNodePath(blocos[b], targetId);
      if (hit) return { bloco: blocos[b], path: hit };
    }
    return null;
  }

  // ----------------------------------------------------------------------------
  // RESOLUÇÃO E SINCRONIZAÇÃO DE ROTA (?bloco=...&pasta=...&sub=...)
  // ----------------------------------------------------------------------------
  function resolveInitialSelection(blocos) {
    const params = new URLSearchParams(window.location.search);
    const reqBloco = params.get('bloco');
    const reqPasta = params.get('pasta');
    const reqSub = params.get('sub');

    let foundBloco = null;
    let foundNodeId = 'TODOS';

    if (reqSub) {
      const subHit = findBlockContainingNode(blocos, reqSub);
      if (subHit) {
        foundBloco = subHit.bloco;
        foundNodeId = getNodeId(subHit.path.node);
      }
    }

    if (!foundBloco && reqPasta) {
      const pastaHit = findBlockContainingNode(blocos, reqPasta);
      if (pastaHit) {
        foundBloco = pastaHit.bloco;
        foundNodeId = getNodeId(pastaHit.path.node);
      }
    }

    if (!foundBloco && reqBloco) {
      for (let b = 0; b < blocos.length; b++) {
        if (blocos[b].id === reqBloco) {
          foundBloco = blocos[b];
          break;
        }
      }
    }

    state.lockedBloco = Boolean(reqBloco || reqPasta || reqSub);
    foundBloco = foundBloco || blocos[0];

    if (foundNodeId === 'TODOS' && (!foundBloco.pastas || foundBloco.pastas.length === 1)) {
      foundNodeId =
        foundBloco.pastas && foundBloco.pastas[0] ? getNodeId(foundBloco.pastas[0]) : 'TODOS';
    }

    state.activeBlocoId = foundBloco.id;
    state.activeNodeId = foundNodeId;
  }

  function syncUrlParams() {
    try {
      const bloco = getActiveBloco();
      const activePath = findNodePath(bloco, state.activeNodeId);
      const url = new URL(window.location.href);
      url.searchParams.set('bloco', state.activeBlocoId);

      if (activePath) {
        url.searchParams.set('pasta', getNodeId(activePath.topPasta));
        if (activePath.trail.length > 1) {
          url.searchParams.set('sub', getNodeId(activePath.node));
        } else {
          url.searchParams.delete('sub');
        }
      } else {
        url.searchParams.delete('pasta');
        url.searchParams.delete('sub');
      }
      window.history.replaceState(null, '', url.pathname + url.search);
    } catch (_) {
      // Silencioso em ambientes restritos
    }
  }

  function getActiveBloco() {
    const blocos = (state.catalogo && state.catalogo.blocos) || [];
    for (let i = 0; i < blocos.length; i++) {
      if (blocos[i].id === state.activeBlocoId) return blocos[i];
    }
    return blocos[0] || null;
  }

  function selectNode(nodeId, nodeNameForGA) {
    if (state.activeNodeId === nodeId) return;
    const bloco = getActiveBloco();
    state.activeNodeId = nodeId;
    syncUrlParams();

    if (bloco) {
      Core.trackEvent('materiais_open_pasta', {
        bloco_id: bloco.id,
        pasta_id: nodeId,
        pasta_nome: nodeNameForGA || 'Todos'
      });
    }
    renderView();
  }

  // ----------------------------------------------------------------------------
  // BUSCA TRANSVERSAL COM TRILHA DA PASTA DE ORIGEM
  // ----------------------------------------------------------------------------
  function collectMatchingFilesRecursive(node, pathLabels, normQuery, bucket) {
    const folderMatches = normalizeSearchText(node.nome).indexOf(normQuery) !== -1;
    const files = Array.isArray(node.arquivos) ? node.arquivos : [];

    for (let i = 0; i < files.length; i++) {
      const arq = files[i];
      const fileMatches =
        folderMatches ||
        normalizeSearchText(arq.nome).indexOf(normQuery) !== -1 ||
        normalizeSearchText(arq.ext).indexOf(normQuery) !== -1;
      if (fileMatches) {
        bucket.push({
          arquivo: arq,
          originLabel: pathLabels.join(' › ')
        });
      }
    }

    const subs = orderSubfolders(node.subpastas);
    for (let j = 0; j < subs.length; j++) {
      collectMatchingFilesRecursive(
        subs[j],
        pathLabels.concat([cleanDisplayTitle(subs[j].nome)]),
        normQuery,
        bucket
      );
    }
  }

  // ----------------------------------------------------------------------------
  // COMPONENTES DOM PUROS: LINHAS DE ARQUIVO (ZERO innerHTML)
  // ----------------------------------------------------------------------------
  function buildBadgeClass(categoria) {
    const valid = ['pdf', 'slide', 'imagem', 'doc', 'planilha'];
    return 'file-badge badge-' + (valid.indexOf(categoria) !== -1 ? categoria : 'arquivo');
  }

  function trackFileAction(eventName, arq, folderLabel, targetUrl) {
    Core.trackEvent(eventName, {
      item_name: cleanDisplayTitle(arq.nome),
      item_category: folderLabel,
      file_ext: arq.ext || 'ARQ',
      link_url: targetUrl
    });
  }

  function createFileInfoLink(arq, folderLabel, displayTitle, originPathText) {
    const infoLink = document.createElement('a');
    infoLink.className = 'file-info-link';
    infoLink.href = arq.urlAbrir;
    infoLink.target = '_blank';
    infoLink.rel = 'noopener noreferrer';
    infoLink.addEventListener('click', function () {
      trackFileAction('materiais_click_abrir', arq, folderLabel, arq.urlAbrir);
    });

    const badge = document.createElement('span');
    badge.className = buildBadgeClass(arq.categoria);
    badge.textContent = arq.ext || 'ARQ';
    infoLink.appendChild(badge);

    const textCol = document.createElement('div');
    textCol.className = 'file-text';

    const nameLine = document.createElement('div');
    nameLine.className = 'file-name-line';

    const nameSpan = document.createElement('span');
    nameSpan.className = 'file-name';
    nameSpan.textContent = displayTitle;
    nameLine.appendChild(nameSpan);

    if (isRecentFile(arq.atualizadoEm)) {
      const newPill = document.createElement('span');
      newPill.className = 'file-new-pill';
      newPill.textContent = 'Novo';
      nameLine.appendChild(newPill);
    }
    textCol.appendChild(nameLine);

    if (originPathText) {
      const originEl = document.createElement('span');
      originEl.className = 'file-origin-path';
      originEl.textContent = originPathText;
      textCol.appendChild(originEl);
    }

    infoLink.appendChild(textCol);
    return infoLink;
  }

  function createActionButton(className, href, label, ariaLabel, iconPaths, onClick) {
    const btn = document.createElement('a');
    btn.className = className;
    btn.href = href;
    btn.target = '_blank';
    btn.rel = 'noopener noreferrer';
    btn.setAttribute('aria-label', ariaLabel);
    btn.appendChild(createSvgIcon(iconPaths));

    const txt = document.createElement('span');
    txt.textContent = label;
    btn.appendChild(txt);
    btn.addEventListener('click', onClick);
    return btn;
  }

  function createFileRow(arq, folderLabel, originPathText) {
    const displayTitle = cleanDisplayTitle(arq.nome);
    const li = document.createElement('li');
    li.className = 'file-row';

    li.appendChild(createFileInfoLink(arq, folderLabel, displayTitle, originPathText));

    const actions = document.createElement('div');
    actions.className = 'file-actions';

    actions.appendChild(
      createActionButton(
        'btn-file-open',
        arq.urlAbrir,
        'Abrir',
        'Abrir ' + displayTitle,
        ICON_PATHS.OPEN_EXT,
        function () {
          trackFileAction('materiais_click_abrir', arq, folderLabel, arq.urlAbrir);
        }
      )
    );

    actions.appendChild(
      createActionButton(
        'btn-file-download',
        arq.urlBaixar,
        'Baixar',
        'Baixar ' + displayTitle,
        ICON_PATHS.DOWNLOAD,
        function () {
          trackFileAction('materiais_click_baixar', arq, folderLabel, arq.urlBaixar);
        }
      )
    );

    li.appendChild(actions);
    return li;
  }

  // ----------------------------------------------------------------------------
  // DESKTOP (> 820px): SIDEBAR DE ÁRVORE HIERÁRQUICA EM VERDE SÁLVIA
  // ----------------------------------------------------------------------------
  function createTreeButton(id, label, count, depth, isArchived, isSynced) {
    const isActive = state.activeNodeId === id;
    const btn = document.createElement('button');
    btn.type = 'button';

    let cls = 'tree-node-btn';
    if (depth > 0) cls += ' depth-' + Math.min(depth, 3);
    if (isArchived) cls += ' is-archived';
    if (isActive) cls += ' is-active';
    btn.className = cls;
    btn.setAttribute('aria-current', isActive ? 'true' : 'false');

    if (depth === 0) {
      const iconPaths = id === 'TODOS' ? ICON_PATHS.LAYERS : ICON_PATHS.FOLDER;
      btn.appendChild(createSvgIcon(iconPaths, 'tree-node-icon'));
    } else {
      const branch = document.createElement('span');
      branch.className = 'tree-branch-glyph';
      branch.setAttribute('aria-hidden', 'true');
      branch.textContent = '↳';
      btn.appendChild(branch);
    }

    const nameSpan = document.createElement('span');
    nameSpan.className = 'tree-node-name';
    nameSpan.textContent = label;
    btn.appendChild(nameSpan);

    if (isSynced) {
      const countSpan = document.createElement('span');
      countSpan.className = 'tree-node-count';
      countSpan.textContent = String(count);
      btn.appendChild(countSpan);
    }

    btn.addEventListener('click', function () {
      selectNode(id, label);
    });
    return btn;
  }

  function appendTreeNodesRecursive(container, node, depth, activeTrailIds, isSynced) {
    const nodeId = getNodeId(node);
    const archived = isArchivedFolder(node);
    const label = cleanDisplayTitle(node.nome);

    container.appendChild(
      createTreeButton(nodeId, label, countNodeFiles(node), depth, archived, isSynced)
    );

    const subs = orderSubfolders(node.subpastas);
    if (subs.length === 0) return;

    // Pastas arquivadas ("Assuntos Antigos") expandem seus subtemas na árvore sob demanda
    const isOnActiveBranch = activeTrailIds.indexOf(nodeId) !== -1;
    if (archived && !isOnActiveBranch) return;

    for (let i = 0; i < subs.length; i++) {
      appendTreeNodesRecursive(container, subs[i], depth + 1, activeTrailIds, isSynced);
    }
  }

  function renderExplorerTree(bloco, activePath, isSynced) {
    if (!els.explorerTree) return;
    els.explorerTree.textContent = '';

    const pastas = (bloco && bloco.pastas) || [];
    const activeTrailIds = activePath
      ? activePath.trail.map(function (n) {
          return getNodeId(n);
        })
      : [];

    if (pastas.length > 1) {
      els.explorerTree.appendChild(
        createTreeButton('TODOS', 'Todos os arquivos', countBlocoFiles(bloco), 0, false, isSynced)
      );
      const div = document.createElement('div');
      div.className = 'tree-divider';
      div.setAttribute('aria-hidden', 'true');
      els.explorerTree.appendChild(div);
    }

    for (let i = 0; i < pastas.length; i++) {
      appendTreeNodesRecursive(els.explorerTree, pastas[i], 0, activeTrailIds, isSynced);
    }
  }

  // ----------------------------------------------------------------------------
  // DESKTOP (> 820px): BREADCRUMB CLICÁVEL & FAIXA DE SUBPASTAS CLICÁVEIS
  // ----------------------------------------------------------------------------
  function createBreadcrumbNav(bloco, trail) {
    const nav = document.createElement('nav');
    nav.className = 'folder-breadcrumb';
    nav.setAttribute('aria-label', 'Caminho da pasta');

    const rootLabel = bloco.nomeCurto || bloco.nome;
    if ((bloco.pastas || []).length > 1) {
      const rootBtn = document.createElement('button');
      rootBtn.type = 'button';
      rootBtn.className = 'breadcrumb-btn';
      rootBtn.textContent = rootLabel;
      rootBtn.addEventListener('click', function () {
        selectNode('TODOS', 'Todos');
      });
      nav.appendChild(rootBtn);
      nav.appendChild(createSvgIcon(ICON_PATHS.CHEVRON, 'breadcrumb-sep'));
    }

    for (let i = 0; i < trail.length; i++) {
      const item = trail[i];
      const isLast = i === trail.length - 1;
      const label = cleanDisplayTitle(item.nome);

      if (isLast) {
        const curr = document.createElement('span');
        curr.className = 'breadcrumb-current';
        curr.setAttribute('aria-current', 'page');
        curr.textContent = label;
        nav.appendChild(curr);
      } else {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'breadcrumb-btn';
        btn.textContent = label;
        btn.addEventListener('click', function () {
          selectNode(getNodeId(item), label);
        });
        nav.appendChild(btn);
        nav.appendChild(createSvgIcon(ICON_PATHS.CHEVRON, 'breadcrumb-sep'));
      }
    }

    return nav;
  }

  function createDriveButtonEl(node) {
    if (!node || !node.driveUrl) return null;
    const driveLink = document.createElement('a');
    driveLink.className = 'folder-panel-drive';
    driveLink.href = node.driveUrl;
    driveLink.target = '_blank';
    driveLink.rel = 'noopener noreferrer';
    driveLink.appendChild(createSvgIcon(ICON_PATHS.FOLDER));

    const txt = document.createElement('span');
    txt.textContent = 'Abrir no Drive';
    driveLink.appendChild(txt);

    driveLink.addEventListener('click', function () {
      Core.trackEvent('materiais_click_drive_folder', {
        item_name: node.nome,
        link_url: node.driveUrl
      });
    });
    return driveLink;
  }

  function createSubfoldersStrip(subpastas) {
    const ordered = orderSubfolders(subpastas);
    const strip = document.createElement('div');
    strip.className = 'subfolders-strip';

    for (let i = 0; i < ordered.length; i++) {
      const sub = ordered[i];
      const archived = isArchivedFolder(sub);
      const label = cleanDisplayTitle(sub.nome);
      const total = countNodeFiles(sub);

      const card = document.createElement('button');
      card.type = 'button';
      card.className = 'subfolder-card' + (archived ? ' is-archived' : '');

      card.appendChild(createSvgIcon(ICON_PATHS.FOLDER, 'subfolder-card-icon'));

      const body = document.createElement('span');
      body.className = 'subfolder-card-body';

      const nameEl = document.createElement('span');
      nameEl.className = 'subfolder-card-name';
      nameEl.textContent = label;
      body.appendChild(nameEl);

      const metaEl = document.createElement('span');
      metaEl.className = 'subfolder-card-meta';
      const countTxt = total === 1 ? '1 arquivo' : total + ' arquivos';
      metaEl.textContent = archived ? countTxt + ' · histórico' : countTxt;
      body.appendChild(metaEl);

      card.appendChild(body);
      card.appendChild(createSvgIcon(ICON_PATHS.ARROW_RIGHT, 'subfolder-card-arrow'));

      card.addEventListener('click', function () {
        selectNode(getNodeId(sub), label);
      });
      strip.appendChild(card);
    }

    return strip;
  }

  function createDesktopExplorerPanel(bloco, node, trail, clickableHeading) {
    const section = document.createElement('section');
    section.className = 'folder-panel';

    const head = document.createElement('div');
    head.className = 'folder-panel-head';

    const titleWrap = document.createElement('div');
    titleWrap.className = 'folder-panel-title-wrap';

    if (trail && trail.length > 0 && !clickableHeading) {
      titleWrap.appendChild(createBreadcrumbNav(bloco, trail));
    } else if (clickableHeading && node.id && String(node.id).indexOf('-raiz') === -1) {
      const titleBtn = document.createElement('button');
      titleBtn.type = 'button';
      titleBtn.className = 'folder-panel-title-btn';
      const spanTxt = document.createElement('span');
      spanTxt.textContent = cleanDisplayTitle(node.nome);
      titleBtn.appendChild(spanTxt);
      titleBtn.appendChild(createSvgIcon(ICON_PATHS.CHEVRON, 'breadcrumb-sep'));
      titleBtn.addEventListener('click', function () {
        selectNode(getNodeId(node), cleanDisplayTitle(node.nome));
      });
      titleWrap.appendChild(titleBtn);
    } else {
      const h2 = document.createElement('h2');
      h2.className = 'folder-panel-title';
      h2.textContent = cleanDisplayTitle(node.nome);
      titleWrap.appendChild(h2);
    }
    head.appendChild(titleWrap);

    const headRight = document.createElement('div');
    headRight.className = 'folder-panel-head-right';

    const total = countNodeFiles(node);
    const countSpan = document.createElement('span');
    countSpan.className = 'folder-panel-count';
    countSpan.textContent = total === 1 ? '1 arquivo' : total + ' arquivos';
    headRight.appendChild(countSpan);

    const driveBtn = createDriveButtonEl(node);
    if (driveBtn) headRight.appendChild(driveBtn);

    head.appendChild(headRight);
    section.appendChild(head);

    const subs = Array.isArray(node.subpastas) ? node.subpastas : [];
    const files = Array.isArray(node.arquivos) ? node.arquivos : [];

    if (subs.length > 0) {
      section.appendChild(createSubfoldersStrip(subs));
    }

    if (files.length > 0) {
      const ul = document.createElement('ul');
      ul.className = 'file-list';
      const scopedLabel = trail
        ? trail.map(function (t) { return t.nome; }).join(' / ')
        : node.nome;
      for (let i = 0; i < files.length; i++) {
        ul.appendChild(createFileRow(files[i], scopedLabel, ''));
      }
      section.appendChild(ul);
    } else if (subs.length === 0) {
      const emptyP = document.createElement('p');
      emptyP.className = 'subfolder-empty';
      emptyP.textContent = 'Pasta sem arquivos publicados no momento.';
      section.appendChild(emptyP);
    }

    return section;
  }

  // ----------------------------------------------------------------------------
  // MOBILE (<= 820px): PÍLULAS + ÁRVORE MONOCROMÁTICA OLIVA / PEDRA QUENTE
  // ----------------------------------------------------------------------------
  function shouldExpandMobileSubfolder(subNode, depth, activeTrailIds) {
    const id = getNodeId(subNode);
    if (activeTrailIds.indexOf(id) !== -1) return true;
    if (isArchivedFolder(subNode)) return false;
    return depth === 1;
  }

  function createMobileSubfolderSummary(subNode) {
    const summary = document.createElement('summary');
    summary.className = 'subfolder-summary';

    const left = document.createElement('div');
    left.className = 'subfolder-summary-left';
    left.appendChild(createSvgIcon(ICON_PATHS.FOLDER, 'subfolder-icon'));

    const nameEl = document.createElement('span');
    nameEl.className = 'subfolder-name';
    nameEl.textContent = cleanDisplayTitle(subNode.nome);
    left.appendChild(nameEl);

    const countEl = document.createElement('span');
    countEl.className = 'subfolder-count';
    countEl.textContent = String(countNodeFiles(subNode));
    left.appendChild(countEl);

    summary.appendChild(left);
    summary.appendChild(createSvgIcon(ICON_PATHS.CHEVRON, 'subfolder-chevron'));
    return summary;
  }

  function createMobileMonoDetails(subNode, depth, parentLabel, activeTrailIds) {
    const details = document.createElement('details');
    let cls = 'subfolder-block ' + (depth === 1 ? 'depth-1' : 'depth-deep');
    if (isArchivedFolder(subNode)) cls += ' is-archived';
    details.className = cls;
    details.open = shouldExpandMobileSubfolder(subNode, depth, activeTrailIds);
    details.appendChild(createMobileSubfolderSummary(subNode));

    const scopedLabel = parentLabel + ' / ' + subNode.nome;
    const files = Array.isArray(subNode.arquivos) ? subNode.arquivos : [];
    const children = orderSubfolders(subNode.subpastas);

    if (files.length === 0 && children.length === 0) {
      const emptyP = document.createElement('p');
      emptyP.className = 'subfolder-empty';
      emptyP.textContent = 'Pasta sem arquivos publicados no momento.';
      details.appendChild(emptyP);
      return details;
    }

    if (files.length > 0) {
      const ul = document.createElement('ul');
      ul.className = 'file-list';
      for (let i = 0; i < files.length; i++) {
        ul.appendChild(createFileRow(files[i], scopedLabel, ''));
      }
      details.appendChild(ul);
    }

    if (children.length > 0) {
      const guideWrap = document.createElement('div');
      guideWrap.className = 'mono-children-guide';
      for (let j = 0; j < children.length; j++) {
        guideWrap.appendChild(
          createMobileMonoDetails(children[j], depth + 1, scopedLabel, activeTrailIds)
        );
      }
      details.appendChild(guideWrap);
    }

    return details;
  }

  function createMobileFolderPanel(node, showPanelHeader, activeTrailIds) {
    const section = document.createElement('section');
    section.className = 'folder-panel';

    if (showPanelHeader) {
      const head = document.createElement('div');
      head.className = 'folder-panel-head';

      const titleWrap = document.createElement('div');
      titleWrap.className = 'folder-panel-title-wrap';
      const h2 = document.createElement('h2');
      h2.className = 'folder-panel-title';
      h2.textContent = cleanDisplayTitle(node.nome);
      titleWrap.appendChild(h2);

      const total = countNodeFiles(node);
      const countSpan = document.createElement('span');
      countSpan.className = 'folder-panel-count';
      countSpan.textContent = total === 1 ? '1 arquivo' : total + ' arquivos';
      titleWrap.appendChild(countSpan);
      head.appendChild(titleWrap);

      const driveBtn = createDriveButtonEl(node);
      if (driveBtn) head.appendChild(driveBtn);
      section.appendChild(head);
    }

    const files = Array.isArray(node.arquivos) ? node.arquivos : [];
    if (files.length > 0) {
      const ul = document.createElement('ul');
      ul.className = 'file-list';
      for (let i = 0; i < files.length; i++) {
        ul.appendChild(createFileRow(files[i], node.nome, ''));
      }
      section.appendChild(ul);
    }

    const subs = orderSubfolders(node.subpastas);
    if (subs.length > 0) {
      const subWrap = document.createElement('div');
      subWrap.className = 'subfolders-wrap';
      for (let j = 0; j < subs.length; j++) {
        subWrap.appendChild(createMobileMonoDetails(subs[j], 1, node.nome, activeTrailIds));
      }
      section.appendChild(subWrap);
    }

    return section;
  }

  function renderMobileFolderPills(bloco, activePath, isSynced) {
    const pastas = (bloco && bloco.pastas) || [];
    if (pastas.length <= 1) {
      els.foldersSection.classList.add('hidden');
      return;
    }

    els.foldersSection.classList.remove('hidden');
    els.folderFilters.textContent = '';

    const activeTopId = activePath ? getNodeId(activePath.topPasta) : 'TODOS';
    const items = [{ id: 'TODOS', nome: 'Todos', count: countBlocoFiles(bloco) }];

    for (let i = 0; i < pastas.length; i++) {
      items.push({
        id: getNodeId(pastas[i]),
        nome: pastas[i].nome,
        count: countNodeFiles(pastas[i])
      });
    }

    for (let j = 0; j < items.length; j++) {
      const item = items[j];
      const isActive = activeTopId === item.id;
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'topic-pill' + (isActive ? ' ativo' : '');
      btn.setAttribute('aria-pressed', isActive ? 'true' : 'false');
      btn.appendChild(document.createTextNode(item.nome));

      if (isSynced) {
        const countSpan = document.createElement('span');
        countSpan.className = 'pill-count';
        countSpan.textContent = String(item.count);
        btn.appendChild(countSpan);
      }

      btn.addEventListener('click', function () {
        selectNode(item.id, item.nome);
      });
      els.folderFilters.appendChild(btn);
    }
  }

  // ----------------------------------------------------------------------------
  // ORQUESTRAÇÃO DA VIEW (HEADER, BUSCA, DESKTOP EXPLORER & MOBILE TREE)
  // ----------------------------------------------------------------------------
  function updateHeaderAndDriveLink(bloco, focusNode, totalScopeFiles, isSynced) {
    els.groupTitle.textContent = bloco.nome;
    document.title = (focusNode ? focusNode.nome + ' — ' : bloco.nome + ' — ') + 'Medhelp';

    if (isSynced && totalScopeFiles > 0) {
      els.filesCounter.textContent =
        totalScopeFiles === 1 ? '1 arquivo' : totalScopeFiles + ' arquivos';
    } else {
      els.filesCounter.textContent = '';
    }

    const targetDriveUrl =
      (focusNode && focusNode.driveUrl) ||
      bloco.driveUrl ||
      (bloco.pastas && bloco.pastas[0] && bloco.pastas[0].driveUrl) ||
      null;
    const targetDriveLabel = (focusNode && focusNode.nome) || bloco.nome;

    if (targetDriveUrl) {
      els.btnDriveFolder.href = targetDriveUrl;
      els.btnDriveFolder.dataset.folderName = targetDriveLabel;
      els.btnDriveFolder.setAttribute('aria-label', 'Abrir ' + targetDriveLabel + ' no Google Drive');
      els.btnDriveFolder.classList.remove('hidden');
    } else {
      els.btnDriveFolder.classList.add('hidden');
    }

    return { driveUrl: targetDriveUrl, label: targetDriveLabel };
  }

  function renderEmptyOrUnsyncedState(isSynced, label, driveUrl) {
    els.explorerLayout.classList.add('hidden');
    els.searchWrap.classList.add('hidden');
    els.emptyState.classList.remove('hidden');

    if (!isSynced) {
      els.emptyTitle.textContent = label;
      els.emptyMsg.textContent =
        'A listagem automática desta pasta está em sincronização. Você já pode acessar e baixar todos os materiais diretamente no Google Drive abaixo.';
    } else {
      els.emptyTitle.textContent = 'Em breve';
      els.emptyMsg.textContent =
        'Os materiais de ' + label + ' serão publicados aqui conforme o andamento do módulo.';
    }

    if (driveUrl) {
      els.btnEmptyDrive.href = driveUrl;
      els.btnEmptyDrive.dataset.folderName = label;
      els.btnEmptyDrive.classList.remove('hidden');
    } else {
      els.btnEmptyDrive.classList.add('hidden');
    }
  }

  function renderSearchResultsStage(bloco, activePath, normQuery) {
    els.catalogStage.textContent = '';
    const matches = [];
    const scopeLabel = activePath
      ? activePath.trail.map(function (t) { return cleanDisplayTitle(t.nome); }).join(' › ')
      : bloco.nome;

    if (activePath) {
      const baseLabels = activePath.trail.map(function (t) { return cleanDisplayTitle(t.nome); });
      collectMatchingFilesRecursive(activePath.node, baseLabels, normQuery, matches);
    } else {
      if (Array.isArray(bloco.arquivosRaiz) && bloco.arquivosRaiz.length > 0) {
        collectMatchingFilesRecursive(
          { nome: 'Arquivos Gerais', arquivos: bloco.arquivosRaiz, subpastas: [] },
          ['Arquivos Gerais'],
          normQuery,
          matches
        );
      }
      const pastas = bloco.pastas || [];
      for (let i = 0; i < pastas.length; i++) {
        collectMatchingFilesRecursive(
          pastas[i],
          [cleanDisplayTitle(pastas[i].nome)],
          normQuery,
          matches
        );
      }
    }

    if (matches.length === 0) {
      const emptySearch = document.createElement('div');
      emptySearch.className = 'search-empty-box';
      const msg = document.createElement('span');
      msg.textContent =
        'Nenhum arquivo encontrado para "' + state.searchQuery.trim() + '" em ' + scopeLabel + '.';
      emptySearch.appendChild(msg);

      if (activePath && (bloco.pastas || []).length > 1) {
        const widenBtn = document.createElement('button');
        widenBtn.type = 'button';
        widenBtn.className = 'btn-search-widen';
        widenBtn.textContent = 'Buscar em todas as pastas de ' + (bloco.nomeCurto || bloco.nome);
        widenBtn.addEventListener('click', function () {
          selectNode('TODOS', 'Todos');
        });
        emptySearch.appendChild(widenBtn);
      }
      els.catalogStage.appendChild(emptySearch);
      return;
    }

    const panel = document.createElement('section');
    panel.className = 'folder-panel';

    const head = document.createElement('div');
    head.className = 'folder-panel-head';
    const titleWrap = document.createElement('div');
    titleWrap.className = 'folder-panel-title-wrap';
    const h2 = document.createElement('h2');
    h2.className = 'folder-panel-title';
    h2.textContent = 'Resultados em ' + scopeLabel;
    titleWrap.appendChild(h2);

    const countSpan = document.createElement('span');
    countSpan.className = 'folder-panel-count';
    countSpan.textContent =
      matches.length === 1 ? '1 arquivo encontrado' : matches.length + ' arquivos encontrados';
    titleWrap.appendChild(countSpan);
    head.appendChild(titleWrap);
    panel.appendChild(head);

    const ul = document.createElement('ul');
    ul.className = 'file-list';
    for (let m = 0; m < matches.length; m++) {
      ul.appendChild(
        createFileRow(matches[m].arquivo, matches[m].originLabel, matches[m].originLabel)
      );
    }
    panel.appendChild(ul);
    els.catalogStage.appendChild(panel);
  }

  function renderDesktopStage(bloco, activePath) {
    els.catalogStage.textContent = '';

    if (activePath) {
      els.catalogStage.appendChild(
        createDesktopExplorerPanel(bloco, activePath.node, activePath.trail, false)
      );
      return;
    }

    if (Array.isArray(bloco.arquivosRaiz) && bloco.arquivosRaiz.length > 0) {
      els.catalogStage.appendChild(
        createDesktopExplorerPanel(
          bloco,
          {
            id: bloco.id + '-raiz',
            nome: 'Arquivos Gerais',
            driveUrl: bloco.driveUrl,
            arquivos: bloco.arquivosRaiz,
            subpastas: []
          },
          null,
          false
        )
      );
    }

    const pastas = bloco.pastas || [];
    for (let i = 0; i < pastas.length; i++) {
      if (countNodeFiles(pastas[i]) === 0) continue;
      els.catalogStage.appendChild(
        createDesktopExplorerPanel(bloco, pastas[i], [pastas[i]], pastas.length > 1)
      );
    }
  }

  function renderMobileStage(bloco, activePath) {
    els.catalogStage.textContent = '';
    const activeTrailIds = activePath
      ? activePath.trail.map(function (n) { return getNodeId(n); })
      : [];

    if (activePath) {
      els.catalogStage.appendChild(
        createMobileFolderPanel(activePath.topPasta, false, activeTrailIds)
      );
      return;
    }

    if (Array.isArray(bloco.arquivosRaiz) && bloco.arquivosRaiz.length > 0) {
      els.catalogStage.appendChild(
        createMobileFolderPanel(
          {
            id: bloco.id + '-raiz',
            nome: 'Arquivos Gerais',
            driveUrl: bloco.driveUrl,
            arquivos: bloco.arquivosRaiz,
            subpastas: []
          },
          true,
          activeTrailIds
        )
      );
    }

    const pastas = bloco.pastas || [];
    for (let i = 0; i < pastas.length; i++) {
      if (countNodeFiles(pastas[i]) === 0) continue;
      els.catalogStage.appendChild(
        createMobileFolderPanel(pastas[i], pastas.length > 1, activeTrailIds)
      );
    }
  }

  function renderView() {
    const bloco = getActiveBloco();
    if (!bloco) return;

    const isSynced = Boolean(state.catalogo && state.catalogo.sincronizado);
    const activePath = findNodePath(bloco, state.activeNodeId);
    const blocosTabs = (state.catalogo.blocos || []).map(function (b) {
      return { id: b.id, nome: b.nomeCurto || b.nome };
    });

    Core.renderGroupTabs(els.groupTabs, blocosTabs, bloco.id, state.lockedBloco, function (novoBlocoId) {
      state.activeBlocoId = novoBlocoId;
      state.activeNodeId = 'TODOS';
      state.searchQuery = '';
      els.searchInput.value = '';
      els.btnClearSearch.classList.add('hidden');
      syncUrlParams();
      renderView();
    });

    renderMobileFolderPills(bloco, activePath, isSynced);
    renderExplorerTree(bloco, activePath, isSynced);

    const focusNode = state.isMobileViewport
      ? activePath && activePath.topPasta
      : activePath && activePath.node;
    const totalBloco = countBlocoFiles(bloco);
    const totalScope = focusNode ? countNodeFiles(focusNode) : totalBloco;

    const driveTarget = updateHeaderAndDriveLink(bloco, focusNode, totalScope, isSynced);
    if (!isSynced || totalBloco === 0) {
      renderEmptyOrUnsyncedState(isSynced, driveTarget.label, driveTarget.driveUrl);
      return;
    }

    els.emptyState.classList.add('hidden');
    els.explorerLayout.classList.remove('hidden');

    if (totalBloco >= SEARCH_MIN_FILES || Boolean(state.searchQuery)) {
      els.searchWrap.classList.remove('hidden');
    } else {
      els.searchWrap.classList.add('hidden');
    }

    const normQuery = normalizeSearchText(state.searchQuery);
    if (normQuery) {
      renderSearchResultsStage(bloco, state.isMobileViewport && activePath ? { node: activePath.topPasta, trail: [activePath.topPasta] } : activePath, normQuery);
    } else if (state.isMobileViewport) {
      renderMobileStage(bloco, activePath);
    } else {
      renderDesktopStage(bloco, activePath);
    }
  }

  // ----------------------------------------------------------------------------
  // CARREGAMENTO STALE-WHILE-REVALIDATE (LOCALSTORAGE 0 MS + NO-CACHE FETCH)
  // ----------------------------------------------------------------------------
  function loadCatalogSWR() {
    const cached = Core.readLocalJson(CACHE_STORAGE_KEY, null);
    state.catalogo = isValidCatalog(cached) ? cached : FALLBACK_CATALOGO;

    resolveInitialSelection(state.catalogo.blocos);
    renderView();

    const activeBloco = getActiveBloco();
    const activePath = findNodePath(activeBloco, state.activeNodeId);
    Core.trackEvent('materiais_open_pasta', {
      bloco_id: state.activeBlocoId,
      pasta_id: state.activeNodeId,
      pasta_nome: activePath ? activePath.node.nome : 'Todos'
    });

    if (typeof window.fetch !== 'function') return;

    const bucket5Min = Math.floor(Date.now() / 300000);
    window
      .fetch(DATA_JSON_URL + '?t=' + bucket5Min, { cache: 'no-cache' })
      .then(function (resp) {
        if (!resp.ok) throw new Error('HTTP ' + resp.status);
        return resp.json();
      })
      .then(function (fresh) {
        if (!isValidCatalog(fresh)) return;

        const prevHash = state.catalogo ? state.catalogo.hash : '';
        const prevSync = state.catalogo ? Boolean(state.catalogo.sincronizado) : false;

        Core.writeLocalJson(CACHE_STORAGE_KEY, fresh);

        if (fresh.hash !== prevHash || Boolean(fresh.sincronizado) !== prevSync) {
          state.catalogo = fresh;
          if (state.activeNodeId !== 'TODOS' && !findNodePath(getActiveBloco(), state.activeNodeId)) {
            resolveInitialSelection(state.catalogo.blocos);
          }
          renderView();
        }
      })
      .catch(function () {
        // Silencioso: mantém cache local ou FALLBACK_CATALOGO com link direto ao Drive
      });
  }

  function bindEvents() {
    if (typeof window.matchMedia === 'function') {
      const mq = window.matchMedia(MOBILE_MAX_WIDTH_QUERY);
      state.isMobileViewport = Boolean(mq.matches);
      const onViewportChange = function (ev) {
        const nextMobile = Boolean(ev.matches);
        if (state.isMobileViewport !== nextMobile) {
          state.isMobileViewport = nextMobile;
          renderView();
        }
      };
      if (typeof mq.addEventListener === 'function') {
        mq.addEventListener('change', onViewportChange);
      } else if (typeof mq.addListener === 'function') {
        mq.addListener(onViewportChange);
      }
    }

    els.searchInput.addEventListener('input', function () {
      state.searchQuery = els.searchInput.value || '';
      if (state.searchQuery.length > 0) {
        els.btnClearSearch.classList.remove('hidden');
      } else {
        els.btnClearSearch.classList.add('hidden');
      }
      renderView();
    });

    els.btnClearSearch.addEventListener('click', function () {
      state.searchQuery = '';
      els.searchInput.value = '';
      els.btnClearSearch.classList.add('hidden');
      els.searchInput.focus();
      renderView();
    });

    els.btnDriveFolder.addEventListener('click', function () {
      Core.trackEvent('materiais_click_drive_folder', {
        item_name: els.btnDriveFolder.dataset.folderName || 'Drive',
        link_url: els.btnDriveFolder.href
      });
    });

    els.btnEmptyDrive.addEventListener('click', function () {
      Core.trackEvent('materiais_click_drive_folder', {
        item_name: els.btnEmptyDrive.dataset.folderName || 'Drive',
        link_url: els.btnEmptyDrive.href
      });
    });
  }

  document.addEventListener('DOMContentLoaded', function () {
    els.groupTitle = document.getElementById('group-title');
    els.filesCounter = document.getElementById('files-counter');
    els.btnDriveFolder = document.getElementById('btn-drive-folder');
    els.groupTabs = document.getElementById('group-tabs');
    els.foldersSection = document.getElementById('folders-section');
    els.folderFilters = document.getElementById('folder-filters');
    els.searchWrap = document.getElementById('search-wrap');
    els.searchInput = document.getElementById('search-input');
    els.btnClearSearch = document.getElementById('btn-clear-search');
    els.explorerLayout = document.getElementById('explorer-layout');
    els.explorerSidebar = document.getElementById('explorer-sidebar');
    els.explorerTree = document.getElementById('explorer-tree');
    els.catalogStage = document.getElementById('catalog-stage');
    els.emptyState = document.getElementById('empty-state');
    els.emptyTitle = document.getElementById('empty-title');
    els.emptyMsg = document.getElementById('empty-msg');
    els.btnEmptyDrive = document.getElementById('btn-empty-drive');

    Core.initGA('Materiais — Medhelp');
    bindEvents();
    loadCatalogSWR();
  });
})();
