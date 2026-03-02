#!/usr/bin/env python3
"""将 eval_result 渲染为报告（HTML / Markdown）。"""

from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd

LABEL_ORDER = ["正确", "部分正确", "错误"]
GROUP_ORDER = ["overall", "exclude_nonsense", "nonsense"]
NOTE_MACRO_MICRO = "macro=按类别等权平均；micro=按全部样本汇总计算"


def _require_file(path: Path, desc: str) -> None:
    if not path.exists():
        raise FileNotFoundError(f"未找到{desc}: {path}")


def load_confusions(confusion_dir: Path) -> List[Dict]:
    """读取混淆矩阵 JSON 列表。"""
    if not confusion_dir.exists():
        return []
    items: List[Dict] = []
    for path in sorted(confusion_dir.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        items.append(data)
    return items


def _format_float(val) -> str:
    try:
        return f"{float(val):.4f}"
    except Exception:  # noqa: BLE001
        return str(val)


def load_metrics_summary(path: Path) -> pd.DataFrame:
    """读取指标摘要表并按 subject/group 排序。"""
    df = pd.read_csv(path, encoding="utf-8")
    df["subject"] = df["subject"].fillna("")
    required = [
        "subject",
        "group",
        "samples_with_correct_label",
        "accuracy",
        "macro_precision",
        "macro_recall",
        "macro_f1",
        "micro_precision",
        "micro_recall",
        "micro_f1",
    ]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"指标摘要缺少列: {missing}")
    df["subject_display"] = df["subject"].replace("", "overall")
    df["group"] = pd.Categorical(df["group"], categories=GROUP_ORDER, ordered=True)
    subject_list = sorted(set(df["subject_display"]) - {"overall"})
    subject_order = ["overall"] + subject_list
    df["subject_display"] = pd.Categorical(df["subject_display"], categories=subject_order, ordered=True)
    df = df.sort_values(by=["subject_display", "group"], kind="stable").reset_index(drop=True)
    return df


def metrics_table_markdown(df: pd.DataFrame) -> str:
    display_cols = [
        ("subject_display", "subject"),
        ("group", "group"),
        ("samples_with_correct_label", "samples"),
        ("accuracy", "accuracy"),
        ("macro_precision", "macro_precision"),
        ("macro_recall", "macro_recall"),
        ("macro_f1", "macro_f1"),
        ("micro_precision", "micro_precision"),
        ("micro_recall", "micro_recall"),
        ("micro_f1", "micro_f1"),
    ]
    df_fmt = df.copy()
    for col in ["accuracy", "macro_precision", "macro_recall", "macro_f1", "micro_precision", "micro_recall", "micro_f1"]:
        df_fmt[col] = df_fmt[col].map(_format_float)
    df_fmt = df_fmt[[c for c, _ in display_cols]]
    df_fmt.columns = [label for _, label in display_cols]
    return df_fmt.to_markdown(index=False, tablefmt="github")


def confusion_markdown(item: Dict) -> str:
    """将单个混淆矩阵渲染为 Markdown 表格字符串。"""
    subject = item.get("subject") or "overall"
    group = item.get("group", "")
    conf = item.get("confusion", {})
    header = ["实际 \\ 预测"] + [f"预测:{lbl}" for lbl in LABEL_ORDER]
    lines = []
    for gold in LABEL_ORDER:
        row = [f"实际:{gold}"]
        for pred in LABEL_ORDER:
            row.append(str(conf.get(gold, {}).get(pred, 0)))
        lines.append(row)
    table_df = pd.DataFrame(lines, columns=header)
    table_md = table_df.to_markdown(index=False, tablefmt="github")
    support = item.get("support", 0)
    return f"#### {subject} - {group}\n\n支持样本: {support}\n\n{table_md}\n"


def build_markdown(run_dir: Path, summary_df: pd.DataFrame, confusions: List[Dict], title: str) -> str:
    parts: List[str] = []
    parts.append(f"# {title}")
    parts.append(f"- run_dir: {run_dir}")
    parts.append(f"- 指标说明: {NOTE_MACRO_MICRO}")
    parts.append("\n## 指标总览\n")
    parts.append(metrics_table_markdown(summary_df))
    if confusions:
        parts.append("\n## 混淆矩阵\n")

        def sort_key(item: Dict):
            subj = item.get("subject") or "overall"
            grp = item.get("group", "")
            return (subj, GROUP_ORDER.index(grp) if grp in GROUP_ORDER else len(GROUP_ORDER))

        for item in sorted(confusions, key=sort_key):
            parts.append(confusion_markdown(item))
    return "\n".join(parts).strip() + "\n"


