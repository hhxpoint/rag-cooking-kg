# -*- coding: utf-8 -*-
"""
系统健康自检脚本（零第三方依赖）：对所有 Web API 做一轮真实请求验证。

用法：
    python scripts/health_check.py                       # 检查本机 8000 端口
    python scripts/health_check.py --base http://127.0.0.1:8001
    python scripts/health_check.py --with-crud           # 额外验证后台增/改/删（会写数据文件）

退出码：0 = 全部通过；1 = 存在失败项。
"""
import argparse
import json
import sys
import urllib.error
import urllib.request

RESULTS = []


def call(method, url, body=None, timeout=30):
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        ctype = resp.headers.get("Content-Type", "")
        if "json" in ctype:
            return resp.status, json.loads(raw.decode("utf-8"))
        return resp.status, raw


def check(name, func):
    try:
        detail = func()
        RESULTS.append((True, name, detail))
        print("PASS  %-34s %s" % (name, detail))
    except Exception as exc:  # noqa: BLE001
        RESULTS.append((False, name, str(exc)))
        print("FAIL  %-34s %s" % (name, exc))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--with-crud", action="store_true", help="同时验证后台菜谱增/改/删")
    args = ap.parse_args()
    base = args.base.rstrip("/")
    print("健康检查目标：%s" % base)
    print("-" * 72)

    # ---------- 静态页面 ----------
    def page():
        status, raw = call("GET", base + "/")
        text = raw.decode("utf-8", "replace")
        assert status == 200, "HTTP %s" % status
        assert "食鉴" in text and "烹饪知识图谱" in text, "页面标题缺失"
        return "HTTP 200，页面 %d 字节" % len(raw)
    check("首页 /", page)

    def assets():
        status, raw = call("GET", base + "/static/app.css")
        assert status == 200 and len(raw) > 5000, "app.css 异常"
        status, raw = call("GET", base + "/static/app.js")
        assert status == 200 and len(raw) > 10000, "app.js 异常"
        return "app.css / app.js 均可访问"
    check("静态资源 app.css / app.js", assets)

    def d3():
        status, raw = call("GET", base + "/static/d3.v7.min.js")
        assert status == 200 and len(raw) > 100000, "d3.js 异常"
        return "HTTP 200，d3.js %d KB" % (len(raw) // 1024)
    check("静态资源 d3.js", d3)

    # ---------- 图谱接口 ----------
    def stats():
        _, j = call("GET", base + "/api/stats")
        assert j["nodes"] > 0 and j["edges"] > 0
        return "节点 %d / 关系 %d" % (j["nodes"], j["edges"])
    check("GET /api/stats", stats)

    def search():
        _, j = call("GET", base + "/api/search?q=%E7%89%9B%E8%82%89&limit=5")
        assert isinstance(j, list) and j, "搜索无结果"
        return "命中 %d 个实体，首个：%s" % (len(j), j[0]["id"])
    check("GET /api/search", search)

    def node():
        _, j = call("GET", base + "/api/node?name=%E7%95%AA%E8%8C%84%E7%82%92%E8%9B%8B")
        assert j and j["attrs"]["type"] == "菜谱"
        return "%s：出边 %d / 入边 %d" % (j["id"], len(j["out"]), len(j["in"]))
    check("GET /api/node", node)

    def subgraph():
        _, j = call("GET", base + "/api/subgraph?name=%E7%89%9B%E8%82%89&radius=1")
        assert j["stats"]["nodes"] > 1 and j["stats"]["edges"] > 1
        return "节点 %d / 边 %d" % (j["stats"]["nodes"], j["stats"]["edges"])
    check("GET /api/subgraph", subgraph)

    def sample():
        _, j = call("GET", base + "/api/graph/sample?n=14")
        return "节点 %d / 边 %d" % (j["stats"]["nodes"], j["stats"]["edges"])
    check("GET /api/graph/sample", sample)

    def sample_truncated():
        _, j = call("GET", base + "/api/graph/sample?n=400")
        ids = {n["id"] for n in j["nodes"]}
        dangling = [e for e in j["edges"] if e["source"] not in ids or e["target"] not in ids]
        assert not dangling, "存在 %d 条悬空边（前端力导向图会报错）" % len(dangling)
        return "截断后节点 %d / 边 %d，无悬空边" % (len(j["nodes"]), len(j["edges"]))
    check("子图截断完整性", sample_truncated)

    # ---------- 桌面端辅助接口 ----------
    def health():
        _, j = call("GET", base + "/api/health")
        assert j.get("ok") and j.get("app") == "shijian-rag-cooking-kg", "health 内容异常"
        return "app=%s version=%s" % (j["app"], j.get("version"))
    check("GET /api/health", health)

    def meta():
        _, j = call("GET", base + "/api/meta")
        assert j["recipes"] >= 500 and len(j["ingredients"]) >= 50 and j["examples"]["qa"]
        return "菜谱 %d / 食材 %d / 示例问题 %d" % (j["recipes"], len(j["ingredients"]), len(j["examples"]["qa"]))
    check("GET /api/meta", meta)

    def suggest():
        _, j = call("GET", base + "/api/suggest?q=%E7%89%9B&limit=8")
        assert isinstance(j, list) and any(x["id"] == "牛肉" for x in j), "联想未包含牛肉"
        return "联想 %d 项，含 牛肉" % len(j)
    check("GET /api/suggest", suggest)

    def experiments():
        _, j = call("GET", base + "/api/experiments")
        assert abs(j["summary"]["graph"]["accuracy"] - 0.885) < 1e-6, "评测指标异常"
        assert len(j["ablation"]["configs"]) == 8, "消融配置数量异常"
        return "对比准确率 %.1f%% / 消融 %d 组" % (j["summary"]["graph"]["accuracy"] * 100, len(j["ablation"]["configs"]))
    check("GET /api/experiments", experiments)

    def recipes_total():
        _, j = call("GET", base + "/api/recipes?limit=1&total=1")
        assert j["total"] >= 500 and len(j["items"]) == 1
        return "共 %d 道菜谱，分页正常" % j["total"]
    check("GET /api/recipes（分页总数）", recipes_total)

    # ---------- 数据接口 ----------
    def recipes():
        _, j = call("GET", base + "/api/recipes?limit=5")
        assert isinstance(j, list) and j
        return "返回 %d 条，首条：%s" % (len(j), j[0]["name"])
    check("GET /api/recipes", recipes)

    def recipe_detail():
        _, j = call("GET", base + "/api/recipes/R0001")
        assert j and j["id"] == "R0001"
        return "%s（%s）" % (j["name"], j["cuisine"])
    check("GET /api/recipes/R0001", recipe_detail)

    def not_found():
        try:
            call("GET", base + "/api/no-such-endpoint")
        except urllib.error.HTTPError as exc:
            assert exc.code == 404
            return "HTTP 404（符合预期）"
        raise AssertionError("未知接口未返回 404")
    check("未知接口返回 404", not_found)

    # ---------- 推理解释接口 ----------
    def qa_dish():
        _, j = call("POST", base + "/api/qa", {"question": "补气血的汤有哪些？", "profile": {}})
        assert len(j["answer"]) > 20
        return "回答 %d 字" % len(j["answer"])
    check("POST /api/qa（菜谱检索）", qa_dish)

    def qa_allergy():
        _, j = call("POST", base + "/api/qa",
                    {"question": "牛奶过敏能用什么替代？", "profile": {"allergies": ["奶"]}})
        assert len(j["answer"]) > 20
        return "回答 %d 字" % len(j["answer"])
    check("POST /api/qa（过敏替代）", qa_allergy)

    def qa_taboo():
        _, j = call("POST", base + "/api/qa",
                    {"question": "孕妇能吃螃蟹吗？", "profile": {"people": ["孕妇"]}})
        assert len(j["answer"]) > 10
        return "回答 %d 字" % len(j["answer"])
    check("POST /api/qa（饮食禁忌）", qa_taboo)

    def substitute():
        _, j = call("POST", base + "/api/substitute", {"ingredient": "五花肉"})
        alts = j["alternatives"]
        assert alts, "无替代推荐"
        return "推荐 %d 个：%s" % (len(alts), "、".join(a["name"] for a in alts[:3]))
    check("POST /api/substitute", substitute)

    def taboo():
        _, j = call("POST", base + "/api/taboo",
                    {"ingredients": ["螃蟹", "年糕", "姜"], "profile": {"people": ["孕妇"]}})
        assert j["risk_level"] in ("高", "中", "低", "无")
        return "风险等级 %s，警告 %d 条" % (j["risk_level"], len(j["warnings"]))
    check("POST /api/taboo", taboo)

    # ---------- 可选：后台写操作 ----------
    if args.with_crud:
        created = {}

        def crud():
            _, before = call("GET", base + "/api/recipes?limit=99999")
            _, made = call("POST", base + "/api/recipes", {
                "name": "健康自检临时菜谱", "cuisine": "测试", "difficulty": "简单",
                "cooking_time": 1, "servings": 1,
                "ingredients": [{"name": "番茄", "amount": "1个", "category": "食材"}],
                "steps": ["自检"], "flavors": [], "effects": [],
                "suitable_for": ["一般人群"], "taboos": [], "description": "自检临时数据"})
            created["id"] = made["id"]
            _, lst = call("GET", base + "/api/recipes?limit=99999")
            assert len(lst) == len(before) + 1, "新增后数量不正确"
            _, up = call("PUT", base + "/api/recipes/" + created["id"],
                         {"name": "健康自检临时菜谱(已改)", "cuisine": "测试", "difficulty": "简单",
                          "cooking_time": 1, "servings": 1,
                          "ingredients": [{"name": "番茄", "amount": "1个", "category": "食材"}],
                          "steps": ["自检"], "flavors": [], "effects": [],
                          "suitable_for": ["一般人群"], "taboos": [], "description": "自检临时数据"})
            assert up["name"].endswith("(已改)"), "更新未生效"
            call("DELETE", base + "/api/recipes/" + created["id"])
            _, lst2 = call("GET", base + "/api/recipes?limit=99999")
            assert len(lst2) == len(before), "删除后数量未恢复"
            ids = [r["id"] for r in lst2]
            dup = sorted({i for i in ids if ids.count(i) > 1})
            assert not dup, "存在重复 ID：%s" % dup
            return "增/改/删均正常，ID 无重复（新增得到 %s）" % created["id"]
        check("后台菜谱 增/改/删", crud)

    passed = sum(1 for ok, _, _ in RESULTS if ok)
    failed = len(RESULTS) - passed
    print("-" * 72)
    print("结果：PASS %d / FAIL %d" % (passed, failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
