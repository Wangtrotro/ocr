#!/usr/bin/env python3
"""批量拉取并打印 test_question_ids 列表中的题干与答案."""

from pathlib import Path

from question_bank.repository import QuestionRepository


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    ids_path = root / "test_question_ids"
    storage = root / "data" / "json_data"

    ids = []
    with ids_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            # 只取 ID 前半部分（去掉注释后的内容）
            ids.append(line.split()[0])

    repo = QuestionRepository(storage, allow_remote=True)

    for qid in ids:
        print(f"\n=== {qid} ===")
        q = repo.fetch(qid)
        print(q["question_text"])
        print("\n答案:")
        print(q["answer_text"])
        import json
        print(json.dumps(q, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
