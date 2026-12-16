# -*- coding: utf-8 -*-
"""
食鉴 · 稳健启动器（run.bat / run.sh 的实际入口）。

职责（按顺序）：
  1. 校验 Python 版本（>=3.8）；
  2. 缺 networkx 时自动 pip 安装；
  3. 缺 data/ 下的数据文件时自动执行 scripts/build_all.py 重建；
  4. 优先启动原生桌面窗口（pywebview + 系统 WebView2）；
     - 缺 pywebview 时尝试自动安装（可用 --no-install 关闭）；
     - 安装失败或缺少 WebView2 运行时，自动回退为浏览器模式（本地服务 + 默认浏览器）；
  5. --web 强制浏览器模式，--port / --devtools / --new-instance 透传给桌面客户端。

用法：
    python scripts/launch.py                # 默认：桌面窗口
    python scripts/launch.py --web          # 强制浏览器模式
    python scripts/launch.py --no-install   # 不自动安装任何依赖，缺失时直接回退
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "src")
DATA = os.path.join(ROOT, "data")
REQUIRED_DATA = ["raw_recipes.json", "graph.pkl", "bm25.pkl", "ingredient_master.json"]
if SRC not in sys.path:
    sys.path.insert(0, SRC)
if os.path.join(SRC, "desktop") not in sys.path:
    sys.path.insert(0, os.path.join(SRC, "desktop"))


def say(msg):
    print(msg, flush=True)


def ensure_deps(allow_install=True):
    try:
        import networkx  # noqa: F401
        return True
    except Exception:
        pass
    if not allow_install:
        say("[ERROR] networkx is missing. Run: pip install -r requirements.txt")
        return False
    say("[deps] networkx not found, installing ...")
    rc = subprocess.call([sys.executable, "-m", "pip", "install", "networkx"])
    if rc != 0:
        say("[ERROR] failed to install networkx. Run: pip install networkx")
        return False
    say("[deps] networkx installed")
    return True


def ensure_data():
    missing = [f for f in REQUIRED_DATA if not os.path.exists(os.path.join(DATA, f))]
    if not missing:
        return True
    say("[data] missing %s, rebuilding (10-30s) ..." % ", ".join(missing))
    rc = subprocess.call([sys.executable, os.path.join("scripts", "build_all.py")], cwd=ROOT)
    if rc != 0:
        say("[ERROR] data rebuild failed, see output above")
        return False
    return True


def has_pywebview():
    try:
        import webview  # noqa: F401
        return True
    except Exception:
        return False


def has_webview2():
    """Windows: 检查系统是否安装 Edge WebView2 Runtime。"""
    if os.name != "nt":
        return True
    try:
        import winreg
        key_names = [
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"),
            (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"),
        ]
        for root, path in key_names:
            try:
                with winreg.OpenKey(root, path) as k:
                    pv, _ = winreg.QueryValueEx(k, "pv")
                    if pv and pv != "0.0.0.0":
                        return True
            except OSError:
                continue
    except Exception:
        pass
    for base in (os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                 os.environ.get("ProgramFiles", r"C:\Program Files")):
        if os.path.isdir(os.path.join(base, "Microsoft", "EdgeWebView", "Application")):
            return True
    return False


def try_install_pywebview():
    say("[desktop] pywebview not found, installing ...")
    try:
        rc = subprocess.call([sys.executable, "-m", "pip", "install", "pywebview"])
    except Exception:
        rc = 1
    if rc == 0 and has_pywebview():
        say("[desktop] pywebview installed")
        return True
    say("[desktop] pywebview install failed; falling back to browser mode")
    return False


def main(argv=None):
    ap = argparse.ArgumentParser(description="ShiJian launcher")
    ap.add_argument("--web", action="store_true", help="force browser mode")
    ap.add_argument("--no-install", action="store_true", help="do not auto-install missing packages")
    ap.add_argument("--port", type=int, default=0, help="local server port (default: auto)")
    ap.add_argument("--devtools", action="store_true", help="enable WebView devtools")
    ap.add_argument("--new-instance", action="store_true", help="allow multiple windows")
    args = ap.parse_args(argv)

    say("=" * 62)
    say("  ShiJian - RAG Cooking Knowledge Graph Workbench")
    say("=" * 62)
    if sys.version_info < (3, 8):
        say("[ERROR] Python 3.8+ required, got %s" % sys.version.split()[0])
        return 1
    if not ensure_deps(allow_install=not args.no_install) or not ensure_data():
        return 1

    allow_install = not args.no_install
    desktop_ok = has_pywebview() and has_webview2()
    if not args.web and not desktop_ok:
        if not has_webview2():
            say("[desktop] Microsoft Edge WebView2 Runtime not found; using browser mode.")
        elif allow_install:
            desktop_ok = try_install_pywebview()
        else:
            say("[desktop] pywebview missing (--no-install). Using browser mode.")

    from client import main as client_main  # src/desktop/client.py

    client_args = []
    if args.port:
        client_args += ["--port", str(args.port)]
    if args.devtools:
        client_args.append("--devtools")
    if args.new_instance:
        client_args.append("--new-instance")
    if args.web or not desktop_ok:
        client_args.append("--web")
        say("[mode] browser (http://127.0.0.1:<port>) - press Ctrl+C to stop")
    else:
        say("[mode] desktop window (pywebview + WebView2)")
    return client_main(client_args)


if __name__ == "__main__":
    sys.exit(main())
