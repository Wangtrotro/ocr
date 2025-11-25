# Subjective Evaluator (New Project)

This project provides a lightweight framework for running direct-image subjective grading experiments.

## Quick Start

1. Prepare data:
   - Copy evaluation CSV files into `data/`.
   - Place question JSON payloads under `data/json_data/` (or set `allow_remote_question_fetch` to pull on demand).

2. Configure a model adapter via environment variables:
   ```bash
   export ARK_API_KEY=your_ark_key
   ```

3. 按 `run.md` 中的命令运行评测（无需配置文件，直接传参）。

4. Render HTML for a run directory（示例见 run.md）

5. Compare with human labels（示例见 run.md）

Results (JSON, CSV, metrics, HTML) are stored under `runs/<run_id>/`.
