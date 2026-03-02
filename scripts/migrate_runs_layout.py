#!/usr/bin/env python3
"""将 runs 下实验目录迁移为 scripts/result 结构。

输入示例：
    uv run python scripts/migrate_runs_layout.py --runs-dir runs

输出示例：
    runs/<exp_name>/scripts/vars.sh
    runs/<exp_name>/scripts/run.sh
    runs/<exp_name>/scripts/eval.sh
    runs/<exp_name>/result/.gitkeep
"""

from __future__ import annotations

import argparse
import json
import re
import shlex
from pathlib import Path


COMMON_SCRIPT = """#!/usr/bin/env bash
set -euo pipefail

ensure_repo_root() {
  if [[ ! -f "pyproject.toml" || ! -d "runs" ]]; then
    echo "[exp] 请在仓库根目录执行脚本（当前目录缺少 pyproject.toml 或 runs/）" >&2
    exit 1
  fi
}

require_var() {
  local var_name="$1"
  if [[ -z "${!var_name:-}" ]]; then
    echo "[exp] 缺少必填配置: ${var_name}" >&2
    exit 1
  fi
}

load_vars() {
  local exp_name="$1"
  local vars_path="runs/${exp_name}/scripts/vars.sh"
  if [[ ! -f "${vars_path}" ]]; then
    echo "[exp] 未找到实验配置: ${vars_path}" >&2
    exit 1
  fi
  # shellcheck disable=SC1090
  source "${vars_path}"

  require_var "EXP_NAME"
  require_var "DATASET"
  require_var "QUESTION_STORAGE"
  require_var "CONCURRENCY"
  require_var "MODEL_NAME"
  require_var "HUMAN_LABEL"
  require_var "MERGE_MODE"

  if [[ "${EXP_NAME}" != "${exp_name}" ]]; then
    echo "[exp] EXP_NAME 与目录不一致: EXP_NAME=${EXP_NAME}, dir=${exp_name}" >&2
    exit 1
  fi
}

resolve_run_dir() {
  local exp_name="$1"
  local input_run_id="${2:-}"
  local result_root="runs/${exp_name}/result"
  local latest_file="${result_root}/.latest"

  if [[ -n "${input_run_id}" ]]; then
    local candidate="${result_root}/${input_run_id}"
    if [[ -d "${candidate}" ]]; then
      echo "${candidate}"
      return
    fi
    echo "[exp] 指定 run_id 不存在: ${candidate}" >&2
    exit 1
  fi

  if [[ -f "${latest_file}" ]]; then
    local latest_run_id
    latest_run_id="$(tr -d '[:space:]' < "${latest_file}")"
    if [[ -n "${latest_run_id}" && -d "${result_root}/${latest_run_id}" ]]; then
      echo "${result_root}/${latest_run_id}"
      return
    fi
  fi

  # 兼容旧目录结构：当 result/.latest 不可用时，回退到 runs/<exp_name>
  local legacy_dir="runs/${exp_name}"
  if [[ -f "${legacy_dir}/summary.csv" && -d "${legacy_dir}/results" ]]; then
    echo "${legacy_dir}"
    return
  fi

  echo "[exp] 未找到可评估目录，请先运行 scripts/run.sh" >&2
  exit 1
}

run_experiment() {
  local exp_name="$1"
  local input_run_id="${2:-}"

  ensure_repo_root
  load_vars "${exp_name}"

  local run_id="${input_run_id}"
  if [[ -z "${run_id}" ]]; then
    run_id="$(date +%Y%m%d-%H%M%S)"
  fi

  local result_root="runs/${exp_name}/result"
  local run_dir="${result_root}/${run_id}"
  mkdir -p "${result_root}"

  echo "[exp][run] 实验: ${exp_name}"
  echo "[exp][run] run_id: ${run_id}"
  echo "[exp][run] 数据集: ${DATASET}"
  echo "[exp][run] 模型: ${MODEL_NAME}"
  echo "[exp][run] 并发: ${CONCURRENCY}"
  echo "[exp][run] 输出目录: ${run_dir}"

  local cmd=(
    uv run python -m experiments.runner
    --dataset "${DATASET}"
    --question-storage "${QUESTION_STORAGE}"
    --output-dir "${result_root}"
    --concurrency "${CONCURRENCY}"
    --model-name "${MODEL_NAME}"
    --name "${run_id}"
    --ocr-no-chinese "${OCR_NO_CHINESE:-1}"
    --ocr-min-length "${OCR_MIN_LENGTH:-0}"
  )

  if [[ "${ENABLE_DOUBAO_THINKING:-0}" == "1" ]]; then
    cmd+=(--enable-doubao-thinking)
  fi
  if [[ "${KEEP_RAW_HTML:-0}" == "1" ]]; then
    cmd+=(--keep-raw-html)
  fi
  if [[ -n "${AS_IMAGE:-}" ]]; then
    cmd+=(--as-image "${AS_IMAGE}")
  fi
  if [[ -n "${WORKFLOW_VERSION:-}" ]]; then
    cmd+=(--workflow-version "${WORKFLOW_VERSION}")
  fi
  if [[ "${ENABLE_OCR:-0}" == "1" ]]; then
    cmd+=(--enable-ocr)
  fi

  "${cmd[@]}"
  printf "%s\\n" "${run_id}" > "${result_root}/.latest"
  echo "[exp][run] 完成: ${run_dir}"
}

eval_experiment() {
  local exp_name="$1"
  local input_run_id="${2:-}"

  ensure_repo_root
  load_vars "${exp_name}"

  local run_dir
  run_dir="$(resolve_run_dir "${exp_name}" "${input_run_id}")"

  if [[ ! -d "${run_dir}" ]]; then
    echo "[exp][eval] run 目录不存在: ${run_dir}" >&2
    exit 1
  fi

  local merged_filename="${MERGED_FILENAME:-}"
  if [[ -z "${merged_filename}" ]]; then
    if [[ "${MERGE_MODE}" == "step6" ]]; then
      merged_filename="merged_with_labels.csv"
    else
      merged_filename="merged_with_labels_1128.csv"
    fi
  fi
  local merged_csv="${run_dir}/${merged_filename}"
  local report_title="${REPORT_TITLE:-${exp_name} 评估结果}"

  echo "[exp][eval] 实验: ${exp_name}"
  echo "[exp][eval] run_dir: ${run_dir}"
  echo "[exp][eval] 合并模式: ${MERGE_MODE}"
  echo "[exp][eval] human_label: ${HUMAN_LABEL}"

  if [[ "${MERGE_MODE}" == "step6" ]]; then
    require_var "MERGE_DATASET"
    uv run python -m data_process.step6_merge_and_validate \\
      --run-dir "${run_dir}" \\
      --human-label "${HUMAN_LABEL}" \\
      --dataset "${MERGE_DATASET}" \\
      --output "${merged_csv}"
  elif [[ "${MERGE_MODE}" == "merge1128" ]]; then
    local merge_cmd=(
      uv run python -m scripts.process_eval_data.merge_run_with_labels_1128
      --run-dir "${run_dir}"
      --human-label "${HUMAN_LABEL}"
      --output "${merged_csv}"
    )
    if [[ -n "${MERGE_DATASET:-}" ]]; then
      merge_cmd+=(--dataset "${MERGE_DATASET}")
    fi
    "${merge_cmd[@]}"
  else
    echo "[exp][eval] 未知 MERGE_MODE: ${MERGE_MODE}" >&2
    exit 1
  fi

  uv run python -m metric.compute_metrics \\
    --merged "${merged_csv}" \\
    --run-dir "${run_dir}" \\
    --output-json "${run_dir}/eval_result/metrics.json" \\
    --output-csv "${run_dir}/eval_result/metrics_summary.csv" \\
    --confusion-dir "${run_dir}/eval_result/confusion_matrix"

  if [[ "${ENABLE_MARKDOWN_REPORT:-1}" == "1" ]]; then
    uv run python -m rendering.eval_result_markdown_render \\
      --run-dir "${run_dir}" \\
      --output "${run_dir}/eval_result/report.md" \\
      --title "${report_title}"
  fi

  local html_cmd=(
    uv run python -m rendering.eval_result_html_render
    --run-dir "${run_dir}"
    --merged "${merged_csv}"
    --output "${run_dir}/eval_result/report.html"
    --title "${report_title}"
  )
  if [[ "${ENABLE_PER_SUBJECT_EXCLUDE:-1}" == "1" ]]; then
    html_cmd+=(--per-subject-exclude)
  fi
  "${html_cmd[@]}"

  echo "[exp][eval] 完成: ${run_dir}/eval_result"
}
"""


