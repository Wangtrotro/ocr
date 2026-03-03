#!/usr/bin/env bash
set -euo pipefail

source "runs/_common/experiment_common.sh"
eval_experiment "20251126-151208" "${1:-}"
