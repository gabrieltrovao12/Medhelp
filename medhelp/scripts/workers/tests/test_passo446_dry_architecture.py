#!/usr/bin/env python3
"""
test_passo446_dry_architecture.py — Testes unitários da Refatoração Estrutural DRY (Passo 44.6).

Valida:
  1. `common/gemini_client.py`: fonte única de modelos Flash, herança `BaseGeminiFlashClient`,
     `GeminiApiFatalError(SafeDiagnosticError)`, circuit-breaker 404, `TypeAdapter` e abort 401/403.
  2. `common/folders_config.py`: fonte única `KNOWN_TURMA_DEFAULTS`, `pick_first_id`,
     `parse_folders_json_dict`, `resolve_target_turmas`, `parse_bool_flag`, `parse_drive_rfc3339`.
  3. Decomposição `tutoria/*`: importação acíclica dos 6 submódulos, enxugamento de `tutoria_worker.py`
     e retrocompatibilidade integral de `python3 -m tutoria_worker --help` e símbolos exportados.
"""

from __future__ import annotations

import importlib
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

from pydantic import BaseModel

_WORKERS_DIR = Path(__file__).resolve().parents[1]
if str(_WORKERS_DIR) not in sys.path:
    sys.path.insert(0, str(_WORKERS_DIR))

from common import folders_config as fc  # noqa: E402
from common import gemini_client as gc  # noqa: E402
from common import log_guard as lg  # noqa: E402
from common import setup_oauth_refresh_token as setup_oauth  # noqa: E402
import pdf_worker  # noqa: E402
import transcribe_worker  # noqa: E402
import tutoria_worker  # noqa: E402


class _MiniSchema(BaseModel):
    codigo: str
    valor: int


