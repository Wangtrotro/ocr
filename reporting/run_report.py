"""渲染 run 目录下的 results 明细报告（HTML）。"""

from __future__ import annotations

import argparse
import html
import json
import random
import re
from pathlib import Path

try:
    import pandas as pd  # type: ignore
except Exception:  # pragma: no cover - optional
    pd = None


def _safe_name(text: str) -> str:
    text = text or "unknown"
    return re.sub(r"[^a-zA-Z0-9\u4e00-\u9fa5]+", "-", text).strip("-") or "unknown"


def _save_subject_csvs(run_dir: Path, dataset_path: Path | None, *, order_hint: dict[str, list[str]] | None = None) -> None:
    if pd is None:
        return
    if not dataset_path or not dataset_path.exists():
        print(f"[csv] dataset missing: {dataset_path}")
        return
    try:
        df = pd.read_csv(dataset_path)
    except Exception:
        print(f"[csv] failed to read dataset: {dataset_path}")
        return
    if "subject_name" not in df.columns:
        print(f"[csv] dataset lacks subject_name: {dataset_path}")
        return
    needed = [
        "answer_record_id",
        "question_id",
        "subject_name",
        "sub_question_index",
        "space_index",
        "space_content",
        "space_answer_type",
        "space_label",
        "nonsense_result",
        "题目序号",
    ]
    base = dataset_path.stem
    print(f"[csv] start split: {dataset_path}, subjects={df['subject_name'].unique().tolist()}")
    for subj, sub_df in df.groupby("subject_name"):
        sub_df = sub_df.copy()
        sub_df["answer_record_id"] = sub_df["answer_record_id"].astype(str)
        hint_ids = (order_hint or {}).get(subj) or []
        hint_ids = [str(x) for x in hint_ids]
        # 若提供 HTML 顺序，则按该顺序过滤并编号；否则沿用原 CSV 出现顺序
        if hint_ids:
            ordered_ids = [arid for arid in hint_ids if arid in sub_df["answer_record_id"].values]
            sub_df = sub_df[sub_df["answer_record_id"].isin(ordered_ids)].copy()
            print(f"[csv] {subj} apply hint: {len(ordered_ids)} ids, filtered rows={len(sub_df)}")
        else:
            ordered_ids = sub_df["answer_record_id"].drop_duplicates().tolist()
            print(f"[csv] {subj} no hint, unique ids={len(ordered_ids)}, rows={len(sub_df)}")

        order_map = {arid: idx + 1 for idx, arid in enumerate(ordered_ids)}
        sub_df["题目序号"] = sub_df["answer_record_id"].map(order_map)
        sub_df = sub_df.sort_values(
            by=["题目序号", "sub_question_index", "space_index"],
            kind="mergesort",
        )
        safe = _safe_name(subj or "未知学科")
        out = run_dir / f"{base}_{safe}.csv"
        # 重新计算保留列，确保新增的“题目序号”被写出
        keep_cols_after = [c for c in needed if c in sub_df.columns]
        if keep_cols_after:
            sub_df = sub_df[keep_cols_after]
        sub_df.to_csv(out, index=False, encoding="utf-8")
        print(f"[csv] wrote {out}, rows={len(sub_df)}, cols={list(sub_df.columns)}")


def _classify_record(row: dict) -> str:
    slots = row.get("slots") or []
    if not slots:
        return "clean"
    total = len(slots)
    noisy = sum(1 for s in slots if (s.get("nonsense_result") or "") == "乱涂乱画")
    return "noisy" if total and noisy / total >= 0.5 else "clean"


