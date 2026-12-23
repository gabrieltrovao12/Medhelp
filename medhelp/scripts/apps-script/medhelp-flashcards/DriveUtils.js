// ============================================================
// SERVIÇOS E UTILITÁRIOS DO GOOGLE DRIVE
// ============================================================

const DriveUtils = {
  _folderCache: {},

  /**
   * Obtém pasta por ID com cache em memória durante a execução.
   * @param {string} folderId
   * @returns {GoogleAppsScript.Drive.Folder}
   */
  obterPastaCacheada: function(folderId) {
    if (!this._folderCache[folderId]) {
      this._folderCache[folderId] = DriveApp.getFolderById(folderId);
    }
    return this._folderCache[folderId];
  },

  /**
   * Obtém os arquivos recentes de uma pasta utilizando busca indexada no Drive
   * (`searchFiles`) para evitar varredura linear à medida que a pasta cresce.
   *
   * @param {string} folderId - ID da pasta a escanear
   * @returns {GoogleAppsScript.Drive.File[]}
   */
  getArquivosRecentes: function(folderId) {
    const folder = this.obterPastaCacheada(folderId);
    const limiteMs = CONFIG.HORAS_RECENTES * 60 * 60 * 1000;
    const limiteDate = new Date(Date.now() - limiteMs);
    const isoCutoff = limiteDate.toISOString();
    const recentes = [];

    try {
      const files = folder.searchFiles(`modifiedDate > '${isoCutoff}' and trashed = false`);
      while (files.hasNext()) {
        recentes.push(files.next());
      }
      return recentes;
    } catch (e) {
      // Fallback defensivo caso searchFiles não esteja disponível ou falhe
      console.warn(`[DRIVE] Fallback para varredura linear em ${folderId}: ${e.message}`);
      const files = folder.getFiles();
      while (files.hasNext()) {
        const file = files.next();
        if (file.isTrashed()) continue;
        const dataMaisRecente = Math.max(file.getDateCreated().getTime(), file.getLastUpdated().getTime());
        if (dataMaisRecente >= limiteDate.getTime()) {
          recentes.push(file);
        }
      }
      return recentes;
    }
  },

  /**
   * Fonte única de verdade para resolver a pasta/subpasta de destino de um flashcard.
   * Evita criar subpastas redundantes quando disciplina coincide com categoria ou é 'Geral'.
   *
   * @param {string} nomePasta     - Nome da subpasta (ex: disciplina)
   * @param {string} categoria     - Categoria do flashcard (ex: 'TFC', 'Tutoria')
   * @param {string} idPastaRaiz   - ID da pasta raiz (vem do TurmaRouter)
   * @param {boolean} [criarSeAusente=true] - Se false, retorna null caso a subpasta ainda não exista
   * @returns {GoogleAppsScript.Drive.Folder|null}
   */
  resolveDestinoFolder: function(nomePasta, categoria, idPastaRaiz, criarSeAusente) {
    const shouldCreate = criarSeAusente !== false;
    const pastaRaiz = this.obterPastaCacheada(idPastaRaiz);

    if (!nomePasta ||
        nomePasta.toLowerCase() === 'geral' ||
        (categoria && nomePasta.toLowerCase() === categoria.toLowerCase())) {
      return pastaRaiz;
    }

    const cacheKey = `${idPastaRaiz}::${nomePasta}`;
    if (this._folderCache[cacheKey]) {
      return this._folderCache[cacheKey];
    }

    const subpastas = pastaRaiz.getFoldersByName(nomePasta);
    if (subpastas.hasNext()) {
      const encontrada = subpastas.next();
      this._folderCache[cacheKey] = encontrada;
      return encontrada;
    }

    if (!shouldCreate) return null;

    const criada = pastaRaiz.createFolder(nomePasta);
    this._folderCache[cacheKey] = criada;
    return criada;
  },

  /** Alias mantido por compatibilidade */
  obterOuCriarSubpastaById: function(nomePasta, categoria, idPastaRaiz) {
    return this.resolveDestinoFolder(nomePasta, categoria, idPastaRaiz, true);
  },

  /**
   * Verifica se um arquivo já existe na pasta de destino resolvida (sem criar subpasta
   * desnecessariamente) e também na pasta raiz legada (evitando duplicar arquivos
   * salvos antes da correção de subpastas).
   *
   * @param {string} nomeDestino
   * @param {string} subpastaNome
   * @param {string} categoria
   * @param {string} idPastaRaiz
   * @returns {GoogleAppsScript.Drive.File|null}
   */
  checkArquivoExistente: function(nomeDestino, subpastaNome, categoria, idPastaRaiz) {
    const pastaDestino = this.resolveDestinoFolder(subpastaNome, categoria, idPastaRaiz, false);
    if (pastaDestino) {
      const arquivos = pastaDestino.getFilesByName(nomeDestino);
      while (arquivos.hasNext()) {
        const f = arquivos.next();
        if (!f.isTrashed()) return f;
      }
    }

    // Checagem retrocompatível na pasta raiz caso exista arquivo legado antes das subpastas
    const pastaRaiz = this.obterPastaCacheada(idPastaRaiz);
    if (!pastaDestino || pastaDestino.getId() !== pastaRaiz.getId()) {
      const arquivosRaiz = pastaRaiz.getFilesByName(nomeDestino);
      while (arquivosRaiz.hasNext()) {
        const f = arquivosRaiz.next();
        if (!f.isTrashed()) return f;
      }
    }

    return null;
  },

  /**
   * Salva um arquivo Markdown na pasta/subpasta de destino correta (bi-turma).
   * Se o arquivo já existir na pasta resolvida, atualiza o conteúdo sem duplicar.
   *
   * @param {string} nomeDestino    - Nome do arquivo (ex: "TFC - Fisiologia - Flashcards.md")
   * @param {string} content        - Conteúdo higienizado dos flashcards gerados
   * @param {string} subpastaNome   - Nome da subpasta (disciplina)
   * @param {string} metaDataHeader - Linha de metadado (fonte original)
   * @param {string} idPastaRaiz    - ID da pasta raiz de destino (vem do TurmaRouter)
   * @param {string} [categoria=''] - Categoria do material para evitar subpasta redundante
   * @param {Object} [opts]         - Metadados opcionais (ex: { totalCards: 14 })
   * @returns {GoogleAppsScript.Drive.File}
   */
  saveMarkdownToFolder: function(nomeDestino, content, subpastaNome, metaDataHeader, idPastaRaiz, categoria, opts) {
    const folder = this.resolveDestinoFolder(subpastaNome, categoria || '', idPastaRaiz, true);
    const dataStr = Utilities.formatDate(new Date(), Session.getScriptTimeZone(), 'dd/MM/yyyy HH:mm:ss');
    const grupoPortal = NamingUtils.mapearGrupoPortal(categoria);

    const linhasMeta = [
      `# ${nomeDestino.replace(/\.md$/i, '')}`,
      ``,
      `> **Grupo Portal:** ${grupoPortal}`,
      `> **Disciplina/Tema:** ${subpastaNome}`,
      `> **Gerado em:** ${dataStr}`
    ];

    if (opts && typeof opts.totalCards === 'number') {
      linhasMeta.push(`> **Cards Gerados:** ${opts.totalCards}`);
    }
    if (metaDataHeader) {
      linhasMeta.push(metaDataHeader);
    }

    const cabecalho = linhasMeta.concat([``, `---`, ``]).join('\n');
    const conteudoCompleto = cabecalho + content;
    const existentes = folder.getFilesByName(nomeDestino);
    while (existentes.hasNext()) {
      const existente = existentes.next();
      if (!existente.isTrashed()) {
        existente.setContent(conteudoCompleto);
        return existente;
      }
    }

    return folder.createFile(nomeDestino, conteudoCompleto, MimeType.PLAIN_TEXT);
  }
};