def strip_quotes(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def extract_flag_value(script_text: str, flag: str) -> str | None:
    flat = re.sub(r"\\\s*\n", " ", script_text)
    tokens = shlex.split(flat, posix=True)
    for idx, token in enumerate(tokens):
        if token == flag and idx + 1 < len(tokens):
            return strip_quotes(tokens[idx + 1].strip())
    return None


def normalize_path(value: str | None, repo_root: Path) -> str:
    if value is None:
        return ""

    raw = value.strip()
    for prefix in ("$ROOT_DIR/", "${ROOT_DIR}/"):
        if raw.startswith(prefix):
            raw = raw[len(prefix) :]
            break

    if raw.startswith("/"):
        abs_path = Path(raw)
        try:
            return abs_path.relative_to(repo_root).as_posix()
        except ValueError as exc:
            raise ValueError(f"路径不在仓库内，无法转相对路径: {raw}") from exc
    return raw


def parse_merged_filename(metric_script_text: str, merge_mode: str) -> str:
    match = re.search(r'MERGED\s*=\s*["\']\$RUN_DIR/([^"\']+)["\']', metric_script_text)
    if match:
        return match.group(1).strip()
    if merge_mode == "step6":
        return "merged_with_labels.csv"
    return "merged_with_labels_1128.csv"


def parse_report_title(metric_script_text: str, exp_name: str) -> str:
    raw_title = extract_flag_value(metric_script_text, "--title")
    if not raw_title:
        return f"{exp_name} 评估结果"
    if "$(" in raw_title or "$RUN_DIR" in raw_title or "${RUN_DIR}" in raw_title:
        return f"{exp_name} 评估结果"
    return raw_title


def shell_escape_double_quotes(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def build_vars_content(
    exp_name: str,
    run_cfg: dict,
    metric_script_text: str,
    repo_root: Path,
) -> str:
    model_cfg = run_cfg.get("model", {})
    model_name = model_cfg.get("model")
    if not model_name:
        raise ValueError(f"{exp_name} 的 config.json 缺少 model.model")

    dataset = normalize_path(run_cfg.get("dataset"), repo_root)
    question_storage = normalize_path(run_cfg.get("question_storage", "data/json_data"), repo_root)
    if not dataset:
        raise ValueError(f"{exp_name} 的 config.json 缺少 dataset")
    if not question_storage:
        raise ValueError(f"{exp_name} 的 config.json 缺少 question_storage")

    merge_mode = "step6" if "data_process.step6_merge_and_validate" in metric_script_text else "merge1128"
    human_label = normalize_path(extract_flag_value(metric_script_text, "--human-label"), repo_root)
    if not human_label:
        raise ValueError(f"{exp_name} 的 metric_and_render.sh 缺少 --human-label")
    merge_dataset = normalize_path(extract_flag_value(metric_script_text, "--dataset"), repo_root)

    as_image_items = run_cfg.get("as_image") or []
    if not isinstance(as_image_items, list):
        raise ValueError(f"{exp_name} 的 as_image 不是数组")
    as_image = ",".join(str(item).strip() for item in as_image_items if str(item).strip())

    workflow_version = str(run_cfg.get("workflow_version") or "")
    concurrency = int(run_cfg.get("concurrency") or 10)
    thinking = 1 if bool(run_cfg.get("thinking", False)) else 0
    keep_raw_html = 1 if bool(run_cfg.get("keep_raw_html", False)) else 0
    enable_ocr = 1 if bool(run_cfg.get("enable_ocr", False)) else 0
    ocr_no_chinese = 1 if bool(run_cfg.get("ocr_no_chinese", True)) else 0
    ocr_min_length = int(run_cfg.get("ocr_min_length") or 0)

    enable_markdown_report = 1 if "rendering.eval_result_markdown_render" in metric_script_text else 0
    enable_per_subject_exclude = 1 if "--per-subject-exclude" in metric_script_text else 0
    merged_filename = parse_merged_filename(metric_script_text, merge_mode)
    report_title = parse_report_title(metric_script_text, exp_name)

    return (
        "#!/usr/bin/env bash\n"
        f'EXP_NAME="{shell_escape_double_quotes(exp_name)}"\n'
        f'DATASET="{shell_escape_double_quotes(dataset)}"\n'
        f'QUESTION_STORAGE="{shell_escape_double_quotes(question_storage)}"\n'
        f"CONCURRENCY={concurrency}\n"
        f'MODEL_NAME="{shell_escape_double_quotes(str(model_name))}"\n'
        f"ENABLE_DOUBAO_THINKING={thinking}\n"
        f"KEEP_RAW_HTML={keep_raw_html}\n"
        f'AS_IMAGE="{shell_escape_double_quotes(as_image)}"\n'
        f'WORKFLOW_VERSION="{shell_escape_double_quotes(workflow_version)}"\n'
        f"ENABLE_OCR={enable_ocr}\n"
        f"OCR_NO_CHINESE={ocr_no_chinese}\n"
        f"OCR_MIN_LENGTH={ocr_min_length}\n"
        "\n"
        f'MERGE_MODE="{merge_mode}"\n'
        f'HUMAN_LABEL="{shell_escape_double_quotes(human_label)}"\n'
        f'MERGE_DATASET="{shell_escape_double_quotes(merge_dataset)}"\n'
        f'MERGED_FILENAME="{shell_escape_double_quotes(merged_filename)}"\n'
        f"ENABLE_MARKDOWN_REPORT={enable_markdown_report}\n"
        f"ENABLE_PER_SUBJECT_EXCLUDE={enable_per_subject_exclude}\n"
        f'REPORT_TITLE="{shell_escape_double_quotes(report_title)}"\n'
    )


def write_executable(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(0o755)


def migrate_one_experiment(exp_dir: Path, repo_root: Path) -> None:
    exp_name = exp_dir.name
    run_script = exp_dir / "run.sh"
    metric_script = exp_dir / "metric_and_render.sh"
    config_path = exp_dir / "config.json"
    scripts_dir = exp_dir / "scripts"
    vars_path = scripts_dir / "vars.sh"

    if not run_script.exists() or not metric_script.exists():
        raise FileNotFoundError(f"{exp_name} 缺少 run.sh 或 metric_and_render.sh")
    result_dir = exp_dir / "result"
    scripts_dir.mkdir(parents=True, exist_ok=True)
    result_dir.mkdir(parents=True, exist_ok=True)
    (result_dir / ".gitkeep").write_text("", encoding="utf-8")

    if not vars_path.exists():
        if not config_path.exists():
            raise FileNotFoundError(f"{exp_name} 缺少 config.json")
        run_cfg = json.loads(config_path.read_text(encoding="utf-8"))
        metric_script_text = metric_script.read_text(encoding="utf-8")
        vars_content = build_vars_content(exp_name, run_cfg, metric_script_text, repo_root)
        write_executable(vars_path, vars_content)

    run_entry = (
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n\n"
        'source "runs/_common/experiment_common.sh"\n'
        f'run_experiment "{exp_name}" "${{1:-}}"\n'
    )
    eval_entry = (
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n\n"
        'source "runs/_common/experiment_common.sh"\n'
        f'eval_experiment "{exp_name}" "${{1:-}}"\n'
    )
    write_executable(scripts_dir / "run.sh", run_entry)
    write_executable(scripts_dir / "eval.sh", eval_entry)

    compat_run = (
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n\n"
        f'bash "runs/{exp_name}/scripts/run.sh" "${{1:-}}"\n'
    )
    compat_eval = (
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n\n"
        f'bash "runs/{exp_name}/scripts/eval.sh" "${{1:-}}"\n'
    )
    write_executable(run_script, compat_run)
    write_executable(metric_script, compat_eval)


def list_experiment_dirs(runs_dir: Path) -> list[Path]:
    candidates: list[Path] = []
    for child in sorted(runs_dir.iterdir()):
        if not child.is_dir():
            continue
        if (child / "run.sh").exists() and (child / "metric_and_render.sh").exists():
            candidates.append(child)
    if not candidates:
        raise ValueError(f"{runs_dir} 下未找到实验目录（要求包含 run.sh 和 metric_and_render.sh）")
    return candidates


def main() -> None:
    parser = argparse.ArgumentParser(description="迁移 runs 目录为 scripts/result 结构")
    parser.add_argument("--runs-dir", default="runs", help="实验根目录，默认 runs")
    args = parser.parse_args()

    repo_root = Path.cwd()
    runs_dir = Path(args.runs_dir)
    if not runs_dir.exists():
        raise FileNotFoundError(f"未找到 runs 目录: {runs_dir}")

    common_dir = runs_dir / "_common"
    common_dir.mkdir(parents=True, exist_ok=True)
    write_executable(common_dir / "experiment_common.sh", COMMON_SCRIPT)

    exp_dirs = list_experiment_dirs(runs_dir)
    print(f"[migrate] 发现 {len(exp_dirs)} 个实验目录")
    for exp_dir in exp_dirs:
        migrate_one_experiment(exp_dir, repo_root)
        print(f"[migrate] 完成: {exp_dir}")
    print("[migrate] 全部完成")


if __name__ == "__main__":
    main()