def _apply_sampling(rows: list[dict], cap: int | None, *, disable_sample: bool = False, disable_nonsense_control: bool = False) -> list[dict]:
    if disable_sample or not cap:
        return rows
    grouped: dict[str, list[dict]] = {}
    for r in rows:
        subj = (r.get("subject_name") or "未知学科").strip() or "未知学科"
        grouped.setdefault(subj, []).append(r)

    sampled: list[dict] = []
    for subj, items in grouped.items():
        noisy = [r for r in items if _classify_record(r) == "noisy"]
        clean = [r for r in items if _classify_record(r) == "clean"]
        cap_total = min(cap, len(items))
        if cap_total <= 0:
            continue

        # 优先保证 clean 目标 70%、noisy 30%，若 clean 不足则用 noisy 补足配额
        target_clean = min(len(clean), int(round(cap_total * 0.7)))
        target_noisy = min(len(noisy), cap_total - target_clean)
        # 若 clean 仍不足以填满 cap_total，则继续用剩余 noisy 补足
        remaining = cap_total - (target_clean + target_noisy)
        if remaining > 0 and len(noisy) > target_noisy:
            extra = min(len(noisy) - target_noisy, remaining)
            target_noisy += extra

        take_noisy = noisy[:target_noisy]
        take_clean = clean[:target_clean]
        subj_sample = take_noisy + take_clean
        sampled.extend(subj_sample)
        print(f"[sample] {subj}: noisy={len(take_noisy)}/{len(noisy)}, clean={len(take_clean)}/{len(clean)}, total={len(subj_sample)}/{len(items)}")
    return sampled


def _shuffle_by_answer_record(rows: list[dict], seed: int | None = None) -> list[dict]:
    """按 answer_record_id 打乱顺序，保证 HTML 与 CSV 使用同一顺序。"""
    rng = random.Random(seed)
    shuffled = list(rows)
    rng.shuffle(shuffled)
    return shuffled


def _cap_by_space_count(rows: list[dict], cap: int | None) -> list[dict]:
    """按学科对 slot 数量截断，保持 HTML 与 CSV 顺序一致。"""
    if cap is None or cap <= 0:
        return rows
    kept: list[dict] = []
    slots_per_subject: dict[str, int] = {}
    dropped = 0
    for r in rows:
        slots = r.get("slots") or []
        slot_count = len(slots)
        subj = (r.get("subject_name") or "未知学科").strip() or "未知学科"
        current = slots_per_subject.get(subj, 0)
        if current + slot_count > cap:
            dropped += 1
            continue
        slots_per_subject[subj] = current + slot_count
        kept.append(r)
    print(f"[cap-space] per_subject_cap={cap}, keep_records={len(kept)}, dropped_records={dropped}, slots_per_subject={slots_per_subject}")
    return kept


def _has_student_answer(slot: dict) -> bool:
    student_answer = slot.get("student_answer")
    if student_answer is None:
        return False
    return str(student_answer).strip() != ""


def _filter_empty_student_answer(rows: list[dict]) -> list[dict]:
    kept_rows: list[dict] = []
    dropped_records = 0
    dropped_slots = 0
    for row in rows:
        slots = row.get("slots") or []
        non_empty_slots = [slot for slot in slots if _has_student_answer(slot)]
        dropped_slots += max(0, len(slots) - len(non_empty_slots))
        if not non_empty_slots:
            dropped_records += 1
            continue
        new_row = row.copy()
        new_row["slots"] = non_empty_slots
        kept_rows.append(new_row)
    print(
        f"[render-filter] keep_records={len(kept_rows)}, dropped_records={dropped_records}, "
        f"dropped_empty_slots={dropped_slots}"
    )
    return kept_rows


