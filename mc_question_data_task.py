'''PyODPS 3
请确保不要使用从 MaxCompute下载数据来处理。下载数据操作常包括Table/Instance的open_reader以及 DataFrame的to_pandas方法。
推荐使用 MaxFrame DataFrame（从 MaxCompute 表创建）来处理数据，MaxFrame DataFrame数据计算发生在MaxCompute集群，无需拉数据至本地。
MaxFrame相关介绍及使用可参考：https://help.aliyun.com/zh/maxcompute/user-guide/maxframe
'''

import json
import re
import time
import traceback
from typing import List, Tuple

import pandas as pd
from odps import ODPS
from odps.df import DataFrame


# ============================================================================
# 文本处理函数 - 在 MaxCompute 上通过 map 并行执行
# ============================================================================


def decode_html_entities(text):
    """HTML实体解码 - 用于 map 和本地调用"""
    if not text:
        return ""

    replacements = {
        "&nbsp;": " ",
        "&lt;": "<",
        "&gt;": ">",
        "&amp;": "&",
        "\\u003c": "<",
        "\\u003e": ">",
    }

    for old, new in replacements.items():
        text = text.replace(old, new)

    # 合并多个空白字符
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def remove_html_tags(text):
    """移除HTML标签 - 用于 map 和本地调用"""
    if not text or text == "":
        return ""

    # 移除HTML标签
    clean_text = re.sub(r"<[^>]+>", "", str(text))
    # 合并多个空白字符
    clean_text = re.sub(r"\s+", " ", clean_text)
    return clean_text.strip()


def build_options(options_str):
    """构建选项字符串 - 用于 map 和本地调用"""
    if not options_str:
        return ""

    try:
        options = json.loads(options_str)
        if not isinstance(options, list):
            return ""

        opts = []
        for opt in options:
            if isinstance(opt, dict):
                option_key = opt.get("optionKey", "")
                option_val = opt.get("optionVal", "")

                if option_key and option_val:
                    opts.append(f"{option_key}.{option_val}")
                elif option_key:
                    opts.append(option_key)
                elif option_val:
                    opts.append(option_val)

        return " ".join(filter(None, opts)) + (" " if opts else "")
    except:  # noqa: E722
        return ""


def build_standalone_question(content_str):
    """构建独立问题 - 用于 map 和本地调用"""
    if not content_str:
        return ""

    try:
        content = json.loads(content_str)
        main_content = content.get("questionStem", "")
        option_matrix = content.get("questionOptionMatrix")
        option_list = content.get("questionOptionList")

        if not option_matrix and not option_list:
            return str(main_content)

        # 构建选项
        opts = ""
        if option_list and len(option_list) > 0:
            opts = build_options(json.dumps(option_list))
        elif option_matrix and len(option_matrix) > 0:
            flattened = [item for sublist in option_matrix for item in sublist]
            opts = build_options(json.dumps(flattened))

        return f"{main_content}\n{opts}" if opts else str(main_content)
    except:  # noqa: E722
        return str(content_str)


def build_standalone_answer(answer_str):
    """构建独立答案 - 用于 map 和本地调用"""
    if not answer_str:
        return ""

    try:
        answer = json.loads(answer_str)
        option_matrix = answer.get("answerOptionMatrix")
        option_list = answer.get("answerOptionList")

        if not option_matrix and not option_list:
            return ""

        if option_list and len(option_list) > 0:
            return build_options(json.dumps(option_list))
        elif option_matrix and len(option_matrix) > 0:
            flattened = [item for sublist in option_matrix for item in sublist]
            return build_options(json.dumps(flattened))
    except:  # noqa: E722
        return ""

    return ""


# ============================================================================
# 数据加载和筛选 - 使用 PyODPS DataFrame
# ============================================================================


