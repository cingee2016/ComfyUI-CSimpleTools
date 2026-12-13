# AGENTS.md

ComfyUI 自定义节点插件。Python 3.8+，uv 管理依赖。

## 结构

- `__init__.py` — ComfyUI 入口，导出 `NODE_CLASS_MAPPINGS` / `NODE_DISPLAY_NAME_MAPPINGS` / `WEB_DIRECTORY`
- `csimpletools_nodes/` — 节点实现：`image_nodes.py`（`csimpletools/image`）、`workflow_nodes.py`（`csimpletools/workflow`）
- `web/js/` — 前端扩展
- `tests/` — 离线 pytest，不依赖 ComfyUI 运行时
- `NODES.md` — 全部节点清单与功能简介

## 命令

改动后运行：

```bash
uv run pytest              # 测试
uv run ruff check . --fix  # lint
uv run ruff format .       # 格式化（行宽 120）
```

## 规则

- 新增节点时在 `csimpletools_nodes/__init__.py` 的两个映射表登记，并在 `NODES.md` 添加条目；修改节点行为时同步更新 `NODES.md`。
- 包名是 `csimpletools_nodes`，禁止 `import nodes`（会命中 ComfyUI 内置模块）。
- 不要 import ComfyUI 模块；`torch` / `numpy` / `PIL` 只在函数内延迟 import，保证模块可离线导入。
- 逻辑放在可单测的 `_*` 私有方法里，节点方法返回 tuple。
- 提交信息用 Conventional Commits + 中文描述，如 `fix(image_nodes): 修复…`。
