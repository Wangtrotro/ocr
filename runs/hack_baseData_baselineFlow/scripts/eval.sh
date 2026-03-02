#!/usr/bin/env bash
set -euo pipefail

source "runs/_common/experiment_common.sh"
eval_experiment "hack_baseData_baselineFlow" "${1:-}"
