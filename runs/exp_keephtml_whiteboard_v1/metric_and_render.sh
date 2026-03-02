#!/usr/bin/env bash
set -euo pipefail

bash "runs/exp_keephtml_whiteboard_v1/scripts/eval.sh" "${1:-}"
