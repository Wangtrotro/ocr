# 评测数据字段说明（many_space_question_answer_record_ocr_1113_1119_v4.csv）

- `answer_record_id`：一次作答记录的唯一 ID，同一题（question_id）的一次作答可能拆成多行（子题/多空各一行）。
- `question_id`：题目 ID。
- `sub_question_index`：子题序号（0 表示母题/材料题自身）。
- `space_index`：子题内空序号，从 0 开始。`sub_question_index + space_index` 组合对应题干中的【作答区域】编号（按全局递增）。
- `total_space_num`：该子题的空总数（辅助校验）。
- `space_content`：学生在对应空的作答内容；当 `space_answer_type` 为“白板/拍照”等时通常是 URL，否则可能是纯文本。
- `space_answer_type`：作答类型（白板、拍照、文本等），用于区分需要取图还是直接用文本。
- `subject_name`：学科名称，可用于抽样/分组。
数据特点与使用要点：
- 一个 `answer_record_id` 代表同一题的一次完整作答，可能包含多行（多子题、多空）。
- 定位某个作答空：用 (`question_id`, `sub_question_index`, `space_index`)；再映射到题干里的【作答区域N】时，按照题目解析时的全局递增编号。
- 作答内容处理：若 `space_answer_type` 指示有图（白板/拍照等），需要取 `space_content` 中的 URL；否则直接用 `space_content` 作为文本。
- 抽样：通常按 `subject_name`、`space_answer_type` 过滤或均衡抽样，再按 `answer_record_id` 聚合同一次作答。***
