# Medhelp — Catálogo Espelhado do Google Drive (`medhelp-catalogo-drive`)

Projeto Google Apps Script responsável por espelhar automaticamente os metadados das pastas do Google Drive para o arquivo estático `assets/data/materiais-data.json` no GitHub Pages (`gabrieltrovao12/Medhelp`), mantendo **100% da proteção de acesso no Google Drive** e **0 ms de carregamento** para os alunos.

## Arquitetura dos Arquivos

- `appsscript.json` — Manifesto V8 (`America/Sao_Paulo`) com escopo de menor privilégio (`drive.readonly`).
- `Config.js` — Mapa dos 4 blocos e 10 subpastas do portal, filtros (`_` e `.`) e destino no GitHub.
- `DriveScanner.js` — Varredura recursiva (até 4 níveis), resolução anti-ciclo de atalhos, ordenação natural `pt-BR`, URLs limpas de Abrir/Baixar e hash SHA-256 canônico.
- `GitHubPublisher.js` — Cliente GitHub Contents API com *Exponential Backoff + Full Jitter*, Base64 UTF-8 e resolução automática de `HTTP 409`.
- `Main.js` — Orquestração com `LockService`, parada preventiva aos 4.5 min (*Daisy-Chain*), alerta por e-mail com *cooldown* de 12h, `diagnosticarConexao()` e `instalarTriggerCatalogo()`.

## Ativação em 4 Passos (5 minutos)

1. **Gerar o Fine-Grained Token no GitHub:**
   - Acesse **GitHub → Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**.
   - **Repository access:** *Only select repositories* → selecione `gabrieltrovao12/Medhelp`.
   - **Permissions → Repository permissions:** marque apenas **Contents: Read and write** (nenhuma outra permissão é necessária).
   - Gere e copie o token (`github_pat_...`).
2. **Criar/subir o projeto no Google Apps Script:**
   - Crie um novo projeto em `script.google.com` (na conta Google principal do Medhelp) ou vincule via `clasp create --title "Medhelp - Catalogo Drive" --type standalone` dentro desta pasta e rode `clasp push`.
3. **Salvar o token em Propriedades do Script (nunca no código):**
   - No Apps Script, abra **Configurações do Projeto (ícone de engrenagem) → Propriedades do script → Adicionar propriedade**:
     - Propriedade: `GITHUB_TOKEN`
     - Valor: *(cole o token gerado no passo 1)*
4. **Validar e ativar o gatilho:**
   - No editor do Apps Script, selecione e execute `diagnosticarConexao` (autorize a leitura na 1ª vez e confira o log `13 pastas verificadas + GitHub OK`).
   - Execute `forcarSincronizacaoCatalogo` para publicar a 1ª listagem real imediatamente.
   - Execute `instalarTriggerCatalogo` para deixar a sincronização automática rodando sozinha a cada 15 minutos.

## Dicas Operacionais

- **Ocultar rascunhos no Drive:** qualquer arquivo ou subpasta cujo nome comece com `_` ou `.` (ex.: `_rascunho.pdf` ou `_antigos`) é ignorado automaticamente pelo catálogo.
- **Zero commits inúteis:** se nenhum arquivo mudou no Drive, o hash SHA-256 permanece igual e o script encerra em poucos segundos sem chamar a API do GitHub.