class Passo446DryArchitectureTests(unittest.TestCase):
    def test_gemini_client_single_source_of_truth_and_cascade(self) -> None:
        expected_models = (
            "gemini-2.5-flash",
            "gemini-3-flash-preview",
            "gemini-2.5-flash-lite",
        )
        self.assertEqual(gc.DEFAULT_GEMINI_FLASH_MODELS, expected_models)
        self.assertEqual(transcribe_worker.DEFAULT_GEMINI_FLASH_MODELS, expected_models)
        self.assertEqual(tutoria_worker.DEFAULT_GEMINI_FLASH_MODELS, expected_models)

        self.assertTrue(issubclass(transcribe_worker.GeminiFlashClient, gc.BaseGeminiFlashClient))
        self.assertIs(tutoria_worker.TutoriaGeminiClient, gc.BaseGeminiFlashClient)
        self.assertTrue(issubclass(gc.GeminiApiFatalError, lg.SafeDiagnosticError))

        # Circuit-breaker 404 + fallback + TypeAdapter JSON validation (resp.parsed=None)
        calls: list[str] = []

        def _fake_generate(*, model: str, contents, config):
            calls.append(model)
            if model == "gemini-missing-404":
                err = RuntimeError("404 NOT_FOUND")
                err.code = 404  # type: ignore[attr-defined]
                raise err
            return SimpleNamespace(parsed=None, text='```json\n{"codigo": "OK", "valor": 42}\n```')

        client = gc.BaseGeminiFlashClient(
            "AIzaFakeDryGeminiKey44600000000",
            models=("gemini-missing-404", "gemini-2.5-flash"),
            genai_client=SimpleNamespace(models=SimpleNamespace(generate_content=_fake_generate)),
            base_delay=0.0,
            sleep_fn=lambda _: None,
        )
        parsed = client.generate_structured(
            "teste",
            system_instruction="sys",
            response_schema=_MiniSchema,
            op_label="dry_test",
        )
        self.assertEqual(parsed, _MiniSchema(codigo="OK", valor=42))
        self.assertEqual(calls, ["gemini-missing-404", "gemini-2.5-flash"])
        self.assertIn("gemini-missing-404", client._unavailable_models)

        # 2ª chamada pula direto o modelo 404 em circuit-breaker
        parsed2 = client.generate_structured(
            "teste2",
            system_instruction="sys",
            response_schema=_MiniSchema,
            op_label="dry_test_2",
        )
        self.assertEqual(parsed2.valor, 42)
        self.assertEqual(calls, ["gemini-missing-404", "gemini-2.5-flash", "gemini-2.5-flash"])

        # HTTP 403 -> aborta imediatamente com GeminiApiFatalError (mensagem segura D9)
        def _fake_403(*, model: str, contents, config):
            err = RuntimeError("403 API_KEY_INVALID AIzaFakeDryGeminiKey44600000000")
            err.code = 403  # type: ignore[attr-defined]
            raise err

        client_403 = gc.BaseGeminiFlashClient(
            "AIzaFakeDryGeminiKey44600000000",
            genai_client=SimpleNamespace(models=SimpleNamespace(generate_content=_fake_403)),
            base_delay=0.0,
            sleep_fn=lambda _: None,
        )
        with self.assertRaises(gc.GeminiApiFatalError) as ctx:
            client_403.generate_structured("x", system_instruction="s", response_schema=_MiniSchema)
        self.assertNotIn("AIzaFakeDryGeminiKey44600000000", lg.sanitize_exception(ctx.exception))

    def test_folders_config_single_source_of_truth_and_helpers(self) -> None:
        # Fonte única compartilhada entre setup_oauth, pdf_worker, transcribe_worker e tutoria_worker
        self.assertIs(setup_oauth.KNOWN_ANCHOR_FOLDERS, fc.KNOWN_TURMA_DEFAULTS)
        for sigla in ("UNDB", "CEUMA"):
            expected_monitor = fc.KNOWN_TURMA_DEFAULTS[sigla]["monitor"]
            self.assertEqual(pdf_worker.DEFAULT_ROUTER[sigla]["monitor"], expected_monitor)
            self.assertEqual(transcribe_worker.DEFAULT_ROUTER[sigla]["monitor"], expected_monitor)
            self.assertEqual(tutoria_worker.DEFAULT_ROUTER[sigla]["monitor"], expected_monitor)
            self.assertEqual(
                tutoria_worker.DEFAULT_ROUTER[sigla]["tutoria_saida_anchor_id"],
                fc.KNOWN_TURMA_DEFAULTS[sigla]["tutoria_saida_anchor_id"],
            )

        # pick_first_id ignora placeholders
        picked = fc.pick_first_id(
            {
                "a": "PREENCHER_ID_TESTE",
                "b": "[PENDENTE] UNDB",
                "c": "1ValidDriveFolderId4460000",
            },
            ("a", "b", "c"),
        )
        self.assertEqual(picked, "1ValidDriveFolderId4460000")

        # parse_bool_flag & parse_drive_rfc3339
        self.assertIs(fc.parse_bool_flag("sim", False), True)
        self.assertIs(fc.parse_bool_flag("não", True), False)
        self.assertIs(fc.parse_bool_flag("invalido", False), False)
        ts1 = fc.parse_drive_rfc3339("2026-12-29T15:00:00.250Z")
        ts2 = fc.parse_drive_rfc3339("2026-12-29T15:00:00.750Z")
        self.assertIsNotNone(ts1)
        self.assertIsNotNone(ts2)
        assert ts1 is not None and ts2 is not None
        self.assertLess(ts1, ts2)
        self.assertIsNone(fc.parse_drive_rfc3339("data-invalida"))

        # resolve_target_turmas preserva prioridade CLI > INPUT_TURMA > DISPATCH_TURMAS_JSON > TODAS
        self.assertEqual(
            fc.resolve_target_turmas("CEUMA", env={"INPUT_TURMA": "UNDB"}),
            ["CEUMA"],
        )
        self.assertEqual(
            fc.resolve_target_turmas(None, env={"DISPATCH_TURMAS_JSON": '["CEUMA", "UNDB", "CEUMA"]'}),
            ["CEUMA", "UNDB"],
        )
        self.assertEqual(fc.resolve_target_turmas(None, env={}), ["UNDB", "CEUMA"])

    def test_tutoria_modular_decomposition_and_cli_entrypoint(self) -> None:
        submodules = (
            "tutoria.schemas",
            "tutoria.youtube",
            "tutoria.pdf_inspector",
            "tutoria.offsets",
            "tutoria.pdf_engine",
            "tutoria.drive_topology",
            "tutoria.runner",
        )
        for mod_name in submodules:
            mod = importlib.import_module(mod_name)
            self.assertIsNotNone(mod)

        # tutoria_worker.py deve ser uma fachada enxuta (< 120 linhas), não mais um God Module de 5.500 linhas
        facade_lines = (_WORKERS_DIR / "tutoria_worker.py").read_text(encoding="utf-8").splitlines()
        self.assertLess(len(facade_lines), 120)

        # Símbolos críticos continuam acessíveis diretamente via `tutoria_worker`
        for attr in (
            "run_tutoria_session",
            "main",
            "build_session_params_from_cli_and_env",
            "gerar_pdf_objetivo",
            "gerar_pdf_completo",
            "aplicar_offsets_deterministicos",
            "aplicar_fusoes",
            "buscar_youtube",
            "resolve_turma_tutoria_config",
            "resolve_tutoria_output_folder_id",
            "TutoriaGeminiClient",
        ):
            self.assertTrue(hasattr(tutoria_worker, attr), f"Faltando re-export '{attr}' em tutoria_worker")

        # Entrypoint CLI `python3 -m tutoria_worker --help` funciona sem erro
        proc = subprocess.run(
            [sys.executable, "-m", "tutoria_worker", "--help"],
            cwd=str(_WORKERS_DIR),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"stderr={proc.stderr}")
        self.assertIn("--pasta-sessao", proc.stdout)
        self.assertIn("--pasta-saida", proc.stdout)


if __name__ == "__main__":
    unittest.main()