def get_valid_question_records(o: ODPS, bizdate: str) -> List[Tuple[str, str]]:
    """
    获取有效的题目记录 (question_id, question_version_id)
    使用 PyODPS DataFrame 进行分布式计算

    Returns:
        List[Tuple[str, str]]: [(question_id, question_version_id), ...]
    """
    print("\n[步骤1] 使用 PyODPS DataFrame 筛选有效题目...")

    # 1. 创建 DataFrame（在 MaxCompute 上执行）
    df = DataFrame(o.get_table("db_question_tbl_question_history"))
    df = df[(df.ds == bizdate) & (df.deleted == 0) & (df.question_type < 999)]
    
    print(f"历史表分区 {bizdate} 数据加载完成")

    # 2. 提取单题（在 MaxCompute 上执行）
    single_questions = df[
        (df.is_parent_child_question == 0) & (df.is_newest_publish == 1)
    ][["question_id", "question_version_id"]]

    # 仅将 question_id 和 question_version_id 拉到本地（数据量很小）
    single_records = set(
        zip(
            single_questions["question_id"].to_pandas().tolist(),
            single_questions["question_version_id"].to_pandas().tolist(),
        )
    )
    print(f"单题数量: {len(single_records)}")

    # 3. 提取父题（在 MaxCompute 上执行）
    parent_questions = df[
        (df.is_parent_child_question == 1)
        & (df.is_newest_publish == 1)
        & (df.root_question_id.astype("string") == df.question_id.astype("string"))
    ][["question_id", "question_version_id", "sub_question_info"]]

    # 将父题信息拉到本地（用于遍历子题树）
    parent_pandas = parent_questions.to_pandas()
    parent_records = set(
        zip(parent_pandas["question_id"].tolist(), parent_pandas["question_version_id"].tolist())
    )
    print(f"父题数量: {len(parent_records)}")

    # 4. 递归提取所有子题（需要在本地进行树遍历）
    all_child_records = set()

    # 从父题的 sub_question_info 中提取一级子题
    for _, row in parent_pandas.iterrows():
        sub_info = row["sub_question_info"]
        if not sub_info or str(sub_info) == "nan":
            continue

        try:
            info = json.loads(sub_info)
            for item in info.get("sub_question_item_list", []):
                q_id = item.get("question_id")
                q_ver_id = item.get("question_version_id")
                if q_id and q_ver_id:
                    all_child_records.add((q_id, q_ver_id))
        except (json.JSONDecodeError, AttributeError, TypeError):
            continue

    # 迭代提取多层子题
    all_child_ids = {record[0] for record in all_child_records}
    processed_ids = set()

    # 将全表数据拉到本地用于快速查询（这里是不可避免的）
    # 但我们只拉取必要的字段以减少内存占用
    df_for_traversal = df[
        ["question_id", "question_version_id", "is_leaf_question", "sub_question_info"]
    ].to_pandas()
    df_indexed = df_for_traversal.set_index("question_id")

    while all_child_ids:
        new_ids = all_child_ids - processed_ids
        if not new_ids:
            break

        processed_ids.update(new_ids)

        try:
            current_level_df = df_indexed.loc[list(new_ids)]
            non_leaf_mask = current_level_df["is_leaf_question"] != 1

            if non_leaf_mask.any():
                next_level_sub_infos = current_level_df.loc[
                    non_leaf_mask, "sub_question_info"
                ].dropna()

                if not next_level_sub_infos.empty:
                    next_level_records = set()
                    for sub_info in next_level_sub_infos:
                        try:
                            info = json.loads(sub_info)
                            for item in info.get("sub_question_item_list", []):
                                q_id = item.get("question_id")
                                q_ver_id = item.get("question_version_id")
                                if q_id and q_ver_id:
                                    next_level_records.add((q_id, q_ver_id))
                        except (json.JSONDecodeError, AttributeError, TypeError):
                            continue

                    all_child_records.update(next_level_records)
                    all_child_ids = {record[0] for record in next_level_records}
                else:
                    break
            else:
                break
        except KeyError:
            break

    print(f"子题数量: {len(all_child_records)}")

    # 5. 合并所有有效记录
    all_valid_records = single_records | parent_records | all_child_records
    print(f"总有效题目数量: {len(all_valid_records)}")
    return list(all_valid_records)