def render_run(
    run_dir: Path,
    output_path: Path | None = None,
    sample_cap: int | None = None,
    disable_nonsense_control: bool = False,
    disable_sample: bool = False,
    *,
    shuffle_answer_records: bool = False,
    shuffle_seed: int | None = None,
    space_num_cap: int | None = None,
) -> Path | list[Path]:
    results_dir = run_dir / "results"
    if not results_dir.exists():
        raise FileNotFoundError(f"results directory missing under {run_dir}")

    rows = []
    for path in sorted(results_dir.glob("*.json")):
        with path.open("r", encoding="utf-8") as handle:
            rows.append(json.load(handle))
    if not rows:
        raise RuntimeError("no result files to render")
    rows = _filter_empty_student_answer(rows)
    if not rows:
        raise RuntimeError("no result files to render after filtering empty student answers")
    rows = _apply_sampling(rows, sample_cap, disable_sample=disable_sample, disable_nonsense_control=disable_nonsense_control)
    if shuffle_answer_records:
        # 打乱 answer_record_id 顺序，同时对 HTML 与 CSV 使用同一顺序，便于对齐查看
        rows = _shuffle_by_answer_record(rows, shuffle_seed)
    rows = _cap_by_space_count(rows, space_num_cap)
    if not rows:
        raise RuntimeError("no result files to render after space cap")
    grouped: dict[str, list[dict]] = {}
    for row in rows:
        key = (row.get("subject_name") or "未知学科").strip() or "未知学科"
        grouped.setdefault(key, []).append(row)

    # 按 HTML 使用的顺序拆分原始 CSV（若可用）
    config_path = run_dir / "config.json"
    dataset_path: Path | None = None
    if config_path.exists():
        try:
            cfg = json.loads(config_path.read_text(encoding="utf-8"))
            dataset_val = cfg.get("dataset")
            if dataset_val:
                dataset_path = Path(dataset_val)
                if not dataset_path.is_absolute():
<<<<<<<< HEAD:reporting/labeling_review_html_renderer.py
                    # 约定以仓库根目录为相对路径基准，避免 data/data 这类重复拼接
                    dataset_path = Path.cwd() / dataset_path
                if not dataset_path.exists():
                    # 兼容历史 run_dir 结构，兜底再尝试一次旧规则
                    fallback = run_dir.parents[1] / Path(dataset_val)
                    if fallback.exists():
                        dataset_path = fallback
========
                    dataset_path = Path.cwd() / dataset_path
>>>>>>>> feat/refactor-exp-run-layout:reporting/run_report.py
        except Exception:
            dataset_path = None

    order_hint = {
        subj: [r.get("answer_record_id") for r in sub_rows if r.get("answer_record_id")]
        for subj, sub_rows in grouped.items()
    }
    _save_subject_csvs(run_dir, dataset_path, order_hint=order_hint)

    outputs: list[Path] = []
    # 若提供 output_path 且仅单学科，则直接写该路径；否则按学科分文件。
    single_subject = len(grouped) == 1
    for subject, sub_rows in grouped.items():
        html_text = _build_html(sub_rows, subject)
        if output_path and single_subject:
            out = output_path
        else:
            safe = _safe_name(subject)
            base = output_path or (run_dir / f"report-{safe}.html")
            # 若用户提供了 output_path 但多学科，按学科追加后缀
            if output_path and not single_subject:
                out = output_path.parent / f"{output_path.stem}-{safe}{output_path.suffix or '.html'}"
            else:
                out = base
        out.write_text(html_text, encoding="utf-8")
        outputs.append(out)
    return outputs[0] if len(outputs) == 1 else outputs


