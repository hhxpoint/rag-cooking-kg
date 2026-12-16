"""桌面客户端桥接与工具函数测试（不打开真实窗口）。"""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
for p in (SRC, os.path.join(SRC, "desktop")):
    if p not in sys.path:
        sys.path.insert(0, p)

import client  # noqa: E402


class DesktopBridgeTest(unittest.TestCase):
    def setUp(self):
        self.bridge = client.DesktopBridge(8123, os.path.join(ROOT, "data"), "http://127.0.0.1:8123/")

    def test_app_info(self):
        info = self.bridge.get_app_info()
        self.assertTrue(info["desktop"])
        self.assertEqual(info["app"], "shijian-rag-cooking-kg")
        self.assertEqual(info["port"], 8123)
        self.assertTrue(os.path.isdir(info["data_dir"]))

    def test_open_external_allowlist(self):
        with mock.patch.object(client.webbrowser, "open") as m:
            r = self.bridge.open_external("https://github.com/hhxpoint/rag-cooking-kg")
            self.assertTrue(r["ok"])
            self.assertTrue(m.called)
        with mock.patch.object(client.webbrowser, "open") as m:
            for url in ("http://example.com", "file:///C:/Windows", "javascript:alert(1)",
                        "https://github.com/hhxpoint/rag-cooking-kg-evil", ""):
                r = self.bridge.open_external(url)
                self.assertFalse(r["ok"], url)
            self.assertFalse(m.called)

    def test_open_data_dir_missing(self):
        b = client.DesktopBridge(1, os.path.join(ROOT, "no-such-dir-xyz"), "http://127.0.0.1:1/")
        self.assertFalse(b.open_data_dir()["ok"])

    def test_free_port(self):
        port = client.free_port()
        self.assertIsInstance(port, int)
        self.assertGreater(port, 1024)

    def test_window_state_roundtrip(self):
        class FakeWin(object):
            width = 1400
            height = 900
            x = 120
            y = 80

        with mock.patch.object(client, "config_dir", return_value=os.path.join(ROOT, "tests", "_tmp_cfg")):
            os.makedirs(os.path.join(ROOT, "tests", "_tmp_cfg"), exist_ok=True)
            client.save_window_state(FakeWin())
            state = client.load_window_state()
            self.assertEqual((state["width"], state["height"]), (1400, 900))
            self.assertEqual((state["x"], state["y"]), (120, 80))
            # 清理
            for name in os.listdir(os.path.join(ROOT, "tests", "_tmp_cfg")):
                os.remove(os.path.join(ROOT, "tests", "_tmp_cfg", name))
            os.rmdir(os.path.join(ROOT, "tests", "_tmp_cfg"))

    def test_window_state_clamps_absurd_size(self):
        tmp = os.path.join(ROOT, "tests", "_tmp_cfg2")
        os.makedirs(tmp, exist_ok=True)
        with open(os.path.join(tmp, "window.json"), "w", encoding="utf-8") as f:
            f.write('{"width": 10, "height": 999999, "x": -999999, "y": "bad"}')
        with mock.patch.object(client, "config_dir", return_value=tmp):
            state = client.load_window_state()
        self.assertEqual(state["width"], client.MIN_W)
        self.assertEqual(state["height"], 2400)
        self.assertIsNone(state["x"])
        self.assertIsNone(state["y"])
        os.remove(os.path.join(tmp, "window.json"))
        os.rmdir(tmp)


if __name__ == "__main__":
    unittest.main(verbosity=2)
