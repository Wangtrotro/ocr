# 运行 slot 级评测
# --dataset 必填：作答记录 CSV 路径
# --question-storage：题目 JSON 存储目录，默认 data/json_data
# --output-dir：输出根目录，默认 runs
# --limit：仅处理前 N 个 answer_record_id，可选
# --concurrency：并发线程数，默认 4
# --model-name：模型名称，含 doubao 自动用 ark，否则 openrouter，默认 doubao-seed-1-6-251015
# --enable-doubao-thinking：豆包模型开启 thinking（仅 doubao 有效）
# --name：运行名称，默认使用时间戳
<<<<<<< HEAD
uv run python -m experiments.runner --dataset data/sub_questions/sample_for_eval_filtered.csv --question-storage data/json_data --output-dir runs --concurrency 4 --model-name doubao-seed-1-6-251015 --enable-doubao-thinking --as-image answer,analysis
=======
uv run python -m experiments.runner --dataset data/sub_questions/sample_for_eval_filtered.csv --question-storage data/json_data --output-dir runs --concurrency 4 --model-name doubao-seed-1-6-251015 --enable-doubao-thinking --as-image answer,analysis
>>>>>>> 98eca30 (v2)
