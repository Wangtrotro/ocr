"""
白板笔迹渲染（skia-python 版本）

输入：白板轨迹 JSON 文件（含 paths 字段，可能是“字符串里再套 JSON 数组”的二次编码）
输出：PNG 图像

示例：
uv run python render_skia.py whiteboard.json out_skia.png --pad 36 --smooth-iters 2 --core-scale 1.3
uv run python render_skia.py whiteboard.json out_skia_glow.png --enable-glow --glow-outer-blur 14 --glow-inner-blur 9
"""

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple, Union

try:
    from src.obg.infra.whiteboard_render.modeling import MODELING_CONFIG, apply_geometry_modeling
except ModuleNotFoundError:
    from modeling import MODELING_CONFIG, apply_geometry_modeling


def _import_skia():
    try:
        import skia  # type: ignore
    except Exception as e:
        raise RuntimeError(
            "缺少依赖：skia-python。请先安装：uv add skia-python 或 pip install skia-python"
        ) from e
    return skia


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


def _hex_to_skia_color(skia, hex_color: str, alpha_255: int = 255):
    h = hex_color.lstrip("#")
    if len(h) != 6:
        raise ValueError(f"颜色格式不正确：{hex_color!r}，期望 '#RRGGBB'")
    r = int(h[0:2], 16)
    g = int(h[2:4], 16)
    b = int(h[4:6], 16)
    return skia.Color(r, g, b, alpha_255)


def render_skia_png(
    payload: Union[str, Dict[str, Any], List[Dict[str, Any]]],
    output_path: Union[str, Path],
    *,
    pad: float = 32.0,
    smooth_iters: int = 2,
    core_scale: float = 1.3,
    background: str = "white",
    enable_glow: bool = False,
    glow_outer_scale: float = 5.5,
    glow_outer_alpha: float = 0.06,
    glow_outer_blur: float = 14.0,
    glow_inner_scale: float = 3.5,
    glow_inner_alpha: float = 0.10,
    glow_inner_blur: float = 9.0,
    enable_modeling: bool = True,
) -> Path:
    """
    渲染为 PNG（skia-python）。

    - 输入示例：payload 为 dict（json.load 结果），其中 payload["paths"] 可能是字符串 JSON。
    - 输出示例：返回 Path('out.png')
    """
    skia = _import_skia()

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

    surface = skia.Surface(width, height)
    canvas = surface.getCanvas()

    if background.lower() == "white":
        canvas.clear(skia.Color(255, 255, 255, 255))
    elif background.lower() == "black":
        canvas.clear(skia.Color(0, 0, 0, 255))
    else:
        canvas.clear(_hex_to_skia_color(skia, background, 255))

    # 对齐到画布坐标
    canvas.translate(-(min_x - pad), -(min_y - pad))

    def _path_from_points(points: List[Tuple[float, float]]):
        path = skia.Path()
        path.moveTo(*points[0])
        for x, y in points[1:]:
            path.lineTo(x, y)
        return path

    def _stroke(points: List[Tuple[float, float]], paint):
        canvas.drawPath(_path_from_points(points), paint)

    print(
        "[INFO] 开始绘制："
        f"core_scale={core_scale}, background={background}, enable_glow={enable_glow}"
    )
    for s in strokes:
        col = s["color"]
        sw = float(s["width"])
        pts = s["points"]
        seg_widths = s.get("segment_widths")

        if enable_glow:
            glow_width = sw if not seg_widths else max(seg_widths)
            # glow：高斯模糊 + 半透明黑色描边
            outer = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style)
            outer.setStrokeCap(skia.Paint.kRound_Cap)
            outer.setStrokeJoin(skia.Paint.kRound_Join)
            outer.setStrokeWidth(glow_width * glow_outer_scale)
            outer.setColor(skia.Color(0, 0, 0, int(255 * glow_outer_alpha)))
            outer.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_SkBlurStyle, float(glow_outer_blur)))
            _stroke(pts, outer)

            inner = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style)
            inner.setStrokeCap(skia.Paint.kRound_Cap)
            inner.setStrokeJoin(skia.Paint.kRound_Join)
            inner.setStrokeWidth(glow_width * glow_inner_scale)
            inner.setColor(skia.Color(0, 0, 0, int(255 * glow_inner_alpha)))
            inner.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_SkBlurStyle, float(glow_inner_blur)))
            _stroke(pts, inner)

        core = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style)
        core.setStrokeCap(skia.Paint.kRound_Cap)
        core.setStrokeJoin(skia.Paint.kRound_Join)
        core.setColor(_hex_to_skia_color(skia, col, 255))
        if isinstance(seg_widths, list) and len(seg_widths) == len(pts) - 1:
            for i in range(len(seg_widths)):
                core.setStrokeWidth(max(0.5, float(seg_widths[i]) * core_scale))
                _stroke([pts[i], pts[i + 1]], core)
        else:
            core.setStrokeWidth(sw * core_scale)
            _stroke(pts, core)

    output_path = Path(output_path)
    print(f"[INFO] 开始写入文件：{output_path}")
    img = surface.makeImageSnapshot()
    img.save(str(output_path), skia.kPNG)
    print(f"[INFO] 写入完成：{output_path}")
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(description="白板笔迹渲染（skia-python）")
    parser.add_argument("json_file", help="白板轨迹 JSON 文件路径（必填）")
    parser.add_argument("output_file", help="输出 PNG 文件路径（必填）")
    parser.add_argument("--pad", type=float, default=32.0, help="四周留白（默认 32）")
    parser.add_argument("--smooth-iters", type=int, default=2, help="Chaikin 平滑次数（默认 2）")
    parser.add_argument("--core-scale", type=float, default=1.3, help="主笔线宽比例（默认 1.3）")
    parser.add_argument("--background", type=str, default="white", help="背景色：white/black/#RRGGBB（默认 white）")
    parser.add_argument("--enable-glow", action="store_true", help="开启 glow（默认关闭）")
    parser.add_argument("--glow-outer-scale", type=float, default=5.5, help="外层 glow 线宽比例（默认 5.5）")
    parser.add_argument("--glow-outer-alpha", type=float, default=0.06, help="外层 glow 透明度（默认 0.06）")
    parser.add_argument("--glow-outer-blur", type=float, default=14.0, help="外层 glow 模糊半径（默认 14）")
    parser.add_argument("--glow-inner-scale", type=float, default=3.5, help="内层 glow 线宽比例（默认 3.5）")
    parser.add_argument("--glow-inner-alpha", type=float, default=0.10, help="内层 glow 透明度（默认 0.10）")
    parser.add_argument("--glow-inner-blur", type=float, default=9.0, help="内层 glow 模糊半径（默认 9）")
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

    render_skia_png(
        payload,
        args.output_file,
        pad=args.pad,
        smooth_iters=args.smooth_iters,
        core_scale=args.core_scale,
        background=args.background,
        enable_glow=args.enable_glow,
        glow_outer_scale=args.glow_outer_scale,
        glow_outer_alpha=args.glow_outer_alpha,
        glow_outer_blur=args.glow_outer_blur,
        glow_inner_scale=args.glow_inner_scale,
        glow_inner_alpha=args.glow_inner_alpha,
        glow_inner_blur=args.glow_inner_blur,
        enable_modeling=args.enable_modeling,
    )


if __name__ == "__main__":
    main()



