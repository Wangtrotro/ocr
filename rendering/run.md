# 渲染评测结果为 HTML 报告（按学科拆分，可选抽样）
# run_dir 必填：包含 results/*.json 的 run 目录；output 选填：输出 HTML 路径；sample-nonsense-cap 选填：每学科最大样本数（按乱涂乱画占比分配，0 表示不过滤）；disable-nonsense-control 选填：关闭乱涂乱画比例控制；disable-sample 选填：完全关闭抽样；shuffle-answer-records 选填：按 answer_record_id 随机打乱顺序（HTML 与 CSV 对齐）；shuffle-seed 选填：打乱随机种子；space-num-cap 选填：抽样与 shuffle 后按学科截断 slot 总数
uv run python -m rendering.html_renderer \
  /Users/zhoulei/Documents/working_dir/subjective_evaluator/new_eval_project/runs/20251125-213106 \
  --sample-nonsense-cap 40 \
  --shuffle-answer-records \
  --shuffle-seed 42 \
  --space-num-cap 300
