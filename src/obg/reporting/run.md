# 渲染 eval_result 为报告（HTML + Markdown，一条命令输出）
# --run-dir 必填：run 目录
# --merged 必填：合并后的 CSV
# --output-md 选填：输出 Markdown 路径，默认 run_dir/eval_result/report.md
# --output-html 选填：输出 HTML 路径，默认 run_dir/eval_result/report.html
# --title 选填：报告标题，默认“评估结果”
# --per-subject-exclude 选填：按学科生成 exclude_nonsense 报告
uv run python -m src.obg.reporting.eval_report \
  --run-dir runs/20251126-151208 \
  --merged runs/20251126-151208/merged_with_labels_1128.csv \
  --output-md runs/20251126-151208/eval_result/report.md \
  --output-html runs/20251126-151208/eval_result/report.html \
  --title 评估结果 \
  --per-subject-exclude
