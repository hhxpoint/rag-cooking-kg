# -*- coding: utf-8 -*-
"""
打包「食鉴」Windows 便携版桌面程序（PyInstaller，onedir 模式）。

用法：
    pip install pyinstaller pywebview
    python scripts/build_desktop.py            # 构建到 dist/ShiJian/
    python scripts/build_desktop.py --zip      # 构建并额外生成 zip 便携包

产物：
    dist/ShiJian/ShiJian.exe                  双击直接启动（无需本机 Python）
    dist/ShiJian/_internal/...                运行库、前端静态资源、数据集、评测产物

说明：
  - 便携目录内的 data/ 可写：在「菜谱管理」中增删改菜谱后会自动重建图谱与 BM25 索引；
  - 窗口尺寸、主题偏好（WebView 本地存储）与日志写入 %APPDATA%/ShiJian/；
  - 需要系统已安装 Microsoft Edge WebView2 Runtime（Win10 1903+ / Win11 通常已内置）。
"""
import argparse
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def add_data(src, dest=None):
    dest = dest or src
    return ["--add-data", "%s%s%s" % (src, os.pathsep, dest)]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build portable Windows desktop app with PyInstaller")
    ap.add_argument("--zip", action="store_true", help="also create a zip archive")
    ap.add_argument("--keep-build", action="store_true", help="keep build/ working directory")
    args = ap.parse_args(argv)

    try:
        import PyInstaller  # noqa: F401
    except Exception:
        print("[ERROR] PyInstaller not installed. Run: pip install pyinstaller")
        return 1

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--windowed",
        "--name", "ShiJian",
        "--icon", os.path.join(ROOT, "assets", "icon.ico"),
        "--paths", os.path.join(ROOT, "src"),
        "--paths", os.path.join(ROOT, "src", "desktop"),
        "--collect-submodules", "webview",
        "--collect-all", "clr_loader",
        "--collect-all", "pythonnet",
        "--hidden-import", "webview.platforms.winforms",
        "--hidden-import", "webview.platforms.edgechromium",
        "--hidden-import", "bottle",
        "--exclude-module", "matplotlib",
        "--exclude-module", "numpy",
        "--exclude-module", "PIL",
        "--exclude-module", "cv2",
        "--exclude-module", "docx",
        "--exclude-module", "pytest",
        "--exclude-module", "playwright",
        "--exclude-module", "pandas",
        "--exclude-module", "scipy",
        "--exclude-module", "flask",
        "--exclude-module", "fastapi",
        "--exclude-module", "starlette",
        "--exclude-module", "pydantic",
        "--exclude-module", "tkinter",
    ]
    cmd += add_data("src/web")
    cmd += add_data("data")
    cmd += add_data("assets")
    cmd += add_data("experiments")
    cmd += ["desktop.py"]

    print("[build] " + " ".join(cmd))
    rc = subprocess.call(cmd, cwd=ROOT)
    if rc != 0:
        print("[ERROR] PyInstaller build failed (exit %d)" % rc)
        return rc

    dist_dir = os.path.join(ROOT, "dist", "ShiJian")
    exe = os.path.join(dist_dir, "ShiJian.exe")
    if not os.path.isfile(exe):
        print("[ERROR] expected exe not found: %s" % exe)
        return 1
    readme = os.path.join(ROOT, "docs", "桌面客户端说明.txt")
    if os.path.isfile(readme):
        shutil.copy2(readme, os.path.join(dist_dir, "使用说明.txt"))
    print("[build] done: %s" % exe)
    if args.zip:
        zip_base = os.path.join(ROOT, "dist", "ShiJian-Windows-x64")
        if os.path.exists(zip_base + ".zip"):
            os.remove(zip_base + ".zip")
        shutil.make_archive(zip_base, "zip", os.path.join(ROOT, "dist"), "ShiJian")
        print("[build] zip: %s.zip (%.1f MB)" % (zip_base, os.path.getsize(zip_base + ".zip") / 1048576))
    if not args.keep_build:
        shutil.rmtree(os.path.join(ROOT, "build"), ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
