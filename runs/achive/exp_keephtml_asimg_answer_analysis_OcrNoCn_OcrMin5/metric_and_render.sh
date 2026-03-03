#!/usr/bin/env bash
set -euo pipefail

bash "runs/exp_keephtml_asimg_answer_analysis_OcrNoCn_OcrMin5/scripts/eval.sh" "${1:-}"
