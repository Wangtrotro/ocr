#!/usr/bin/env bash
set -euo pipefail

bash "runs/exp_keephtml_whiteboard_v1_gemini31_pro/scripts/run.sh" "${1:-}"
