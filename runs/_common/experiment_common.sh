#!/usr/bin/env bash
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

  # 兼容历史配置：merge1128 统一迁移到 step6
  if [[ "${MERGE_MODE}" == "merge1128" ]]; then
    echo "[exp] 检测到历史 MERGE_MODE=merge1128，已自动切换为 step6" >&2
    MERGE_MODE="step6"
    LEGACY_MERGE1128=1
  else
    LEGACY_MERGE1128=0
  fi

  if [[ "${EXP_NAME}" != "${exp_name}" ]]; then
    echo "[exp] EXP_NAME 与目录不一致: EXP_NAME=${EXP_NAME}, dir=${exp_name}" >&2
    exit 1
  fi
}

resolve_merge_dataset() {
  local run_dir="$1"

  if [[ -n "${MERGE_DATASET:-}" ]]; then
    echo "${MERGE_DATASET}"
    return
  fi

  local config_path="${run_dir}/config.json"
  if [[ ! -f "${config_path}" ]]; then
    echo "[exp][eval] 缺少 MERGE_DATASET，且未找到配置文件: ${config_path}" >&2
    exit 1
  fi

  local dataset_path
  dataset_path="$(uv run python - "${config_path}" <<'PY'
import json
import sys
from pathlib import Path

config_path = Path(sys.argv[1])
payload = json.loads(config_path.read_text(encoding="utf-8"))
dataset = str(payload.get("dataset") or "").strip()
if not dataset:
    raise ValueError(f"config.json 中缺少 dataset: {config_path}")
print(dataset)
PY
)"

  if [[ -z "${dataset_path}" ]]; then
    echo "[exp][eval] 无法从 ${config_path} 解析 dataset" >&2
    exit 1
  fi

  echo "${dataset_path}"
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
    uv run python -m src.obg.experiments.runner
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
  printf "%s\n" "${run_id}" > "${result_root}/.latest"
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
    if [[ "${LEGACY_MERGE1128:-0}" == "1" ]]; then
      merged_filename="merged_with_labels_1128.csv"
    else
      merged_filename="merged_with_labels.csv"
    fi
  fi
  local merged_csv="${run_dir}/${merged_filename}"
  local report_title="${REPORT_TITLE:-${exp_name} 评估结果}"

  echo "[exp][eval] 实验: ${exp_name}"
  echo "[exp][eval] run_dir: ${run_dir}"
  echo "[exp][eval] 合并模式: ${MERGE_MODE}"
  echo "[exp][eval] human_label: ${HUMAN_LABEL}"

  if [[ "${MERGE_MODE}" != "step6" ]]; then
    echo "[exp][eval] 未知 MERGE_MODE: ${MERGE_MODE}" >&2
    exit 1
  fi

  local resolved_merge_dataset
  resolved_merge_dataset="$(resolve_merge_dataset "${run_dir}")"
  echo "[exp][eval] merge_dataset: ${resolved_merge_dataset}"
  uv run python -m src.obg.data_process.step6_merge_and_validate \
    --run-dir "${run_dir}" \
    --human-label "${HUMAN_LABEL}" \
    --dataset "${resolved_merge_dataset}" \
    --output "${merged_csv}"

  uv run python -m src.obg.metrics.compute_metrics \
    --merged "${merged_csv}" \
    --run-dir "${run_dir}" \
    --output-json "${run_dir}/eval_result/metrics.json" \
    --output-csv "${run_dir}/eval_result/metrics_summary.csv" \
    --confusion-dir "${run_dir}/eval_result/confusion_matrix"

  local eval_report_cmd=(
    uv run python -m src.obg.reporting.eval_report
    --run-dir "${run_dir}"
    --merged "${merged_csv}"
    --output-md "${run_dir}/eval_result/report.md"
    --output-html "${run_dir}/eval_result/report.html"
    --title "${report_title}"
  )
  if [[ "${ENABLE_PER_SUBJECT_EXCLUDE:-1}" == "1" ]]; then
    eval_report_cmd+=(--per-subject-exclude)
  fi
  if [[ "${ENABLE_MARKDOWN_REPORT:-1}" != "1" ]]; then
    eval_report_cmd+=(--format html)
  fi
  "${eval_report_cmd[@]}"

  echo "[exp][eval] 完成: ${run_dir}/eval_result"
}
