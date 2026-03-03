#!/usr/bin/env bash
set -euo pipefail

bash "runs/exp_clean_plain/scripts/run.sh" "${1:-}"
