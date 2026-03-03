#!/usr/bin/env bash
set -euo pipefail

bash "runs/exp_keephtml_asimg_answer_analysis_doubao_1_6_think/scripts/eval.sh" "${1:-}"
