# 渲染 eval_result 为 Markdown 报告
# --run-dir run 目录，可选，默认 runs/20251126-151208
# --output 输出 Markdown 路径，可选，默认 run_dir/eval_result/report.md
# --title  报告标题，可选，默认“评估结果”
uv run python -m rendering.eval_result_markdown_render \
  --run-dir runs/20251126-151208 \
  --output runs/20251126-151208/eval_result/report.md \
  --title 评估结果

# 渲染单学科 exclude_nonsense 报告（勾选后按学科生成 report_{subject}_exclude_nonsense.html）
# --per-subject-exclude 启用后自动生成各学科 exclude_nonsense 报告
uv run python -m rendering.eval_result_html_render \
  --run-dir runs/20251126-151208 \
  --merged runs/20251126-151208/merged_with_labels_1128.csv \
  --output runs/20251126-151208/eval_result/report.html \
  --title 评估结果 \
  --per-subject-exclude
