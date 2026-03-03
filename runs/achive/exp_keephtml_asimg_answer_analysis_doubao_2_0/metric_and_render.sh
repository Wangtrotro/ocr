#!/usr/bin/env bash
set -euo pipefail

bash "runs/exp_keephtml_asimg_answer_analysis_doubao_2_0/scripts/eval.sh" "${1:-}"