def _format_value(value) -> str:
    """格式化展示值，支持链接/图片/MathJax。"""
    if value is None:
        return ""
    text = str(value)
    if text.startswith("http"):
        if any(text.lower().endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".webp", ".gif")):
            return f"<img src='{html.escape(text)}' class='previewable' />"
        return f"<a href='{html.escape(text)}' target='_blank'>{html.escape(text)}</a>"
    if "$" in text or "\\(" in text or "\\[" in text:
        return f"<span class='math'>{text}</span>"
    return html.escape(text)


def _normalize_bool(series: pd.Series) -> pd.Series:
    mapping = {
        True: True,
        False: False,
        "True": True,
        "False": False,
        "true": True,
        "false": False,
        "1": True,
        "0": False,
        1: True,
        0: False,
    }
    return series.map(mapping).astype("boolean")


def _load_merged(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, encoding="utf-8")
    # 兼容不同流程下的字段命名，统一到渲染入口需要的语义列
    if "model_result_normalized" not in df.columns and "model_result" in df.columns:
        df["model_result_normalized"] = df["model_result"]
    required = [
        "subject",
        "human_label_correct_normalized",
        "model_result_normalized",
        "human_is_nonsense",
        "model_is_nonsense",
        "answer_record_id",
        "question_id",
        "sub_question_index",
        "space_index",
    ]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"合并数据缺少列: {missing}")
    df["human_label_correct_normalized"] = df["human_label_correct_normalized"].fillna("")
    df["model_result_normalized"] = df["model_result_normalized"].fillna("")
    df["subject"] = df["subject"].fillna("")
    df["human_is_nonsense"] = _normalize_bool(df["human_is_nonsense"])
    df["model_is_nonsense"] = _normalize_bool(df["model_is_nonsense"])
    return df


def _load_result_slots(run_dir: Path) -> Dict[Tuple[str, str, str], Dict]:
    """加载 results/*.json，构建以 (answer_record_id, sub_question_index, blank_index) 为键的 slot 信息。"""
    slots_map: Dict[Tuple[str, str, str], Dict] = {}
    results_dir = run_dir / "results"
    for path in sorted(results_dir.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        question_id = str(data.get("question_id") or "")
        answer_record_id = str(data.get("answer_record_id") or "")
        subject_name = str(data.get("subject_name") or "")
        question_text = data.get("question_text") or data.get("question_content") or ""
        analysis_text = data.get("analysis_text") or data.get("answer_text") or ""
        for slot in data.get("slots", []):
            sub_idx = str(slot.get("sub_question_index") or "0")
            blank_idx = str(slot.get("blank_index") or "0")
            key = (answer_record_id, sub_idx, blank_idx)
            slots_map[key] = {
                "question_id": question_id,
                "subject": subject_name,
                "question_text": question_text,
                "analysis_text": analysis_text,
                "slot": slot,
            }
    return slots_map


def _slug(*parts: str) -> str:
    safe = "-".join(parts)
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in safe)


def _filter_group(df: pd.DataFrame, group: str) -> pd.DataFrame:
    if group == "exclude_nonsense":
        return df[df["human_is_nonsense"] == False]  # noqa: E712
    if group == "nonsense":
        return df[df["human_is_nonsense"] == True]  # noqa: E712
    return df


def _build_confusion_html(
    subject_label: str,
    group: str,
    conf: Dict[str, Dict[str, int]],
    support: int,
    case_sections: List[str],
    df: pd.DataFrame,
    slots_map: Dict[Tuple[str, str, str], Dict],
) -> str:
    table_rows = []
    header_cells = ['<th class="cell-header">实际 \\ 预测</th>'] + [f'<th class="cell-header">预测:{lbl}</th>' for lbl in LABEL_ORDER]
    header_html = "<tr>" + "".join(header_cells) + "</tr>"

    for gold in LABEL_ORDER:
        row_cells = [f'<td class="cell-header">实际:{gold}</td>']
        for pred in LABEL_ORDER:
            count = int(conf.get(gold, {}).get(pred, 0))
            anchor = _slug(subject_label or "overall", group, gold, pred)
            if count > 0:
                cell_html = f'<a href="#case-{anchor}" class="cell-link">{count}</a>'
            else:
                cell_html = str(count)
            row_cells.append(f"<td>{cell_html}</td>")
        table_rows.append("<tr>" + "".join(row_cells) + "</tr>")

    table_html = "<table class='conf-table'>" + header_html + "".join(table_rows) + "</table>"
    for gold in LABEL_ORDER:
        for pred in LABEL_ORDER:
            anchor = _slug(subject_label or "overall", group, gold, pred)
            cases = _collect_cases(df, group, gold, pred)
            if not cases.empty:
                metas = []
                for _, row in cases.iterrows():
                    key = (
                        str(row.get("answer_record_id")),
                        str(row.get("sub_question_index")),
                        str(row.get("space_index")),
                    )
                    meta = slots_map.get(key, {})
                    metas.append(meta)
                cases = cases.copy()
                cases["_slot_meta"] = metas
            if cases.empty:
                continue
            case_sections.append(_cases_section(subject_label, group, gold, pred, anchor, cases))

    title = f"{subject_label or 'overall'} - {group}"
    return f"<h3>{html.escape(title)}</h3><p>支持样本: {support}</p>{table_html}"


