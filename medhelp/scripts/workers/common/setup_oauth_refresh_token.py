#!/usr/bin/env python3
"""
setup_oauth_refresh_token.py — Utilitário local one-shot para gerar `GDRIVE_REFRESH_TOKEN`
e mapear `MEDHELP_FOLDERS_JSON` para os GitHub Secrets da Fase 1 (Decisão D8).

EXECUÇÃO LOCAL (apenas 1 vez na máquina do operador, NUNCA no CI):
  python3 scripts/workers/common/setup_oauth_refresh_token.py
  python3 scripts/workers/common/setup_oauth_refresh_token.py --create-missing-folders --save-env scratch/github_secrets_fase1.env

IMPORTANTE (D8):
  No Google Cloud Console -> APIs & Services -> OAuth consent screen, certifique-se
  de que o Publishing status esteja como **"In production"** (e não "Testing"), para
  que o `GDRIVE_REFRESH_TOKEN` não expire após 7 dias.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

# Permite execução direta via `python3 scripts/workers/common/setup_oauth_refresh_token.py`
_WORKERS_DIR = Path(__file__).resolve().parents[1]
_MEDHELP_ROOT = _WORKERS_DIR.parents[1]
if str(_WORKERS_DIR) not in sys.path:
    sys.path.insert(0, str(_WORKERS_DIR))

from google_auth_oauthlib.flow import InstalledAppFlow  # noqa: E402
from googleapiclient.discovery import build  # noqa: E402

from common.drive_client import DRIVE_SCOPES, DriveClient, TOKEN_URI  # noqa: E402
from common.folders_config import KNOWN_TURMA_DEFAULTS  # noqa: E402

DEFAULT_CLIENT_SECRETS_PATH = _MEDHELP_ROOT / "config" / "gcp-oauth.keys.json"

# Fonte única em common/folders_config.py (IDs âncora de TurmaRouter.js para Fases 1, 2 e 3)
KNOWN_ANCHOR_FOLDERS: dict[str, dict[str, str]] = KNOWN_TURMA_DEFAULTS


def load_oauth_client_credentials(
    client_secrets_path: Path | None,
    client_id: str | None = None,
    client_secret: str | None = None,
) -> tuple[dict[str, Any], str, str]:
    """
    Carrega `(client_config_dict, client_id, client_secret)` a partir de argumentos/env
    ou de um arquivo JSON padrão do Google Cloud (`installed` ou `web`).
    """
    cid = (client_id or os.environ.get("GDRIVE_CLIENT_ID") or "").strip()
    csec = (client_secret or os.environ.get("GDRIVE_CLIENT_SECRET") or "").strip()

    if cid and csec:
        config = {
            "installed": {
                "client_id": cid,
                "client_secret": csec,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": TOKEN_URI,
                "redirect_uris": ["http://localhost"],
            }
        }
        return config, cid, csec

    if client_secrets_path is None or not client_secrets_path.is_file():
        raise FileNotFoundError(
            f"Arquivo OAuth JSON não encontrado em '{client_secrets_path}'. "
            "Passe --client-secrets CAMINHO ou defina --client-id e --client-secret."
        )

    raw = json.loads(client_secrets_path.read_text(encoding="utf-8"))
    section = raw.get("installed") or raw.get("web")
    if not isinstance(section, dict):
        raise ValueError(
            "Formato inválido de OAuth JSON: esperado bloco raiz 'installed' ou 'web'."
        )

    cid = str(section.get("client_id") or "").strip()
    csec = str(section.get("client_secret") or "").strip()
    if not cid or not csec:
        raise ValueError("OAuth JSON não contém 'client_id' e 'client_secret' válidos.")

    # Normaliza como `installed` para o InstalledAppFlow local
    normalized = {
        "installed": {
            "client_id": cid,
            "client_secret": csec,
            "auth_uri": section.get("auth_uri", "https://accounts.google.com/o/oauth2/auth"),
            "token_uri": section.get("token_uri", TOKEN_URI),
            "redirect_uris": section.get("redirect_uris", ["http://localhost"]),
        }
    }
    return normalized, cid, csec


def _discover_tutoria_for_turma(
    drive_client: DriveClient,
    raw_service: Any,
    *,
    sigla: str,
    sufixo: str,
    tutoria_anchor_id: str,
    transcricoes_base_id: str,
    create_missing: bool,
) -> tuple[str, str]:
    """
    Descobre `(tutoria_livros_id, tutoria_saida_id)` para a Fase 3:
      1. Prioridade máxima: sobe ao pai de `transcricoes_base_id` (`Logística - {TURMA}`)
         e procura a pasta irmã `Tutoria - {TURMA}` / `Tutoria` e sua subpasta `saida`.
      2. Fallback: inspeciona `tutoria_anchor_id` (`ID_PASTA_ENTRADA_TUTORIA`).
    """
    livros_id = ""
    saida_id = ""

    if transcricoes_base_id:
        try:
            tr_meta = drive_client.execute_with_retry(
                raw_service.files()
                .get(fileId=transcricoes_base_id, fields="id, name, parents", supportsAllDrives=True)
                .execute,
                f"discover_logistica_parent_{sigla}",
            )
            log_parents = tr_meta.get("parents") or []
            if log_parents:
                logistica_id = str(log_parents[0])
                for cand in (f"Tutoria{sufixo}", f"Tutoria - {sigla}", "Tutoria"):
                    matches = drive_client.find_files_by_name(
                        logistica_id,
                        cand,
                        mime_type="application/vnd.google-apps.folder",
                    )
                    if matches:
                        livros_id = str(matches[0]["id"])
                        break
                if livros_id:
                    saida_id = (
                        drive_client.ensure_subfolder(
                            livros_id,
                            "saida",
                            create_if_missing=create_missing,
                        )
                        or ""
                    )
        except Exception:
            pass

    if not livros_id and tutoria_anchor_id:
        try:
            tut_meta = drive_client.execute_with_retry(
                raw_service.files()
                .get(fileId=tutoria_anchor_id, fields="id, name, parents", supportsAllDrives=True)
                .execute,
                f"discover_tutoria_anchor_{sigla}",
            )
            tut_name = str(tut_meta.get("name") or "").strip().lower()
            tut_parents = tut_meta.get("parents") or []
            if tut_name.startswith(("saida", "saída")) and tut_parents:
                saida_id = saida_id or tutoria_anchor_id
                livros_id = str(tut_parents[0])
            else:
                livros_id = tutoria_anchor_id
                found_saida = drive_client.ensure_subfolder(
                    livros_id,
                    "saida",
                    create_if_missing=create_missing,
                )
                saida_id = saida_id or found_saida or ""
        except Exception:
            pass

    return (
        livros_id or f"PREENCHER_ID_TUTORIA_LIVROS_{sigla}",
        saida_id or tutoria_anchor_id or f"PREENCHER_ID_TUTORIA_SAIDA_{sigla}",
    )


def discover_turma_folders(
    drive_client: DriveClient,
    raw_service: Any,
    *,
    create_missing: bool = False,
) -> dict[str, dict[str, Any]]:
    """
    Descobre os IDs das pastas de Fases 1, 2 e 3 (`PDFs_Premium`, `Arquivados`, `Entrada`,
    `Transcricoes_Medicina`, `Tutoria/Livros` e `Tutoria/saida`) para `MEDHELP_FOLDERS_JSON`.
    """
    folders_map: dict[str, dict[str, Any]] = {}

    for sigla, info in KNOWN_ANCHOR_FOLDERS.items():
        resumos_id = info["resumos_prontos_id"]
        txt_anchor_id = info.get("transcricoes_txt_id", "")
        tutoria_anchor_id = info.get("tutoria_saida_anchor_id", "")
        sufixo = info["sufixo"]
        entry: dict[str, Any] = {
            "monitor": info["monitor"],
            "entrada_audios_id": "",
            "audios_arquivados_id": "",
            "transcricoes_txt_id": txt_anchor_id,
            "resumos_prontos_id": resumos_id,
            "pdfs_premium_id": "",
            "resumos_arquivados_id": "",
            "tutoria_livros_id": "",
            "tutoria_saida_id": "",
        }
        parent_id = ""

        try:
            meta = drive_client.execute_with_retry(
                raw_service.files()
                .get(fileId=resumos_id, fields="id, name, parents", supportsAllDrives=True)
                .execute,
                f"discover_parent_{sigla}",
            )
            parents = meta.get("parents") or []
            if parents:
                parent_id = str(parents[0])
                entry["transcricoes_base_id"] = parent_id

                entrada_id: str | None = None
                for cand_name in (f"Entrada{sufixo}", f"Entrada {sigla}", f"{sigla} - Entrada"):
                    found = drive_client.find_files_by_name(
                        parent_id,
                        cand_name,
                        mime_type="application/vnd.google-apps.folder",
                    )
                    if found:
                        entrada_id = str(found[0]["id"])
                        break
                if not entrada_id and create_missing:
                    entrada_id = drive_client.ensure_subfolder(
                        parent_id,
                        f"Entrada{sufixo}",
                        create_if_missing=True,
                    )

                arq_audios_id: str | None = None
                for cand_name in (
                    f"Audios_Arquivados{sufixo}",
                    f"Audios_Arquivados - {sigla}",
                    f"Audios Arquivados{sufixo}",
                    f"Audios Arquivados - {sigla}",
                ):
                    found_arq = drive_client.find_files_by_name(
                        parent_id,
                        cand_name,
                        mime_type="application/vnd.google-apps.folder",
                    )
                    if found_arq:
                        arq_audios_id = str(found_arq[0]["id"])
                        break
                if not arq_audios_id and create_missing:
                    arq_audios_id = drive_client.ensure_subfolder(
                        parent_id,
                        f"Audios_Arquivados{sufixo}",
                        create_if_missing=True,
                    )

                txt_id = txt_anchor_id or drive_client.ensure_subfolder(
                    parent_id,
                    f"Transcricoes_Medicina{sufixo}",
                    create_if_missing=create_missing,
                )
                pdfs_id = drive_client.ensure_subfolder(
                    parent_id,
                    f"PDFs_Premium{sufixo}",
                    create_if_missing=create_missing,
                )
                arq_id = drive_client.ensure_subfolder(
                    parent_id,
                    f"Arquivados{sufixo}",
                    create_if_missing=create_missing,
                )
                entry["entrada_audios_id"] = entrada_id or f"PREENCHER_ID_ENTRADA_AUDIOS_{sigla}"
                entry["audios_arquivados_id"] = arq_audios_id or ""
                entry["transcricoes_txt_id"] = txt_id or f"PREENCHER_ID_TRANSCRICOES_TXT_{sigla}"
                entry["pdfs_premium_id"] = pdfs_id or f"PREENCHER_ID_PDFS_PREMIUM_{sigla}"
                entry["resumos_arquivados_id"] = arq_id or f"PREENCHER_ID_ARQUIVADOS_MD_{sigla}"
            else:
                entry["entrada_audios_id"] = f"PREENCHER_ID_ENTRADA_AUDIOS_{sigla}"
                entry["transcricoes_txt_id"] = txt_anchor_id or f"PREENCHER_ID_TRANSCRICOES_TXT_{sigla}"
                entry["pdfs_premium_id"] = f"PREENCHER_ID_PDFS_PREMIUM_{sigla}"
                entry["resumos_arquivados_id"] = f"PREENCHER_ID_ARQUIVADOS_MD_{sigla}"
        except Exception as err:
            print(
                f"⚠️  Não foi possível inspecionar automaticamente as pastas de {sigla}: {err}",
                file=sys.stderr,
            )
            entry["entrada_audios_id"] = f"PREENCHER_ID_ENTRADA_AUDIOS_{sigla}"
            entry["transcricoes_txt_id"] = txt_anchor_id or f"PREENCHER_ID_TRANSCRICOES_TXT_{sigla}"
            entry["pdfs_premium_id"] = f"PREENCHER_ID_PDFS_PREMIUM_{sigla}"
            entry["resumos_arquivados_id"] = f"PREENCHER_ID_ARQUIVADOS_MD_{sigla}"

        tut_livros_id, tut_saida_id = _discover_tutoria_for_turma(
            drive_client,
            raw_service,
            sigla=sigla,
            sufixo=sufixo,
            tutoria_anchor_id=tutoria_anchor_id,
            transcricoes_base_id=parent_id,
            create_missing=create_missing,
        )
        entry["tutoria_livros_id"] = tut_livros_id
        entry["tutoria_saida_id"] = tut_saida_id

        folders_map[sigla] = entry

    return folders_map


def write_private_env_file(
    output_path: Path,
    *,
    client_id: str,
    client_secret: str,
    refresh_token: str,
    folders_map: dict[str, Any] | None,
) -> None:
    """Grava arquivo `.env` local com permissão restrita `0600` (apenas leitura pelo dono)."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Arquivo local temporário — NÃO VERSIONAR NO GIT",
        f"GDRIVE_CLIENT_ID={client_id}",
        f"GDRIVE_CLIENT_SECRET={client_secret}",
        f"GDRIVE_REFRESH_TOKEN={refresh_token}",
    ]
    if folders_map is not None:
        compact_json = json.dumps(folders_map, ensure_ascii=False, separators=(",", ":"))
        lines.append(f"MEDHELP_FOLDERS_JSON='{compact_json}'")

    fd = os.open(str(output_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.chmod(output_path, 0o600)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Gera GDRIVE_REFRESH_TOKEN (OAuth2 pessoal) e MEDHELP_FOLDERS_JSON para o GitHub Actions."
    )
    parser.add_argument(
        "--client-secrets",
        type=Path,
        default=DEFAULT_CLIENT_SECRETS_PATH,
        help=f"Caminho para o JSON OAuth2 Desktop do GCP (padrão: {DEFAULT_CLIENT_SECRETS_PATH})",
    )
    parser.add_argument("--client-id", help="OAuth2 Client ID (alternativa ao arquivo JSON)")
    parser.add_argument("--client-secret", help="OAuth2 Client Secret (alternativa ao arquivo JSON)")
    parser.add_argument(
        "--port",
        type=int,
        default=0,
        help="Porta local para callback OAuth2 (0 = escolhe porta livre automaticamente)",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Não tentar abrir o navegador automaticamente (exibe apenas a URL no terminal)",
    )
    parser.add_argument(
        "--no-discover-folders",
        action="store_true",
        help="Pular descoberta automática dos IDs de pastas UNDB/CEUMA para MEDHELP_FOLDERS_JSON",
    )
    parser.add_argument(
        "--create-missing-folders",
        action="store_true",
        help="Criar automaticamente subpastas PDFs_Premium / Arquivados caso ainda não existam",
    )
    parser.add_argument(
        "--save-env",
        type=Path,
        default=None,
        help="Salvar os segredos gerados em um arquivo local com permissão 0600 (ex.: scratch/github_secrets_fase1.env)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    client_config, client_id, client_secret = load_oauth_client_credentials(
        args.client_secrets,
        client_id=args.client_id,
        client_secret=args.client_secret,
    )

    print("🔐 Iniciando autorização OAuth2 pessoal para Google Drive (escopo: drive)...")
    print("   Dica (Decisão D8): confirme no GCP Console que o OAuth Consent Screen está 'In production'.\n")

    flow = InstalledAppFlow.from_client_config(client_config, scopes=DRIVE_SCOPES)
    creds = flow.run_local_server(
        port=args.port,
        open_browser=not args.no_browser,
        access_type="offline",
        prompt="consent",
    )

    refresh_token = (creds.refresh_token or "").strip()
    if not refresh_token:
        print(
            "❌ O Google não retornou refresh_token. Revogue o acesso anterior em "
            "https://myaccount.google.com/permissions e execute novamente.",
            file=sys.stderr,
        )
        return 1

    # Smoke test de conectividade real com a Drive API v3
    service = build("drive", "v3", credentials=creds, cache_discovery=False)
    drive_client = DriveClient(service)
    about = drive_client.get_about_user()
    user_info = about.get("user", {})
    print(
        f"✅ OAuth2 validado com sucesso para: "
        f"{user_info.get('displayName', 'Usuário')} <{user_info.get('emailAddress', '')}>\n"
    )

    folders_map: dict[str, Any] | None = None
    if not args.no_discover_folders:
        print("📂 Descobrindo pastas UNDB / CEUMA para montar MEDHELP_FOLDERS_JSON...")
        folders_map = discover_turma_folders(
            drive_client,
            service,
            create_missing=args.create_missing_folders,
        )

    if args.save_env:
        write_private_env_file(
            args.save_env,
            client_id=client_id,
            client_secret=client_secret,
            refresh_token=refresh_token,
            folders_map=folders_map,
        )
        print(f"💾 Segredos salvos com permissão 0600 em: {args.save_env}\n")

    print("=" * 72)
    print("CADASTRE OS SEGUINTES REPOSITORY SECRETS EM:")
    print("https://github.com/gabrieltrovao12/Medhelp/settings/secrets/actions")
    print("=" * 72)
    print(f"\n[1] GDRIVE_CLIENT_ID\n{client_id}")
    print(f"\n[2] GDRIVE_CLIENT_SECRET\n{client_secret}")
    print(f"\n[3] GDRIVE_REFRESH_TOKEN\n{refresh_token}")
    if folders_map is not None:
        print("\n[4] MEDHELP_FOLDERS_JSON")
        print(json.dumps(folders_map, ensure_ascii=False, indent=2))
    print("\n" + "=" * 72)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
