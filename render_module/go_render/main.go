package main

import (
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"log"
	"math"
	"math/rand"
	"os"
	"path/filepath"
	"strconv"
	"strings"

	"github.com/fogleman/gg"
)

type Point struct {
	X float64 `json:"x"`
	Y float64 `json:"y"`
}

type Stroke struct {
	DrawMode    bool    `json:"drawMode"`
	StrokeColor string  `json:"strokeColor"`
	StrokeWidth float64 `json:"strokeWidth"`
	Paths       []Point `json:"paths"`
}

type Payload struct {
	// 你的数据里 paths 是 “字符串里的 JSON”，所以这里用 RawMessage 再拆一层。
	Paths json.RawMessage `json:"paths"`
}

type Options struct {
	Pad                float64
	SmoothIters        int
	CoreScale          float64
	Background         string
	EnableGlow         bool
	GlowOuterScale     float64
	GlowOuterAlpha     float64
	GlowInnerScale     float64
	GlowInnerAlpha     float64
	VelocityWidth      bool
	VelocityRef        float64
	VelocityKMin       float64
	VelocityKMax       float64
	VelocityMinSegment float64
	ResampleStep       float64
	TaperStart         float64
	TaperEnd           float64
	WidthSmooth        float64
	Jitter             float64
	JitterSeed         int64
}

func main() {
	log.SetFlags(log.LstdFlags | log.Lmicroseconds)

	var opts Options
	fs := flag.NewFlagSet(filepath.Base(os.Args[0]), flag.ContinueOnError)
	fs.SetOutput(os.Stderr)

	fs.Float64Var(&opts.Pad, "pad", 32.0, "画布四周留白（像素坐标单位）")
	fs.IntVar(&opts.SmoothIters, "smooth-iters", 2, "Chaikin 平滑次数（越大越顺滑）")
	fs.Float64Var(&opts.CoreScale, "core-scale", 1.3, "主笔线宽比例（strokeWidth * coreScale）")
	fs.StringVar(&opts.Background, "background", "white", "背景色：white/black/#RRGGBB")
	fs.BoolVar(&opts.EnableGlow, "enable-glow", true, "是否启用两层 glow（纯 Go 用粗线叠加模拟）")
	// 默认把晕圈调弱一点：更干净、更像“轻微柔边”
	fs.Float64Var(&opts.GlowOuterScale, "glow-outer-scale", 3.5, "外层 glow 线宽比例")
	fs.Float64Var(&opts.GlowOuterAlpha, "glow-outer-alpha", 0.03, "外层 glow 透明度 [0,1]")
	fs.Float64Var(&opts.GlowInnerScale, "glow-inner-scale", 2.2, "内层 glow 线宽比例")
	fs.Float64Var(&opts.GlowInnerAlpha, "glow-inner-alpha", 0.06, "内层 glow 透明度 [0,1]")
	fs.BoolVar(&opts.VelocityWidth, "velocity-width", true, "是否启用“速度->线宽”拟压感")
	// 默认把拟压感调弱：线宽变化更小（更接近“均匀线宽”）
	fs.Float64Var(&opts.VelocityRef, "velocity-ref", 1.2, "速度映射参考系数：k = velocityRef / max(v, eps)")
	fs.Float64Var(&opts.VelocityKMin, "velocity-k-min", 0.9, "速度映射系数下限（越小越细）")
	fs.Float64Var(&opts.VelocityKMax, "velocity-k-max", 1.1, "速度映射系数上限（越大越粗）")
	fs.Float64Var(&opts.VelocityMinSegment, "velocity-min-seg", 1e-3, "速度计算最小分段长度（避免除零）")
	// 更像真实手写的参数
	fs.Float64Var(&opts.ResampleStep, "resample-step", 2.5, "重采样步长（像素）；<=0 表示不重采样")
	fs.Float64Var(&opts.TaperStart, "taper-start", 0.08, "起笔渐细比例（0~0.5；0 表示关闭）")
	fs.Float64Var(&opts.TaperEnd, "taper-end", 0.12, "收笔渐细比例（0~0.5；0 表示关闭）")
	fs.Float64Var(&opts.WidthSmooth, "width-smooth", 0.85, "线宽变化平滑系数（0~1；越大越平滑）")
	fs.Float64Var(&opts.Jitter, "jitter", 0.0, "点坐标抖动幅度（像素；0 表示关闭）")
	fs.Int64Var(&opts.JitterSeed, "jitter-seed", 1, "抖动随机种子（固定种子便于复现）")

	fs.Usage = func() {
		_, _ = fmt.Fprintf(
			os.Stderr,
			"用法：%s <input.json> <out.png> [参数...]\n\n参数说明：\n",
			filepath.Base(os.Args[0]),
		)
		fs.PrintDefaults()
		_, _ = fmt.Fprintln(os.Stderr, "\n输入输出示例：")
		_, _ = fmt.Fprintln(os.Stderr, "  render_gg whiteboard.json out.png")
		_, _ = fmt.Fprintln(os.Stderr, "  render_gg whiteboard.json out.png --smooth-iters 2 --core-scale 1.3")
		_, _ = fmt.Fprintln(os.Stderr, "  render_gg whiteboard.json out.png --enable-glow=false --velocity-width=false")
		_, _ = fmt.Fprintln(os.Stderr, "  render_gg whiteboard.json out.png --resample-step 2.5 --taper-start 0.08 --taper-end 0.12 --width-smooth 0.9")
	}

	// 约定：先给 input/output，再给参数（你希望的形式）
	if len(os.Args) < 3 {
		fs.Usage()
		os.Exit(2)
	}

	inPath := os.Args[1]
	outPath := os.Args[2]
	rest := os.Args[3:]

	if err := fs.Parse(rest); err != nil {
		// flag 包已经把错误写到 stderr 了，这里直接退出
		os.Exit(2)
	}
	if extra := fs.Args(); len(extra) > 0 {
		log.Printf("[ERROR] 存在无法解析的多余参数：%v", extra)
		fs.Usage()
		os.Exit(2)
	}

	if err := run(inPath, outPath, opts); err != nil {
		log.Printf("[ERROR] 渲染失败：%v", err)
		os.Exit(1)
	}
	log.Printf("[INFO] 渲染完成：%s", outPath)
}

