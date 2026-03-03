#!/usr/bin/env bash
set -euo pipefail

source "runs/_common/experiment_common.sh"
run_experiment "exp_clean_plain" "${1:-}"
