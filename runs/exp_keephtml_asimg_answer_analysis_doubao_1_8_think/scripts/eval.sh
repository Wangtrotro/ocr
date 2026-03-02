#!/usr/bin/env bash
set -euo pipefail

source "runs/_common/experiment_common.sh"
eval_experiment "exp_keephtml_asimg_answer_analysis_doubao_1_8_think" "${1:-}"
