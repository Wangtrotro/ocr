#!/usr/bin/env bash
set -euo pipefail

bash "runs/exp_keephtml_asimg_answer_analysis_OcrAllowCn_OcrMin100/scripts/eval.sh" "${1:-}"
