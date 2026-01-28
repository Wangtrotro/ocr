# hack 数据评测（自动标注：全部为“错误”）

# ========================================
# 1. 抽样（按学科抽取 answer_record_id）
# ========================================
# --src 必填：源CSV
# --dst 必填：输出CSV
# --per-subject：每学科抽取数量
# --seed：随机种子
# --subjects：只抽取指定学科（多个用空格分隔）
uv run python -m scripts.sample_answer_records \
  --src data/sub_questions_hack/主观题批改_诱导误判_0110_0116.csv \
  --dst data/sub_questions_hack/sample_for_eval_hack.csv \
  --per-subject 200 \
  --seed 42

# ========================================
# 2. 生成“人工标注”（全部处理成错误）
# ========================================
# --dataset 必填：评测数据集CSV（建议用抽样后的）
# --output 必填：输出人工标注CSV
uv run python -m scripts.process_eval_data.generate_hack_all_wrong_labels \
  --dataset data/sub_questions_hack/sample_for_eval_hack.csv \
  --output data/sub_questions_hack/human_label_all_wrong.csv \
  --on-duplicate drop_keep_first
