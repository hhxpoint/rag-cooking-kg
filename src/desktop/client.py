# -*- coding: utf-8 -*-
"""
食鉴 · 烹饪知识图谱工作台 —— 原生桌面客户端（pywebview + WebView2）。

职责：
  1. 在本机回环地址的随机空闲端口启动内嵌 HTTP 服务（复用 src/api/server.py）；
  2. 打开原生桌面窗口载入本地单页应用，窗口图标 / 标题 / 尺寸均按桌面应用配置；
  3. 通过 pywebview js_api 向页面暴露少量受控的桌面能力：
     get_app_info / open_data_dir / open_external（仅白名单域名）；
  4. Windows 单实例（命名互斥量）：重复启动时把已有窗口带到前台；
  5. 记忆窗口尺寸与位置（%APPDATA%/ShiJian/window.json）。

直接运行：python desktop.py          或   python src/desktop/client.py
"""
import argparse
import json
import os
import socket
import subprocess
import sys
import threading
import time
import traceback
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
_SRC_DEV = os.path.dirname(HERE)
for _p in (_SRC_DEV, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from runtime_paths import data_dir as _data_dir, project_root as _project_root, src_dir as _src_dir  # noqa: E402
from version import APP_FULL_NAME, APP_ID, APP_TAGLINE, __version__  # noqa: E402

ROOT = _project_root()
SRC_DIR = _src_dir()
WINDOW_TITLE = "食鉴 · 烹饪知识图谱工作台"
DATA_DIR = _data_dir()
DEFAULT_W, DEFAULT_H = 1380, 880
MIN_W, MIN_H = 1024, 680


# --------------------------------------------------------------------------- #
# 配置与窗口状态
# --------------------------------------------------------------------------- #
def config_dir():
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    path = os.path.join(base, "ShiJian")
    os.makedirs(path, exist_ok=True)
    return path


def load_window_state():
    state = {"width": DEFAULT_W, "height": DEFAULT_H, "x": None, "y": None, "maximized": False}
    try:
        with open(os.path.join(config_dir(), "window.json"), encoding="utf-8") as f:
            data = json.load(f)
        w = int(data.get("width", DEFAULT_W))
        h = int(data.get("height", DEFAULT_H))
        state["width"] = max(MIN_W, min(4096, w))
        state["height"] = max(MIN_H, min(2400, h))
        x, y = data.get("x"), data.get("y")
        if isinstance(x, int) and isinstance(y, int) and -10000 < x < 10000 and -10000 < y < 10000:
            state["x"], state["y"] = x, y
        state["maximized"] = bool(data.get("maximized", False))
    except Exception:
        pass
    return state


def save_window_state(win):
    try:
        data = {"width": int(win.width), "height": int(win.height)}
        try:
            data["x"] = int(win.x)
            data["y"] = int(win.y)
        except Exception:
            pass
        with open(os.path.join(config_dir(), "window.json"), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    except Exception:
        pass


# --------------------------------------------------------------------------- #
# 单实例（Windows）
# --------------------------------------------------------------------------- #
_MUTEX = None


def single_instance_guard():
    """已有实例在运行时，将其窗口带到前台并返回 False。"""
    global _MUTEX
    if os.name != "nt":
        return True
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        user32 = ctypes.windll.user32
        _MUTEX = kernel32.CreateMutexW(None, False, "Local\\ShiJianRagCookingKgDesktop")
        if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            user32.FindWindowW.restype = ctypes.c_void_p
            user32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
            hwnd = user32.FindWindowW(None, WINDOW_TITLE)
            if hwnd:
                user32.ShowWindow(ctypes.c_void_p(hwnd), 9)  # SW_RESTORE
                user32.SetForegroundWindow(ctypes.c_void_p(hwnd))
            return False
    except Exception:
        return True
    return True


# --------------------------------------------------------------------------- #
# 内嵌服务
# --------------------------------------------------------------------------- #
def free_port(host="127.0.0.1"):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return s.getsockname()[1]


def start_embedded_server(port=0):
    """启动内嵌 HTTP 服务（后台线程），返回 (server, port)。"""
    from api import server as api_server  # 导入时完成 Backend 初始化
    srv = api_server.make_server("127.0.0.1", int(port or 0))
    thread = threading.Thread(target=srv.serve_forever, name="shijian-http", daemon=True)
    thread.start()
    return srv, srv.server_address[1]


# --------------------------------------------------------------------------- #
# 桌面桥接（页面通过 window.pywebview.api 调用）
# --------------------------------------------------------------------------- #
class DesktopBridge:
    def __init__(self, port, data_dir, base_url):
        self.port = port
        self.data_dir = data_dir
        self.base_url = base_url

    def get_app_info(self):
        return {
            "app": APP_ID, "name": APP_FULL_NAME, "tagline": APP_TAGLINE, "version": __version__,
            "desktop": True, "port": self.port, "base_url": self.base_url,
            "root_dir": ROOT, "data_dir": self.data_dir,
            "python": sys.version.split()[0], "platform": sys.platform,
        }

    def open_data_dir(self):
        try:
            if not os.path.isdir(self.data_dir):
                return {"ok": False, "message": "数据目录不存在"}
            if os.name == "nt":
                os.startfile(self.data_dir)  # noqa: S606 - 本地固定目录
            elif sys.platform == "darwin":
                subprocess.Popen(["open", self.data_dir])
            else:
                subprocess.Popen(["xdg-open", self.data_dir])
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "message": str(exc)}

    def open_external(self, url):
        url = str(url or "").strip()
        try:
            from urllib.parse import urlparse
            u = urlparse(url)
            host = (u.hostname or "").lower()
            allowed = (
                (u.scheme in ("http", "https") and host == "github.com"
                 and (u.path == "/hhxpoint/rag-cooking-kg" or u.path.startswith("/hhxpoint/rag-cooking-kg/")))
                or (u.scheme == "https" and host == "hhxpoint.github.io")
            )
        except Exception:
            allowed = False
        if not allowed:
            return {"ok": False, "message": "仅允许打开本仓库相关链接"}
        try:
            webbrowser.open(url)
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "message": str(exc)}


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #
def run_browser_mode(url, srv):
    print("服务已启动：%s" % url)
    print("在默认浏览器中打开；按 Ctrl+C 停止服务。")
    webbrowser.open(url)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            srv.shutdown()
            srv.server_close()
        except Exception:
            pass


