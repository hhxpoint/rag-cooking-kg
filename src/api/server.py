# -*- coding: utf-8 -*-
"""
后端服务（零第三方 Web 框架：Python 标准库 http.server 实现轻量 REST API）。

提供：
  - 健康检查 / 元信息 / 实体联想 / 实验指标（桌面端概览页使用）
  - 图谱统计 / 搜索 / 节点详情 / 子图 / 示例图
  - 图谱增强 RAG 问答（附引用线索）、食材替代推理、饮食禁忌校验
  - 后台菜谱 CRUD（写操作自动重建图谱与 BM25 索引）
  - 重建索引、静态资源托管（全新桌面端单页应用）

运行方式：
  python src/api/server.py                 # 独立 Web 服务，默认 127.0.0.1:8000
  python src/api/server.py --port 8010
  python desktop.py                        # 桌面客户端（内部同样复用本模块）
环境变量：RAG_HOST / RAG_PORT / RAG_VERBOSE
"""
import argparse
import copy
import json
import mimetypes
import os
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
_SRC_DEV = os.path.abspath(os.path.join(HERE, ".."))
if _SRC_DEV not in sys.path:
    sys.path.insert(0, _SRC_DEV)

from runtime_paths import (  # noqa: E402
    assets_dir, data_dir, experiments_dir, project_root, src_dir, web_dir,
)
from version import APP_ID, APP_FULL_NAME, APP_TAGLINE, __version__  # noqa: E402

SRC_DIR = src_dir()
ROOT = project_root()
WEB_DIR = web_dir()
DATA_DIR = data_dir()
ASSETS_DIR = assets_dir()
EXPERIMENTS_DIR = experiments_dir()
RECIPES_PATH = os.path.join(DATA_DIR, "raw_recipes.json")
from kg.graph_store import GraphStore  # noqa: E402
from kg.build_graph import build as build_graph  # noqa: E402
from rag.retriever import Retriever  # noqa: E402
from rag.generator import generate, generate_with_llm  # noqa: E402
from rag.vector_store import build_index  # noqa: E402
from reasoning.substitute import MASTER, recommend  # noqa: E402
from reasoning.taboo import check_ingredients  # noqa: E402
from extraction.rule_extractor import ALIAS_MAP, disambiguate  # noqa: E402

_lock = threading.RLock()
_STARTED_AT = time.time()

# 页面示例数据（与真实接口契约一致，供桌面端“快速开始”与联想使用）
EXAMPLES = {
    "qa": [
        "补气血的汤有哪些？",
        "牛奶过敏能用什么替代？",
        "孕妇能吃螃蟹吗？",
        "番茄和鸡蛋能一起吃吗？",
        "适合老人的补钙菜",
        "红烧肉怎么做？",
    ],
    "substitute": ["五花肉", "牛奶", "鸡蛋", "猪肉"],
    "taboo": [
        {"label": "螃蟹 + 年糕 + 姜 · 孕妇", "ingredients": ["螃蟹", "年糕", "姜"], "people": ["孕妇"]},
        {"label": "鸡蛋 + 豆浆 · 相克", "ingredients": ["鸡蛋", "豆浆"], "people": []},
        {"label": "花生 + 虾 · 海鲜过敏", "ingredients": ["花生", "虾"], "allergies": ["海鲜"]},
    ],
    "search": ["番茄炒蛋", "牛肉", "红烧肉", "桂圆", "鸡蛋"],
}

# 用户画像可选项（与 reasoning/taboo.py 中的人群/体质关键词一致）
PEOPLE_SUGGESTIONS = ["孕妇", "老人", "儿童", "婴幼儿", "高血压", "糖尿病", "痛风",
                      "高血脂", "经期女性", "哺乳期", "贫血", "体虚"]
CONSTITUTION_SUGGESTIONS = ["寒性体质", "虚寒体质", "热性体质", "脾胃虚寒", "湿热", "上火", "结石体质"]


def _as_str_list(value, limit=32):
    """把任意输入规整为去重、去空、限长的字符串列表。"""
    if value is None:
        return []
    if isinstance(value, str):
        items = [value]
    elif isinstance(value, (list, tuple, set)):
        items = list(value)
    else:
        return []
    out, seen = [], set()
    for item in items:
        s = str(item).strip() if item is not None else ""
        if s and s not in seen:
            seen.add(s)
            out.append(s[:64])
        if len(out) >= limit:
            break
    return out