def load_and_merge_data(o: ODPS, bizdate: str, valid_records: List[Tuple[str, str]]) -> DataFrame:
    """
    加载并合并历史表和内容表数据
    使用 semi_join 高效过滤，替代 IN 子句

    Args:
        o: ODPS 实例
        bizdate: 业务日期
        valid_records: 有效的 (question_id, question_version_id) 对列表

    Returns:
        DataFrame: 合并后的 PyODPS DataFrame
    """
    print("\n[步骤2] 使用 PyODPS DataFrame 进行数据合并...")

    # 1. 将本地的 valid_records 转换为 PyODPS DataFrame
    if not valid_records:
        raise ValueError("valid_records 列表不能为空")

    valid_records_df = DataFrame(
        pd.DataFrame(valid_records, columns=["question_id", "question_version_id"])
    ).distinct()

    # 2. 加载历史表并使用 semi_join 高效过滤
    history_table = o.get_table("db_question_tbl_question_history")

    # 使用 semi_join 过滤 history_df
    history_partition_spec = f"ds={bizdate}"
    if not history_table.exist_partition(history_partition_spec):
        raise ValueError(f"分区 {history_partition_spec} 在表 db_question_tbl_question_history 中不存在")
    history_from_partition_df = DataFrame(history_table.get_partition(history_partition_spec))
    filtered_history_df = history_from_partition_df.join(valid_records_df, on=["question_id", "question_version_id"], how='inner')
    filtered_history_df = filtered_history_df[history_from_partition_df.schema.names]

    print("历史表数据筛选完成")

    # 3. 加载内容表并使用 semi_join 高效过滤
    content_table = o.get_table("db_question_tbl_question_content_history")

    # 使用 semi_join 过滤 content_df
    content_partition_spec = f"ds={bizdate}"
    if not content_table.exist_partition(content_partition_spec):
        raise ValueError(f"分区 {content_partition_spec} 在表 db_question_tbl_question_content_history 中不存在")
    content_from_partition_df = DataFrame(content_table.get_partition(content_partition_spec))
    filtered_content_df = content_from_partition_df.join(valid_records_df, on=["question_id", "question_version_id"], how='inner')
    filtered_content_df = filtered_content_df[content_from_partition_df.schema.names]

    print("内容表数据筛选完成")

    # 4. 执行 JOIN（在 MaxCompute 上分布式执行）
    merged_df = filtered_history_df.join(
        filtered_content_df, on=["question_id", "question_version_id"], how="inner"
    )

    print("数据合并完成")

    return merged_df


# ============================================================================
# 独立题处理 - 使用 PyODPS DataFrame 和 map
# ============================================================================


