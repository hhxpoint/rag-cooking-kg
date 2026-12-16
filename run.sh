#!/usr/bin/env sh
# 食鉴 · 烹饪知识图谱工作台 —— Linux / macOS 启动脚本
# 优先启动桌面窗口（pywebview），缺少桌面依赖时自动回退为浏览器模式。
cd "$(dirname "$0")" || exit 1
PY=python3
command -v python3 >/dev/null 2>&1 || PY=python
exec "$PY" scripts/launch.py "$@"
