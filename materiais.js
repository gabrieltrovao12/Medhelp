// ==============================================================================
// MEDHELP MATERIAIS — CATÁLOGO ESPELHADO DO GOOGLE DRIVE (SWR + RECURSIVO)
// ==============================================================================

(function () {
  'use strict';

  const Core = window.MedhelpStudyCore;
  const CACHE_STORAGE_KEY = 'medhelp_materiais_cache_v1';
  const DATA_JSON_URL = 'materiais-data.json';
  const NEW_FILE_WINDOW_MS = 7 * 24 * 60 * 60 * 1000;
  const SEARCH_MIN_FILES = 5;
  const ARCHIVED_FOLDER_RE = /\b(antig[oa]s?|arquivad[oa]s?|anteriores|legad[oa]s?)\b/i;
  const CHAINED_EXT_CLEAN_RE = /(?:\.(?:pdf|pptx|ppt|docx|doc|xlsx|xls|csv|png|jpe?g|webp|gif|svg|apkg|zip|txt|md))+$/i;

  const ICON_PATHS = {
    FOLDER: ['M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z'],
    OPEN_EXT: ['M15 3h6v6', 'M10 14 21 3', 'M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6'],
    DOWNLOAD: ['M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4', 'M7 10l5 5 5-5', 'M12 15V3'],
    CHEVRON: ['m9 18 6-6-6-6']
  };

  // Mapa canônico de fallback (garante navegação 100% funcional mesmo offline ou em file://)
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
    activePastaId: 'TODOS',
    lockedBloco: false,
    searchQuery: ''
  };

  const els = {};

  // ----------------------------------------------------------------------------
  // FORMATAÇÃO & UTILITÁRIOS PUROS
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

  function filterFolderTree(node, normQuery) {
    if (!normQuery) return node;

    if (normalizeSearchText(node.nome).indexOf(normQuery) !== -1) return node;

    const matchedFiles = (node.arquivos || []).filter(function (arq) {
      return (
        normalizeSearchText(arq.nome).indexOf(normQuery) !== -1 ||
        normalizeSearchText(arq.ext).indexOf(normQuery) !== -1
      );
    });

    const matchedSubs = [];
    const subs = node.subpastas || [];
    for (let i = 0; i < subs.length; i++) {
      const filteredSub = filterFolderTree(subs[i], normQuery);
      if (filteredSub) matchedSubs.push(filteredSub);
    }

    if (matchedFiles.length === 0 && matchedSubs.length === 0) return null;

    return Object.assign({}, node, {
      arquivos: matchedFiles,
      subpastas: matchedSubs,
      totalArquivos: matchedFiles.length + matchedSubs.reduce(function (acc, s) {
        return acc + countNodeFiles(s);
      }, 0)
    });
  }

  // ----------------------------------------------------------------------------
  // RESOLUÇÃO DE ROTA (?bloco=...&pasta=...)
  // ----------------------------------------------------------------------------
  function resolveInitialSelection(blocos) {
    const params = new URLSearchParams(window.location.search);
    const reqBloco = params.get('bloco');
    const reqPasta = params.get('pasta');

    let foundBloco = null;
    let foundPastaId = 'TODOS';

    if (reqPasta) {
      for (let b = 0; b < blocos.length; b++) {
        const pastas = blocos[b].pastas || [];
        for (let p = 0; p < pastas.length; p++) {
          if (pastas[p].id === reqPasta) {
            foundBloco = blocos[b];
            foundPastaId = pastas[p].id;
            break;
          }
        }
        if (foundBloco) break;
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

    state.lockedBloco = Boolean(reqBloco || reqPasta);
    foundBloco = foundBloco || blocos[0];

    if (foundPastaId === 'TODOS' && (!foundBloco.pastas || foundBloco.pastas.length === 1)) {
      foundPastaId = foundBloco.pastas && foundBloco.pastas[0] ? foundBloco.pastas[0].id : 'TODOS';
    }

    state.activeBlocoId = foundBloco.id;
    state.activePastaId = foundPastaId;
  }

  function syncUrlParams() {
    try {
      const url = new URL(window.location.href);
      url.searchParams.set('bloco', state.activeBlocoId);
      if (state.activePastaId && state.activePastaId !== 'TODOS') {
        url.searchParams.set('pasta', state.activePastaId);
      } else {
        url.searchParams.delete('pasta');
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

  function getActivePasta(bloco) {
    if (!bloco || state.activePastaId === 'TODOS') return null;
    const pastas = bloco.pastas || [];
    for (let i = 0; i < pastas.length; i++) {
      if (pastas[i].id === state.activePastaId) return pastas[i];
    }
    return null;
  }

  // ----------------------------------------------------------------------------
  // COMPONENTES DOM PUROS (ZERO innerHTML — XSS-SAFE & SRP < 50 LINHAS)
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

  function createFileInfoLink(arq, folderLabel, displayTitle) {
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

  function createFileRow(arq, folderLabel) {
    const displayTitle = cleanDisplayTitle(arq.nome);
    const li = document.createElement('li');
    li.className = 'file-row';

    li.appendChild(createFileInfoLink(arq, folderLabel, displayTitle));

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

  function shouldExpandSubfolder(subNode, depth) {
    if (Boolean(state.searchQuery)) return true;
    if (ARCHIVED_FOLDER_RE.test(String(subNode.nome || ''))) return false;
    return depth === 1;
  }

  function createSubfolderSummary(subNode) {
    const summary = document.createElement('summary');
    summary.className = 'subfolder-summary';

    const left = document.createElement('div');
    left.className = 'subfolder-summary-left';
    const iconChip = document.createElement('span');
    iconChip.className = 'subfolder-icon-chip';
    iconChip.appendChild(createSvgIcon(ICON_PATHS.FOLDER, 'subfolder-icon'));
    left.appendChild(iconChip);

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

  function createSubfolderDetails(subNode, depth, parentLabel) {
    const details = document.createElement('details');
    details.className = 'subfolder-block depth-' + Math.min(depth, 4);
    details.open = shouldExpandSubfolder(subNode, depth);
    details.appendChild(createSubfolderSummary(subNode));

    const scopedLabel = parentLabel + ' / ' + subNode.nome;
    const files = subNode.arquivos || [];
    const children = subNode.subpastas || [];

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
        ul.appendChild(createFileRow(files[i], scopedLabel));
      }
      details.appendChild(ul);
    }

    if (children.length > 0) {
      const subWrap = document.createElement('div');
      subWrap.className = 'subfolders-wrap';
      for (let j = 0; j < children.length; j++) {
        subWrap.appendChild(createSubfolderDetails(children[j], depth + 1, scopedLabel));
      }
      details.appendChild(subWrap);
    }

    return details;
  }

  function createFolderPanelHeader(node) {
    const head = document.createElement('div');
    head.className = 'folder-panel-head';

    const titleWrap = document.createElement('div');
    titleWrap.className = 'folder-panel-title-wrap';

    const h2 = document.createElement('h2');
    h2.className = 'folder-panel-title';
    h2.textContent = node.nome;
    titleWrap.appendChild(h2);

    const total = countNodeFiles(node);
    const countSpan = document.createElement('span');
    countSpan.className = 'folder-panel-count';
    countSpan.textContent = total === 1 ? '1 arquivo' : total + ' arquivos';
    titleWrap.appendChild(countSpan);

    head.appendChild(titleWrap);

    if (node.driveUrl) {
      const driveLink = document.createElement('a');
      driveLink.className = 'folder-panel-drive';
      driveLink.href = node.driveUrl;
      driveLink.target = '_blank';
      driveLink.rel = 'noopener noreferrer';
      driveLink.textContent = 'Abrir no Drive';
      driveLink.addEventListener('click', function () {
        Core.trackEvent('materiais_click_drive_folder', {
          item_name: node.nome,
          link_url: node.driveUrl
        });
      });
      head.appendChild(driveLink);
    }

    return head;
  }

  function createFolderPanel(node, showPanelHeader) {
    const section = document.createElement('section');
    section.className = 'folder-panel';

    if (showPanelHeader) {
      section.appendChild(createFolderPanelHeader(node));
    }

    const files = node.arquivos || [];
    if (files.length > 0) {
      const ul = document.createElement('ul');
      ul.className = 'file-list';
      for (let i = 0; i < files.length; i++) {
        ul.appendChild(createFileRow(files[i], node.nome));
      }
      section.appendChild(ul);
    }

    const subs = node.subpastas || [];
    if (subs.length > 0) {
      const subWrap = document.createElement('div');
      subWrap.className = 'subfolders-wrap';
      for (let j = 0; j < subs.length; j++) {
        subWrap.appendChild(createSubfolderDetails(subs[j], 1, node.nome));
      }
      section.appendChild(subWrap);
    }

    return section;
  }

  function createFolderPillButton(bloco, item, isSynced) {
    const isActive = state.activePastaId === item.id;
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
      if (state.activePastaId === item.id) return;
      state.activePastaId = item.id;
      syncUrlParams();
      Core.trackEvent('materiais_open_pasta', {
        bloco_id: bloco.id,
        pasta_id: item.id,
        pasta_nome: item.nome
      });
      renderView();
    });

    return btn;
  }

  function renderFolderPills(bloco, isSynced) {
    const pastas = (bloco && bloco.pastas) || [];
    if (pastas.length <= 1) {
      els.foldersSection.classList.add('hidden');
      return;
    }

    els.foldersSection.classList.remove('hidden');
    els.folderFilters.textContent = '';

    const items = [{ id: 'TODOS', nome: 'Todos', count: countBlocoFiles(bloco) }];
    for (let i = 0; i < pastas.length; i++) {
      items.push({
        id: pastas[i].id,
        nome: pastas[i].nome,
        count: countNodeFiles(pastas[i])
      });
    }

    for (let j = 0; j < items.length; j++) {
      els.folderFilters.appendChild(createFolderPillButton(bloco, items[j], isSynced));
    }
  }

  function updateHeaderAndDriveLink(bloco, pastaAtiva, totalUnfilteredFiles, isSynced) {
    els.groupTitle.textContent = bloco.nome;
    document.title = (pastaAtiva ? pastaAtiva.nome + ' — ' : bloco.nome + ' — ') + 'Medhelp';

    if (isSynced && totalUnfilteredFiles > 0) {
      els.filesCounter.textContent =
        totalUnfilteredFiles === 1 ? '1 arquivo' : totalUnfilteredFiles + ' arquivos';
    } else {
      els.filesCounter.textContent = '';
    }

    const targetDriveUrl =
      (pastaAtiva && pastaAtiva.driveUrl) ||
      bloco.driveUrl ||
      (bloco.pastas && bloco.pastas[0] && bloco.pastas[0].driveUrl) ||
      null;
    const targetDriveLabel = (pastaAtiva && pastaAtiva.nome) || bloco.nome;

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
    els.catalogStage.classList.add('hidden');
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

  function collectActiveNodes(bloco, pastaAtiva) {
    if (pastaAtiva) {
      return [{ node: pastaAtiva, showHeader: false }];
    }

    const nodes = [];
    if (Array.isArray(bloco.arquivosRaiz) && bloco.arquivosRaiz.length > 0) {
      nodes.push({
        node: {
          id: bloco.id + '-raiz',
          nome: 'Arquivos Gerais',
          driveUrl: bloco.driveUrl,
          arquivos: bloco.arquivosRaiz,
          subpastas: []
        },
        showHeader: true
      });
    }

    const pastas = bloco.pastas || [];
    for (let i = 0; i < pastas.length; i++) {
      nodes.push({ node: pastas[i], showHeader: pastas.length > 1 });
    }
    return nodes;
  }

  function renderCatalogPanels(rawNodes, pastaAtiva) {
    const normQuery = normalizeSearchText(state.searchQuery);
    els.catalogStage.textContent = '';
    let panelsRendered = 0;

    for (let j = 0; j < rawNodes.length; j++) {
      const entry = rawNodes[j];
      if (countNodeFiles(entry.node) === 0 && !pastaAtiva) continue;

      const filtered = filterFolderTree(entry.node, normQuery);
      if (!filtered || countNodeFiles(filtered) === 0) continue;

      els.catalogStage.appendChild(createFolderPanel(filtered, entry.showHeader));
      panelsRendered++;
    }

    if (panelsRendered === 0 && normQuery) {
      const emptySearch = document.createElement('div');
      emptySearch.className = 'search-empty-box';
      emptySearch.textContent = 'Nenhum arquivo encontrado para "' + state.searchQuery.trim() + '".';
      els.catalogStage.appendChild(emptySearch);
    }
  }

  function renderView() {
    const bloco = getActiveBloco();
    if (!bloco) return;

    const isSynced = Boolean(state.catalogo && state.catalogo.sincronizado);
    const pastaAtiva = getActivePasta(bloco);
    const blocosTabs = (state.catalogo.blocos || []).map(function (b) {
      return { id: b.id, nome: b.nomeCurto || b.nome };
    });

    Core.renderGroupTabs(els.groupTabs, blocosTabs, bloco.id, state.lockedBloco, function (novoBlocoId) {
      state.activeBlocoId = novoBlocoId;
      state.activePastaId = 'TODOS';
      state.searchQuery = '';
      els.searchInput.value = '';
      els.btnClearSearch.classList.add('hidden');
      syncUrlParams();
      renderView();
    });

    renderFolderPills(bloco, isSynced);

    const rawNodes = collectActiveNodes(bloco, pastaAtiva);
    let totalUnfiltered = 0;
    for (let i = 0; i < rawNodes.length; i++) {
      totalUnfiltered += countNodeFiles(rawNodes[i].node);
    }

    const driveTarget = updateHeaderAndDriveLink(bloco, pastaAtiva, totalUnfiltered, isSynced);
    if (!isSynced || totalUnfiltered === 0) {
      renderEmptyOrUnsyncedState(isSynced, driveTarget.label, driveTarget.driveUrl);
      return;
    }

    els.emptyState.classList.add('hidden');
    els.catalogStage.classList.remove('hidden');

    if (totalUnfiltered >= SEARCH_MIN_FILES || Boolean(state.searchQuery)) {
      els.searchWrap.classList.remove('hidden');
    } else {
      els.searchWrap.classList.add('hidden');
    }

    renderCatalogPanels(rawNodes, pastaAtiva);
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
    const activePasta = getActivePasta(activeBloco);
    Core.trackEvent('materiais_open_pasta', {
      bloco_id: state.activeBlocoId,
      pasta_id: state.activePastaId,
      pasta_nome: activePasta ? activePasta.nome : 'Todos'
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
          if (state.activePastaId !== 'TODOS' && !getActivePasta(getActiveBloco())) {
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
