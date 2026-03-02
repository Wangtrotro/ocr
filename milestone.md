# 本次会话里程碑（可直接续接下一对话）

## 1. 数据流程与标注清洗（step5/step6）
- 已完成 `step5` 对新标注文件的适配：`data/human_label_data/science_data_0226/主观题批改测评表 副本 - 批改-2.26.csv`。
- `data_process/step5_clean_human_label.py` 已按该文件真实列名映射：
  - `回答ID\nanswer_record_id` -> `answer_record_id`
  - `题目ID` -> `question_id`
  - `子题\nsub_question_index` -> `sub_question_index`
  - `空\nspace_index` -> `space_index`
  - `学科` -> `subject`
  - `人工判答结果` -> `human_label_correct`
  - `人工判断是否为乱答` -> `human_label_nonsense`
- 标注中的 `未判断` 已显式处理为 `否`（并打印日志，不静默）。
- 已产出：`data/human_label_data/science_data_0226/clean.csv`（359 行）。

- 已完成 `step6` 跑通：
  - 输出：`data/merged_data/science_data_0226/merged_with_labels.csv`
  - 合并结果：359 行，323 个 `answer_record_id`
- `data_process/step6_merge_and_validate.py` 已修复 `nonsense_result` 的 NaN 兼容（先 `fillna("")` 后校验）。

## 2. 推理与渲染逻辑关键修复
- 修复空作答判分逻辑（`v1/v2`）：
  - 空作答不再调用模型；
  - 直接返回 `result="错误"`，`raw_response="SKIPPED_EMPTY_ANSWER"`。
- 修复图片输入识别（`v1/v2`）：
  - 图片类型集合已扩展为 `{"白板", "拍照", "板书", "图片"}`，避免把图片 URL 当纯文本传给模型。
- `step3` 标注抽样比例已调整为 noisy 5%（clean 95%）。

## 3. 新增 workflow v3（白板轨迹重建后判分）
- 新增：`workflows/slot_grading_v3.py`
  - 基于 v1；
  - 当存在 `white_board_content` 时：
    - 拉取轨迹 JSON；
    - 调用 `render_module.render.render_whiteboard_png` 做 modeling + matplotlib 渲染；
    - 将渲染结果图片送入多模态模型。
  - 渲染缓存目录：`tmp/whiteboard_render_cache/`
- `experiments/runner.py` 已接入 `v3`：
  - `--workflow-version` 支持 `v1/v2/v3`
  - `_map_student_answers` 已透传 `white_board_content`

## 4. 实验目录与脚本
- 已创建并整理：
  - `runs/exp_keephtml_whiteboard_v3/`
  - `runs/exp_keephtml_whiteboard_v1/`
- 两个目录均包含：
  - `run.sh`
  - `metric_and_render.sh`
- `v3` 已统一改为输出到 `runs`（不再写入 `data/answer_record_data_inference`）。
- 已将已生成的 `v3` 结果搬回：
  - `runs/exp_keephtml_whiteboard_v3/{config.json,summary.csv,metrics.json,results/}`

## 5. 指标脚本兼容修复
- `runs/.../metric_and_render.sh` 已修正 `metric.compute_metrics` 参数：
  - 使用 `--output-json`，不再使用歧义参数 `--output`。
- `metric/compute_metrics.py` 已做两处兼容修复：
  1. 字符串清洗由 `applymap` 改为 `map`（兼容当前 pandas 版本）。
  2. 自动兼容 step6 列名：
     - 若缺 `model_result_normalized`，回退用 `model_result`
     - 若缺 `model_nonsense_result`，回退用 `nonsense_result`
- 已实测 `v3` 目录下 metrics 计算可成功输出：
  - `eval_result/metrics.json`
  - `eval_result/metrics_summary.csv`
  - `eval_result/confusion_matrix/`
  - `eval_result/per_label_metrics.csv`

## 6. 本会话排查结论（供下轮快速对齐）
- `app.log` 不能直接按末尾固定行做“请求-响应一一配对”统计（并发+重试+任务混合会失真）。
- 正确率统计应以 `results/*.json` / `summary.csv` 为准，并区分“全量口径”与“非空作答口径”。
- `nonsense_result` 的空值在 CSV 中读成 NaN 是正常现象，后续统一按空串处理。

## 7. 下一会话建议起点
- 如果继续对比 v1/v3：
  1. 先分别跑 `runs/exp_keephtml_whiteboard_v1/run.sh` 与 `runs/exp_keephtml_whiteboard_v3/run.sh`
  2. 再跑各自 `metric_and_render.sh`
  3. 对比 `eval_result/metrics_summary.csv` 与 `report.html`。

## 8. 语义统一任务（概念/功能/架构）
- 目标：统一“正确性结果语义”和“乱答结果语义”的字段标准，确保评估、渲染、分析链路使用同一语义契约。
- 功能要求：任何上游流程产物进入评估与报告前，都具备一致且可验证的标准语义字段，避免跨模块字段名差异导致运行失败或解释偏差。
- 架构方向：在数据合并后的统一出口层定义标准语义模型，下游模块仅依赖该标准模型，不再耦合历史命名或来源差异。
