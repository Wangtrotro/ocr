"""
轨迹几何建模模块（低侵入版）。

目标：
- 在渲染前统一做轻量几何建模；
- 保持现有渲染脚本入口不变；
- 所有建模参数集中在一个配置对象里，方便调参。
"""

from __future__ import annotations

from dataclasses import dataclass
from math import hypot
from typing import Any, Dict, List, Tuple


Point = Tuple[float, float]


@dataclass
class ModelingConfig:
    """
    建模参数。

    输入示例：
    - ModelingConfig(enable=True, resample_step=2.0)

    输出示例：
    - 传给 apply_geometry_modeling 后，返回带 segment_widths 的 stroke 列表
    """

    enable: bool = True
    resample_step: float = 2.0
    smooth_alpha: float = 0.35
    velocity_ref: float = 1.8
    velocity_min_segment: float = 1e-3
    width_exp: float = 0.8
    width_factor_min: float = 0.75
    width_factor_max: float = 1.35
    taper_start: float = 0.08
    taper_end: float = 0.12


MODELING_CONFIG = ModelingConfig()


def _resample_polyline(points: List[Point], step: float) -> List[Point]:
    if len(points) < 2 or step <= 0:
        return points
    sampled: List[Point] = [points[0]]
    remain = step
    prev_x, prev_y = points[0]
    for x2, y2 in points[1:]:
        seg_len = hypot(x2 - prev_x, y2 - prev_y)
        if seg_len <= 0:
            continue
        while seg_len >= remain:
            t = remain / seg_len
            x_new = prev_x + (x2 - prev_x) * t
            y_new = prev_y + (y2 - prev_y) * t
            sampled.append((x_new, y_new))
            prev_x, prev_y = x_new, y_new
            seg_len = hypot(x2 - prev_x, y2 - prev_y)
            remain = step
        remain -= seg_len
        prev_x, prev_y = x2, y2
    if sampled[-1] != points[-1]:
        sampled.append(points[-1])
    return sampled


def _smooth_points(points: List[Point], alpha: float) -> List[Point]:
    if len(points) < 3:
        return points
    smoothed: List[Point] = [points[0]]
    px, py = points[0]
    for x, y in points[1:-1]:
        px = alpha * x + (1.0 - alpha) * px
        py = alpha * y + (1.0 - alpha) * py
        smoothed.append((px, py))
    smoothed.append(points[-1])
    return smoothed


def _segment_lengths(points: List[Point]) -> List[float]:
    lens: List[float] = []
    for i in range(len(points) - 1):
        x1, y1 = points[i]
        x2, y2 = points[i + 1]
        lens.append(hypot(x2 - x1, y2 - y1))
    return lens


def _point_speeds(seg_lengths: List[float]) -> List[float]:
    if not seg_lengths:
        return []
    if len(seg_lengths) == 1:
        return [seg_lengths[0], seg_lengths[0]]
    speeds: List[float] = [seg_lengths[0]]
    for i in range(1, len(seg_lengths)):
        speeds.append((seg_lengths[i - 1] + seg_lengths[i]) * 0.5)
    speeds.append(seg_lengths[-1])
    return speeds


def _clamp(v: float, low: float, high: float) -> float:
    if v < low:
        return low
    if v > high:
        return high
    return v


def _apply_taper(factor: float, t: float, cfg: ModelingConfig) -> float:
    if cfg.taper_start > 0 and t < cfg.taper_start:
        factor *= _clamp(t / cfg.taper_start, 0.05, 1.0)
    if cfg.taper_end > 0 and t > (1.0 - cfg.taper_end):
        factor *= _clamp((1.0 - t) / cfg.taper_end, 0.05, 1.0)
    return factor


def _segment_widths(base_width: float, speeds: List[float], cfg: ModelingConfig) -> List[float]:
    if not speeds:
        return []
    point_factors: List[float] = []
    denom = max(1, len(speeds) - 1)
    for idx, v in enumerate(speeds):
        safe_v = max(v, cfg.velocity_min_segment)
        raw = (cfg.velocity_ref / safe_v) ** cfg.width_exp
        factor = _clamp(raw, cfg.width_factor_min, cfg.width_factor_max)
        factor = _apply_taper(factor, idx / denom, cfg)
        point_factors.append(factor)

    seg_widths: List[float] = []
    for i in range(len(point_factors) - 1):
        seg_factor = (point_factors[i] + point_factors[i + 1]) * 0.5
        seg_widths.append(max(0.5, base_width * seg_factor))
    return seg_widths


def apply_geometry_modeling(
    strokes: List[Dict[str, Any]],
    cfg: ModelingConfig = MODELING_CONFIG,
    *,
    enable: bool | None = None,
) -> List[Dict[str, Any]]:
    """
    对笔迹做几何建模。

    输入示例：
    - [{"color":"#000000","width":2.0,"points":[(10,10),(20,18),...]}]

    输出示例：
    - [{"color":"#000000","width":2.0,"points":[...],"segment_widths":[1.8,2.2,...]}]
    """
    modeling_enabled = cfg.enable if enable is None else enable
    if not modeling_enabled:
        print("[INFO] 几何建模关闭，跳过建模。")
        return strokes

    print(
        "[INFO] 开始几何建模："
        f"resample_step={cfg.resample_step}, smooth_alpha={cfg.smooth_alpha}, "
        f"velocity_ref={cfg.velocity_ref}, width_exp={cfg.width_exp}"
    )

    modeled_strokes: List[Dict[str, Any]] = []
    for stroke in strokes:
        points: List[Point] = stroke["points"]
        if len(points) < 2:
            modeled_strokes.append(stroke)
            continue

        resampled = _resample_polyline(points, cfg.resample_step)
        smoothed = _smooth_points(resampled, cfg.smooth_alpha)
        seg_lengths = _segment_lengths(smoothed)
        speeds = _point_speeds(seg_lengths)
        seg_widths = _segment_widths(float(stroke["width"]), speeds, cfg)

        modeled = dict(stroke)
        modeled["points"] = smoothed
        modeled["segment_widths"] = seg_widths
        modeled_strokes.append(modeled)

    print(f"[INFO] 几何建模完成：{len(modeled_strokes)} 条笔迹")
    return modeled_strokes

