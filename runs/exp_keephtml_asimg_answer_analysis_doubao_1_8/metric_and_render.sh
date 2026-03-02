#!/usr/bin/env bash
set -euo pipefail

bash "runs/exp_keephtml_asimg_answer_analysis_doubao_1_8/scripts/eval.sh" "${1:-}"
