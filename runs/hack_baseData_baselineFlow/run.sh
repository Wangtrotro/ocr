#!/usr/bin/env bash
set -euo pipefail

bash "runs/hack_baseData_baselineFlow/scripts/run.sh" "${1:-}"
