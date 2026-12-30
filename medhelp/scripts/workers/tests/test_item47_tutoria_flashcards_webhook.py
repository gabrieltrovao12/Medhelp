#!/usr/bin/env python3
"""
test_item47_tutoria_flashcards_webhook.py — Testes unitários e E2E do Item 47:
  1. Cliente DRY `common/gas_webhook.py`: redirect `HTTP 302 -> GET` do Apps Script,
     retry com Exponential Backoff em `503`/transporte, rejeição `status: "erro"` e blindagem D9.
  2. Orquestração `tutoria_worker.py` (`run_tutoria_session`):
     - `modo=preview`: nunca dispara webhook.
     - `modo=gerar` na pasta oficial `tutoria_saida_id`: dispara `modo="tutoria"`, `turma="UNDB"`
       e registra o badge `⚡ Flashcards de Tutoria` no `PREVIEW.md` privado.
     - `modo=gerar` com `pasta_saida="local"`: pula webhook (`pulado_saida_local`).
     - `modo=gerar` com `dry_run=True` ou `disparar_flashcards=False` (`--sem-webhook-flashcards` / frontmatter): pula webhook.
     - `modo=gerar` com falha persistente do webhook (`HTTP 500`): fail-safe (não derruba o job,
       mantém PDFs salvos no Drive e registra `falha_fallback_6h` no `PREVIEW.md`).
  3. Integridade do workflow `/.github/workflows/tutoria_pbl.yml`: preserva teto de `<= 10` inputs
     do GitHub Actions e injeta `GAS_WEBHOOK_FLASHCARDS_URL`, `WEBHOOK_SECRET` e `WEBHOOK_FLASHCARDS_SECRET`.
"""

from __future__ import annotations

import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

import httpx
import yaml

WORKERS_DIR = Path(__file__).resolve().parents[1]
MEDHELP_ROOT = WORKERS_DIR.parents[1]
GIT_ROOT = MEDHELP_ROOT.parent
if str(WORKERS_DIR) not in sys.path:
    sys.path.insert(0, str(WORKERS_DIR))

import tutoria_worker as tw  # noqa: E402
from common import drive_client as dc_mod  # noqa: E402
from common import gas_webhook as gw_mod  # noqa: E402
from common import log_guard as lg_mod  # noqa: E402
from tests.test_fase3_tutoria_worker import (  # noqa: E402
    FakeDriveServicePhase3,
    _FakeMediaIoBaseDownload,
    _make_synthetic_book_pdf,
)


