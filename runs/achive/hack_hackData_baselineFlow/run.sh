#!/usr/bin/env bash
set -euo pipefail

bash "runs/hack_hackData_baselineFlow/scripts/run.sh" "${1:-}"