def run_desktop(args):
    try:
        import webview
    except Exception:
        print("[提示] 未安装 pywebview，改用系统浏览器打开。")
        print("       安装桌面依赖： pip install pywebview")
        return None

    srv, port = start_embedded_server(args.port)
    url = "http://127.0.0.1:%d/" % port
    state = load_window_state()
    icon = os.path.join(ROOT, "assets", "icon.ico")
    if not os.path.isfile(icon):
        icon = os.path.join(ROOT, "assets", "icon.png")
    bridge = DesktopBridge(port, DATA_DIR, url)

    kwargs = dict(
        title=WINDOW_TITLE, url=url, js_api=bridge,
        width=state["width"], height=state["height"],
        min_size=(MIN_W, MIN_H), resizable=True, text_select=True,
        background_color="#F5F0E6", confirm_close=False, zoomable=True, focus=True,
    )
    if state.get("x") is not None and state.get("y") is not None:
        kwargs["x"], kwargs["y"] = state["x"], state["y"]
    if state.get("maximized"):
        kwargs["maximized"] = True

    win = webview.create_window(**kwargs)

    def on_closing():
        save_window_state(win)

    try:
        win.events.closing += on_closing
    except Exception:
        pass

    storage = os.path.join(config_dir(), "webview")
    os.makedirs(storage, exist_ok=True)
    start_kwargs = dict(debug=args.devtools, private_mode=False, storage_path=storage)
    if os.path.isfile(icon):
        start_kwargs["icon"] = icon
    try:
        try:
            webview.start(**start_kwargs)
        except TypeError:
            webview.start(debug=args.devtools)
    finally:
        try:
            srv.shutdown()
            srv.server_close()
        except Exception:
            pass
    return 0


def _setup_frozen_logging():
    """打包为无控制台 exe 时，把标准输出重定向到 %APPDATA%/ShiJian/app.log。"""
    if not getattr(sys, "frozen", False) or sys.stdout is not None:
        return
    try:
        log_path = os.path.join(config_dir(), "app.log")
        stream = open(log_path, "a", encoding="utf-8", buffering=1)
        sys.stdout = stream
        sys.stderr = stream
    except Exception:
        pass


def _fatal(message):
    """致命错误提示：窗口模式 exe 下用系统消息框，其余情况打印到控制台。"""
    try:
        print(message, flush=True)
    except Exception:
        pass
    if getattr(sys, "frozen", False) and os.name == "nt":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, message, WINDOW_TITLE, 0x10)
        except Exception:
            pass


def main(argv=None):
    _setup_frozen_logging()
    ap = argparse.ArgumentParser(description="%s —— 原生桌面客户端" % APP_FULL_NAME)
    ap.add_argument("--web", action="store_true", help="不打开桌面窗口，改用系统浏览器")
    ap.add_argument("--port", type=int, default=0, help="指定本地服务端口（默认自动选择空闲端口）")
    ap.add_argument("--devtools", action="store_true", help="开启 WebView 调试工具")
    ap.add_argument("--new-instance", action="store_true", help="允许同时启动多个窗口")
    args = ap.parse_args(argv)

    if sys.version_info < (3, 8):
        print("[错误] 需要 Python 3.8 及以上版本，当前为 %s" % sys.version.split()[0])
        return 1

    if not args.new_instance and not single_instance_guard():
        print("检测到食鉴已在运行，已将已有窗口带到前台。")
        return 0

    if args.web:
        srv, port = start_embedded_server(args.port)
        run_browser_mode("http://127.0.0.1:%d/" % port, srv)
        return 0

    try:
        import webview  # noqa: F401
    except Exception:
        srv, port = start_embedded_server(args.port)
        run_browser_mode("http://127.0.0.1:%d/" % port, srv)
        return 0

    try:
        return run_desktop(args) or 0
    except Exception as exc:  # noqa: BLE001
        print("[错误] 桌面窗口启动失败：%s" % exc)
        if os.environ.get("SHIJIAN_DEBUG"):
            traceback.print_exc()
        print("[提示] 可使用 python desktop.py --web 以浏览器模式运行。")
        return 1


if __name__ == "__main__":
    sys.exit(main())
