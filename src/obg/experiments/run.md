# 运行 slot 级评测
# --dataset 必填：作答记录 CSV 路径
# --question-storage 选填：题目 JSON 存储目录，默认 data/json_data
# --output-dir 选填：输出根目录，默认 runs
# --limit 选填：仅处理前 N 个 answer_record_id
# --concurrency 选填：并发线程数，默认 4
# --model-name 选填：模型名称，含 doubao 自动用 ark，否则 openrouter，默认 doubao-seed-1-6-251015
# --enable-doubao-thinking 选填：豆包模型开启 thinking（仅 doubao 有效）
# --keep-raw-html 选填：题干/答案/解析保留原始 HTML
# --as-image 选填：逗号分隔字段列表（question,answer,analysis），按图文混排拆分
# --name 选填：运行名称，默认使用时间戳
uv run python -m src.obg.experiments.runner \
  --dataset data/sub_questions/sample_for_eval_filtered.csv \
  --question-storage data/json_data \
  --output-dir runs \
  --concurrency 4 \
  --model-name doubao-seed-1-6-251015 \
  --enable-doubao-thinking \
  --as-image answer,analysis
