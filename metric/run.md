# 计算评测指标
# run_dir 必填：包含 results/*.json 的目录
# output 选填：输出路径，默认写到 run_dir/metrics.json
uv run python -m metric.compute_metrics \
  --run_dir runs/20251125-150023