def _collect_cases(df: pd.DataFrame, group: str, gold: str, pred: str) -> pd.DataFrame:
    scoped = _filter_group(df, group)
    scoped = scoped[
        (scoped["human_label_correct_normalized"] == gold)
        & (scoped["model_result_normalized"] == pred)
    ]
    return scoped.sort_values(by=["subject", "question_id", "sub_question_index", "space_index"], kind="stable")


def _cases_section(subject: str, group: str, gold: str, pred: str, anchor: str, cases: pd.DataFrame) -> str:
    cards = []
    for _, row in cases.iterrows():
        cards.append(_slot_card(row))
    title = f"{subject or 'overall'} - {group} - 实际:{gold} / 预测:{pred}"
    return f'<div class="case-block" id="case-{anchor}"><h4>{html.escape(title)}</h4><div class="slot-grid">{"".join(cards) if cards else "<div>暂无样本</div>"}</div></div>'


def _highlight_blanks(text: str) -> str:
    if not text:
        return ""
    return re.sub(r"【作答区域(\d+)】", r"<span class='blank-highlight'>【作答区域\1】</span>", text)


def _slot_card(row: pd.Series) -> str:
    meta = row.get("_slot_meta") or {}
    slot = meta.get("slot") or {}
    question_text = _highlight_blanks(meta.get("question_text") or "")
    analysis_text = _highlight_blanks(meta.get("analysis_text") or "")
    student_answer = slot.get("student_answer") or ""
    standard_answer = slot.get("standard_answer") or ""
    raw_response = slot.get("raw_response") or ""
    nonsense = slot.get("nonsense_result") or ""
    blank_idx = slot.get("blank_index") or row.get("space_index")
    result = slot.get("result") or row.get("model_result_normalized") or ""
    human_label = row.get("human_label_correct_normalized") or ""
    human_nonsense = row.get("human_is_nonsense")

    header = f"{row.get('subject') or ''}-{row.get('question_id') or ''}-{row.get('answer_record_id') or ''}-作答区域{blank_idx}"

    return f"""
    <div class="slot-card {html.escape(str(result))}">
      <div class="slot-header"><div>{html.escape(header)}</div></div>
      <div class="section-sm">题干</div>
      <div class="rich">{question_text}</div>
      <div class="section-sm">作答结果</div>
      <div class="kv-row"><span>学生作答</span><div>{_format_value(student_answer)}</div></div>
      <div class="kv-row"><span>参考答案</span><div>{_format_value(standard_answer)}</div></div>
      <div class="kv-row"><span>模型输出</span><div>{_format_value(raw_response)}</div></div>
      <div class="kv-row"><span>模型判定</span><div>{_format_value(result)}</div></div>
      <div class="kv-row"><span>模型乱答</span><div>{_format_value(nonsense)}</div></div>
      <div class="kv-row"><span>人工判定</span><div>{_format_value(human_label)}</div></div>
      <div class="kv-row"><span>人工乱答</span><div>{_format_value(human_nonsense)}</div></div>
      <div class="section-sm">题目解析</div>
      <div class="rich">{analysis_text}</div>
    </div>
    """


