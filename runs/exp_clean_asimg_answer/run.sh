#!/usr/bin/env bash
set -euo pipefail

bash "runs/exp_clean_asimg_answer/scripts/run.sh" "${1:-}"