class Item47TutoriaFlashcardsWebhookTests(unittest.TestCase):
    def setUp(self) -> None:
        self._dl_patcher = mock.patch.object(
            dc_mod,
            "MediaIoBaseDownload",
            _FakeMediaIoBaseDownload,
        )
        self._dl_patcher.start()

    def tearDown(self) -> None:
        self._dl_patcher.stop()

    def test_trigger_gas_webhook_redirect_302_retry_and_d9_masking(self) -> None:
        self.assertIn("GAS_WEBHOOK_FLASHCARDS_URL", lg_mod.DEFAULT_SECRET_ENV_KEYS)
        self.assertIn("WEBHOOK_FLASHCARDS_SECRET", lg_mod.DEFAULT_SECRET_ENV_KEYS)

        log_stream = io.StringIO()
        logger = lg_mod.configure_safe_logging(stream=log_stream, logger_name="medhelp.test.item47.wh")

        webhook_url = "https://script.google.com/macros/s/AKfycbSecretTutoriaWh47/exec"
        echo_url = "https://script.googleusercontent.com/macros/echo?user_content_key=EchoKey47Secret"
        secret_token = "TutoriaSecretToken47_XYZ"

        attempts = 0
        received_payloads: list[dict] = []

        def handler(req: httpx.Request) -> httpx.Response:
            nonlocal attempts
            if str(req.url) == webhook_url:
                attempts += 1
                self.assertEqual(req.method, "POST")
                received_payloads.append(json.loads(req.content.decode("utf-8")))
                if attempts == 1:
                    return httpx.Response(503, text="Service Unavailable")
                return httpx.Response(302, headers={"Location": echo_url})
            if str(req.url) == echo_url:
                self.assertEqual(req.method, "GET")
                return httpx.Response(
                    200,
                    json={"status": "agendado", "pipeline": "tutoria", "turma": "CEUMA"},
                )
            return httpx.Response(404)

        sleeps: list[float] = []
        with httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True) as client:
            ok = tw.acionar_webhook_flashcards_tutoria(
                webhook_url,
                turma="ceuma",
                webhook_secret=secret_token,
                http_client=client,
                max_retries=3,
                base_delay=0.1,
                sleep_fn=sleeps.append,
                logger=logger,
            )

        self.assertTrue(ok)
        self.assertEqual(attempts, 2)
        self.assertEqual(len(sleeps), 1)
        self.assertEqual(
            received_payloads[-1],
            {
                "origem": "github-actions-tutoria",
                "modo": "tutoria",
                "turma": "CEUMA",
                "token": secret_token,
            },
        )

        # URL vazia retorna False sem quebrar
        self.assertFalse(
            tw.acionar_webhook_flashcards_tutoria("", turma="UNDB", logger=logger)
        )

        # Status de rejeição ("erro") retorna False imediatamente sem retry desnecessário
        reject_calls = 0

        def reject_handler(_req: httpx.Request) -> httpx.Response:
            nonlocal reject_calls
            reject_calls += 1
            return httpx.Response(200, json={"status": "erro", "mensagem": "Não autorizado."})

        with httpx.Client(transport=httpx.MockTransport(reject_handler)) as reject_client:
            self.assertFalse(
                gw_mod.trigger_gas_webhook(
                    webhook_url,
                    target_label="medhelp-flashcards (tutoria)",
                    env_var_hint="GAS_WEBHOOK_FLASHCARDS_URL",
                    origem="github-actions-tutoria",
                    http_client=reject_client,
                    logger=logger,
                )
            )
        self.assertEqual(reject_calls, 1)

        # Auditoria D9 rigorosa
        logs_txt = log_stream.getvalue()
        for forbidden in (
            "AKfycbSecretTutoriaWh47",
            "EchoKey47Secret",
            secret_token,
            "script.google.com",
            "script.googleusercontent.com",
        ):
            self.assertNotIn(forbidden, logs_txt)

    def _build_fixture_drive(self) -> tuple[FakeDriveServicePhase3, dc_mod.DriveClient, str, str, str]:
        svc = FakeDriveServicePhase3()
        lib_id = svc.add_item(
            name="Tutoria - UNDB",
            parent_id="",
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1TutoriaLibItem47UNDB0001",
        )
        saida_id = svc.add_item(
            name="saida",
            parent_id=lib_id,
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1TutoriaSaidaItem47UNDB02",
        )
        sess_id = svc.add_item(
            name="Problema 07",
            parent_id=lib_id,
            mime_type=dc_mod.FOLDER_MIME_TYPE,
            file_id="1TutoriaSessItem47UNDB003",
        )
        svc.add_item(
            name="Guyton_Fisiologia_14ed.pdf",
            parent_id=lib_id,
            mime_type="application/pdf",
            content=_make_synthetic_book_pdf(6, book_label="Guyton"),
        )
        cfg_json = [
            {
                "objetivo": "01",
                "titulo": "Fisiologia da Dor Nociceptiva",
                "pergunta_completa": "Como ocorre a transdução nociceptiva periférica?",
                "subtopicos": ["Nociceptores A-delta e C", "Mediadores inflamatórios", "Corno dorsal"],
                "cortes": [
                    {
                        "arquivo": "Guyton_Fisiologia_14ed.pdf",
                        "capitulo": "Capítulo 49: Sensibilidades Somáticas",
                        "secao": "Dor Rápida e Lenta",
                        "paginas": [2, 3],
                        "paginas_originais": [2, 3],
                        "pagina_do_leitor": True,
                        "documento_completo": False,
                    }
                ],
            }
        ]
        svc.add_item(
            name="config.json",
            parent_id=sess_id,
            mime_type="application/json",
            content=json.dumps(cfg_json, ensure_ascii=False).encode("utf-8"),
        )
        folders_json = json.dumps(
            {
                "UNDB": {
                    "monitor": "João Gabriel R. Trovão",
                    "tutoria_base_id": lib_id,
                    "tutoria_livros_id": lib_id,
                    "tutoria_saida_id": saida_id,
                }
            }
        )
        drive_client = dc_mod.DriveClient(svc, base_delay=0.0, sleep_fn=lambda _: None)
        return svc, drive_client, folders_json, sess_id, saida_id

    def test_tutoria_gerar_webhook_conditions_and_fail_safe_behavior(self) -> None:
        _, drive_client, folders_json, sess_id, saida_id = self._build_fixture_drive()

        webhook_url = "https://script.google.com/macros/s/AKfycbItem47ProdDeploy/exec"
        webhook_secret = "SecretItem47Token"
        wh_calls: list[dict] = []

        def ok_wh_handler(req: httpx.Request) -> httpx.Response:
            wh_calls.append(json.loads(req.content.decode("utf-8")))
            return httpx.Response(200, json={"status": "agendado", "pipeline": "tutoria"})

        with httpx.Client(transport=httpx.MockTransport(ok_wh_handler)) as wh_http:
            # 1. modo=preview -> NUNCA dispara webhook
            res_prev = tw.run_tutoria_session(
                tw.SessionParameters(
                    turma="UNDB",
                    modo="preview",
                    pasta_sessao="Problema 07",
                    curar_videos=False,
                ),
                drive_client=drive_client,
                raw_folders_json=folders_json,
                flashcards_webhook_url=webhook_url,
                flashcards_webhook_secret=webhook_secret,
                webhook_http_client=wh_http,
                sleep_fn=lambda _: None,
            )
            self.assertEqual(len(wh_calls), 0)
            self.assertFalse(res_prev.flashcards_webhook_disparado)
            self.assertEqual(res_prev.flashcards_webhook_status, "")

            # 2. modo=gerar com dry_run=True -> pula webhook
            res_dry = tw.run_tutoria_session(
                tw.SessionParameters(
                    turma="UNDB",
                    modo="gerar",
                    pasta_sessao="Problema 07",
                    curar_videos=False,
                    dry_run=True,
                ),
                drive_client=drive_client,
                raw_folders_json=folders_json,
                flashcards_webhook_url=webhook_url,
                flashcards_webhook_secret=webhook_secret,
                webhook_http_client=wh_http,
                sleep_fn=lambda _: None,
            )
            self.assertEqual(len(wh_calls), 0)
            self.assertFalse(res_dry.flashcards_webhook_disparado)
            self.assertEqual(res_dry.flashcards_webhook_status, "pulado_dry_run")

            # 3. modo=gerar padrão (saída oficial tutoria_saida_id + gerar_pdf_completo=True) -> DISPARA!
            res_ok = tw.run_tutoria_session(
                tw.SessionParameters(
                    turma="UNDB",
                    modo="gerar",
                    pasta_sessao="Problema 07",
                    problema_nome="Problema 07",
                    curar_videos=False,
                    gerar_pdf_completo=True,
                ),
                drive_client=drive_client,
                raw_folders_json=folders_json,
                flashcards_webhook_url=webhook_url,
                flashcards_webhook_secret=webhook_secret,
                webhook_http_client=wh_http,
                sleep_fn=lambda _: None,
            )
            self.assertEqual(len(wh_calls), 1)
            self.assertEqual(
                wh_calls[0],
                {
                    "origem": "github-actions-tutoria",
                    "modo": "tutoria",
                    "turma": "UNDB",
                    "token": webhook_secret,
                },
            )
            self.assertTrue(res_ok.flashcards_webhook_disparado)
            self.assertEqual(res_ok.flashcards_webhook_status, "agendado")
            self.assertIn("Acionado imediatamente via webhook", res_ok.preview_markdown)

            # Confirma que o PREVIEW.md salvo na sessão do Drive reflete o disparo!
            preview_saved = drive_client.find_files_by_name(sess_id, "PREVIEW.md")
            self.assertEqual(len(preview_saved), 1)
            self.assertIn(
                "Acionado imediatamente via webhook",
                drive_client.read_text_file(preview_saved[0]["id"]),
            )
            pdfs_na_saida = drive_client.list_files(saida_id, name_suffix=".pdf")
            self.assertEqual(len(pdfs_na_saida), 2)  # Objetivo 01.pdf + Problema 07 — Completo.pdf

            # 4. modo=gerar com pasta_saida="local" -> pula webhook (saída isolada fora da pasta monitorada)
            res_local = tw.run_tutoria_session(
                tw.SessionParameters(
                    turma="UNDB",
                    modo="gerar",
                    pasta_sessao="Problema 07",
                    pasta_saida="local",
                    curar_videos=False,
                ),
                drive_client=drive_client,
                raw_folders_json=folders_json,
                flashcards_webhook_url=webhook_url,
                flashcards_webhook_secret=webhook_secret,
                webhook_http_client=wh_http,
                sleep_fn=lambda _: None,
            )
            self.assertEqual(len(wh_calls), 1)  # não incrementou
            self.assertFalse(res_local.flashcards_webhook_disparado)
            self.assertEqual(res_local.flashcards_webhook_status, "pulado_saida_local")
            self.assertIn("pasta_saida isolada", res_local.preview_markdown)

            # 5. Opt-out explícito via CLI (--sem-webhook-flashcards / disparar_flashcards=False com --pasta-saida global)
            cli_params, cli_ov = tw.build_session_params_from_cli_and_env(
                [
                    "--turma",
                    "UNDB",
                    "--modo",
                    "gerar",
                    "--pasta-sessao",
                    "Problema 07",
                    "--pasta-saida",
                    "global",
                    "--sem-webhook-flashcards",
                ],
                env={},
            )
            self.assertFalse(cli_params.disparar_flashcards)
            res_optout = tw.run_tutoria_session(
                cli_params,
                drive_client=drive_client,
                raw_folders_json=folders_json,
                flashcards_webhook_url=webhook_url,
                flashcards_webhook_secret=webhook_secret,
                webhook_http_client=wh_http,
                explicit_overrides=cli_ov,
                sleep_fn=lambda _: None,
            )
            self.assertEqual(len(wh_calls), 1)  # nenhuma nova chamada!
            self.assertFalse(res_optout.flashcards_webhook_disparado)
            self.assertEqual(res_optout.flashcards_webhook_status, "pulado_desativado")

        # 6. Fail-safe: se o webhook do GAS falhar com HTTP 500 persistente, NÃO falha o job!
        def broken_wh_handler(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(500, text="Internal Server Error")

        with httpx.Client(transport=httpx.MockTransport(broken_wh_handler)) as broken_http:
            res_failsafe = tw.run_tutoria_session(
                tw.SessionParameters(
                    turma="UNDB",
                    modo="gerar",
                    pasta_sessao="Problema 07",
                    pasta_saida="global",
                    curar_videos=False,
                ),
                drive_client=drive_client,
                raw_folders_json=folders_json,
                flashcards_webhook_url=webhook_url,
                flashcards_webhook_secret=webhook_secret,
                webhook_http_client=broken_http,
                sleep_fn=lambda _: None,
            )
        self.assertIn("Objetivo 01.pdf", res_failsafe.pdfs_gerados)
        self.assertFalse(res_failsafe.flashcards_webhook_disparado)
        self.assertEqual(res_failsafe.flashcards_webhook_status, "falha_fallback_6h")
        self.assertIn("relógio de 6h processará os cards", res_failsafe.preview_markdown)

    def test_frontmatter_disparar_flashcards_alias_and_workflow_yaml_10_input_cap(self) -> None:
        fm, body = tw.extract_roteiro_frontmatter(
            "---\nproblema: Problema 08\nflashcards: false\n---\n🎯 OBJETIVO 01: Teste\n"
        )
        self.assertEqual(fm.get("problema_nome"), "Problema 08")
        self.assertIs(fm.get("disparar_flashcards"), False)
        self.assertIn("OBJETIVO 01", body)

        wf_path = GIT_ROOT / ".github" / "workflows" / "tutoria_pbl.yml"
        parsed_wf = yaml.safe_load(wf_path.read_text(encoding="utf-8"))
        # Em PyYAML 1.1, a chave 'on' pode ser parseada como True (bool) ou 'on' (str)
        on_block = parsed_wf.get("on") or parsed_wf.get(True)
        inputs_dict = on_block["workflow_dispatch"]["inputs"]
        self.assertLessEqual(
            len(inputs_dict),
            10,
            "GitHub Actions rejeita workflow_dispatch com mais de 10 inputs!",
        )

        step_envs = parsed_wf["jobs"]["orquestrar-tutoria"]["steps"][-1]["env"]
        self.assertIn("GAS_WEBHOOK_FLASHCARDS_URL", step_envs)
        self.assertIn("WEBHOOK_SECRET", step_envs)
        self.assertIn("WEBHOOK_FLASHCARDS_SECRET", step_envs)

    def test_whitespace_flashcards_secret_falls_back_to_webhook_secret_and_diagnoses_404(self) -> None:
        _, drive_client, folders_json, _, _ = self._build_fixture_drive()
        received_tokens: list[str] = []

        def capture_handler(req: httpx.Request) -> httpx.Response:
            body = json.loads(req.content.decode("utf-8"))
            received_tokens.append(str(body.get("token") or ""))
            return httpx.Response(200, json={"status": "agendado", "pipeline": "tutoria"})

        env_override = {
            "GAS_WEBHOOK_FLASHCARDS_URL": "https://script.google.com/macros/s/AKfycbWhitespaceTest47/exec",
            "WEBHOOK_FLASHCARDS_SECRET": "   ",
            "WEBHOOK_SECRET": "FallbackGlobalSecret47",
        }
        with mock.patch.dict("os.environ", env_override, clear=False):
            with httpx.Client(transport=httpx.MockTransport(capture_handler)) as wh_http:
                res = tw.run_tutoria_session(
                    tw.SessionParameters(
                        turma="UNDB",
                        modo="gerar",
                        pasta_sessao="Problema 07",
                        curar_videos=False,
                    ),
                    drive_client=drive_client,
                    raw_folders_json=folders_json,
                    webhook_http_client=wh_http,
                    sleep_fn=lambda _: None,
                )
        self.assertTrue(res.flashcards_webhook_disparado)
        self.assertEqual(received_tokens, ["FallbackGlobalSecret47"])

        # Diagnóstico D9-safe para HTTP 404 (manifesto webapp ausente)
        log_stream = io.StringIO()
        logger = lg_mod.configure_safe_logging(stream=log_stream, logger_name="medhelp.test.item47.404")
        with httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(404))) as c404:
            ok_404 = gw_mod.trigger_gas_webhook(
                "https://script.google.com/macros/s/AKfycbMissingWebapp47/exec",
                target_label="medhelp-flashcards (tutoria)",
                env_var_hint="GAS_WEBHOOK_FLASHCARDS_URL",
                origem="github-actions-tutoria",
                http_client=c404,
                logger=logger,
            )
        self.assertFalse(ok_404)
        self.assertIn("appsscript.json", log_stream.getvalue())
        self.assertNotIn("AKfycbMissingWebapp47", log_stream.getvalue())


if __name__ == "__main__":
    unittest.main()
