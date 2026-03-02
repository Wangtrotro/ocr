#!/usr/bin/env bash
set -euo pipefail

source "runs/_common/experiment_common.sh"
eval_experiment "hack_baseData_v2Flow" "${1:-}"