def _build_html(rows: list[dict], subject: str) -> str:
    cards = []
    for idx, row in enumerate(rows, start=1):
        slots = row.get("slots") or []
        slot_cards = []
        for slot in slots:
            reasoning = slot.get("reasoning_content") or ""
            reasoning_preview = html.escape(reasoning[:15]) + ("..." if len(reasoning) > 15 else "")
            reasoning_block = ""
            if reasoning:
                reasoning_block = f"<div class='kv-row'><span>思考</span><div><details><summary>{reasoning_preview}</summary><div class='reasoning-full'>{html.escape(reasoning)}</div></details></div></div>"
            gold = slot.get("gold_label") or ""
            gold_block = f"<div class='kv-row'><span>人工标注</span><div>{_format_value(gold)}</div></div>" if gold else ""
            nonsense = slot.get("nonsense_result") or ""
            nonsense_block = f"<div class='kv-row'><span>乱涂乱画</span><div>{_format_value(nonsense)}</div></div>" if nonsense else ""
            slot_cards.append(
                f"""
                <div class='slot-card {_css_class(slot.get('result'))}'>
                    <div class='slot-header'>
                        <div>【作答区域{slot.get('global_index') or 0}】·子题{slot.get('sub_question_index') or 0}·空{slot.get('blank_index') or 0}</div>
                    </div>
                    <div class='kv-row'><span>学生作答</span><div>{_format_value(slot.get('student_answer'))}</div></div>
                    <div class='kv-row'><span>参考答案</span><div>{_format_value(slot.get('standard_answer'))}</div></div>
                    <div class='kv-row'><span>模型输出</span><div>{_format_value(slot.get('raw_response'))}</div></div>
                    {nonsense_block}
                    {gold_block}
                    {reasoning_block}
                    <div class='kv-row meta'><span>耗时</span><div>{slot.get('duration')}</div></div>
                </div>
                """
            )
        question_html = row.get("question_text") or row.get("question_content") or ""
        # 将题干中的占位符高亮，确保数字被正确匹配
        question_html = re.sub(r"【作答区域(\d+)】", r"<span class='blank-highlight'>【作答区域\1】</span>", question_html)
        answer_html = row.get("analysis_text") or ""
        answer_html = re.sub(r"【作答区域(\d+)】", r"<span class='blank-highlight'>【作答区域\1】</span>", answer_html)
        card = f"""
        <div class='question-card'>
            <div class='header'>
                <div class='meta-line'>
                    <span class='qid'>第{idx}题-{row.get('question_id')}-{row.get('answer_record_id') or ''}</span>
                </div>
            </div>
            <div class='section'>题干</div>
            <div class='rich'>{question_html}</div>
            <div class='section'>作答结果</div>
            <div class='slot-grid'>
                {''.join(slot_cards) if slot_cards else '<div class=\"kv-row\">无 slot 数据</div>'}
            </div>
            <div class='section'>题目解析</div>
            <div class='rich'>{answer_html}</div>
        </div>
        """
        cards.append(card)
    style = """
    body { font-family: -apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif; background:#f5f5f5; margin:0; padding:20px; }
    .container { max-width: 1100px; margin: auto; }
    .question-card { background:white; border-radius:8px; padding:16px; margin-bottom:16px; box-shadow:0 2px 4px rgba(0,0,0,0.1); }
    .question-card.correct { border-left:4px solid #4caf50; }
    .question-card.错误 { border-left:4px solid #f44336; }
    .question-card.部分正确 { border-left:4px solid #ff9800; }
    .header { display:flex; justify-content:space-between; }
    .meta-line { display:flex; gap:12px; align-items:center; flex-wrap:wrap; }
    .qid { font-weight:bold; color:#1976d2; }
    .meta { color:#666; font-size:13px; }
    .badge { font-weight:bold; }
    pre { background:#fafafa; padding:12px; border-radius:6px; overflow:auto; white-space:pre-wrap; }
    .section { font-weight:600; margin-top:12px; }
    .rich { background:#fafafa; padding:12px; border-radius:6px; }
    .rich p { display:inline; margin:0; }
    .slot-grid { display:grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap:8px; }
    .slot-card { border:1px solid #e0e0e0; border-left:4px solid #ccc; border-radius:6px; padding:10px; background:#fff; }
    .slot-card.correct { border-left-color:#4caf50; }
    .slot-card.错误 { border-left-color:#f44336; }
    .slot-card.部分正确 { border-left-color:#ff9800; }
    .slot-header { display:flex; justify-content:space-between; font-weight:600; margin-bottom:6px; }
    .kv-row { display:flex; gap:8px; margin:4px 0; }
    .kv-row span { width:80px; color:#555; flex-shrink:0; }
    .kv-row meta { color:#999; font-size:12px; }
    .kv-row div { flex:1; }
    a { color:#1976d2; }
    img { max-width:33%; height:auto; cursor: zoom-in; background:#fff; padding:4px; border-radius:4px; box-sizing:border-box; }
    .preview-overlay { position:fixed; inset:0; background:rgba(0,0,0,0.7); display:none; align-items:center; justify-content:center; z-index:9999; }
    .preview-overlay.active { display:flex; }
    .preview-overlay img { max-width:90vw; max-height:90vh; border-radius:6px; box-shadow:0 6px 24px rgba(0,0,0,0.5); cursor: zoom-out; background:#fff; padding:8px; box-sizing:border-box; }
    details summary { cursor:pointer; color:#1976d2; }
    .reasoning-full { white-space:pre-wrap; padding-top:4px; color:#333; font-size:13px; }
    .blank-highlight { color:#d32f2f; font-weight:600; }
    """
    return f"""
    <!DOCTYPE html>
    <html lang='zh-CN'>
    <head>
        <meta charset='UTF-8'>
        <title>{subject}AI批改结果</title>
        <style>{style}</style>
        <script>
        window.MathJax = {{
            tex: {{
                inlineMath: [['$', '$'], ['\\\\(', '\\\\)']],
                displayMath: [['$$', '$$'], ['\\\\[', '\\\\]']]
            }},
            svg: {{ fontCache: 'global' }}
        }};
        </script>
        <script src="https://polyfill.io/v3/polyfill.min.js?features=es6"></script>
        <script id="MathJax-script" async src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-mml-chtml.js"></script>
    </head>
    <body>
        <div class='container'>
            <h1>{subject}AI批改结果</h1>
            {''.join(cards)}
        </div>
        <div id='img-preview' class='preview-overlay'>
            <img src='' alt='preview'>
        </div>
        <script>
        document.addEventListener('DOMContentLoaded', function() {{
            const overlay = document.getElementById('img-preview');
            if (!overlay) return;
            const overlayImg = overlay.querySelector('img');
            const close = () => overlay.classList.remove('active');
            overlay.addEventListener('click', close);
            document.querySelectorAll('img').forEach(img => {{
                img.addEventListener('click', ev => {{
                    ev.preventDefault();
                    overlayImg.src = img.src;
                    overlay.classList.add('active');
                }});
            }});
        }});
        </script>
    </body>
    </html>
    """


