# 文科数据评测 & 标注流程

# ========================================
# 1. 抽样（按学科抽取 answer_record_id）
# ========================================
# --src 必填：源CSV
# --dst 必填：输出CSV
# --per-subject：每学科抽取数量
# --seed：随机种子
# --filter-single-space-question：过滤单空题
# --subjects：只抽取指定学科（多个用空格分隔）
uv run python -m scripts.sample_answer_records \
  --src data/sub_questions_art/data/sub_questions/many_space_question_answer_record_ocr_v4_art.csv \
  --dst data/sub_questions_art/sample_for_eval.csv \
  --per-subject 3000 \
  --seed 42 \
  --filter-single-space-question \
  --subjects 语文 英语 历史 政治 地理

# ========================================
# 2. 过滤作答完整的记录（可选）
# ========================================
# --question-storage：题目JSON缓存目录
# --max-per-subject：每学科最多保留数量
uv run python -m scripts.filter_answer_records \
  --src data/sub_questions_art/sample_for_eval.csv \
  --dst data/sub_questions_art/sample_for_eval_filtered.csv \
  --question-storage data/json_data \
  --max-per-subject 1000

# ========================================
# 3. 模型推理
# ========================================
# --dataset 必填：CSV路径
# --question-storage：题目JSON目录
# --output-dir：输出目录
# --concurrency：并发数
# --model-name：模型名
# --keep-raw-html：保留原始HTML
# --as-image：图文混排字段
uv run python -m experiments.runner \
  --dataset data/sub_questions_art/sample_for_eval_filtered.csv \
  --question-storage data/json_data \
  --output-dir runs \
  --concurrency 100 \
  --model-name doubao-seed-1-6-251015 \
  --as-image answer,analysis

# ========================================
# 4. 渲染 HTML 报告（供老师标注）
# ========================================
# --run_dir 必填：模型推理输出目录（替换为实际生成的目录名）
# --sample-nonsense-cap：每学科抽样数量（按nonsense比例平衡）
# --shuffle-answer-records：打乱顺序
uv run python -m reporting.run_report \
  runs/20260115-220738 \
  --sample-nonsense-cap 40 \
  --shuffle-answer-records \
  --shuffle-seed 42

# ========================================
# 5. 老师标注完成后，处理标注结果
# ========================================
# 将老师标注的CSV放到 data/human_label_result_art/human_label_art.csv
# 然后清洗标注数据
uv run python -m data_process.clean_human_label_csv_1128 \
  --input data/human_label_result_art/human_label_art.csv \
  --output data/human_label_result_art/human_label_art_clean.csv

# ========================================
# 6. 合并模型结果与人工标注
# ========================================
# --run-dir：模型推理输出目录
# --human-label：清洗后的人工标注CSV
# --output：合并后的输出CSV
# --dataset：原始评测数据集
uv run python -m data_process.merge_run_with_labels_1128 \
  --run-dir runs_art/<替换为实际run目录> \
  --human-label data/human_label_result_art/human_label_art_clean.csv \
  --output data/sub_questions_art/merged_with_labels_art.csv \
  --dataset data/sub_questions_art/sample_for_eval_filtered.csv

# ========================================
# 7. 计算评测指标
# ========================================
# --merged 必填：合并后的CSV
# --output-json：指标输出JSON
uv run python -m metrics.compute_metrics \
  --merged data/sub_questions_art/merged_with_labels_art.csv \
  --output-json data/sub_questions_art/metrics_art.json

# ========================================
# 8. 渲染最终评测报告（含人工标注对比）
# ========================================
# --run-dir 必填；--merged 必填；--output-html 原 --output；--output-md 选填，默认 report.md
uv run python -m reporting.eval_report \
  --run-dir runs_art/<替换为实际run目录> \
  --merged data/sub_questions_art/merged_with_labels_art.csv \
  --output-html runs_art/<替换为实际run目录>/eval_result/report.html \
  --output-md runs_art/<替换为实际run目录>/eval_result/report.md \
  --title 文科评估结果 \
  --per-subject-exclude
