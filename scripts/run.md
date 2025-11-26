# 打印指定题目（按 test_question_ids 列表）
uv run python -m scripts.print_questions

# 按学科抽样 answer_record_id 并导出子集 CSV
# --src 必填：源 CSV；--dst 必填：输出 CSV；--per-subject 选填：每学科抽取数量，默认 40；--seed 选填：随机种子；--filter-single-space-question 选填：过滤仅 1 行（单空）记录
uv run python -m scripts.sample_answer_records \
  --src data/sub_questions/many_space_question_answer_record_ocr_1113_1119_v4.csv \
  --dst data/sub_questions/sample_for_eval.csv \
  --per-subject 150 \
  --seed 42 \
  --filter-single-space-question

# 筛选作答完整的 answer_record_id（预取题目后过滤，并可按学科截断）
# --src 必填：源 CSV；--dst 必填：输出 CSV；--question-storage 选填：题目 JSON 存储目录
# --ignore-slot-fill 选填：只校验条数与 slot 数匹配，忽略内容为空
# --max-per-subject 选填：每学科最多保留的 answer_record_id 数量（默认不限，示例为 40）
uv run python -m scripts.filter_answer_records \
  --src data/sub_questions/sample_for_eval.csv \
  --dst data/sub_questions/sample_for_eval_filtered.csv \
  --question-storage data/json_data \
  --max-per-subject 40
