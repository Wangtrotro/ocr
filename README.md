# 建立python环境
uv venv .venv
source .venv/bin/activate
uv sync

# 拼接 llm 批改prompt
uv run python -m scripts.build_prompts q1j0rk7qd39368 \
  --question-storage data/json_data \
  --keep-raw-html \
  --as-image analysis,answer \
  --pretty