def process_standalone_questions_distributed(merged_df: DataFrame) -> DataFrame:
    """
    处理独立题目 - 使用 PyODPS DataFrame 和 map 在 MaxCompute 上并行执行

    Args:
        merged_df: 合并后的 DataFrame

    Returns:
        DataFrame: 处理后的独立题 DataFrame
    """
    print("\n[步骤3] 使用 PyODPS DataFrame 处理独立题...")

    # 1. 筛选独立题（在 MaxCompute 上执行）
    standalone_df = merged_df[merged_df.is_parent_child_question == 0]

    # 2. 应用 map 处理内容（在 MaxCompute 集群上并行执行）
    # 注意：直接使用普通 Python 函数，无需装饰器
    standalone_df = standalone_df[
        standalone_df,
        standalone_df.question_content.map(build_standalone_question, rtype="string").rename(
            "content_parsed"
        ),
        standalone_df.question_answer.map(build_standalone_answer, rtype="string").rename(
            "answer_parsed"
        ),
    ]

    # 解码 HTML 实体
    standalone_df = standalone_df[
        standalone_df,
        standalone_df.content_parsed.map(decode_html_entities, rtype="string").rename(
            "content_decoded"
        ),
        standalone_df.answer_parsed.map(decode_html_entities, rtype="string").rename(
            "answer_decoded"
        ),
        standalone_df.question_explanation.fillna("")
        .map(decode_html_entities, rtype="string")
        .rename("explanation_decoded"),
    ]

    # 清理 HTML 标签
    standalone_df = standalone_df[
        standalone_df,
        standalone_df.content_decoded.map(remove_html_tags, rtype="string").rename("content"),
        standalone_df.answer_decoded.map(remove_html_tags, rtype="string").rename("answer"),
        standalone_df.explanation_decoded.map(remove_html_tags, rtype="string").rename(
            "analysis"
        ),
    ]

    # 3. 选择和重命名字段
    result_df = standalone_df[
        [
            standalone_df.question_id.astype("string").rename("question_id"),
            standalone_df.content,
            standalone_df.content_decoded.rename("content_raw"),
            standalone_df.answer,
            standalone_df.answer_decoded.rename("answer_raw"),
            standalone_df.analysis,
            standalone_df.explanation_decoded.rename("analysis_raw"),
            standalone_df.question_type.fillna(0).astype("int").rename("question_type"),
            standalone_df.question_topic.fillna("").rename("question_topic"),
            standalone_df.question_difficult.fillna(0).astype("int").rename("difficulty_level"),
            standalone_df.question_answer_mode.fillna(0).astype("int").rename("answer_mode"),
            standalone_df.subject.fillna(0).astype("int").rename("subject_enum"),
            standalone_df.phase.fillna(0).astype("int"),
            standalone_df.base_tree_id.fillna(0).astype("int"),
            standalone_df.base_tree_node_ids.fillna(""),
            standalone_df.label_question_type.fillna(0).astype("int").rename("label_type"),
            standalone_df.province_code.fillna(0).astype("int"),
            standalone_df.city_code.fillna(0).astype("int"),
            standalone_df.area_code.fillna(0).astype("int"),
            standalone_df.question_year.fillna(0).astype("int"),
            standalone_df.create_time_x.rename("create_time"),
            standalone_df.update_time_x.rename("update_time"),
        ]
    ]

    from odps.df import Scalar

    # 空字符串列
    result_df = result_df[
        result_df,
        Scalar("").rename("remark"),
        Scalar("").rename("extend_info"),
    ]

    # 时间字段处理
    col_names = [(c.name if hasattr(c, 'name') else c) for c in result_df.columns]
    dtypes = result_df.dtypes  # dict: 列名 -> 类型字符串
    result_df = result_df.select(*[
        result_df[name].astype('datetime').rename(name) if 'timestamp' in str(dtypes[name]).lower()
        else result_df[name]
        for name in col_names
    ])

    print("独立题处理完成")
    return result_df


# ============================================================================
# 父子题处理 - 混合策略
# ============================================================================


