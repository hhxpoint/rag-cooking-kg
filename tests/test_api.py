"""API 与数据层回归测试：直接启动内嵌服务（随机端口），不依赖网络。"""
import contextlib
import io
import json
import os
import shutil
import sys
import threading
import unittest
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
API_DIR = os.path.join(SRC, "api")
for p in (SRC, API_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

import server as api_server  # noqa: E402

DATA_FILES = ["raw_recipes.json", "graph.json", "graph.pkl", "bm25.pkl"]


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = api_server.make_server("127.0.0.1", 0)
        cls.port = cls.srv.server_address[1]
        cls.base = "http://127.0.0.1:%d" % cls.port
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    # ---------- helpers ----------
    def call(self, method, path, body=None, raw=None):
        data = None
        headers = {"Accept": "application/json"}
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        if raw is not None:
            data = raw
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                with urllib.request.urlopen(req, timeout=30) as resp:
                    payload = resp.read()
                    ctype = resp.headers.get("Content-Type", "")
                    if "json" in ctype:
                        return resp.status, json.loads(payload.decode("utf-8"))
                    return resp.status, payload
        except urllib.error.HTTPError as exc:
            payload = exc.read()
            try:
                return exc.code, json.loads(payload.decode("utf-8"))
            except Exception:
                return exc.code, payload

    # ---------- 基础 ----------
    def test_health_and_meta(self):
        code, j = self.call("GET", "/api/health")
        self.assertEqual(code, 200)
        self.assertTrue(j["ok"])
        self.assertEqual(j["app"], "shijian-rag-cooking-kg")
        code, m = self.call("GET", "/api/meta")
        self.assertEqual(code, 200)
        self.assertGreaterEqual(m["recipes"], 500)
        self.assertGreaterEqual(len(m["ingredients"]), 50)
        self.assertIn("奶", m["allergens"])
        self.assertTrue(m["examples"]["qa"])
        self.assertEqual(m["graph"]["nodes"], 742)

    def test_index_and_static(self):
        code, body = self.call("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn("食鉴".encode("utf-8"), body)
        code, body = self.call("GET", "/static/app.js")
        self.assertEqual(code, 200)
        self.assertGreater(len(body), 10000)
        code, body = self.call("GET", "/static/app.css")
        self.assertEqual(code, 200)
        code, _ = self.call("GET", "/static/../api/server.py")
        self.assertEqual(code, 404)
        code, _ = self.call("GET", "/api/unknown")
        self.assertEqual(code, 404)

    def test_stats_and_experiments(self):
        code, s = self.call("GET", "/api/stats")
        self.assertEqual(code, 200)
        self.assertEqual(s["nodes"], 742)
        self.assertEqual(s["edges"], 13002)
        self.assertEqual(s["type_counter"]["菜谱"], 600)
        code, ex = self.call("GET", "/api/experiments")
        self.assertEqual(code, 200)
        self.assertAlmostEqual(ex["summary"]["graph"]["accuracy"], 0.885)
        self.assertEqual(len(ex["ablation"]["configs"]), 8)

    def test_suggest_and_search(self):
        code, items = self.call("GET", "/api/suggest?q=%E7%89%9B&limit=8")
        self.assertEqual(code, 200)
        self.assertTrue(items)
        self.assertLessEqual(len(items), 8)
        ids = [i["id"] for i in items]
        self.assertIn("牛肉", ids)
        code, items = self.call("GET", "/api/suggest?q=")
        self.assertEqual(code, 200)
        self.assertTrue(items)
        code, res = self.call("GET", "/api/search?q=%E7%95%AA%E8%8C%84&limit=5")
        self.assertEqual(code, 200)
        self.assertTrue(res)
        self.assertLessEqual(len(res), 5)

    def test_graph_endpoints(self):
        code, d = self.call("GET", "/api/node?name=%E7%95%AA%E8%8C%84%E7%82%92%E8%9B%8B")
        self.assertEqual(code, 200)
        self.assertEqual(d["attrs"]["type"], "菜谱")
        code, d = self.call("GET", "/api/node?name=nosuch-entity")
        self.assertEqual(code, 404)
        code, sg = self.call("GET", "/api/subgraph?name=%E7%89%9B%E8%82%89&radius=1")
        self.assertEqual(code, 200)
        self.assertGreater(sg["stats"]["nodes"], 5)
        code, sg = self.call("GET", "/api/subgraph?name=nosuch-entity")
        self.assertEqual(code, 200)
        self.assertEqual(sg["nodes"], [])
        # 截断后不允许出现悬空边
        code, sg = self.call("GET", "/api/graph/sample?n=200")
        self.assertEqual(code, 200)
        ids = {n["id"] for n in sg["nodes"]}
        dangling = [e for e in sg["edges"] if e["source"] not in ids or e["target"] not in ids]
        self.assertEqual(dangling, [])
        self.assertTrue(sg["stats"].get("truncated"))

    # ---------- 推理接口 ----------
    def test_qa_intents(self):
        code, r = self.call("POST", "/api/qa", {"question": "补气血的汤有哪些？", "profile": {}})
        self.assertEqual(code, 200)
        self.assertEqual(r["intent"], "general")
        self.assertIn("菜谱", r["answer"])
        self.assertIn("citations", r)
        code, r = self.call("POST", "/api/qa", {"question": "牛奶过敏能用什么替代？",
                                                 "profile": {"allergies": ["奶"]}})
        self.assertEqual(code, 200)
        self.assertEqual(r["intent"], "substitute")
        self.assertIn("可替代", r["answer"])
        code, r = self.call("POST", "/api/qa", {"question": "孕妇能吃螃蟹吗？", "profile": {}})
        self.assertEqual(code, 200)
        self.assertEqual(r["intent"], "taboo")
        self.assertIn("风险等级", r["answer"])
        code, r = self.call("POST", "/api/qa", {"question": "  "})
        self.assertEqual(code, 400)
        code, r = self.call("POST", "/api/qa", raw=b"{bad json")
        self.assertEqual(code, 400)

    def test_substitute_endpoint(self):
        code, r = self.call("POST", "/api/substitute", {"ingredient": "五花肉"})
        self.assertEqual(code, 200)
        self.assertEqual(r["ingredient"], "五花肉")
        self.assertTrue(r["recognized"])
        self.assertEqual(r["alternatives"][0]["name"], "瘦肉")
        self.assertEqual(r["source"]["group"], "红肉")
        code, r = self.call("POST", "/api/substitute", {"ingredient": "不存在的食材"})
        self.assertEqual(code, 200)
        self.assertFalse(r["recognized"])
        self.assertEqual(r["alternatives"], [])
        code, r = self.call("POST", "/api/substitute", {"ingredient": ""})
        self.assertEqual(code, 400)

    def test_taboo_endpoint(self):
        code, r = self.call("POST", "/api/taboo", {"ingredients": ["鸡蛋", "豆浆"], "profile": {}})
        self.assertEqual(code, 200)
        self.assertEqual(r["risk_level"], "高")
        self.assertTrue(any(w["type"] == "相克" for w in r["warnings"]))
        code, r = self.call("POST", "/api/taboo", {"ingredients": ["螃蟹", "年糕", "姜"],
                                                    "profile": {"people": ["孕妇"]}})
        self.assertEqual(code, 200)
        self.assertEqual(r["risk_level"], "中")

    # ---------- 菜谱 CRUD（会写数据文件，结束后恢复） ----------
    def test_recipe_crud_restores_data(self):
        backups = {}
        for name in DATA_FILES:
            path = os.path.join(ROOT, "data", name)
            tmp = path + ".bak_test"
            shutil.copy2(path, tmp)
            backups[path] = tmp
        try:
            code, lst = self.call("GET", "/api/recipes?limit=99999&total=1")
            self.assertEqual(code, 200)
            total_before = lst["total"]
            self.assertEqual(total_before, 600)
            code, page = self.call("GET", "/api/recipes?limit=5&offset=5&total=1")
            self.assertEqual(code, 200)
            self.assertEqual(len(page["items"]), 5)
            self.assertEqual(page["items"][0]["id"], "R0006")

            # 非法载荷
            code, err = self.call("POST", "/api/recipes", {"name": "   "})
            self.assertEqual(code, 400)
            self.assertIn("error", err)

            # 新增（故意携带脏字段，验证规整）
            payload = {"name": "测试菜谱·番茄炒蛋", "cuisine": "家常菜", "difficulty": "奇怪难度",
                       "cooking_time": "abc", "servings": 2,
                       "ingredients": ["番茄", "鸡蛋", "食盐", {"name": "番茄", "amount": "2个"}],
                       "steps": "番茄切块\n鸡蛋打散\n下锅翻炒", "flavors": "酸甜,咸鲜"}
            code, made = self.call("POST", "/api/recipes", payload)
            self.assertEqual(code, 200, made)
            self.assertEqual(made["id"], "R0601")
            self.assertEqual(made["difficulty"], "简单")
            self.assertEqual(made["cooking_time"], 15)
            self.assertEqual([i["name"] for i in made["ingredients"]], ["番茄", "鸡蛋", "食盐"])
            self.assertEqual(made["ingredients"][2]["category"], "调料")
            self.assertEqual(len(made["steps"]), 3)

            code, st = self.call("GET", "/api/stats")
            self.assertEqual(st["type_counter"]["菜谱"], 601)

            # 更新
            payload["name"] = "测试菜谱·已修改"
            payload["cooking_time"] = 20
            code, upd = self.call("PUT", "/api/recipes/R0601", payload)
            self.assertEqual(code, 200)
            self.assertEqual(upd["name"], "测试菜谱·已修改")
            self.assertEqual(upd["id"], "R0601")
            code, missing = self.call("PUT", "/api/recipes/R9999", payload)
            self.assertEqual(code, 404)

            # 删除后再次新增：ID 不得与既有菜谱冲突
            code, res = self.call("DELETE", "/api/recipes/R0601")
            self.assertEqual(code, 200)
            self.assertTrue(res["ok"])
            code, made2 = self.call("POST", "/api/recipes", {"name": "测试菜谱·二次新增", "ingredients": ["土豆"]})
            self.assertEqual(code, 200)
            code, lst2 = self.call("GET", "/api/recipes?limit=99999&total=1")
            ids = [r["id"] for r in lst2["items"]]
            self.assertEqual(len(ids), len(set(ids)), "存在重复菜谱 ID")
            code, _ = self.call("DELETE", "/api/recipes/" + made2["id"])
            self.assertEqual(code, 200)
            code, lst3 = self.call("GET", "/api/recipes?limit=99999&total=1")
            self.assertEqual(lst3["total"], total_before)
            code, st = self.call("GET", "/api/stats")
            self.assertEqual(st["type_counter"]["菜谱"], 600)
        finally:
            for path, tmp in backups.items():
                if os.path.exists(tmp):
                    os.replace(tmp, path)
            # 仅刷新内存状态，不再写回文件（保证测试不污染仓库数据）
            with api_server._lock:
                with open(os.path.join(ROOT, "data", "raw_recipes.json"), encoding="utf-8") as f:
                    api_server.BACKEND.recipes = json.load(f)
                api_server.BACKEND.by_id = {r["id"]: r for r in api_server.BACKEND.recipes}
                api_server.BACKEND.gs.reload()
                api_server.BACKEND.retriever = api_server.Retriever()


if __name__ == "__main__":
    unittest.main(verbosity=2)