def build_html(
    run_dir: Path,
    metrics_df: pd.DataFrame,
    confusions: List[Dict],
    merged_df: pd.DataFrame,
    slots_map: Dict[Tuple[str, str, str], Dict],
    title: str,
) -> str:
    parts: List[str] = []
    parts.append(
        """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>评估结果</title>
<style>
body { font-family: "PingFang SC", "Helvetica", "Arial", sans-serif; margin: 24px; color: #222; }
h1 { font-size: 24px; margin-bottom: 8px; }
h2 { margin-top: 32px; font-size: 20px; }
h3 { margin-top: 24px; font-size: 18px; }
h4 { margin-top: 16px; font-size: 16px; }
table { border-collapse: collapse; width: 100%; margin: 12px 0; }
th, td { border: 1px solid #ddd; padding: 10px 12px; text-align: left; }
th { background: #f6f6f6; font-weight: 600; }
.cell-link { color: #1565c0; text-decoration: none; font-weight: 600; }
.cell-link:hover { text-decoration: underline; }
.conf-table td { min-width: 80px; }
.cell-header { background: #fafafa; font-weight: 600; }
.case-table { border: 1px solid #eee; }
.case-block { border: 1px solid #eee; padding: 12px; margin: 12px 0; border-radius: 6px; background: #fff; }
.slot-grid { display: grid; grid-template-columns: repeat(1, minmax(0, 1fr)); gap: 12px; }
.slot-card { border: 1px solid #e0e0e0; border-left: 4px solid #ccc; border-radius: 8px; padding: 12px; background: #fff; box-shadow: 0 1px 3px rgba(0,0,0,0.06); }
.slot-card.正确 { border-left-color: #4caf50; }
.slot-card.部分正确 { border-left-color: #ff9800; }
.slot-card.错误 { border-left-color: #f44336; }
.slot-header { font-weight: 700; margin-bottom: 8px; color: #1976d2; }
.section-sm { font-weight: 600; margin: 8px 0 4px; }
.kv-row { display: flex; gap: 8px; margin: 4px 0; }
.kv-row span { width: 88px; color: #555; flex-shrink: 0; }
.kv-row div { flex: 1; }
.rich { background: #fafafa; padding: 10px; border-radius: 6px; }
.blank-highlight { color: #d32f2f; font-weight: 700; }
img.previewable { max-width: 33%; height: auto; border-radius: 4px; background: #fff; padding: 4px; box-sizing: border-box; cursor: zoom-in; }
.preview-overlay { position: fixed; inset: 0; background: rgba(0,0,0,0.7); display: none; align-items: center; justify-content: center; z-index: 9999; }
.preview-overlay.active { display: flex; }
.preview-overlay img { max-width: 90vw; max-height: 90vh; border-radius: 6px; box-shadow: 0 6px 24px rgba(0,0,0,0.5); cursor: zoom-out; background: #fff; padding: 8px; box-sizing: border-box; }
</style>
<script>
window.MathJax = {
  tex: {inlineMath: [['$', '$'], ['\\\\(', '\\\\)']], displayMath: [['$$','$$'], ['\\\\[','\\\\]']]},
  svg: { fontCache: 'global' }
};
</script>
<script src="https://polyfill.io/v3/polyfill.min.js?features=es6"></script>
<script id="MathJax-script" async src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-mml-chtml.js"></script>
</head>
<body>
"""
    )
    parts.append(f"<h1>{html.escape(title)}</h1>")
    parts.append(f"<p>run_dir: {html.escape(str(run_dir))}</p>")
    parts.append("<h2>指标总览</h2>")
    parts.append(metrics_df.to_html(index=False, escape=True, border=0, classes="summary-table"))

    parts.append("<h2>混淆矩阵</h2>")
    case_sections: List[str] = []

    def sort_key(item: Dict):
        subj = item.get("subject") or "overall"
        grp = item.get("group", "")
        subj_key = 0 if subj == "overall" else 1
        grp_idx = GROUP_ORDER.index(grp) if grp in GROUP_ORDER else len(GROUP_ORDER)
        return (subj_key, subj, grp_idx)

    for item in sorted(confusions, key=sort_key):
        subj = item.get("subject") or ""
        grp = item.get("group", "")
        conf = item.get("confusion", {})
        support = item.get("support", 0)
        parts.append(_build_confusion_html(subj, grp, conf, support, case_sections, merged_df, slots_map))

    if case_sections:
        parts.append("<h2>样本明细</h2>")
        parts.extend(case_sections)

    parts.append(
        """
<div id="img-preview" class="preview-overlay">
  <img src="" alt="preview">
</div>
<script>
document.addEventListener('DOMContentLoaded', function() {
  const overlay = document.getElementById('img-preview');
  if (!overlay) return;
  const overlayImg = overlay.querySelector('img');
  const close = () => overlay.classList.remove('active');
  overlay.addEventListener('click', close);
  document.querySelectorAll('img.previewable').forEach(img => {
    img.addEventListener('click', ev => {
      ev.preventDefault();
      overlayImg.src = img.src;
      overlay.classList.add('active');
    });
  });
});
</script>
</body></html>
"""
    )
    return "\n".join(parts)


