# Analysis Feedback Archive

这是 `analysis_feedback` 这条线的历史/专项目录，不是项目级统一实验归档规则。

原则上：

- `tmp/analysis_feedback/`
  - 工作区
  - 中间数据、补跑目录、临时说明
- `runs/analysis_feedback_archive/`
  - `analysis_feedback` 专项资料
  - 带时间戳的实验记录
  - 关键指标快照
  - 仅在这条专题线内部引用

## 归档规则

项目级统一归档规则以 `agent.md` 为准：

- 正式实验归档放在 `runs/{实验主题}/`
- 不额外固定某个业务线目录
- 本目录只服务于 `analysis_feedback` 这条专题线的历史资料整理

- 每次实验一个目录：
  - `YYYYMMDD-HHMMSS_主题/`
- 每个目录至少包含：
  - `README.md`
  - `metrics/`
- 如果这次实验有专题页或关键导出，也可以补：
  - `report/`
  - `assets/`
  - `notes/`

## 模板

- `REPORT_TEMPLATE.md`

## 当前归档

- `20260318-145116_badcase_doubao_16_20/`
