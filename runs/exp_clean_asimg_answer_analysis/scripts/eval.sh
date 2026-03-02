#!/usr/bin/env bash
set -euo pipefail

source "runs/_common/experiment_common.sh"
eval_experiment "exp_clean_asimg_answer_analysis" "${1:-}"
