from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from src.obg.experiments.runner import _map_student_answers, _resolve_path


REPO_ROOT = Path(__file__).resolve().parents[1]


class SrcObgMigrationTests(unittest.TestCase):
    """src/obg 结构迁移的核心回归测试。"""

    def test_resolve_path_with_repo_base_dir(self) -> None:
        # 校验路径解析规则：相对路径必须以仓库根作为基准，绝对路径保持不变。
        base_dir = Path("/tmp/repo-root")
        resolved = _resolve_path("data/input.csv", base_dir)
        self.assertEqual(resolved, base_dir / "data/input.csv")

        abs_path = Path("/tmp/absolute.csv")
        resolved_abs = _resolve_path(str(abs_path), base_dir)
        self.assertEqual(resolved_abs, abs_path)

    def test_map_student_answers_fail_fast_on_missing_slot(self) -> None:
        # 校验 fail-fast：作答与题目 slots 不对齐时应直接抛错，而不是静默跳过。
        question = {
            "slots": [
                {"sub_question_index": 0, "blank_index": 0},
            ]
        }
        rows = [
            {
                "sub_question_index": "0",
                "space_index": "1",
                "space_content": "x",
                "space_answer_type": "文本",
                "space_label": "错误",
            }
        ]
        with self.assertRaises(KeyError):
            _map_student_answers(question, rows)

    def test_key_modules_cli_help(self) -> None:
        # 校验关键模块 CLI 可用性：保证主链路模块至少能正常解析参数并启动。
        modules = [
            "src.obg.experiments.runner",
            "src.obg.data_process.step1_prepare_and_sample",
            "src.obg.data_process.step2_run_inference",
            "src.obg.data_process.step6_merge_and_validate",
            "src.obg.metrics.compute_metrics",
            "src.obg.reporting.eval_report",
            "src.obg.reporting.overall_report",
            "src.obg.reporting.run_report",
        ]
        for module in modules:
            with self.subTest(module=module):
                completed = subprocess.run(
                    [sys.executable, "-m", module, "--help"],
                    cwd=REPO_ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(
                    completed.returncode,
                    0,
                    msg=f"{module} --help 失败: {completed.stderr}",
                )

    def test_no_legacy_module_path_in_run_chain(self) -> None:
        # 校验运行链路中无旧路径残留，避免迁移后误调用历史模块。
        targets = [
            REPO_ROOT / "runs/_common/experiment_common.sh",
            REPO_ROOT / "README.md",
        ]
        legacy_keywords = [
            "python -m experiments.runner",
            "python -m data_process.",
            "python -m metrics.",
            "python -m reporting.",
            "python -m metric.compute_metrics",
            "python -m rendering.",
            "scripts.process_eval_data",
            "from question_bank.",
            "from workflows.",
            "from utils.",
        ]
        for target in targets:
            text = target.read_text(encoding="utf-8")
            for keyword in legacy_keywords:
                self.assertNotIn(keyword, text, msg=f"{target} 仍包含旧路径: {keyword}")

    def test_minimal_end_to_end_chain(self) -> None:
        # 最小端到端回归：step6 合并 -> metrics 计算 -> report 渲染整链路可运行。
        with TemporaryDirectory(prefix="src-obg-e2e-") as tmp_dir:
            tmp_root = Path(tmp_dir)
            run_dir = tmp_root / "runs" / "demo"
            run_dir.mkdir(parents=True, exist_ok=True)

            summary_csv = run_dir / "summary.csv"
            summary_csv.write_text(
                (
                    "answer_record_id,question_id,subject_name,sub_question_index,blank_index,result,nonsense_result,duration,global_index,gold_label\n"
                    "ar1,q1,数学,0,0,正确,正常,0.1,0,正确\n"
                ),
                encoding="utf-8",
            )
            human_csv = tmp_root / "human_label_clean.csv"
            human_csv.write_text(
                (
                    "answer_record_id,question_id,sub_question_index,space_index,subject,human_label_correct,human_label_nonsense\n"
                    "ar1,q1,0,0,数学,正确,否\n"
                ),
                encoding="utf-8",
            )
            dataset_csv = tmp_root / "eval_sample.csv"
            dataset_csv.write_text(
                (
                    "answer_record_id,question_id,subject,sub_question_index,space_index,space_content,total_space_num,white_board_content\n"
                    "ar1,q1,数学,0,0,,1,\n"
                ),
                encoding="utf-8",
            )
            merged_csv = run_dir / "merged_with_labels.csv"

            merge_cmd = [
                sys.executable,
                "-m",
                "src.obg.data_process.step6_merge_and_validate",
                "--run-dir",
                str(run_dir),
                "--human-label",
                str(human_csv),
                "--dataset",
                str(dataset_csv),
                "--output",
                str(merged_csv),
            ]
            merge_result = subprocess.run(merge_cmd, cwd=REPO_ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(merge_result.returncode, 0, msg=merge_result.stderr)
            self.assertTrue(merged_csv.exists())

            metrics_json = run_dir / "eval_result" / "metrics.json"
            metrics_csv = run_dir / "eval_result" / "metrics_summary.csv"
            confusion_dir = run_dir / "eval_result" / "confusion_matrix"
            metrics_cmd = [
                sys.executable,
                "-m",
                "src.obg.metrics.compute_metrics",
                "--merged",
                str(merged_csv),
                "--run-dir",
                str(run_dir),
                "--output-json",
                str(metrics_json),
                "--output-csv",
                str(metrics_csv),
                "--confusion-dir",
                str(confusion_dir),
            ]
            metrics_result = subprocess.run(metrics_cmd, cwd=REPO_ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(metrics_result.returncode, 0, msg=metrics_result.stderr)
            self.assertTrue(metrics_json.exists())
            self.assertTrue(metrics_csv.exists())

            report_html = run_dir / "eval_result" / "report.html"
            report_cmd = [
                sys.executable,
                "-m",
                "src.obg.reporting.eval_report",
                "--run-dir",
                str(run_dir),
                "--format",
                "html",
                "--merged",
                str(merged_csv),
                "--output-html",
                str(report_html),
                "--title",
                "demo",
            ]
            report_result = subprocess.run(report_cmd, cwd=REPO_ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(report_result.returncode, 0, msg=report_result.stderr)
            self.assertTrue(report_html.exists())

    def test_overall_report_with_latest_run_layout(self) -> None:
        # 校验 overall_report 按 result/.latest 约定读取最新 run 并完成汇总输出。
        with TemporaryDirectory(prefix="src-obg-overall-") as tmp_dir:
            tmp_root = Path(tmp_dir)
            runs_root = tmp_root / "runs"
            output_csv = tmp_root / "overall_report.csv"

            for exp_name, run_id, acc in [("exp_a", "r001", "1.0"), ("exp_b", "r777", "0.5")]:
                run_dir = runs_root / exp_name / "result" / run_id
                eval_dir = run_dir / "eval_result"
                eval_dir.mkdir(parents=True, exist_ok=True)
                (runs_root / exp_name / "result" / ".latest").write_text(run_id, encoding="utf-8")
                (eval_dir / "metrics_summary.csv").write_text(
                    "subject,group,accuracy,support\n"
                    f"overall,overall,{acc},10\n",
                    encoding="utf-8",
                )

            cmd = [
                sys.executable,
                "-m",
                "src.obg.reporting.overall_report",
                "--runs-root",
                str(runs_root),
                "--runs",
                "exp_a",
                "--runs",
                "exp_b",
                "--output",
                str(output_csv),
            ]
            result = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, msg=result.stderr)
            self.assertTrue(output_csv.exists())
            text = output_csv.read_text(encoding="utf-8")
            self.assertIn("exp_a", text)
            self.assertIn("exp_b", text)


if __name__ == "__main__":
    unittest.main()
