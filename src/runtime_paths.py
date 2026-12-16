# -*- coding: utf-8 -*-
"""统一的运行时路径解析：同时兼容「源码运行」与「PyInstaller 打包运行」。

源码布局：<ROOT>/src/<pkg>/<module>.py，数据在 <ROOT>/data，前端在 <ROOT>/src/web；
打包布局：PyInstaller onedir 的 sys._MEIPASS（_internal 目录）下包含 data/、assets/、
experiments/、src/web/ 等随包资源，各模块通过本模块解析路径，避免硬编码相对层级。
"""
import os
import sys


def is_frozen():
    return bool(getattr(sys, "frozen", False))


def project_root():
    if is_frozen():
        return os.path.abspath(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable))))
    return os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def src_dir():
    if is_frozen():
        return os.path.join(project_root(), "src")
    return os.path.dirname(os.path.abspath(__file__))


def web_dir():
    return os.path.join(src_dir(), "web")


def data_dir():
    return os.path.join(project_root(), "data")


def assets_dir():
    return os.path.join(project_root(), "assets")


def experiments_dir():
    return os.path.join(project_root(), "experiments")
