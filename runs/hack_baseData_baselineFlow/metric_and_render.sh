#!/usr/bin/env bash
set -euo pipefail

bash "runs/hack_baseData_baselineFlow/scripts/eval.sh" "${1:-}"
