# 参数: run_dir(必填, 推理或抽样后的run目录), --output(选填, 指定输出html路径), --sample-nonsense-cap(选填, 每学科抽样上限), --disable-nonsense-control(选填, 不按乱答比例控制), --disable-sample(选填, 关闭抽样), --shuffle-answer-records(选填, 打乱记录), --shuffle-seed(选填, 打乱种子), --space-num-cap(选填, 每学科slot上限)
uv run python -m rendering.labeling_review_html_renderer \
  data/answer_record_data_inference/exp_science_data_0226_v1_labeling \
  --output data/answer_record_data_inference/exp_science_data_0226_v1_labeling/report.html \
  --sample-nonsense-cap 80 \
  --shuffle-answer-records \
  --shuffle-seed 42

# 参数: --run-dir(必填, run目录), --output(选填, markdown输出路径), --title(选填, 报告标题)
uv run python -m rendering.eval_result_markdown_render \
  --run-dir data/answer_record_data_inference/exp_science_data_0226_v1 \
  --output data/answer_record_data_inference/exp_science_data_0226_v1/eval_result/report.md \
  --title 评估结果

# 参数: --run-dir(必填, run目录), --merged(必填, merge后的csv), --output(选填, html输出路径), --title(选填, 报告标题), --per-subject-exclude(选填, 输出各学科exclude_nonsense报告)
uv run python -m rendering.eval_result_html_render \
  --run-dir data/answer_record_data_inference/exp_science_data_0226_v1 \
  --merged data/merged_data/science_data_0226/merged_with_labels.csv \
  --output data/answer_record_data_inference/exp_science_data_0226_v1/eval_result/report.html \
  --title 评估结果 \
  --per-subject-exclude
