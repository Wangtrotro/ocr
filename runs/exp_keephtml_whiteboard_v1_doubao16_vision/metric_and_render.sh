#!/usr/bin/env bash
set -euo pipefail

bash "runs/exp_keephtml_whiteboard_v1_doubao16_vision/scripts/eval.sh" "${1:-}"
