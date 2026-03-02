# 抽样 CSV（按学科均衡）
# src 必填：源 CSV 路径；dst 必填：输出 CSV 路径；per-subject 必填：每学科抽取数量；seed 选填：随机种子；filter-single-space-question 选填：过滤仅 1 行（单空）记录
uv run python -m scripts.sample_answer_records \
  --src data/sub_questions/many_space_question_answer_record_ocr_1113_1119_v4.csv \
  --dst data/sub_questions/sample_for_eval.csv \
  --per-subject 500 \
  --seed 42 \
  --filter-single-space-question

# 过滤作答完整的记录（可忽略填充或截断）
# src 必填：源 CSV；dst 必填：输出 CSV；question-storage 选填：题目 JSON 存储目录；ignore-slot-fill 选填：忽略空内容但校验条数；max-per-subject 选填：每学科最多保留条数
uv run python -m scripts.filter_answer_records \
  --src data/sub_questions/sample_for_eval.csv \
  --dst data/sub_questions/sample_for_eval_filtered.csv \
  --question-storage data/json_data \
  --max-per-subject 200

# 运行评测（示例：开启 thinking，题干/答案/解析图文混排）
# dataset 必填：CSV 路径；question-storage 选填：题目 JSON 目录；output-dir 选填：输出目录；concurrency 选填：并发数；model-name 选填：模型名；enable-doubao-thinking 选填：豆包思考；as-image 选填：图文混排的字段列表（question,answer,analysis）；keep-raw-html 选填：题目解析等保留原始 HTML
uv run python -m experiments.runner \
  --dataset data/sub_questions/sample_for_eval_filtered.csv \
  --question-storage data/json_data \
  --output-dir runs \
  --concurrency 10 \
  --model-name doubao-seed-1-6-251015 \
  --keep-raw-html \
  --as-image answer,analysis

# 渲染 HTML 报告（按学科拆分，可选抽样）
# run_dir 必填；output 选填；sample-nonsense-cap 选填：每学科最大样本数（按乱涂乱画占比分配，0 表示不过滤）；disable-nonsense-control 选填：关闭乱涂乱画比例控制；disable-sample 选填：完全关闭抽样；shuffle-answer-records 选填：按 answer_record_id 随机打乱顺序（HTML 与 CSV 对齐）；shuffle-seed 选填：打乱随机种子；space-num-cap 选填：抽样与 shuffle 后按学科截断 slot 总数
uv run python -m reporting.run_report \
  runs/20251125-195513 \
  --sample-nonsense-cap 40 \
  --shuffle-answer-records \
  --shuffle-seed 42 \
  --space-num-cap 300

# 计算评测指标
# --run-dir 必填：包含 merged_with_labels_1128.csv 的目录；--output-json 选填：指标 JSON 输出路径；--output-csv 选填：摘要 CSV 输出路径
uv run python -m metrics.compute_metrics \
  --run-dir runs/20251125-195513