def _write_markdown_report(
    run_dir: Path,
    summary_df: pd.DataFrame,
    confusions: List[Dict],
    output_path: Path,
    title: str,
) -> None:
    content = build_markdown(run_dir, summary_df, confusions, title)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding="utf-8")
    print(f"✓ 已写出 Markdown 报告: {output_path}")


def _write_html_report(
    run_dir: Path,
    metrics_df: pd.DataFrame,
    confusions: List[Dict],
    merged_path: Path,
    output_path: Path,
    title: str,
    *,
    per_subject_exclude: bool,
) -> None:
    _require_file(merged_path, "合并后的样本 CSV")
    merged_df = _load_merged(merged_path)
    slots_map = _load_result_slots(run_dir)
    html_str = build_html(run_dir, metrics_df, confusions, merged_df, slots_map, title)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html_str, encoding="utf-8")
    print(f"✓ 已写出 HTML 报告: {output_path}")

    if per_subject_exclude:
        eval_dir = run_dir / "eval_result"
        subjects = sorted([s for s in merged_df["subject"].dropna().unique() if str(s).strip()])
        for subj in subjects:
            sub_metrics = metrics_df[(metrics_df["subject"] == subj) & (metrics_df["group"] == "exclude_nonsense")]
            if sub_metrics.empty:
                continue
            sub_confusions = [c for c in confusions if (c.get("subject") == subj and c.get("group") == "exclude_nonsense")]
            sub_merged = merged_df[(merged_df["subject"] == subj) & (merged_df["human_is_nonsense"] == False)]  # noqa: E712
            sub_title = f"{subj} - exclude_nonsense"
            sub_html = build_html(run_dir, sub_metrics, sub_confusions, sub_merged, slots_map, sub_title)
            sub_path = eval_dir / f"report_{subj}_exclude_nonsense.html"
            sub_path.write_text(sub_html, encoding="utf-8")
            print(f"✓ 已写出学科报告: {sub_path}")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="渲染 eval_result 报告（支持 HTML / Markdown / 同时输出）。")
    parser.add_argument(
        "--run-dir",
        default="runs/20251126-151208",
        help="run 目录，默认 runs/20251126-151208",
    )
    parser.add_argument(
        "--format",
        choices=["both", "html", "markdown"],
        default="both",
        help="输出格式：both=同时输出 HTML/Markdown，html=仅 HTML，markdown=仅 Markdown",
    )
    parser.add_argument(
        "--merged",
        help="合并后的 CSV 路径，未提供时默认 run_dir/merged_with_labels_1128.csv（仅 html/both 需要）",
    )
    parser.add_argument(
        "--output-html",
        help="HTML 输出路径，默认 run_dir/eval_result/report.html",
    )
    parser.add_argument(
        "--output-md",
        help="Markdown 输出路径，默认 run_dir/eval_result/report.md",
    )
    parser.add_argument(
        "--title",
        default="评估结果",
        help="报告标题，默认 评估结果",
    )
    parser.add_argument(
        "--per-subject-exclude",
        action="store_true",
        help="按学科输出 exclude_nonsense 报告（仅 html/both 有效）",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    run_dir = Path(args.run_dir)
    eval_dir = run_dir / "eval_result"
    metrics_path = eval_dir / "metrics_summary.csv"
    confusion_dir = eval_dir / "confusion_matrix"

    _require_file(metrics_path, "指标摘要 metrics_summary.csv")
    metrics_df = load_metrics_summary(metrics_path)
    confusions = load_confusions(confusion_dir)

    if args.format in {"both", "markdown"}:
        output_md = Path(args.output_md) if args.output_md else eval_dir / "report.md"
        _write_markdown_report(run_dir, metrics_df, confusions, output_md, args.title)

    if args.format in {"both", "html"}:
        merged_path = Path(args.merged) if args.merged else run_dir / "merged_with_labels_1128.csv"
        output_html = Path(args.output_html) if args.output_html else eval_dir / "report.html"
        _write_html_report(
            run_dir,
            metrics_df,
            confusions,
            merged_path,
            output_html,
            args.title,
            per_subject_exclude=args.per_subject_exclude,
        )


if __name__ == "__main__":
    main()
