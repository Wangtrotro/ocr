# 清洗人工标注 CSV（可选参数，默认路径如下注释）
# --input  原始人工标注 CSV 路径，可选，默认 data/human_label_result/human_label_1128.csv
# --output 清洗后输出路径，可选，默认 data/human_label_result/human_label_1128_clean.csv
uv run python -m data_process.clean_human_label_csv_1128 \
  --input data/human_label_result/human_label_1128.csv \
  --output data/human_label_result/human_label_1128_clean.csv

# 汇总 run 输出并关联人工标注（可选参数，默认路径如下注释）
# --run-dir    run 目录，可选，默认 runs/20251126-151208
# --human-label 清洗后的人工标注 CSV 路径，可选，默认 data/human_label_result/human_label_1128_clean.csv
# --output     合并后输出路径，可选，默认 runs/20251126-151208/merged_with_labels_1128.csv
uv run python -m data_process.merge_run_with_labels_1128 \
  --run-dir runs/20251126-151208 \
  --human-label data/human_label_result/human_label_1128_clean.csv \
  --output runs/20251126-151208/merged_with_labels_1128.csv

# 生成全错误人工标注（hack 流程）
# --dataset 必填：评测数据集 CSV 路径
# --output 必填：输出人工标注 CSV 路径
# --on-duplicate 选填：重复处理策略，默认 error
uv run python -m data_process.generate_hack_all_wrong_labels \
  --dataset data/sub_questions_hack/xxx.csv \
  --output data/sub_questions_hack/human_label_all_wrong.csv
