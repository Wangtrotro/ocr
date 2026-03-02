# 当天重构会话总结（数据流程）

## 1. 本次会话已完成

1. 数据目录重构完成（按批次管理）：
   - `data/answer_record_data/science_data_0226/raw.csv`
   - `data/answer_record_data/base_1119/raw.csv`
   - `data/human_label_data/base_1119/clean.csv`
   - `data/merged_data/<batch>/`（作为流程产物目录）
   - 保留 `data/json_data/` 供题库读取

2. `data_process` 主流程重构完成，当前顺序为：
   - `step1_prepare_and_sample.py`
   - `step2_run_inference.py`
   - `step3_sample_labeling_set.py`
   - `step4_render_labeling_html.py`
   - `step5_clean_human_label.py`
   - `step6_merge_and_validate.py`

3. 抽样与渲染已解耦：
   - `step3_sample_labeling_set.py` 负责 `sample-nonsense-cap` 抽样
   - `step4_render_labeling_html.py` 只负责渲染（不再做抽样决策）

4. 渲染模块命名调整完成：
   - 原 `rendering/html_renderer.py` 已重命名为 `rendering/labeling_review_html_renderer.py`
   - 标注前浏览与评测后报告语义分离更清晰

5. `white_board_content` 改为可选字段：
   - 若数据中缺失该列，流程自动补空列，不阻塞执行
   - 评测主输入仍要求 `space_content` 等关键列

6. `step5_clean_human_label.py` 已改为模板模式：
   - 不再内置固定清洗映射
   - 每次人工标注格式变化时，仅需重写 `build_clean_dataframe(raw_df)`
   - 输出格式契约固定并强校验

## 2. 当前标准流程（可执行）

1. `step1`：从 raw 作答数据生成 `eval_sample.csv`
2. `step2`：运行推理，输出到指定目录（当前使用 `data/answer_record_data_inference/...`）
3. `step3`：基于 `nonsense_result` 构建标注抽样集（`*_labeling` 目录）
4. `step4`：渲染标注前样本浏览 HTML
5. 人工标注（外部动作）
6. `step5`：清洗人工标注到固定输出契约
7. `step6`：merge + validate 产出 `merged_with_labels.csv`
8. `src.obg.metrics.compute_metrics` + `src.obg.reporting.eval_report` 生成最终评测报告

## 3. 当前已知注意事项

1. `step2 --concurrency` 参数当前在 `experiments/runner.py` 中未真正生效（代码里外层并发仍是固定 semaphore），会导致提速不明显。
2. 标注前渲染时，`run_dir` 应优先指向抽样目录（`*_labeling`），否则会渲染全量结果。
3. `rendering/run.md` 需要避免引用已不存在的 `eval_result_markdown_render.py`（当前仅保留 HTML 最终报告流程）。
4. 旧 `scripts/*` 仍有历史命令文档引用，但主流程已迁移到 `data_process/*`。

## 4. 后续待办（下一阶段）

1. 修正 `experiments/runner.py` 并发参数，让 `--concurrency` 真正生效。
2. 把所有文档命令统一到 `data_process/run.md`（清理旧 `run_art_label_cmd.md`、`run_hack_label_cmd.md`、`run.md` 里的旧入口）。
3. 评估并下线 `scripts/` 的历史脚本（先标注可删清单，再删除）。
4. 在 `step3_sample_labeling_set.py` 增加可复现产物（如保存抽样清单 CSV/JSON）便于追溯。
5. 确认是否将 `step5 + step6` 合并为单步，以维持 `step1~step5` 编号风格。

---

结论：数据重构主干已跑通，后续重点是“并发性能修正 + 文档入口收敛 + 历史脚本清理”。
