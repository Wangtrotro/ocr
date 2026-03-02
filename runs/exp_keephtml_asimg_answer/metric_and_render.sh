#!/usr/bin/env bash
set -euo pipefail

bash "runs/exp_keephtml_asimg_answer/scripts/eval.sh" "${1:-}"
