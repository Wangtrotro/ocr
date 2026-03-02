# whiteboard_render.py
# -*- coding: utf-8 -*-
"""
将白板轨迹 JSON 渲染为顺滑、带柔光的笔迹 PNG。

支持的输入格式示例（与你发来的一致）：
{
    "paths": "[{...}, {...}]",     # 注意：这里是“字符串里再包含 JSON”的二次编码
    "imageData": "data:image/webp;base64,...",   # 可忽略
    "imageUrl": "https://..."                   # 可忽略
}
"""

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Tuple, Union

import matplotlib.pyplot as plt
try:
    from src.obg.infra.whiteboard_render.modeling import MODELING_CONFIG, apply_geometry_modeling
except ModuleNotFoundError:
    from modeling import MODELING_CONFIG, apply_geometry_modeling


# ---------- 平滑：Chaikin 曲线（适合笔迹） ----------
def chaikin(points: List[Tuple[float, float]], iterations: int = 2) -> List[Tuple[float, float]]:
    """Chaikin corner cutting; iterations 越大越顺滑。"""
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


# ---------- 基础工具 ----------
def _float_x(v: Any) -> float:
    """兼容少量 'x' 被当成字符串的异常情况。"""
    try:
        return float(v)
    except Exception:
        return float(str(v).strip('"'))