def process_parent_sub_questions_hybrid(merged_df: DataFrame) -> DataFrame:
    """
    处理父子题（材料题） - 混合策略
    1. 使用 PyODPS DataFrame 筛选数据
    2. 将父子题数据拉到本地进行树遍历和内容合并
    3. 复用相同的文本处理函数

    Args:
        merged_df: 合并后的 DataFrame

    Returns:
        DataFrame: 处理后的父子题 DataFrame
    """
    print("\n[步骤4] 处理父子题（材料题）...")

    # 1. 筛选父子题（在 MaxCompute 上执行）
    parent_sub_df = merged_df[merged_df.is_parent_child_question != 0]

    # 2. 将数据拉到本地（这是不可避免的，因为需要递归遍历树结构）
    parent_sub_pandas = parent_sub_df.to_pandas()

    if parent_sub_pandas.empty:
        print("没有父子题数据")
        return None

    print(f"父子题数量: {len(parent_sub_pandas)}")

    # 3. 在本地处理父子题
    records = []

    # 按root_question_id分组处理
    for root_id, group in parent_sub_pandas.groupby("root_question_id"):
        try:
            # 找出根题
            root_questions = group[group["question_id"] == root_id]
            if root_questions.empty:
                continue

            root_row = root_questions.iloc[0]

            # 构建parent_map
            parent_map = {}
            for _, row in group.iterrows():
                if pd.notna(row["parent_question_id"]) and row["parent_question_id"]:
                    parent_map[row["question_id"]] = row["parent_question_id"]

            # 获取层级
            def get_level(q_id):
                if q_id == root_id:
                    return 0
                parent = parent_map.get(q_id)
                if parent:
                    return 1 + get_level(parent)
                return 0

            # 获取子题
            def get_children(parent_id):
                children = []
                for q_id, p_id in parent_map.items():
                    if p_id == parent_id:
                        children.append(q_id)
                return sorted(children)

            # 递归构建题目树
            all_contents = []
            all_answers = []

            def build_tree(q_id, level_prefix=""):
                q_rows = group[group["question_id"] == q_id]
                if q_rows.empty:
                    return

                q_row = q_rows.iloc[0]

                # 复用相同的函数
                content = build_standalone_question(q_row["question_content"])
                answer = build_standalone_answer(q_row["question_answer"])

                content = decode_html_entities(content)
                answer = decode_html_entities(answer)

                level = get_level(q_id)
                if level == 0:
                    all_contents.append("材料题：")
                    all_contents.append(content)
                    if answer:
                        all_answers.append(f"材料题答案：{answer}")
                else:
                    all_contents.append(f"{level_prefix}{content}")
                    if answer:
                        all_answers.append(f"{level_prefix}{answer}")

                children = get_children(q_id)
                for idx, child_id in enumerate(children, 1):
                    child_level = get_level(child_id)
                    if child_level == 1:
                        child_prefix = f"({idx}) "
                    elif child_level == 2:
                        numerals = ["①", "②", "③", "④", "⑤", "⑥", "⑦", "⑧", "⑨", "⑩"]
                        child_prefix = (
                            f"  {numerals[idx - 1] if idx <= 10 else str(idx)}. "
                        )
                    elif child_level == 3:
                        letters = "abcdefghijklmnopqrstuvwxyz"
                        child_prefix = (
                            f"    {letters[idx - 1] if idx <= 26 else str(idx)}) "
                        )
                    else:
                        child_prefix = f"      {idx}. "

                    build_tree(child_id, child_prefix)

            # 构建题目树
            build_tree(root_id)

            # 合并内容
            merged_content = "\n".join(all_contents)
            merged_answer = "\n".join(all_answers) if all_answers else ""
            explanation = decode_html_entities(root_row.get("question_explanation", ""))

            # 创建记录
            record = {
                "question_id": str(root_row["question_id"]),
                "content": remove_html_tags(merged_content),
                "content_raw": merged_content,
                "answer": remove_html_tags(merged_answer),
                "answer_raw": merged_answer,
                "analysis": remove_html_tags(explanation),
                "analysis_raw": explanation,
                "question_type": root_row["question_type"],
                "question_topic": root_row.get("question_topic", ""),
                "difficulty_level": int(root_row["question_difficult"])
                if pd.notna(root_row["question_difficult"])
                else 0,
                "answer_mode": int(root_row["question_answer_mode"])
                if pd.notna(root_row["question_answer_mode"])
                else 0,
                "subject_enum": int(root_row["subject"])
                if pd.notna(root_row["subject"])
                else 0,
                "phase": int(root_row["phase"]) if pd.notna(root_row["phase"]) else 0,
                "base_tree_id": int(root_row["base_tree_id"])
                if pd.notna(root_row["base_tree_id"])
                else 0,
                "base_tree_node_ids": str(root_row.get("base_tree_node_ids", "")),
                "label_type": int(root_row["label_question_type"])
                if pd.notna(root_row["label_question_type"])
                else 0,
                "province_code": int(root_row["province_code"])
                if pd.notna(root_row["province_code"])
                else 0,
                "city_code": int(root_row["city_code"])
                if pd.notna(root_row["city_code"])
                else 0,
                "area_code": int(root_row["area_code"])
                if pd.notna(root_row["area_code"])
                else 0,
                "question_year": int(root_row["question_year"])
                if pd.notna(root_row["question_year"])
                else 0,
                "create_time": root_row['create_time_x'],
                "update_time": root_row['update_time_x'],
                "remark": f"merged_from_{len(group)}_questions",
                "extend_info": "",
            }

            records.append(record)
        except Exception as e:
            print(f"处理题组 {root_id} 时出错: {e}")
            continue

    if not records:
        print("没有成功处理的父子题")
        return None

    print(f"处理完成 {len(records)} 个父子题组")

    # 将处理结果转换为 pandas DataFrame
    result_pandas = pd.DataFrame(records)
    return result_pandas


# ============================================================================
# 主函数
# ============================================================================


