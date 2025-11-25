issue1:
- 现象：answer_record_id=75704381，question=q1j185292dbr26，CSV 有3条非空作答（sub_question_index 0/1/2），但构建出的 slots 只有2个，校对时报 “slots=2, 非空作答=3” 被丢弃。
- 根因1：`question_bank/xiaoluxue.py` 只遍历了一层 `subQuestionList`，忽略了 `q1j185293fbr28` 内部嵌套的两个子题（q1j185cjs8brg9、q1j185cjt8brga），导致这些空白未生成 slot。
- 根因2：包装子题 `q1j185293fbr28` 的选项 A/B/C/D 均为空值，`_collect_answer_lines` 仍把 `optionKey` 当答案行，促使 `_render_stem_with_blanks` 给包装子题生成了一个虚假空白 `【作答区域1】`，最终 slots 只包含 `(0,0)` 与包装子题 `(1,0)`，缺少真实的 `(2,0)`。
- 影响：作答映射 `_map_student_answers` 按 `(sub_question_index, blank_index)` 对齐，找不到 `(2,0)`，该题全案被丢弃。
- 建议修复（仅建议，未改代码）：a) 构建文本包时递归/展开处理嵌套 `subQuestionList`；b) `_collect_answer_lines` 过滤 `optionVal` 为空的选项，避免包装题虚造空白；c) 生成 slot 时保留真实子题序号，确保 CSV 的 `(2,0)` 能匹配。