func run(inPath string, outPath string, opts Options) error {
	log.Printf("[INFO] 读取输入：%s", inPath)
	b, err := os.ReadFile(inPath)
	if err != nil {
		return fmt.Errorf("读取输入失败：%w", err)
	}

	log.Printf("[INFO] 解析笔迹数据...")
	strokes, err := parseStrokes(b)
	if err != nil {
		return err
	}
	if len(strokes) == 0 {
		return errors.New("没有可渲染的笔迹：paths 为空或格式不正确")
	}
	log.Printf("[INFO] 解析完成：%d 条笔迹", len(strokes))

	log.Printf("[INFO] 开始平滑处理：smoothIters=%d", opts.SmoothIters)
	for i := range strokes {
		strokes[i].Paths = chaikin(strokes[i].Paths, opts.SmoothIters)
	}

	minX, minY, maxX, maxY, err := bounds(strokes)
	if err != nil {
		return err
	}
	// 抖动可能让点略超出边界，给 pad 加一点余量避免裁切
	padEffective := opts.Pad
	if opts.Jitter > 0 {
		padEffective += opts.Jitter * 2
	}
	w := int(math.Ceil((maxX-minX) + 2*padEffective))
	h := int(math.Ceil((maxY-minY) + 2*padEffective))
	if w < 1 {
		w = 1
	}
	if h < 1 {
		h = 1
	}
	log.Printf(
		"[INFO] 计算画布完成：bounds=(x[%.2f,%.2f], y[%.2f,%.2f]) pad=%.2f canvas=(%dx%d)",
		minX, maxX, minY, maxY, padEffective, w, h,
	)

	dc := gg.NewContext(w, h)
	if err := fillBackground(dc, opts.Background); err != nil {
		return err
	}

	// 对齐坐标系，使图形落在留白内
	dc.Translate(-(minX - padEffective), -(minY - padEffective))
	dc.SetLineCapRound()
	dc.SetLineJoinRound()

	log.Printf(
		"[INFO] 开始绘制：enableGlow=%v velocityWidth=%v coreScale=%.3f resampleStep=%.3f taperStart=%.3f taperEnd=%.3f widthSmooth=%.3f jitter=%.3f",
		opts.EnableGlow, opts.VelocityWidth, opts.CoreScale, opts.ResampleStep, opts.TaperStart, opts.TaperEnd, opts.WidthSmooth, opts.Jitter,
	)

	rng := rand.New(rand.NewSource(opts.JitterSeed))
	for si, s := range strokes {
		if len(s.Paths) < 2 {
			continue
		}

		pts := preprocessPoints(s.Paths, opts, rng)
		if len(pts) < 2 {
			continue
		}

		if opts.EnableGlow {
			// 外层 glow：更宽更淡（纯 Go 无高斯模糊，这里是粗线叠加模拟）
			drawStroke(dc, pts, s.StrokeWidth, opts.GlowOuterScale, opts, rgba{0, 0, 0, clamp01(opts.GlowOuterAlpha)}, si)
			// 内层 glow
			drawStroke(dc, pts, s.StrokeWidth, opts.GlowInnerScale, opts, rgba{0, 0, 0, clamp01(opts.GlowInnerAlpha)}, si)
		}

		r, g, b, err := hexToRGB01Strict(s.StrokeColor)
		if err != nil {
			return fmt.Errorf("strokeColor=%q 解析失败：%w", s.StrokeColor, err)
		}
		drawStroke(dc, pts, s.StrokeWidth, opts.CoreScale, opts, rgba{r, g, b, 1.0}, si)
	}

	log.Printf("[INFO] 写入输出：%s", outPath)
	if err := dc.SavePNG(outPath); err != nil {
		return fmt.Errorf("写入 PNG 失败：%w", err)
	}
	return nil
}

