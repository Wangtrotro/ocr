#!/usr/bin/env bash
set -euo pipefail

source "runs/_common/experiment_common.sh"
run_experiment "hack_hackData_baselineFlow" "${1:-}"
