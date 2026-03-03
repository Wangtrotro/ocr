#!/usr/bin/env bash
set -euo pipefail

source "runs/_common/experiment_common.sh"
run_experiment "20260115-220738" "${1:-}"
