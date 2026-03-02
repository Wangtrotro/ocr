#!/usr/bin/env bash
set -euo pipefail

bash "runs/hack_baseData_v2Flow/scripts/eval.sh" "${1:-}"