func parseStrokes(payloadBytes []byte) ([]Stroke, error) {
	// 兼容：顶层直接就是 strokes 数组
	var direct []Stroke
	if err := json.Unmarshal(payloadBytes, &direct); err == nil && len(direct) > 0 {
		return direct, nil
	}

	var p Payload
	if err := json.Unmarshal(payloadBytes, &p); err != nil {
		return nil, fmt.Errorf("输入 JSON 解析失败：%w", err)
	}
	if len(p.Paths) == 0 {
		return nil, errors.New("payload 缺少 paths 字段")
	}

	// paths 可能是一段字符串（字符串内容是 JSON 数组）
	var asString string
	if err := json.Unmarshal(p.Paths, &asString); err == nil {
		var strokes []Stroke
		if err2 := json.Unmarshal([]byte(asString), &strokes); err2 != nil {
			return nil, fmt.Errorf("paths（二次编码字符串）解析失败：%w", err2)
		}
		return strokes, nil
	}

	// 或 paths 已经是数组
	var strokes []Stroke
	if err := json.Unmarshal(p.Paths, &strokes); err != nil {
		return nil, fmt.Errorf("paths（数组）解析失败：%w", err)
	}
	return strokes, nil
}

func chaikin(pts []Point, iterations int) []Point {
	res := make([]Point, len(pts))
	copy(res, pts)
	for k := 0; k < iterations; k++ {
		if len(res) < 3 {
			break
		}
		out := make([]Point, 0, len(res)*2)
		out = append(out, res[0])
		for i := 0; i < len(res)-1; i++ {
			x0, y0 := res[i].X, res[i].Y
			x1, y1 := res[i+1].X, res[i+1].Y
			qx := 0.75*x0 + 0.25*x1
			qy := 0.75*y0 + 0.25*y1
			rx := 0.25*x0 + 0.75*x1
			ry := 0.25*y0 + 0.75*y1
			out = append(out, Point{qx, qy}, Point{rx, ry})
		}
		out = append(out, res[len(res)-1])
		res = out
	}
	return res
}

