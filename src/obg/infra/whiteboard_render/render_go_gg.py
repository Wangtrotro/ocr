"""
Python -> Go（gg）渲染封装

用途：
    - 从仓库根目录运行
    - 自动构建 ./src/obg/infra/whiteboard_render/go_render 的 Go 二进制（缓存到 ./src/obg/infra/whiteboard_render/go_render/.build/）
    - 调用 Go 渲染器：whiteboard.json -> PNG

输入示例：
    uv run python -m src.obg.infra.whiteboard_render.render_go_gg whiteboard.json out_go_gg.png --pad 36 --smooth-iters 2

输出示例：
    生成 out_go_gg.png，并在控制台打印 Go 渲染日志。
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from shutil import which
from pathlib import Path


def _repo_root() -> Path:
    # 约定：永远从仓库根目录运行（按你的规则）
    return Path.cwd()


def _ensure_go_renderer_binary(*, rebuild: bool) -> Path:
    """
    确保 Go 渲染器二进制存在；必要时执行 go build。

    输入示例：
        rebuild=False

    输出示例：
        Path("src/obg/infra/whiteboard_render/go_render/.build/render_gg")
    """
    root = _repo_root()
    go_dir = root / "src" / "obg" / "infra" / "whiteboard_render" / "go_render"
    if not go_dir.exists():
        raise FileNotFoundError(f"缺少目录：{go_dir}（请确认已创建 Go 渲染模块）")

    if which("go") is None:
        raise RuntimeError(
            "未找到 Go 工具链（go）。请先安装 Go 并确保终端可直接运行 go。\n"
            "校验方式：go version\n"
            "macOS（Homebrew）示例：brew install go"
        )

    build_dir = go_dir / ".build"
    build_dir.mkdir(parents=True, exist_ok=True)
    bin_path = build_dir / "render_gg"
    if bin_path.exists() and not rebuild:
        print(f"[INFO] 复用已构建二进制：{bin_path}")
        return bin_path

    print(f"[INFO] 开始构建 Go 二进制（rebuild={rebuild}）...")
    cmd = ["go", "build", "-o", str(bin_path), "."]
    print(f"[INFO] 构建命令：{' '.join(cmd)} (cwd={go_dir})")
    subprocess.run(cmd, cwd=str(go_dir), check=True)
    if not bin_path.exists():
        raise RuntimeError(f"go build 成功返回但未找到输出二进制：{bin_path}")
    print(f"[INFO] 构建完成：{bin_path}")
    return bin_path


def _load_json(path: Path) -> dict:
    """
    读取 JSON 文件（用于前置校验：确保包含 paths 字段）。

    输入示例：
        Path("whiteboard.json")
    输出示例：
        {"paths": "...", "imageData": "...", "imageUrl": "..."}
    """
    if not path.exists():
        raise FileNotFoundError(f"输入文件不存在：{path}")
    return json.loads(path.read_text(encoding="utf-8"))


def run_go_render(
    *,
    input_json: Path,
    output_png: Path,
    pad: float,
    smooth_iters: int,
    core_scale: float,
    background: str,
    enable_glow: bool,
    glow_outer_scale: float,
    glow_outer_alpha: float,
    glow_inner_scale: float,
    glow_inner_alpha: float,
    velocity_width: bool,
    velocity_ref: float,
    velocity_k_min: float,
    velocity_k_max: float,
    velocity_min_seg: float,
    rebuild: bool,
) -> None:
    """
    调用 Go 渲染器。

    输入示例：
        input_json=Path("whiteboard.json")
        output_png=Path("out.png")
        pad=36
        smooth_iters=2
        core_scale=1.3
        enable_glow=True

    输出示例：
        在 output_png 生成 PNG 文件；并将 Go 日志原样输出到控制台。
    """
    payload = _load_json(input_json)
    if "paths" not in payload:
        raise ValueError("输入 JSON 缺少 paths 字段（无法渲染）")

    bin_path = _ensure_go_renderer_binary(rebuild=rebuild)

    cmd = [
        str(bin_path),
        str(input_json),
        str(output_png),
        "--pad",
        str(pad),
        "--smooth-iters",
        str(smooth_iters),
        "--core-scale",
        str(core_scale),
        "--background",
        background,
        f"--enable-glow={str(enable_glow).lower()}",
        "--glow-outer-scale",
        str(glow_outer_scale),
        "--glow-outer-alpha",
        str(glow_outer_alpha),
        "--glow-inner-scale",
        str(glow_inner_scale),
        "--glow-inner-alpha",
        str(glow_inner_alpha),
        f"--velocity-width={str(velocity_width).lower()}",
        "--velocity-ref",
        str(velocity_ref),
        "--velocity-k-min",
        str(velocity_k_min),
        "--velocity-k-max",
        str(velocity_k_max),
        "--velocity-min-seg",
        str(velocity_min_seg),
    ]

    print("[INFO] 开始调用 Go 渲染器...")
    print(f"[INFO] 命令：{' '.join(cmd)}")
    subprocess.run(cmd, check=True)

    if not output_png.exists():
        raise RuntimeError(f"Go 渲染器返回成功但输出文件不存在：{output_png}")
    print(f"[INFO] 输出已生成：{output_png}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Go(gg) 白板笔迹渲染封装（Python 调用）")
    parser.add_argument("json_file", help="白板轨迹 JSON 文件路径（必填）")
    parser.add_argument("output_file", help="输出 PNG 文件路径（必填）")
    parser.add_argument("--pad", type=float, default=32.0, help="四周留白（默认 32）")
    parser.add_argument("--smooth-iters", type=int, default=2, help="Chaikin 平滑次数（默认 2）")
    parser.add_argument("--core-scale", type=float, default=1.3, help="主笔线宽比例（默认 1.3）")
    parser.add_argument("--background", type=str, default="white", help="背景色：white/black/#RRGGBB（默认 white）")
    parser.add_argument(
        "--enable-glow",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="是否启用两层 glow（默认开启；可用 --no-enable-glow 关闭）",
    )
    # 默认把晕圈调弱一点：更干净
    parser.add_argument("--glow-outer-scale", type=float, default=3.5, help="外层 glow 线宽比例（默认 3.5）")
    parser.add_argument("--glow-outer-alpha", type=float, default=0.03, help="外层 glow 透明度（默认 0.03）")
    parser.add_argument("--glow-inner-scale", type=float, default=2.2, help="内层 glow 线宽比例（默认 2.2）")
    parser.add_argument("--glow-inner-alpha", type=float, default=0.06, help="内层 glow 透明度（默认 0.06）")
    parser.add_argument(
        "--velocity-width",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="是否启用“速度->线宽”拟压感（默认开启；可用 --no-velocity-width 关闭）",
    )
    # 默认把拟压感调弱：线宽变化更小
    parser.add_argument("--velocity-ref", type=float, default=1.2, help="速度映射参考系数（默认 1.2）")
    parser.add_argument("--velocity-k-min", type=float, default=0.9, help="速度映射系数下限（默认 0.9）")
    parser.add_argument("--velocity-k-max", type=float, default=1.1, help="速度映射系数上限（默认 1.1）")
    parser.add_argument("--velocity-min-seg", type=float, default=1e-3, help="速度计算最小分段长度（默认 1e-3）")
    parser.add_argument("--rebuild", action="store_true", help="强制重新 go build（默认复用缓存二进制）")
    args = parser.parse_args()

    input_json = Path(args.json_file)
    output_png = Path(args.output_file)

    run_go_render(
        input_json=input_json,
        output_png=output_png,
        pad=args.pad,
        smooth_iters=args.smooth_iters,
        core_scale=args.core_scale,
        background=args.background,
        enable_glow=args.enable_glow,
        glow_outer_scale=args.glow_outer_scale,
        glow_outer_alpha=args.glow_outer_alpha,
        glow_inner_scale=args.glow_inner_scale,
        glow_inner_alpha=args.glow_inner_alpha,
        velocity_width=args.velocity_width,
        velocity_ref=args.velocity_ref,
        velocity_k_min=args.velocity_k_min,
        velocity_k_max=args.velocity_k_max,
        velocity_min_seg=args.velocity_min_seg,
        rebuild=args.rebuild,
    )


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        print(f"[ERROR] 子进程失败：cmd={e.cmd} returncode={e.returncode}", file=sys.stderr)
        raise


