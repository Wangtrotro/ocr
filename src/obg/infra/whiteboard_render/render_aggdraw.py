"""
白板笔迹渲染（aggdraw 版本）

输入：白板轨迹 JSON 文件（含 paths 字段，可能是“字符串里再套 JSON 数组”的二次编码）
输出：PNG 图像

说明：
- aggdraw 基于 AGG，线条抗锯齿效果一般比 Pillow 原生更好
- 这里默认不做 glow（避免阴影边缘）；需要时你可以自己叠加半透明粗线实现

示例：
uv run python render_aggdraw.py whiteboard.json out_aggdraw.png --pad 36 --smooth-iters 2 --core-scale 1.3
"""

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple, Union

try:
    from src.obg.infra.whiteboard_render.modeling import MODELING_CONFIG, apply_geometry_modeling
except ModuleNotFoundError:
    from modeling import MODELING_CONFIG, apply_geometry_modeling


def _import_aggdraw():
    try:
        import aggdraw  # type: ignore
    except Exception as e:
        raise RuntimeError(
            "缺少依赖：aggdraw。请先安装：uv add aggdraw 或 pip install aggdraw"
        ) from e
    return aggdraw


def chaikin(points: List[Tuple[float, float]], iterations: int = 2) -> List[Tuple[float, float]]:
    """Chaikin 平滑；iterations 越大越顺滑。"""
    pts = points[:]
    for _ in range(max(0, iterations)):
        if len(pts) < 3:
            break
        new_pts = [pts[0]]
        for i in range(len(pts) - 1):
            x0, y0 = pts[i]
            x1, y1 = pts[i + 1]
            qx = 0.75 * x0 + 0.25 * x1
            qy = 0.75 * y0 + 0.25 * y1
            rx = 0.25 * x0 + 0.75 * x1
            ry = 0.25 * y0 + 0.75 * y1
            new_pts.extend([(qx, qy), (rx, ry)])
        new_pts.append(pts[-1])
        pts = new_pts
    return pts


