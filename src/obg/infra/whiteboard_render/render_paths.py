"""
白板笔迹渲染脚本
读取白板轨迹数据JSON文件，将笔迹渲染为图像

输入: JSON文件，包含paths字段（字符串形式的JSON数组）
输出: 渲染后的PNG图像
"""
import json
import sys
from pathlib import Path
from PIL import Image, ImageDraw
try:
    from src.obg.infra.whiteboard_render.modeling import MODELING_CONFIG, apply_geometry_modeling
except ModuleNotFoundError:
    from modeling import MODELING_CONFIG, apply_geometry_modeling


def parse_paths_data(json_file: str) -> list:
    """
    解析JSON文件中的paths数据
    
    Args:
        json_file: JSON文件路径
        
    Returns:
        list: 解析后的路径数组
        
    示例输入: {"paths": "[{...},{...}]"}
    示例输出: [{drawMode: true, paths: [...], strokeColor: "#000000", ...}, ...]
    """
    print(f"[INFO] 读取文件: {json_file}")
    with open(json_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    # paths字段是一个JSON字符串，需要再次解析
    paths_str = data.get('paths')
    if not paths_str:
        raise ValueError("JSON文件中缺少paths字段")
    
    paths_list = json.loads(paths_str)
    print(f"[INFO] 解析到 {len(paths_list)} 条路径")
    
    return paths_list


def get_bounds(paths_list: list) -> tuple:
    """
    计算所有路径点的坐标边界。

    Args:
        paths_list: 路径数组

    Returns:
        tuple: (min_x, min_y, max_x, max_y)

    示例输入: [{paths: [{x: 100, y: 200}, ...]}, ...]
    示例输出: (100.0, 200.0, 700.0, 500.0)
    """
    if not paths_list:
        raise ValueError("paths_list 为空，无法计算边界")

    min_x = min_y = float("inf")
    max_x = max_y = float("-inf")
    for path_group in paths_list:
        for point in path_group["paths"]:
            x, y = point["x"], point["y"]
            min_x = min(min_x, x)
            max_x = max(max_x, x)
            min_y = min(min_y, y)
            max_y = max(max_y, y)

    return min_x, min_y, max_x, max_y


def get_canvas_size(bounds: tuple, padding: int = 50) -> tuple:
    """
    根据所有路径的坐标计算画布大小
    
    Args:
        bounds: 坐标边界 (min_x, min_y, max_x, max_y)
        padding: 边距
        
    Returns:
        tuple: (width, height)
        
    示例输入: [{paths: [{x: 100, y: 200}, ...]}, ...]
    示例输出: (800, 600)
    """
    min_x, min_y, max_x, max_y = bounds
    width = int(max_x - min_x) + 2 * padding
    height = int(max_y - min_y) + 2 * padding
    
    print(f"[INFO] 画布大小: {width}x{height} (坐标范围: x[{min_x:.1f}, {max_x:.1f}], y[{min_y:.1f}, {max_y:.1f}])")
    
    return (width, height)


def hex_to_rgb(hex_color: str) -> tuple:
    """
    将十六进制颜色转换为RGB元组
    
    Args:
        hex_color: 十六进制颜色字符串，如 "#000000"
        
    Returns:
        tuple: (r, g, b)
        
    示例输入: "#FF5733"
    示例输出: (255, 87, 51)
    """
    hex_color = hex_color.lstrip('#')
    return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))


def render_paths(paths_list: list, output_file: str, enable_modeling: bool = True):
    """
    渲染所有路径到图像
    
    Args:
        paths_list: 路径数组
        output_file: 输出图像文件路径
        
    示例输入: [{drawMode: true, paths: [...], strokeColor: "#000000", strokeWidth: 2}, ...]
    示例输出: 生成PNG图像文件
    """
    if not paths_list:
        raise ValueError("没有可渲染的路径数据")

    # 计算边界和画布
    bounds = get_bounds(paths_list)
    min_x, min_y, _, _ = bounds
    padding = 50
    canvas_size = get_canvas_size(bounds, padding=padding)
    offset_x = -min_x + padding
    offset_y = -min_y + padding
    print(f"[INFO] 坐标偏移: offset_x={offset_x:.2f}, offset_y={offset_y:.2f}")
    
    # 创建白色背景的图像
    image = Image.new('RGB', canvas_size, 'white')
    draw = ImageDraw.Draw(image)
    
    print(f"[INFO] 开始渲染 {len(paths_list)} 条路径...")

    modeling_input = []
    modeling_source_indices = []
    for idx, path_group in enumerate(paths_list):
        points = [(float(p["x"]), float(p["y"])) for p in path_group["paths"]]
        if len(points) < 2:
            continue
        modeling_source_indices.append(idx)
        modeling_input.append(
            {
                "color": path_group.get("strokeColor", "#000000"),
                "width": float(path_group.get("strokeWidth", 2)),
                "points": points,
            }
        )
    modeled_strokes = apply_geometry_modeling(modeling_input, MODELING_CONFIG, enable=enable_modeling)
    modeled_by_idx = {modeling_source_indices[i]: modeled_strokes[i] for i in range(len(modeled_strokes))}
    
    # 遍历每条路径组
    for idx, path_group in enumerate(paths_list):
        stroke_color = path_group.get('strokeColor', '#000000')
        stroke_width = path_group.get('strokeWidth', 2)
        points = path_group['paths']
        
        if len(points) < 2:
            print(f"[WARN] 路径 {idx+1} 只有 {len(points)} 个点，跳过")
            continue
        
        # 转换颜色
        color = hex_to_rgb(stroke_color)
        modeled = modeled_by_idx.get(idx)
        seg_widths = None if modeled is None else modeled.get("segment_widths")
        
        # 绘制连续的线段
        for i in range(len(points) - 1):
            x1, y1 = points[i]['x'] + offset_x, points[i]['y'] + offset_y
            x2, y2 = points[i+1]['x'] + offset_x, points[i+1]['y'] + offset_y
            line_width = max(1, int(stroke_width))
            if isinstance(seg_widths, list) and i < len(seg_widths):
                line_width = max(1, int(float(seg_widths[i])))
            draw.line([(x1, y1), (x2, y2)], fill=color, width=line_width)
        
        print(f"[INFO] 路径 {idx+1}/{len(paths_list)}: {len(points)} 个点, 颜色={stroke_color}, 宽度={stroke_width}")
    
    # 保存图像
    image.save(output_file)
    print(f"[SUCCESS] 图像已保存: {output_file}")


def main():
    """
    主函数
    """
    if len(sys.argv) < 2:
        print("用法: python -m render_paths <json_file> [output_file] [--enable-modeling|--no-enable-modeling]")
        print("示例: python -m render_paths format.1766477698872.json output.png --no-enable-modeling")
        sys.exit(1)
    
    json_file = sys.argv[1]
    
    # 默认输出文件名
    if len(sys.argv) >= 3:
        output_file = sys.argv[2]
    else:
        input_path = Path(json_file)
        output_file = input_path.stem + "_rendered.png"
    enable_modeling = True
    for extra_arg in sys.argv[3:]:
        if extra_arg == "--enable-modeling":
            enable_modeling = True
        elif extra_arg == "--no-enable-modeling":
            enable_modeling = False
        else:
            raise ValueError(f"未知参数：{extra_arg}")
    
    print(f"[INFO] 输入文件: {json_file}")
    print(f"[INFO] 输出文件: {output_file}")
    
    # 解析数据
    paths_list = parse_paths_data(json_file)
    
    # 渲染
    render_paths(paths_list, output_file, enable_modeling=enable_modeling)


if __name__ == "__main__":
    main()