def parse_strokes(payload: Union[str, Dict[str, Any], List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """
    解析多种输入：
    - 直接传入 payload dict（含 'paths' 字段）
    - 传入 payload 的 JSON 字符串
    - 直接传入 strokes 列表（即 payload["paths"] 里那层真正的列表）
    返回统一的 strokes 列表：每个元素包含 'paths'（点序列）、'strokeColor'、'strokeWidth'
    """
    if isinstance(payload, str):
        payload = json.loads(payload)

    # 如果 payload 就是最终的 strokes 列表
    if isinstance(payload, list):
        strokes = payload
    else:
        # 官方/常见白板：payload["paths"] 是“字符串”里再套 JSON 数组
        raw = payload.get("paths")
        if isinstance(raw, str):
            strokes = json.loads(raw)
        else:
            strokes = raw or []

    # 规范化
    norm = []
    for s in strokes:
        color = s.get("strokeColor", "#000000")
        width = float(s.get("strokeWidth", 2))
        pts = [(_float_x(p["x"]), float(p["y"])) for p in s.get("paths", []) if "x" in p and "y" in p]
        if len(pts) >= 2:
            norm.append({"color": color, "width": width, "points": pts})
    return norm


def compute_bounds(strokes: List[Dict[str, Any]]) -> Tuple[float, float, float, float]:
    xs, ys = [], []
    for s in strokes:
        for x, y in s["points"]:
            xs.append(x); ys.append(y)
    if not xs:
        return 0, 0, 100, 100
    return min(xs), min(ys), max(xs), max(ys)


# ---------- 渲染主函数 ----------
def render_whiteboard_png(
    payload: Union[str, Dict[str, Any], List[Dict[str, Any]]],
    output_path: Union[str, Path],
    *,
    dpi: int = 200,
    pad: float = 32.0,
    smooth_iters: int = 2,
    core_scale: float = 3,
    background: str = "white",
    enable_modeling: bool = True,
) -> Path:
    """
    将白板轨迹渲染为 PNG。
    - payload：dict / JSON 字符串 / 直接的 strokes 列表
    - output_path：输出 PNG 路径
    - dpi：分辨率（越大越清晰）
    - pad：画布四周留白（像素坐标单位）
    - smooth_iters：Chaikin 平滑次数
    - core_scale：主笔线宽相对原始 strokeWidth 的比例
    - background：背景色（如 "white"、"#111"）
    """
    print("[INFO] 开始解析笔迹数据...")
    strokes = parse_strokes(payload)
    if not strokes:
        raise ValueError("没有可渲染的笔迹：payload['paths'] 为空或格式不正确。")
    print(f"[INFO] 解析完成：{len(strokes)} 条笔迹")

    # 预平滑
    print(f"[INFO] 开始平滑处理：smooth_iters={smooth_iters}")
    for s in strokes:
        s["points"] = chaikin(s["points"], iterations=smooth_iters)
    strokes = apply_geometry_modeling(strokes, MODELING_CONFIG, enable=enable_modeling)

    # 画布范围
    min_x, min_y, max_x, max_y = compute_bounds(strokes)
    W = (max_x - min_x) + 2 * pad
    H = (max_y - min_y) + 2 * pad
    print(
        "[INFO] 计算画布完成："
        f"bounds=(x[{min_x:.2f},{max_x:.2f}], y[{min_y:.2f},{max_y:.2f}]), "
        f"pad={pad}, canvas=({W:.2f}x{H:.2f})"
    )

    # Matplotlib 画布
    fig_w = max(W / dpi, 1e-2)
    fig_h = max(H / dpi, 1e-2)
    fig = plt.figure(figsize=(fig_w, fig_h), dpi=dpi)
    ax = plt.axes([0, 0, 1, 1])
    ax.set_xlim(min_x - pad, max_x + pad)
    # 翻转 Y 轴以匹配屏幕坐标
    ax.set_ylim(max_y + pad, min_y - pad)
    ax.axis("off")
    ax.set_facecolor(background)

    def draw_polyline(points: List[Tuple[float, float]], lw: float, alpha: float = 1.0, color: str = "#000000", z=10):
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        ax.plot(
            xs, ys,
            linewidth=lw,
            solid_capstyle="round",
            solid_joinstyle="round",
            alpha=alpha,
            color=color,
            zorder=z,
        )

    # 绘制：只画主笔迹（不叠加 glow / 阴影边缘）
    print(f"[INFO] 开始绘制：core_scale={core_scale}, background={background}")
    for s in strokes:
        col = s["color"]
        sw = float(s["width"])
        pts = s["points"]
        seg_widths = s.get("segment_widths")

        # 主笔画
        if isinstance(seg_widths, list) and len(seg_widths) == len(pts) - 1:
            for i in range(len(seg_widths)):
                draw_polyline(
                    [pts[i], pts[i + 1]],
                    lw=max(0.5, float(seg_widths[i]) * core_scale),
                    alpha=1.0,
                    color=col,
                    z=10,
                )
        else:
            draw_polyline(pts, lw=sw * core_scale, alpha=1.0, color=col, z=10)

    output_path = Path(output_path)
    print(f"[INFO] 开始写入文件：{output_path} (dpi={dpi})")
    fig.savefig(output_path, dpi=dpi, transparent=False)
    plt.close(fig)
    print(f"[INFO] 写入完成：{output_path}")
    return output_path


# ---------- 可选：命令行 ----------
if __name__ == "__main__":
    import sys

    if len(sys.argv) < 3:
        print("用法：python whiteboard_render.py whiteboard.json out.png [--enable-modeling|--no-enable-modeling]")
        sys.exit(1)

    in_path = Path(sys.argv[1])
    out_path = Path(sys.argv[2])
    enable_modeling = True
    for extra_arg in sys.argv[3:]:
        if extra_arg == "--enable-modeling":
            enable_modeling = True
        elif extra_arg == "--no-enable-modeling":
            enable_modeling = False
        else:
            raise ValueError(f"未知参数：{extra_arg}")

    data = json.loads(in_path.read_text(encoding="utf-8"))
    # 直接把 payload dict 丢进去；函数内部会解析二次编码的 "paths"
    p = render_whiteboard_png(
        data,
        out_path,
        dpi=220,          # 更清晰一点
        pad=36,           # 多留点边
        smooth_iters=2,   # 平滑强度
        core_scale= 1,
        background="white",
        enable_modeling=enable_modeling,
    )
    print(f"Saved: {p}")
