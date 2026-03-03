#!/usr/bin/env bash
set -euo pipefail

bash "runs/exp_clean_plain/scripts/eval.sh" "${1:-}"
