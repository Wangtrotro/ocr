#!/usr/bin/env bash
set -euo pipefail

bash "runs/hack_hackData_v2Flow/scripts/eval.sh" "${1:-}"
