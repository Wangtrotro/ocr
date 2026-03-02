#!/usr/bin/env bash
set -euo pipefail

bash "runs/exp_keephtml_plain/scripts/run.sh" "${1:-}"
