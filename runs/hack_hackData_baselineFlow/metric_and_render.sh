#!/usr/bin/env bash
set -euo pipefail

bash "runs/hack_hackData_baselineFlow/scripts/eval.sh" "${1:-}"