func bounds(strokes []Stroke) (minX, minY, maxX, maxY float64, err error) {
	minX, minY = math.Inf(1), math.Inf(1)
	maxX, maxY = math.Inf(-1), math.Inf(-1)
	count := 0
	for _, s := range strokes {
		for _, p := range s.Paths {
			count++
			if p.X < minX {
				minX = p.X
			}
			if p.Y < minY {
				minY = p.Y
			}
			if p.X > maxX {
				maxX = p.X
			}
			if p.Y > maxY {
				maxY = p.Y
			}
		}
	}
	if count == 0 {
		return 0, 0, 0, 0, errors.New("没有可渲染的点")
	}
	return minX, minY, maxX, maxY, nil
}

type rgba struct {
	R float64
	G float64
	B float64
	A float64
}

func preprocessPoints(pts []Point, opts Options, rng *rand.Rand) []Point {
	out := pts

	if opts.ResampleStep > 0 {
		out = resamplePoints(out, opts.ResampleStep)
	}

	if opts.Jitter > 0 {
		// 轻微抖动：减少“矢量味”。注意：抖动幅度要小，否则会显得脏/晃。
		amp := opts.Jitter
		// 每条 stroke 用不同的随机序列（但整体仍受 jitter-seed 控制）
		_ = rng.Int()
		j := make([]Point, len(out))
		for i := range out {
			j[i] = Point{
				X: out[i].X + (rng.Float64()*2-1)*amp,
				Y: out[i].Y + (rng.Float64()*2-1)*amp,
			}
		}
		out = j
	}

	return out
}

func drawStroke(dc *gg.Context, pts []Point, strokeWidth float64, scale float64, opts Options, c rgba, strokeIndex int) {
	if len(pts) < 2 {
		return
	}

	dc.SetRGBA(c.R, c.G, c.B, c.A)

	taperStart := clamp(opts.TaperStart, 0, 0.5)
	taperEnd := clamp(opts.TaperEnd, 0, 0.5)
	widthSmooth := clamp(opts.WidthSmooth, 0, 1)

	totalLen, segLens, cumLens := polylineMetrics(pts)
	if totalLen <= 0 {
		return
	}

	var kPrev float64
	for i := 0; i < len(pts)-1; i++ {
		x0, y0 := pts[i].X, pts[i].Y
		x1, y1 := pts[i+1].X, pts[i+1].Y

		// 速度->线宽映射（拟压感）
		kNow := 1.0
		if opts.VelocityWidth {
			v := segLens[i]
			v = math.Max(opts.VelocityMinSegment, v)
			kNow = opts.VelocityRef / v // 越快越细：v 越大 => k 越小
			kNow = clamp(kNow, opts.VelocityKMin, opts.VelocityKMax)
		}

		// 线宽变化平滑：低通滤波，避免每段跳变太明显
		if i == 0 {
			kPrev = kNow
		}
		k := widthSmooth*kPrev + (1-widthSmooth)*kNow
		kPrev = k

		// 起笔/收笔渐细（taper）
		tMid := (cumLens[i] + 0.5*segLens[i]) / totalLen // [0,1]
		taper := taperFactor(tMid, taperStart, taperEnd)

		dc.SetLineWidth(strokeWidth * scale * k * taper)
		dc.DrawLine(x0, y0, x1, y1)
		dc.Stroke()
	}
}