def main():
    """主函数 - 使用 PyODPS DataFrame 进行分布式处理"""
    TARGET_TABLE = "dwd_question_snapshot"

    start_time = time.time()

    print("=" * 50)
    print("开始数据处理（PyODPS 优化版本 v3）...")
    print("=" * 50)

    try:
        # 获取 ODPS 实例（由 DataWorks 自动注入）
        odps_instance = o # noqa: F821
        bizdate = args["bizdate"]  # noqa: F821

        # 步骤1: 获取有效题目记录
        valid_records = get_valid_question_records(odps_instance, bizdate)

        # 步骤2: 加载并合并数据
        merged_df = load_and_merge_data(odps_instance, bizdate, valid_records)

        # 步骤3: 处理独立题（使用 PyODPS DataFrame 和 map）
        standalone_result = process_standalone_questions_distributed(merged_df)

        # 步骤4: 处理父子题（混合策略）
        parent_sub_result = process_parent_sub_questions_hybrid(merged_df)

        # 步骤5: 合并结果
        print("\n[步骤5] 合并处理结果...")

        # 将独立题结果持久化到临时表
        temp_table_standalone = f"temp_standalone_{bizdate.replace('-', '')}"
        standalone_result.persist(temp_table_standalone, lifecycle=1, drop_table=True)
        print(f"独立题结果已写入临时表: {temp_table_standalone}")

        # 如果有父子题结果，也持久化
        if parent_sub_result is not None and not parent_sub_result.empty:
            temp_table_parent_sub = f"temp_parent_sub_{bizdate.replace('-', '')}"

            # 将 pandas DataFrame 转换为 PyODPS DataFrame
            parent_sub_df = DataFrame(parent_sub_result)
            parent_sub_df.persist(temp_table_parent_sub, lifecycle=1, drop_table=True)
            print(f"父子题结果已写入临时表: {temp_table_parent_sub}")

            # 从临时表读取并合并
            standalone_df_temp = odps_instance.get_table(temp_table_standalone).to_df()
            parent_sub_df_temp = odps_instance.get_table(temp_table_parent_sub).to_df()

            # 使用 UNION ALL 合并
            final_df = standalone_df_temp.union(parent_sub_df_temp)
        else:
            final_df = odps_instance.get_table(temp_table_standalone).to_df()

        # 步骤6: 写入目标表
        print(f"\n[步骤6] 写入数据到目标表 {TARGET_TABLE}...")

        # 确保字段顺序正确
        final_df = final_df[
            [
                "question_id",
                "content",
                "answer",
                "analysis",
                "content_raw",
                "answer_raw",
                "analysis_raw",
                "question_type",
                "question_topic",
                "difficulty_level",
                "answer_mode",
                "subject_enum",
                "phase",
                "base_tree_id",
                "base_tree_node_ids",
                "label_type",
                "province_code",
                "city_code",
                "area_code",
                "question_year",
                "create_time",
                "update_time",
                "remark",
                "extend_info",
            ]
        ]

        # 写入目标表（覆盖分区）
        final_df.persist(
            TARGET_TABLE,
            partition=f"ds={bizdate}",
            partitions=["ds"],
            create_partition=True,
            drop_partition=True,
        )

        print(f"成功写入数据到 {TARGET_TABLE}，分区: ds={bizdate}")

        # 清理临时表
        if odps_instance.exist_table(temp_table_standalone):
            odps_instance.delete_table(temp_table_standalone)
        if parent_sub_result is not None and odps_instance.exist_table(temp_table_parent_sub):
            odps_instance.delete_table(temp_table_parent_sub)

        # 统计运行时间
        end_time = time.time()
        elapsed_time = end_time - start_time

        print("\n" + "=" * 50)
        print("数据处理完成！")
        print(f"总耗时: {elapsed_time:.2f} 秒")
        print(f"目标表: {TARGET_TABLE}")
        print(f"分区: ds={bizdate}")
        print("=" * 50)
    except Exception as e:
        print(f"\n错误：处理过程中发生异常: {e}")
        traceback.print_exc()
        end_time = time.time()
        elapsed_time = end_time - start_time
        print(f"\n处理失败，耗时: {elapsed_time:.2f} 秒")
        raise


if __name__ == "__main__":
    main()