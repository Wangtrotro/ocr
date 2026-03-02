# 未完成的代码结构重构计划

## 当前状态
- 已完成一轮模块收口：`data_process`、`metrics`、`reporting` 已独立。
- 尚未完成原计划的核心目标：统一迁移到 `src/obg` 分层结构。

## 目标结构（仍待落地）
```text
src/obg/
  question_bank/      # 题目解析与仓储（领域）
  workflows/          # 判分流程（应用）
  experiments/        # 实验编排（应用）
  data_process/       # 数据清洗/merge（应用）
  metrics/            # 指标计算（应用）
  reporting/          # 报告渲染（应用）
  infra/              # ai_clients / ocr / log（基础设施）

scripts/              # 仅保留薄入口，调用 src/obg/*
runs/                 # 运行产物与配置
```

## 未完成任务清单
- [ ] 创建 `src/obg` 包结构与对应 `__init__.py`，先建立空壳目录边界。
- [ ] 按职责迁移 `question_bank`、`workflows`、`experiments`、`data_process`、`metrics`、`reporting` 到 `src/obg/*`。
- [ ] 新建 `src/obg/infra`，把 `ai_clients`、`ocr`、日志相关基础能力归位。
- [ ] `scripts/` 仅保留参数解析与调用，不再承载业务逻辑。
- [ ] 保留 `slot_grading` v1/v2 两套实现，不做语义合并，只做目录整理与调用收口。
- [ ] 统一更新所有 `runs/*/*.sh`、`run.md`、`run_art_label_cmd.md`、`run_hack_label_cmd.md` 到新模块路径。
- [ ] 删除迁移后确认无引用的旧目录与旧模块，避免双轨长期共存。

## 开发约束（执行时必须满足）
- 以仓库根目录为运行基准，禁止基于 `__file__` 计算相对路径层级。
- 不做静默失败，异常直接暴露（let it crash / fail fast）。
- 关键节点打印日志：读取输入、核心处理、写出结果、外部调用返回。
- 每个模块单一职责，目录嵌套不超过 2 层。

## 验收标准
- 所有脚本入口可用：`uv run python -m ... --help` 正常。
- 至少 1 条端到端链路回归通过：`merge -> metrics -> reporting`。
- 全仓无旧路径残留引用（`scripts/process_eval_data`、`metric`、`rendering` 等历史路径）。
- 迁移后目录职责清晰，`runs/` 不承载源码逻辑。
