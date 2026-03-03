#!/usr/bin/env bash
set -euo pipefail

bash "runs/exp_clean_asimg_answer_analysis/scripts/eval.sh" "${1:-}"