func fillBackground(dc *gg.Context, bg string) error {
	b := strings.TrimSpace(strings.ToLower(bg))
	switch b {
	case "white":
		dc.SetRGBA(1, 1, 1, 1)
		dc.Clear()
		return nil
	case "black":
		dc.SetRGBA(0, 0, 0, 1)
		dc.Clear()
		return nil
	default:
		r, g, b2, err := hexToRGB01Strict(bg)
		if err != nil {
			return fmt.Errorf("background=%q 解析失败：%w", bg, err)
		}
		dc.SetRGBA(r, g, b2, 1)
		dc.Clear()
		return nil
	}
}

func hexToRGB01Strict(hex string) (float64, float64, float64, error) {
	s := strings.TrimSpace(hex)
	if strings.HasPrefix(s, "#") {
		s = s[1:]
	}
	if len(s) != 6 {
		return 0, 0, 0, fmt.Errorf("颜色格式不正确：%q，期望 '#RRGGBB'", hex)
	}
	r, err := strconv.ParseUint(s[0:2], 16, 8)
	if err != nil {
		return 0, 0, 0, err
	}
	g, err := strconv.ParseUint(s[2:4], 16, 8)
	if err != nil {
		return 0, 0, 0, err
	}
	b, err := strconv.ParseUint(s[4:6], 16, 8)
	if err != nil {
		return 0, 0, 0, err
	}
	return float64(r) / 255.0, float64(g) / 255.0, float64(b) / 255.0, nil
}

func clamp01(v float64) float64 {
	if v < 0 {
		return 0
	}
	if v > 1 {
		return 1
	}
	return v
}

func clamp(v float64, lo float64, hi float64) float64 {
	if v < lo {
		return lo
	}
	if v > hi {
		return hi
	}
	return v
}

func resamplePoints(pts []Point, step float64) []Point {
	if len(pts) < 2 {
		return pts
	}
	if step <= 0 {
		return pts
	}

	out := make([]Point, 0, len(pts))
	out = append(out, pts[0])

	remain := step
	prev := pts[0]

	for i := 1; i < len(pts); i++ {
		cur := pts[i]
		segLen := math.Hypot(cur.X-prev.X, cur.Y-prev.Y)
		if segLen <= 0 {
			continue
		}

		for segLen >= remain {
			t := remain / segLen
			p := Point{
				X: prev.X + (cur.X-prev.X)*t,
				Y: prev.Y + (cur.Y-prev.Y)*t,
			}
			out = append(out, p)
			prev = p
			segLen = math.Hypot(cur.X-prev.X, cur.Y-prev.Y)
			remain = step
		}

		remain -= segLen
		prev = cur
	}

	// 保证末尾点存在（避免裁掉最后一小段）
	last := pts[len(pts)-1]
	if len(out) == 0 || math.Hypot(out[len(out)-1].X-last.X, out[len(out)-1].Y-last.Y) > 1e-6 {
		out = append(out, last)
	}
	return out
}

func polylineMetrics(pts []Point) (total float64, segLens []float64, cumLens []float64) {
	if len(pts) < 2 {
		return 0, nil, nil
	}
	segLens = make([]float64, len(pts)-1)
	cumLens = make([]float64, len(pts)-1)
	total = 0
	for i := 0; i < len(pts)-1; i++ {
		d := math.Hypot(pts[i+1].X-pts[i].X, pts[i+1].Y-pts[i].Y)
		segLens[i] = d
		cumLens[i] = total
		total += d
	}
	return total, segLens, cumLens
}

func taperFactor(t float64, taperStart float64, taperEnd float64) float64 {
	// t in [0,1]
	f := 1.0
	if taperStart > 0 && t < taperStart {
		f = t / taperStart
	}
	if taperEnd > 0 && t > 1.0-taperEnd {
		f2 := (1.0 - t) / taperEnd
		if f2 < f {
			f = f2
		}
	}
	// 最小给一点点线宽，避免断笔
	return clamp(f, 0.05, 1.0)
}


