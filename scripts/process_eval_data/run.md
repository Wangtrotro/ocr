# 清洗人工标注 CSV（可选参数，默认路径如下注释）
# --input  原始人工标注 CSV 路径，可选，默认 data/human_label_result/human_label_1128.csv
# --output 清洗后输出路径，可选，默认 data/human_label_result/human_label_1128_clean.csv
uv run python -m scripts.process_eval_data._tmp_process_human_label_csv_1128 \
  --input data/human_label_result/human_label_1128.csv \
  --output data/human_label_result/human_label_1128_clean.csv

# 汇总 run 输出并关联人工标注（可选参数，默认路径如下注释）
# --run-dir    run 目录，可选，默认 runs/20251126-151208
# --human-label 清洗后的人工标注 CSV 路径，可选，默认 data/human_label_result/human_label_1128_clean.csv
# --output     合并后输出路径，可选，默认 runs/20251126-151208/merged_with_labels_1128.csv
uv run python -m scripts.process_eval_data.merge_run_with_labels_1128 \
  --run-dir runs/20251126-151208 \
  --human-label data/human_label_result/human_label_1128_clean.csv \
  --output runs/20251126-151208/merged_with_labels_1128.csv

# 计算指标（可选参数，默认路径如下注释）
# --merged      合并后的 CSV 路径，可选，默认 --run-dir/merged_with_labels_1128.csv
# --run-dir     用于推导合并文件的 run 目录，可选，默认 runs/20251126-151208
# --output-json 指标 JSON 输出路径，可选，默认与 merged 同名后缀 _metrics.json
# --output-csv  摘要 CSV 输出路径，可选，默认与 merged 同名后缀 _metrics_summary.csv
uv run python -m metric.compute_metrics \
  --merged runs/20251126-151208/merged_with_labels_1128.csv \
  --output-json runs/20251126-151208/merged_with_labels_1128_metrics.json \
  --output-csv runs/20251126-151208/merged_with_labels_1128_metrics_summary.csv
