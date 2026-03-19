# 项目给 AI Agent 的最小入口

### 初始化
先在仓库根目录创建并激活环境：`uv venv .venv && source .venv/bin/activate && uv sync`。

### 数据处理模块
看 `src/obg/data_process/`，执行入口示例看 `src/obg/data_process/run.md`

### 实验模块
看 `src/obg/experiments/` 和 `runs/_common/experiment_common.sh`，实验目录约定看 `runs/readme.md`。

### 实验归档约定
正式实验归档统一放在 `runs/{实验主题}/` 下，不额外固定某个业务线目录。
如果某个主题下需要保留多次记录，再在该主题目录下按时间戳继续分层。

要求：
- 一级归档目录直接体现这次研究 / 实验的主题，不要写死成某条业务线的固定前缀
- 不要把 `runs/analysis_feedback_archive/{实验主题}` 这类业务线目录误当成全局归档规范
- 能复用已有实验目录时优先复用；需要新建归档时再按这个规则创建
- 跨实验汇总结果仍放 `runs/all_report/`

### 实验结果呈现模块
看 `src/obg/metrics/` 与 `src/obg/reporting/`，先产出 metrics 再渲染 report。
跨实验总体报告统一使用 `src.obg.reporting.overall_report`，输出目录固定为 `runs/all_report/`。
示例：`uv run python -m src.obg.reporting.overall_report --runs-root runs --runs exp_keephtml_whiteboard_v1 --runs exp_keephtml_whiteboard_v1_doubao16_vision --runs exp_keephtml_whiteboard_v1_gemini31_pro --runs exp_keephtml_whiteboard_v3 --output runs/all_report/overall_report_whiteboard_v1_v3.csv`。

### 执行与排错约定
遇到参数或数据格式问题，先读对应 step 的源码参数与校验逻辑，再改命令，不要靠猜。
修改后先跑 `uv run python -m unittest discover -s tests -p "test_*.py"`，保证主链路回归通过。
所有相对路径默认基于仓库根目录，避免在脚本里按文件位置推导路径。
