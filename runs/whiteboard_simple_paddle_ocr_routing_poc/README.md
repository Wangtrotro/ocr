# whiteboard simple paddle ocr routing poc

## 背景

这次实验属于 `simple handwrite / whiteboard` 专题预研，目标不是直接比较模型代际，而是验证一条新的治理思路：

- 对 `1 / -1 / √3 / 极短符号答案` 这类 simple 手写 case，
  - `Doubao VLM` 直接看图可能不稳定；
- 但对稍复杂的板书作答，
  - `Doubao VLM` 仍然有较好的综合理解能力。

因此这条线要评估的不是“单个模型谁更强”，而是：

- 是否值得引入 `OCR route`
- 是否值得把 `图片直判 / OCR 文本 / 图片+OCR` 作为三种候选策略
- 后续是否值得继续做 route policy / route model

## 命名与归档位置

- 主题名称：
  - `whiteboard_simple_paddle_ocr_routing_poc`
- 正式归档目录：
  - `runs/whiteboard_simple_paddle_ocr_routing_poc/`
- 本次记录时间：
  - `20260319-214436`

命名含义：

- `whiteboard_simple`
  - 明确关注白板短答案 / simple handwritten case
- `paddle_ocr_routing`
  - 明确是围绕 Paddle OCR 分流策略展开
- `poc`
  - 当前阶段仍是可行性验证，不是完整结论实验

## 本次变更

- 新增 Paddle OCR 基础设施：
  - `src/obg/infra/paddle_ocr.py`
- 新增两条 workflow 分支：
  - `v1_paddle_ocr_text`
  - `v1_paddle_ocr_image`
- 新增实验脚本模板：
  - `runs/exp_keephtml_whiteboard_v1_paddle_ocr_text/`
  - `runs/exp_keephtml_whiteboard_v1_paddle_ocr_image/`

两条 workflow 的定义：

- `v1_paddle_ocr_text`
  - 学生答案图片先走 Paddle OCR
  - 学生答案只以 OCR 文本形式参与判分
  - 题干 / 解析 / 标准答案仍按现有 `as_image` 逻辑保留多模态上下文
- `v1_paddle_ocr_image`
  - 学生答案图片先走 Paddle OCR
  - 学生答案图片和 OCR 文本同时参与判分
  - 适合作为 `图片直判` 和 `OCR 直判` 之间的混合路线

## 本次验证

### 1. 直接喂原始 whiteboard `.webp`

对项目内现成白板图片 URL 做实测时，Paddle OCR 请求成功，但返回空识别结果：

- `status_code=200`
- `errorCode=0`
- `layoutParsingResults[0].markdown.text == ""`

结论：

- 原始 `.webp` 白板图直接送当前 Paddle OCR 服务，至少在抽测样本上不稳定

### 2. 转白底 PNG 后再送 Paddle OCR

随后把上传前预处理改成：

- 任意输入图片统一转成白底 `PNG`
- 再做 base64 上传

复测样本：

- `https://static.xiaoluxue.com/study-api/tmp/whiteboard_preview_21df6f8f-98b3-4392-9d2a-4b363eecc5a0.webp`

实际 OCR 输出：

```text
$ HIO_{3} + OH^{-} + Ba^{2+} = Ba(O_{3})_{2} + H_{2}O $
```

结论：

- 这条 Paddle OCR 链路对 `webp -> 白底 PNG` 预处理明显敏感
- 后续所有正式实验应默认使用“先转码、再 OCR”的版本

## 当前结论

- `Paddle OCR` 具备继续评估的价值，但必须保留图像预处理
- 当前阶段最合理的三路实验定义是：
  - `图片 + Doubao VLM`
  - `Paddle OCR + Doubao`
  - `图片 + Paddle OCR + Doubao`
- 这波工作应该视为 route 实验的基础设施准备和 smoke test，不应直接写成“Paddle OCR 方案已验证有效”

## 下一步

- 在 `simple / whiteboard_short_answer / fraction_or_radical / formula_or_symbol` 子集上抽样补测
- 用同一批数据正式比较三条 workflow：
  - `v1`
  - `v1_paddle_ocr_text`
  - `v1_paddle_ocr_image`
- 记录以下分桶指标：
  - overall
  - simple
  - whiteboard_short_answer
  - whiteboard_formula_or_symbol
- 如果 `v1_paddle_ocr_text` 在 simple 子集显著优于 `v1`，再进入 route policy 设计阶段

## 归档内容

- 本目录：
  - `README.md`
  - `metrics/`
- 对应实验入口：
  - `runs/exp_keephtml_whiteboard_v1_paddle_ocr_text/`
  - `runs/exp_keephtml_whiteboard_v1_paddle_ocr_image/`

## 备注

- 这次归档是“实验想法 + 基础设施 + 单样本验证”的记录，不是完整离线评测报告
- 后续如果开始正式跑数，建议在本目录下继续补：
  - `metrics/`
  - `notes/`
  - 或建立新的带时间戳记录
