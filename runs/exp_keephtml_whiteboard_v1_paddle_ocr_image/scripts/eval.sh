#!/usr/bin/env bash
set -euo pipefail

source "runs/_common/experiment_common.sh"
eval_experiment "exp_keephtml_whiteboard_v1_paddle_ocr_image" "${1:-}"