def _css_class(result: str | None) -> str:
    if not result:
        return ""
    return result


def _format_value(value) -> str:
    if value is None:
        return ""
    text = str(value)
    # 简单识别 URL
    if text.startswith("http"):
        if any(text.lower().endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".webp", ".gif")):
            return f"<img src='{text}' class='previewable' />"
        return f"<a href='{text}' target='_blank'>{html.escape(text)}</a>"
    # 允许 MathJax 渲染
    if "$" in text or "\\(" in text or "\\[" in text:
        return f"<span class='math'>{text}</span>"
    return html.escape(text)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="渲染 run 结果为 HTML")
    parser.add_argument("run_dir", help="包含 results/*.json 的 run 目录")
    parser.add_argument("--output", help="输出 HTML 路径，默认写到 run_dir/report.html")
    parser.add_argument("--sample-nonsense-cap", type=int, default=40, help="每个学科抽样的最大记录数（按乱涂乱画占比分配，0 或空表示不抽样）")
    parser.add_argument("--disable-nonsense-control", action="store_true", help="不按乱涂乱画比例控制抽样，只按 cap 截断")
    parser.add_argument("--disable-sample", action="store_true", help="关闭抽样，保留全部记录")
    parser.add_argument("--shuffle-answer-records", action="store_true", help="按 answer_record_id 打乱顺序（HTML 与 CSV 对齐使用）")
    parser.add_argument("--shuffle-seed", type=int, default=42, help="打乱顺序的随机种子")
    parser.add_argument("--space-num-cap", type=int, help="按学科保留的 slot 数量上限（在抽样、shuffle 后生效）")
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    run_dir = Path(args.run_dir)
    output = Path(args.output) if args.output else None
    out_path = render_run(
        run_dir,
        output,
        args.sample_nonsense_cap or None,
        args.disable_nonsense_control,
        args.disable_sample,
        shuffle_answer_records=args.shuffle_answer_records,
        shuffle_seed=args.shuffle_seed,
        space_num_cap=args.space_num_cap,
    )
    print(f"✓ 已生成 HTML: {out_path}")


if __name__ == "__main__":
    main()
