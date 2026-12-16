# -*- coding: utf-8 -*-
"""
食鉴 · 烹饪知识图谱工作台 —— 桌面客户端入口。

用法：
    python desktop.py                 # 启动原生桌面窗口
    python desktop.py --web           # 改用系统浏览器模式
    python desktop.py --devtools      # 开启 WebView 调试工具
    python desktop.py --port 8010     # 指定本地端口

依赖：networkx（必需）、pywebview（桌面窗口，Windows 使用系统自带 WebView2 运行时）。
"""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.join(ROOT, "src"), os.path.join(ROOT, "src", "desktop")):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

from client import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
