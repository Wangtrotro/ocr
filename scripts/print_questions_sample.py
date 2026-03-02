#!/usr/bin/env python3
"""按学科抽样题目并打印题干/答案。"""

from pathlib import Path

import pandas as pd

from src.obg.question_bank.repository import QuestionRepository


def main() -> None:
    csv_path = Path("data/sub_questions/many_space_question_answer_record_ocr_1113_1119_v4.csv")
    df = pd.read_csv(csv_path, usecols=["question_id", "subject_name"])
    df = df.dropna(subset=["question_id"])
    repo = QuestionRepository(Path("data/json_data"), allow_remote=True)

    for subject, g in df.groupby("subject_name"):
        qids = g["question_id"].drop_duplicates()
        sample_ids = qids.sample(n=min(20, len(qids)), random_state=42)
        print(f"\n===== 学科: {subject} (抽样 {len(sample_ids)}) =====")
        for qid in sample_ids:
            print(f"\n=== {qid} ===")
            q = repo.fetch(str(qid))
            print(q["question_text"])
            print("\n答案:")
            print(q["answer_text"])


if __name__ == "__main__":
    main()