def _as_int(value, default, lo=None, hi=None):
    try:
        if isinstance(value, bool):
            raise ValueError
        n = int(value)
    except (TypeError, ValueError):
        return default
    if lo is not None and n < lo:
        n = lo
    if hi is not None and n > hi:
        n = hi
    return n


def _clamp_text(value, max_len, default=""):
    if value is None:
        return default
    s = str(value).strip()
    return s[:max_len] if s else default


class Backend:
    """领域能力门面：所有接口逻辑集中于此，HTTP 层只做路由与序列化。"""

    def __init__(self):
        self.gs = GraphStore()
        self.retriever = Retriever()
        with open(RECIPES_PATH, encoding="utf-8") as f:
            self.recipes = json.load(f)
        self.by_id = {r["id"]: r for r in self.recipes}
        self.rebuild_count = 0

    # ---------- 数据持久化与重建 ----------
    def save_recipes(self):
        tmp = RECIPES_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.recipes, f, ensure_ascii=False, indent=2)
        os.replace(tmp, RECIPES_PATH)
        self.by_id = {r["id"]: r for r in self.recipes}

    def rebuild(self):
        """由当前菜谱数据重建图谱与 BM25 索引，并热替换内存中的查询对象。"""
        build_graph()
        build_index()
        self.gs.reload()
        self.retriever = Retriever()
        self.rebuild_count += 1
        return self.gs.stats()

    # ---------- 基础信息 ----------
    def health(self):
        return {"ok": True, "app": APP_ID, "name": APP_FULL_NAME, "version": __version__,
                "pid": os.getpid(), "uptime_s": round(time.time() - _STARTED_AT, 1)}

    def stats(self):
        return self.gs.stats()

    def meta(self):
        stats = self.gs.stats()
        allergens = sorted({a.get("allergen") for a in MASTER.values()
                            if a.get("allergen") and a.get("allergen") != "无"})
        return {
            "app": APP_ID, "name": APP_FULL_NAME, "tagline": APP_TAGLINE, "version": __version__,
            "recipes": len(self.recipes),
            "ingredients": [{"name": n, "cat": a.get("cat", ""), "group": a.get("group", ""),
                             "nature": a.get("nature", ""), "allergen": a.get("allergen", "")}
                            for n, a in MASTER.items()],
            "aliases": len(ALIAS_MAP),
            "allergens": allergens,
            "people": PEOPLE_SUGGESTIONS,
            "constitution": CONSTITUTION_SUGGESTIONS,
            "examples": EXAMPLES,
            "graph": {"nodes": stats["nodes"], "edges": stats["edges"]},
        }

    def experiments(self):
        """读取仓库内真实评测产物（不存在时返回空结构，前端据此隐藏卡片）。"""
        out = {"summary": None, "ablation": None}
        for key, fname in (("summary", "summary.json"), ("ablation", "ablation.json")):
            path = os.path.join(EXPERIMENTS_DIR, fname)
            try:
                with open(path, encoding="utf-8") as f:
                    out[key] = json.load(f)
            except Exception:
                out[key] = None
        return out

    # ---------- 图谱查询 ----------
    def search(self, q, limit=20):
        return self.gs.search_node(q, _as_int(limit, 20, 1, 100))

    def suggest(self, q, limit=8):
        """实体联想：前缀命中优先，其次包含命中；菜谱与食材优先展示。"""
        kw = (q or "").strip()
        limit = _as_int(limit, 8, 1, 20)
        if not kw:
            seeds = [n for n in MASTER if MASTER[n].get("cat") == "食材"][:limit]
            return [{"id": n, "type": "食材"} for n in seeds]
        prio = {"食材": 0, "调料": 1, "菜谱": 2}
        hits = []
        for n, d in self.gs.G.nodes(data=True):
            if kw in n:
                hits.append((0 if n == kw else 1, 0 if n.startswith(kw) else 1,
                             prio.get(d.get("type"), 5), len(n), n, d.get("type")))
        hits.sort()
        return [{"id": n, "type": t} for _, _, _, _, n, t in hits[:limit]]

    def node(self, name):
        return self.gs.node_detail((name or "").strip())

    def subgraph(self, name, radius=1):
        name = (name or "").strip()
        if not name:
            return {"nodes": [], "edges": [], "stats": {"nodes": 0, "edges": 0}}
        return self.gs.subgraph([name], radius=_as_int(radius, 1, 1, 3))

    def sample_graph(self, n_recipes=12):
        """取若干种子菜谱及其邻居构成可可视化的小图，并保证截断后无悬空边。"""
        n = _as_int(n_recipes, 12, 1, 200)
        names = [r["name"] for r in self.recipes[:n]]
        sg = self.gs.subgraph(names, radius=1)
        if sg["stats"]["nodes"] > 200 or sg["stats"]["edges"] > 480:
            nodes = sg["nodes"][:200]
            keep = {node["id"] for node in nodes}
            edges = [e for e in sg["edges"] if e["source"] in keep and e["target"] in keep][:480]
            sg = {"nodes": nodes, "edges": edges,
                  "stats": {"nodes": len(nodes), "edges": len(edges), "truncated": True}}
        return sg

    # ---------- 推理与问答 ----------
    def qa(self, question, profile=None, use_llm=False):
        question = _clamp_text(question, 500)
        if not question:
            raise ValueError("问题不能为空")
        prof = copy.deepcopy(profile) if isinstance(profile, dict) else {}
        t0 = time.perf_counter()
        ctx = self.retriever.retrieve(question, use_graph=True)
        if use_llm:
            out = generate_with_llm(ctx, question, prof)
        else:
            out = generate(ctx, question, prof)
        out = dict(out or {})
        out["answer"] = str(out.get("answer", ""))
        out["intent"] = out.get("intent", "general")
        out["evidence"] = list(out.get("evidence", []) or [])
        out.setdefault("grounded", True)
        out["citations"] = [{
            "name": v.get("name", ""), "score": v.get("score", 0),
            "flavors": v.get("flavors", []), "effects": v.get("effects", []),
            "ingredients": (v.get("ingredients") or [])[:8],
        } for v in ctx.get("vector_results", [])]
        out["graph_facts"] = [f for f in ctx.get("graph_facts", []) if isinstance(f, str)][:12]
        out["entities"] = (ctx.get("graph_results") or {}).get("entities", [])
        out["elapsed_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        return out

    def substitute(self, ingredient, allergies=None, dish=None):
        raw = _clamp_text(ingredient, 40)
        if not raw:
            raise ValueError("请填写待替代食材")
        allergies = _as_str_list(allergies)
        dish = _as_str_list(dish)
        src = disambiguate(raw)
        t0 = time.perf_counter()
        alts = recommend(src, user_allergies=allergies, dish_ingredients=dish, top_k=5)
        attr = MASTER.get(src)
        profile = None
        if attr:
            profile = {k: attr.get(k) for k in
                       ("cat", "group", "nature", "flavors", "effects", "nutrition",
                        "allergen", "substitutes", "contraindication")}
        return {"ingredient": src, "query": raw, "recognized": src in MASTER,
                "source": profile, "alternatives": alts, "allergies": allergies,
                "dish": dish, "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1)}

    def taboo(self, ingredients, profile=None):
        profile = profile if isinstance(profile, dict) else {}
        t0 = time.perf_counter()
        res = check_ingredients(_as_str_list(ingredients), {
            "allergies": _as_str_list(profile.get("allergies")),
            "constitution": _as_str_list(profile.get("constitution")),
            "people": _as_str_list(profile.get("people")),
            "avoid": _as_str_list(profile.get("avoid")),
        })
        res = dict(res)
        res["input_ingredients"] = _as_str_list(ingredients)
        res["elapsed_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        return res

    # ---------- 菜谱数据 ----------
    def list_recipes(self, q="", limit=50, offset=0):
        q = (q or "").strip()
        limit = _as_int(limit, 50, 1, 5000)
        offset = _as_int(offset, 0, 0, 10 ** 7)
        if q:
            res = [r for r in self.recipes if q in r["name"] or q in r.get("cuisine", "")]
        else:
            res = self.recipes
        return res[offset:offset + limit]

    def count_recipes(self, q=""):
        q = (q or "").strip()
        if not q:
            return len(self.recipes)
        return sum(1 for r in self.recipes if q in r["name"] or q in r.get("cuisine", ""))

    def get_recipe(self, rid):
        return self.by_id.get((rid or "").strip())

    def _normalize_recipe(self, data, existing=None):
        """把任意来源的菜谱载荷规整为规范的菜谱字典，避免脏数据破坏重建。"""
        data = data if isinstance(data, dict) else {}
        base = existing or {}
        name = _clamp_text(data.get("name", base.get("name")), 60)
        if not name:
            raise ValueError("菜名不能为空")
        cuisine = _clamp_text(data.get("cuisine", base.get("cuisine")), 20, "家常菜")
        difficulty = data.get("difficulty", base.get("difficulty", "简单"))
        if difficulty not in ("简单", "中等", "稍难"):
            difficulty = "简单"
        cooking_time = _as_int(data.get("cooking_time", base.get("cooking_time", 15)), 15, 1, 1440)
        servings = _as_int(data.get("servings", base.get("servings", 2)), 2, 1, 100)

        raw_ings = data.get("ingredients", base.get("ingredients", []))
        if isinstance(raw_ings, str):
            raw_ings = [x for x in raw_ings.replace("，", ",").split(",")]
        ingredients, seen = [], set()
        for item in (raw_ings or []):
            if isinstance(item, dict):
                iname = _clamp_text(item.get("name"), 30)
                amount = _clamp_text(item.get("amount"), 20, "适量")
                category = item.get("category")
            else:
                iname = _clamp_text(item, 30)
                amount = "适量"
                category = None
            if not iname:
                continue
            std = disambiguate(iname)
            if std in seen:
                continue
            seen.add(std)
            if category not in ("食材", "调料"):
                category = MASTER.get(std, {}).get("cat") or "食材"
            ingredients.append({"name": iname, "amount": amount, "category": category})

        steps = data.get("steps", base.get("steps", []))
        if isinstance(steps, str):
            steps = steps.splitlines()
        steps = [str(s).strip()[:200] for s in (steps or []) if str(s).strip()][:30] or ["（用户自定义菜谱）"]

        def str_list(key, default=None, max_items=20):
            raw = data.get(key, base.get(key, default if default is not None else []))
            if isinstance(raw, str):
                raw = raw.replace("，", ",").split(",")
            return [s for s in _as_str_list(raw, max_items)]

        taboos = data.get("taboos", base.get("taboos", []))
        if isinstance(taboos, str):
            taboos = [t.strip() for t in taboos.replace("，", ",").split(",") if t.strip()]
        if not isinstance(taboos, list):
            taboos = []
        taboos = [t if isinstance(t, dict) else {"type": "忌口人群", "detail": str(t)[:80]}
                  for t in taboos][:20]

        return {
            "name": name,
            "cuisine": cuisine,
            "difficulty": difficulty,
            "cooking_time": cooking_time,
            "servings": servings,
            "ingredients": ingredients,
            "steps": steps,
            "flavors": str_list("flavors"),
            "effects": str_list("effects"),
            "suitable_for": str_list("suitable_for") or ["一般人群"],
            "taboos": taboos,
            "description": _clamp_text(data.get("description", base.get("description", "")), 300),
        }

    def create_recipe(self, data):
        nums = []
        for r in self.recipes:
            rid = r.get("id", "")
            if isinstance(rid, str) and rid[:1] == "R" and rid[1:].isdigit():
                nums.append(int(rid[1:]))
        rid = "R%04d" % ((max(nums) + 1) if nums else 1)
        recipe = {"id": rid}
        recipe.update(self._normalize_recipe(data))
        self.recipes.append(recipe)
        self.save_recipes()
        return recipe

    def update_recipe(self, rid, data):
        rid = (rid or "").strip()
        if rid not in self.by_id:
            return None
        existing = self.by_id[rid]
        recipe = {"id": rid}
        recipe.update(self._normalize_recipe(data, existing))
        idx = self.recipes.index(existing)
        self.recipes[idx] = recipe
        self.save_recipes()
        return recipe

    def delete_recipe(self, rid):
        rid = (rid or "").strip()
        if rid not in self.by_id:
            return False
        self.recipes.remove(self.by_id[rid])
        self.save_recipes()
        return True


BACKEND = Backend()


CORS_HEADERS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
}

_EXTRA_TYPES = {
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
}


class Handler(BaseHTTPRequestHandler):
    server_version = "ShiJian/" + __version__
    protocol_version = "HTTP/1.1"

    # ---------- 响应工具 ----------
    def _send(self, code, obj=None, ctype="application/json; charset=utf-8", extra=None):
        body = b"" if obj is None else json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in CORS_HEADERS.items():
            self.send_header(k, v)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if body and self.command != "HEAD":
            self.wfile.write(body)

    def _error(self, code, message):
        self._send(code, {"error": message})

    def _send_file(self, path, cache="no-cache"):
        path = os.path.abspath(path)
        if not os.path.isfile(path):
            self._error(404, "not found")
            return
        ext = os.path.splitext(path)[1].lower()
        ctype = _EXTRA_TYPES.get(ext) or mimetypes.guess_type(path)[0] or "application/octet-stream"
        with open(path, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        for k, v in CORS_HEADERS.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _body(self):
        try:
            length = int(self.headers.get("Content-Length", 0) or 0)
        except ValueError:
            raise ValueError("Content-Length 非法")
        if length > 2 * 1024 * 1024:
            raise OverflowError("请求体过大")
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            raise ValueError("请求体不是合法的 JSON")

    @staticmethod
    def _q_int(qs, key, default, lo=None, hi=None):
        return _as_int(qs.get(key, [default])[0], default, lo, hi)

    def _static_path(self, rel):
        rel = unquote(rel).replace("\\", "/").lstrip("/")
        full = os.path.abspath(os.path.join(WEB_DIR, rel))
        web_root = WEB_DIR + os.sep
        if not full.startswith(web_root):
            return None
        return full

    # ---------- 路由：GET ----------
    def _get(self):
        u = urlparse(self.path)
        path = u.path
        qs = parse_qs(u.query)
        if path in ("/", "/index.html"):
            return self._send_file(os.path.join(WEB_DIR, "index.html"))
        if path.startswith("/static/"):
            full = self._static_path(path[len("/static/"):])
            if not full:
                return self._error(404, "not found")
            return self._send_file(full)
        if path == "/favicon.ico":
            icon = os.path.join(ASSETS_DIR, "icon.ico")
            if os.path.isfile(icon):
                return self._send_file(icon, cache="public, max-age=3600")
            alt = os.path.join(WEB_DIR, "icon.png")
            return self._send_file(alt, cache="public, max-age=3600")
        if path == "/api/health":
            with _lock:
                return self._send(200, BACKEND.health())
        if path == "/api/meta":
            with _lock:
                return self._send(200, BACKEND.meta())
        if path == "/api/experiments":
            with _lock:
                return self._send(200, BACKEND.experiments())
        if path == "/api/stats":
            with _lock:
                return self._send(200, BACKEND.stats())
        if path == "/api/suggest":
            with _lock:
                return self._send(200, BACKEND.suggest(qs.get("q", [""])[0],
                                                       self._q_int(qs, "limit", 8, 1, 20)))
        if path == "/api/search":
            with _lock:
                return self._send(200, BACKEND.search(qs.get("q", [""])[0],
                                                      self._q_int(qs, "limit", 20, 1, 100)))
        if path == "/api/node":
            with _lock:
                detail = BACKEND.node(qs.get("name", [""])[0])
            if not detail:
                return self._error(404, "未找到实体的详情")
            return self._send(200, detail)
        if path == "/api/subgraph":
            with _lock:
                return self._send(200, BACKEND.subgraph(qs.get("name", [""])[0],
                                                        self._q_int(qs, "radius", 1, 1, 3)))
        if path == "/api/graph/sample":
            with _lock:
                return self._send(200, BACKEND.sample_graph(self._q_int(qs, "n", 12, 1, 200)))
        if path == "/api/recipes":
            q = qs.get("q", [""])[0]
            limit = self._q_int(qs, "limit", 200, 1, 5000)
            offset = self._q_int(qs, "offset", 0, 0, 10 ** 7)
            with _lock:
                items = BACKEND.list_recipes(q, limit, offset)
                if qs.get("total", ["0"])[0] in ("1", "true"):
                    return self._send(200, {"total": BACKEND.count_recipes(q), "items": items})
            return self._send(200, items)
        if path.startswith("/api/recipes/"):
            rid = unquote(path.split("/")[-1])
            with _lock:
                r = BACKEND.get_recipe(rid)
            if not r:
                return self._error(404, "菜谱不存在")
            return self._send(200, r)
        return self._error(404, "unknown endpoint")

    # ---------- 路由：POST / PUT / DELETE ----------
    def _post(self):
        path = urlparse(self.path).path
        data = self._body()
        if path == "/api/qa":
            with _lock:
                return self._send(200, BACKEND.qa(data.get("question", ""), data.get("profile"),
                                                  bool(data.get("use_llm", False))))
        if path == "/api/substitute":
            with _lock:
                return self._send(200, BACKEND.substitute(data.get("ingredient", ""),
                                                          data.get("allergies"), data.get("dish")))
        if path == "/api/taboo":
            with _lock:
                return self._send(200, BACKEND.taboo(data.get("ingredients", []), data.get("profile")))
        if path == "/api/rebuild":
            with _lock:
                stats = BACKEND.rebuild()
            return self._send(200, {"ok": True, "stats": stats})
        if path == "/api/recipes":
            with _lock:
                recipe = BACKEND.create_recipe(data)
                try:
                    BACKEND.rebuild()
                except Exception:
                    BACKEND.delete_recipe(recipe["id"])
                    raise
            return self._send(200, recipe)
        return self._error(404, "unknown endpoint")

    def _put(self):
        path = urlparse(self.path).path
        if path.startswith("/api/recipes/"):
            rid = unquote(path.split("/")[-1])
            data = self._body()
            with _lock:
                if BACKEND.get_recipe(rid) is None:
                    return self._error(404, "菜谱不存在")
                recipe = BACKEND.update_recipe(rid, data)
                BACKEND.rebuild()
            return self._send(200, recipe)
        return self._error(404, "unknown endpoint")

    def _delete(self):
        path = urlparse(self.path).path
        if path.startswith("/api/recipes/"):
            rid = unquote(path.split("/")[-1])
            with _lock:
                ok = BACKEND.delete_recipe(rid)
                if not ok:
                    return self._error(404, "菜谱不存在")
                BACKEND.rebuild()
            return self._send(200, {"ok": True})
        return self._error(404, "unknown endpoint")

    # ---------- HTTP 方法入口（统一异常处理） ----------
    def _dispatch(self, fn):
        try:
            fn()
        except (ValueError, KeyError) as exc:
            self._error(400, str(exc))
        except OverflowError as exc:
            self._error(413, str(exc))
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass  # 客户端提前断开
        except Exception as exc:  # noqa: BLE001
            if os.environ.get("RAG_VERBOSE"):
                traceback.print_exc()
            try:
                self._error(500, "服务器内部错误：%s" % exc)
            except Exception:  # noqa: BLE001
                pass

    def do_GET(self):
        self._dispatch(self._get)

    def do_HEAD(self):
        self._dispatch(self._get)

    def do_POST(self):
        self._dispatch(self._post)

    def do_PUT(self):
        self._dispatch(self._put)

    def do_DELETE(self):
        self._dispatch(self._delete)

    def do_OPTIONS(self):
        self.send_response(204)
        for k, v in CORS_HEADERS.items():
            self.send_header(k, v)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        if os.environ.get("RAG_VERBOSE"):
            sys.stderr.write("%s - %s\n" % (self.address_string(), args[2] if len(args) > 2 else ""))


class AppServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def make_server(host="127.0.0.1", port=8000):
    return AppServer((host, int(port)), Handler)


def main(argv=None):
    ap = argparse.ArgumentParser(description="烹饪知识图谱 RAG 系统 · 本地服务")
    ap.add_argument("--host", default=os.environ.get("RAG_HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("RAG_PORT", "8000")))
    args = ap.parse_args(argv)
    server = make_server(args.host, args.port)
    shown_host = "localhost" if args.host in ("127.0.0.1", "0.0.0.0") else args.host
    print("%s 服务已启动： http://%s:%d" % (APP_FULL_NAME, shown_host, server.server_address[1]))
    print("按 Ctrl+C 停止。")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
