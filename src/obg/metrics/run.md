# 计算评测指标
# --run-dir 选填：run 目录，默认 runs/20251126-151208，其下需有 merged_with_labels_1128.csv
# --merged 选填：若提供则覆盖默认合并文件路径
# --output-json、--output-csv 选填：输出路径
uv run python -m src.obg.metrics.compute_metrics --run-dir runs/20251125-150023