def parse_strokes(payload: Union[str, Dict[str, Any], List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """
    解析多种输入：
    - payload dict（含 'paths' 字段）
    - payload 的 JSON 字符串
    - strokes 列表（即 payload["paths"] 里那层真正的数组）

    返回 strokes 列表：每项包含 color/width/points。

    示例输入：
    {"paths": "[{...}, {...}]"}

    示例输出：
    [{"color":"#000000","width":2.0,"points":[(x1,y1), (x2,y2), ...]}, ...]
    """
    if isinstance(payload, str):
        payload = json.loads(payload)

    if isinstance(payload, list):
        strokes = payload
    else:
        raw = payload.get("paths")
        if raw is None:
            raise ValueError("payload 缺少 paths 字段")
        strokes = json.loads(raw) if isinstance(raw, str) else raw

    norm: List[Dict[str, Any]] = []
    for s in strokes:
        color = s.get("strokeColor", "#000000")
        width = float(s.get("strokeWidth", 2))
        pts = [(float(p["x"]), float(p["y"])) for p in s.get("paths", []) if "x" in p and "y" in p]
        if len(pts) >= 2:
            norm.append({"color": color, "width": width, "points": pts})
    return norm


def compute_bounds(strokes: List[Dict[str, Any]]) -> Tuple[float, float, float, float]:
    xs: List[float] = []
    ys: List[float] = []
    for s in strokes:
        for x, y in s["points"]:
            xs.append(x)
            ys.append(y)
    if not xs:
        raise ValueError("没有可渲染的点")
    return min(xs), min(ys), max(xs), max(ys)


def render_aggdraw_png(
    payload: Union[str, Dict[str, Any], List[Dict[str, Any]]],
    output_path: Union[str, Path],
    *,
    pad: float = 32.0,
    smooth_iters: int = 2,
    core_scale: float = 1.3,
    background: str = "white",
    enable_modeling: bool = True,
) -> Path:
    """
    渲染为 PNG（aggdraw）。

    - 输入示例：payload 为 dict（json.load 结果），其中 payload["paths"] 可能是字符串 JSON。
    - 输出示例：返回 Path('out.png')
    """
    aggdraw = _import_aggdraw()
    from PIL import Image  # Pillow 已在项目依赖里

    print("[INFO] 开始解析笔迹数据...")
    strokes = parse_strokes(payload)
    if not strokes:
        raise ValueError("没有可渲染的笔迹：paths 为空或格式不正确。")
    print(f"[INFO] 解析完成：{len(strokes)} 条笔迹")

    print(f"[INFO] 开始平滑处理：smooth_iters={smooth_iters}")
    for s in strokes:
        s["points"] = chaikin(s["points"], iterations=smooth_iters)
    strokes = apply_geometry_modeling(strokes, MODELING_CONFIG, enable=enable_modeling)

    min_x, min_y, max_x, max_y = compute_bounds(strokes)
    W = (max_x - min_x) + 2 * pad
    H = (max_y - min_y) + 2 * pad
    width = max(1, int(W))
    height = max(1, int(H))
    print(
        "[INFO] 计算画布完成："
        f"bounds=(x[{min_x:.2f},{max_x:.2f}], y[{min_y:.2f},{max_y:.2f}]), "
        f"pad={pad}, canvas=({width}x{height})"
    )

    img = Image.new("RGB", (width, height), background)
    draw = aggdraw.Draw(img)

    print(f"[INFO] 开始绘制：core_scale={core_scale}, background={background}")
    for s in strokes:
        col = s["color"]
        sw = float(s["width"])
        pts = s["points"]
        seg_widths = s.get("segment_widths")

        if isinstance(seg_widths, list) and len(seg_widths) == len(pts) - 1:
            for i in range(len(seg_widths)):
                x1, y1 = pts[i]
                x2, y2 = pts[i + 1]
                coords = [
                    x1 - (min_x - pad),
                    y1 - (min_y - pad),
                    x2 - (min_x - pad),
                    y2 - (min_y - pad),
                ]
                pen = aggdraw.Pen(col, max(1, int(float(seg_widths[i]) * core_scale)))
                draw.line(coords, pen)
        else:
            # aggdraw 线段 API 需要一维坐标序列
            coords: List[float] = []
            for x, y in pts:
                coords.extend([x - (min_x - pad), y - (min_y - pad)])
            pen = aggdraw.Pen(col, max(1, int(sw * core_scale)))
            draw.line(coords, pen)

    draw.flush()

    output_path = Path(output_path)
    print(f"[INFO] 开始写入文件：{output_path}")
    img.save(output_path)
    print(f"[INFO] 写入完成：{output_path}")
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(description="白板笔迹渲染（aggdraw）")
    parser.add_argument("json_file", help="白板轨迹 JSON 文件路径（必填）")
    parser.add_argument("output_file", help="输出 PNG 文件路径（必填）")
    parser.add_argument("--pad", type=float, default=32.0, help="四周留白（默认 32）")
    parser.add_argument("--smooth-iters", type=int, default=2, help="Chaikin 平滑次数（默认 2）")
    parser.add_argument("--core-scale", type=float, default=1.3, help="主笔线宽比例（默认 1.3）")
    parser.add_argument("--background", type=str, default="white", help="背景色：white/black/#RRGGBB（默认 white）")
    parser.add_argument(
        "--enable-modeling",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="是否启用几何建模（默认开启；可用 --no-enable-modeling 关闭）",
    )
    args = parser.parse_args()

    in_path = Path(args.json_file)
    if not in_path.exists():
        raise FileNotFoundError(f"输入文件不存在：{in_path}")
    payload = json.loads(in_path.read_text(encoding="utf-8"))

    render_aggdraw_png(
        payload,
        args.output_file,
        pad=args.pad,
        smooth_iters=args.smooth_iters,
        core_scale=args.core_scale,
        background=args.background,
        enable_modeling=args.enable_modeling,
    )


if __name__ == "__main__":
    main()



