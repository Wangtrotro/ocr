from __future__ import annotations

import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from src.obg.data_process import step2_run_inference
from src.obg.experiments.runner import _resolve_evaluator


class WorkflowEntrypointTests(TestCase):
    def test_runner_resolves_new_workflows(self) -> None:
        self.assertTrue(callable(_resolve_evaluator("v1_paddle_ocr_text")))
        self.assertTrue(callable(_resolve_evaluator("v1_paddle_ocr_image")))

    @patch("src.obg.data_process.step2_run_inference.run_experiment")
    def test_step2_accepts_new_workflow_version(self, mock_run_experiment) -> None:
        argv = [
            "step2_run_inference.py",
            "--dataset",
            "data/sample.csv",
            "--name",
            "demo",
            "--model-name",
            "doubao-seed-1-6-251015",
            "--workflow-version",
            "v1_paddle_ocr_text",
        ]
        with patch.object(sys, "argv", argv):
            step2_run_inference.main()

        config = mock_run_experiment.call_args.args[0]
        self.assertEqual(config["workflow_version"], "v1_paddle_ocr_text")
        self.assertEqual(mock_run_experiment.call_args.kwargs["base_dir"], Path.cwd())
