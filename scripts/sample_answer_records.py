#!/usr/bin/env python3
"""按学科抽样 answer_record_id 并导出子集 CSV。"""

from pathlib import Path
import argparse
import pandas as pd


def sample_records(
    src: Path,
    dst: Path,
    per_subject: int,
    random_state: int = 42,
    filter_single_space_question: bool = False,
    subjects: list[str] | None = None,
) -> None:
    df = pd.read_csv(src)
    if "answer_record_id" not in df.columns or "subject_name" not in df.columns:
        raise ValueError("CSV 缺少 answer_record_id 或 subject_name 列")

    # 按学科过滤
    if subjects:
        before = len(df)
        df = df[df["subject_name"].isin(subjects)]
        print(f"按学科过滤 {subjects}: {before} -> {len(df)}")

    if filter_single_space_question:
        counts = df["answer_record_id"].astype(str).value_counts()
        keep_ids = counts[counts > 1].index
        before = len(df)
        df = df[df["answer_record_id"].astype(str).isin(keep_ids)]
        print(f"过滤单行记录: {before} -> {len(df)}")

    keep_ids = []
    for subject, g in df.groupby("subject_name"):
        ids = g["answer_record_id"].dropna().astype(str).unique()
        if len(ids) == 0:
            continue
        take = min(per_subject, len(ids))
        sample_ids = pd.Series(ids).sample(n=take, random_state=random_state)
        keep_ids.extend(sample_ids.tolist())
        print(f"{subject}: 总 {len(ids)}，抽取 {take}")

    sub_df = df[df["answer_record_id"].astype(str).isin(keep_ids)]
    dst.parent.mkdir(parents=True, exist_ok=True)
    sub_df.to_csv(dst, index=False, encoding="utf-8")
    print(f"已写出 {len(sub_df)} 行到 {dst}")


def main() -> None:
    parser = argparse.ArgumentParser(description="按学科抽样 answer_record_id，保留其所有作答行")
    parser.add_argument("--src", required=True, help="源 CSV 路径")
    parser.add_argument("--dst", required=True, help="输出 CSV 路径")
    parser.add_argument("--per-subject", type=int, default=40, help="每个学科抽取的 answer_record_id 数量")
    parser.add_argument("--seed", type=int, default=42, help="随机种子")
    parser.add_argument(
        "--filter-single-space-question",
        action="store_true",
        help="过滤掉仅有 1 行作答（仅 1 个空）的 answer_record_id",
    )
    parser.add_argument(
        "--subjects",
        nargs="+",
        help="只抽取指定学科，多个学科用空格分隔，如: --subjects 语文 英语 历史",
    )
    args = parser.parse_args()

    sample_records(
        Path(args.src),
        Path(args.dst),
        args.per_subject,
        args.seed,
        args.filter_single_space_question,
        args.subjects,
    )


if __name__ == "__main__":
    main()
