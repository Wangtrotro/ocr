# runs 操作约定（给 AI）
1) 新实验目录固定为 `runs/<exp_name>/scripts` 和 `runs/<exp_name>/result`。
2) 配置唯一来源是 `runs/<exp_name>/scripts/vars.sh`。
3) 运行实验：`bash runs/<exp_name>/scripts/run.sh`。
4) 评估结果：`bash runs/<exp_name>/scripts/eval.sh`。
5) 指定 run_id 评估：`bash runs/<exp_name>/scripts/eval.sh <run_id>`。
6) 兼容入口 `run.sh` 与 `metric_and_render.sh` 只做转发，不写业务逻辑。
7) 新结果写到 `runs/<exp_name>/result/<run_id>`，`result/.latest` 记录最近一次运行。
