# 参数: --src(必填, raw作答CSV), --dst(必填, eval_sample输出CSV), --question-storage(选填, 题目JSON目录), --per-subject(必填, 每学科抽样记录数), --seed(选填, 随机种子), --subjects(选填, 指定学科列表), --max-empty-slots-per-record(选填, 每记录最多允许空白未作答空数)
uv run python -m src.obg.data_process.step1_prepare_and_sample \
  --src data/answer_record_data/science_data_0226/raw.csv \
  --dst data/merged_data/science_data_0226/eval_sample.csv \
  --question-storage data/json_data \
  --per-subject 200 \
  --seed 42 \
  --subjects 数学 物理 化学 生物 \
  --max-empty-slots-per-record 0

# 参数: --dataset(必填, step1输出eval_sample.csv), --question-storage(选填, 题目JSON目录), --output-dir(必填, 实验输出根目录), --concurrency(选填, 并发数), --model-name(必填, 模型名), --name(必填, 实验名), --keep-raw-html(选填, 保留原始HTML), --as-image(选填, 图文混排字段), --workflow-version(选填, v1或v2)
uv run python -m src.obg.data_process.step2_run_inference \
  --dataset data/merged_data/science_data_0226/eval_sample.csv \
  --question-storage data/json_data \
  --output-dir data/answer_record_data_inference \
  --concurrency 50 \
  --model-name doubao-seed-1-6-251015 \
  --name exp_science_data_0226_v1 \
  --keep-raw-html \
  --as-image answer,analysis \
  --workflow-version v1

# 参数: --run-dir(必填, 实验目录), --output-run-dir(选填, 抽样后run目录), --sample-nonsense-cap(选填, 每学科抽样上限), --shuffle-answer-records(选填, 打乱记录), --shuffle-seed(选填, 打乱种子), --space-num-cap(选填, 每学科slot上限)
uv run python -m src.obg.data_process.step3_sample_labeling_set \
  --run-dir data/answer_record_data_inference/exp_science_data_0226_v1 \
  --sample-nonsense-cap 100 \
  --shuffle-answer-records \
  --shuffle-seed 42

# 参数: --run-dir(必填, 抽样后run目录), --output(选填, 输出HTML路径)
uv run python -m src.obg.data_process.step4_render_labeling_html \
  --run-dir data/answer_record_data_inference/exp_science_data_0226_v1_sample_for_labeling

# 参数: --src(必填, 人工标注raw CSV), --dst(必填, 人工标注clean CSV)
uv run python -m src.obg.data_process.step5_clean_human_label \
  --src data/human_label_data/science_data_0226/raw.csv \
  --dst data/human_label_data/science_data_0226/clean.csv

# 参数: --run-dir(必填, 实验目录), --human-label(必填, step5输出clean CSV), --dataset(必填, step1输出eval_sample.csv), --output(必填, 合并输出CSV)
uv run python -m src.obg.data_process.step6_merge_and_validate \
  --run-dir runs/exp_science_data_0226_v1 \
  --human-label data/human_label_data/science_data_0226/clean.csv \
  --dataset data/merged_data/science_data_0226/eval_sample.csv \
  --output data/merged_data/science_data_0226/merged_with_labels.csv

# 参数: --merged(必填, step6输出merged CSV), --output(必填, 指标JSON输出路径)
uv run python -m src.obg.metrics.compute_metrics \
  --merged data/merged_data/science_data_0226/merged_with_labels.csv \
  --output data/merged_data/science_data_0226/metrics.json

# 参数: --run-dir(必填, 实验目录), --format(选填, html/markdown/both), --merged(必填, step6输出merged CSV), --output-html(选填, 报告HTML输出路径), --title(选填, 报告标题), --per-subject-exclude(选填, 输出分学科报告)
uv run python -m src.obg.reporting.eval_report \
  --run-dir runs/exp_science_data_0226_v1 \
  --format html \
  --merged data/merged_data/science_data_0226/merged_with_labels.csv \
  --output-html runs/exp_science_data_0226_v1/eval_result/report.html \
  --title 理科评估结果 \
  --per-subject-exclude
