# 食鉴 · HTTP API 接口文档

> 服务地址：默认 `http://127.0.0.1:8000`（桌面客户端会绑定 `127.0.0.1` 的随机空闲端口）。
> 所有接口返回 `application/json; charset=utf-8`（静态资源与首页除外），响应头带 `Cache-Control: no-store`。
> 通用错误格式：`{"error": "错误说明"}`。状态码：`400` 参数非法、`404` 资源或路由不存在、`413` 请求体超过 2 MB、`500` 内部错误。

## 目录

- [1. 基础与元信息](#1-基础与元信息)
- [2. 图谱查询](#2-图谱查询)
- [3. 推理与问答](#3-推理与问答)
- [4. 菜谱管理](#4-菜谱管理)
- [5. 系统维护与静态资源](#5-系统维护与静态资源)

---

## 1. 基础与元信息

### GET `/api/health` — 健康检查

```json
{
  "ok": true,
  "app": "shijian-rag-cooking-kg",
  "name": "食鉴 · 烹饪知识图谱工作台",
  "version": "2.0.0",
  "pid": 12345,
  "uptime_s": 12.3
}
```

### GET `/api/meta` — 应用元信息与联想词表

```json
{
  "app": "shijian-rag-cooking-kg",
  "name": "食鉴 · 烹饪知识图谱工作台",
  "tagline": "以图为谱，以问为鉴",
  "version": "2.0.0",
  "recipes": 600,
  "ingredients": [{"name": "鸡蛋", "cat": "食材", "group": "蛋奶", "nature": "平", "allergen": "蛋"}],
  "aliases": 40,
  "allergens": ["大豆", "奶", "海鲜", "蛋", "麸质"],
  "people": ["孕妇", "老人", "儿童", "婴幼儿", "高血压", "糖尿病", "痛风", "..."],
  "constitution": ["寒性体质", "虚寒体质", "热性体质", "脾胃虚寒", "湿热", "上火", "结石体质"],
  "examples": {
    "qa": ["补气血的汤有哪些？", "牛奶过敏能用什么替代？", "..."],
    "substitute": ["五花肉", "牛奶", "鸡蛋", "猪肉"],
    "taboo": [{"label": "螃蟹 + 年糕 + 姜 · 孕妇", "ingredients": ["螃蟹", "年糕", "姜"], "people": ["孕妇"]}],
    "search": ["番茄炒蛋", "牛肉", "红烧肉", "桂圆", "鸡蛋"]
  },
  "graph": {"nodes": 742, "edges": 13002}
}
```

### GET `/api/experiments` — 评测产物

返回 `{summary, ablation}`，分别来自 `experiments/summary.json` 与 `experiments/ablation.json`；文件缺失时对应字段为 `null`。

```json
{
  "summary": {
    "pure":  {"accuracy": 0.385, "completeness": 0.385, "hallucination": 0.0, "n": 26},
    "graph": {"accuracy": 0.885, "completeness": 0.865, "hallucination": 0.0, "n": 26},
    "improvement": {"accuracy": 0.5, "completeness": 0.48}
  },
  "ablation": {"n": 26, "configs": [{"key": "A", "name": "纯文本 BM25（基线）", "accuracy": 0.385, "context_hit": 0.385, "...": "..."}]}
}
```

### GET `/api/stats` — 图谱统计

```json
{
  "nodes": 742,
  "edges": 13002,
  "type_counter": {"菜谱": 600, "食材": 51, "调料": 12, "工序": 6, "口味": 28, "功效": 38, "人群": 7},
  "rel_counter": {"包含": 6113, "采用工序": 600, "属于": 2345, "具有功效": 2172, "适用": 1180, "搭配": 520, "替代": 67, "相克": 5}
}
```

---

## 2. 图谱查询

### GET `/api/suggest?q=牛&limit=8` — 实体联想

排序规则：完全匹配 > 前缀匹配 > 包含匹配；同档内食材 / 调料优先于菜谱；再按长度升序。`limit` 1–20（默认 8）；`q` 为空时返回若干食材词条。

```json
[{"id": "牛肉", "type": "食材"}, {"id": "牛奶", "type": "食材"}, {"id": "牛肉炖", "type": "菜谱"}]
```

### GET `/api/search?q=番茄&limit=20` — 实体子串搜索

`limit` 1–100。返回：`[{"id", "type", "cat", "nature", "allergen"}]`。

### GET `/api/node?name=番茄炒蛋` — 节点详情

```json
{
  "id": "番茄炒蛋",
  "attrs": {"type": "菜谱"},
  "out": [{"relation": "包含", "target": "番茄", "target_type": "食材"}],
  "in":  [{"relation": "适用", "source": "一般人群", "source_type": "人群"}]
}
```

节点不存在时返回 `404 {"error": "未找到实体的详情"}`。

### GET `/api/subgraph?name=牛肉&radius=1` — 子图

`radius` 1–3（默认 1）；实体不存在时返回 `{"nodes": [], "edges": [], "stats": {"nodes": 0, "edges": 0}}`。

```json
{
  "nodes": [{"id": "牛肉", "type": "食材", "cat": "食材", "nature": "温", "allergen": "无"}],
  "edges": [{"source": "牛肉", "target": "土豆", "relation": "搭配"}],
  "stats": {"nodes": 55, "edges": 385}
}
```

### GET `/api/graph/sample?n=12` — 示例图谱

取前 `n`（1–200）道菜谱及其 1 跳邻居。节点超过 200 或边超过 480 时截断，并**同步过滤悬空边**，返回 `stats.truncated = true`。

---

## 3. 推理与问答

### POST `/api/qa` — 图谱增强问答

请求：

```json
{
  "question": "牛奶过敏能用什么替代？",
  "profile": {"allergies": ["奶"], "people": [], "constitution": [], "avoid": []},
  "use_llm": false
}
```

响应：

```json
{
  "answer": "【食材替代建议】\n『牛奶』可替代为：燕麦奶（与牛奶同属「蛋奶」，主表显式推荐替代）；豆浆（...）；鸡蛋（...）",
  "intent": "substitute",
  "evidence": ["牛奶"],
  "grounded": true,
  "citations": [
    {"name": "牛奶拌", "score": 21.2828, "flavors": ["清爽", "酸辣"], "effects": ["补钙", "安神"], "ingredients": ["牛奶", "..."]}
  ],
  "graph_facts": ["[图谱] 菜谱『牛奶拌』包含食材：牛奶", "[图谱] 食材『牛奶』替代『燕麦奶』"],
  "entities": ["牛奶"],
  "elapsed_ms": 68.4
}
```

- `intent`：`general`（菜谱检索）/ `substitute`（替代推理）/ `taboo`（禁忌校验）；
- `question` 为空或仅有空白 → `400 {"error": "问题不能为空"}`；`question` 超过 500 字会被截断；`profile` 非法时按空画像处理；
- `use_llm: true` 且配置了 `RAG_LLM_BASE_URL / RAG_LLM_API_KEY / RAG_LLM_MODEL` 时走大模型生成，否则退化为抽取式。

### POST `/api/substitute` — 食材替代推理

请求：`{"ingredient": "五花肉", "allergies": ["奶"], "dish": ["土豆"]}`

响应：

```json
{
  "ingredient": "五花肉",
  "query": "五花肉",
  "recognized": true,
  "source": {"cat": "食材", "group": "红肉", "nature": "平", "flavors": ["香", "鲜"], "effects": ["补气血"],
             "nutrition": ["高蛋白", "高脂肪"], "allergen": "无", "substitutes": ["瘦肉"], "contraindication": {"constitution": [], "people": []}},
  "alternatives": [
    {"name": "瘦肉", "score": 100, "reason": "与五花肉同属「红肉」，主表显式推荐替代", "explicit": true},
    {"name": "猪肉", "score": 76, "reason": "同替代分组；口味相近(香/鲜)；功效相近(补气血)；营养构成相近；性味相近", "explicit": false}
  ],
  "allergies": ["奶"],
  "dish": ["土豆"],
  "elapsed_ms": 0.6
}
```

- `ingredient` 为空 → `400 {"error": "请填写待替代食材"}`；
- 未收录食材：`recognized=false`、`source=null`、`alternatives=[]`（200）；
- 别名会归一（如 `西红柿` → `番茄`）。

### POST `/api/taboo` — 饮食禁忌校验

请求：

```json
{"ingredients": ["螃蟹", "年糕", "姜"], "profile": {"allergies": ["海鲜"], "people": ["孕妇"], "constitution": [], "avoid": []}}
```

响应：

```json
{
  "risk_level": "中",
  "warnings": [{"level": "中", "type": "人群禁忌", "detail": "『螃蟹』对「孕妇」需慎食/忌食"}],
  "suggestions": [],
  "checked_ingredients": ["螃蟹", "年糕", "姜"],
  "input_ingredients": ["螃蟹", "年糕", "姜"],
  "elapsed_ms": 0.2
}
```

- `risk_level ∈ {高, 中, 低, 无}`；
- 未收录的食材不会进入 `checked_ingredients`，但保留在 `input_ingredients` 供前端提示；
- `ingredients` 可为字符串数组（推荐）或单个字符串；`profile` 各字段接受数组或字符串，自动去重、去空、限长。

---

## 4. 菜谱管理

### GET `/api/recipes?q=&limit=200&offset=0[&total=1]`

- 默认返回数组（向后兼容）：`[recipe, ...]`；
- `total=1` 时返回 `{"total": 600, "items": [recipe, ...]}`；
- `q` 同时匹配菜名与菜系；`limit` 1–5000，`offset` ≥ 0。

### GET `/api/recipes/<id>` — 单条菜谱

返回菜谱对象；不存在返回 `404 {"error": "菜谱不存在"}`。

### POST `/api/recipes` — 新增菜谱（自动重建索引）

请求字段（均可省略，只有 `name` 必填）：

```json
{
  "name": "番茄炒蛋",
  "cuisine": "家常菜",
  "difficulty": "简单 | 中等 | 稍难",
  "cooking_time": 15,
  "servings": 2,
  "ingredients": ["番茄", "鸡蛋", "食盐"],
  "steps": ["番茄切块", "鸡蛋打散", "下锅翻炒"],
  "flavors": ["酸甜"],
  "effects": ["补气血"],
  "suitable_for": ["一般人群"],
  "description": "一句话介绍"
}
```

规整规则（`Backend._normalize_recipe`）：

- `name` 去空白、最长 60 字；为空 → `400 {"error": "菜名不能为空"}`；
- `difficulty` 非法时回退为 `简单`；`cooking_time` 钳位 1–1440（非数字取 15）；`servings` 钳位 1–100（非数字取 2）；
- `ingredients` 接受字符串数组、逗号分隔字符串或 `{name, amount, category}` 对象数组；按标准名去重；`category` 未指定时按食材主表归类（`调料` 或 `食材`），用量默认 `适量`；
- `steps` 接受字符串数组或换行分隔字符串，空则 `["（用户自定义菜谱）"]`；
- `suitable_for` 为空时默认 `["一般人群"]`。

响应：规整后的菜谱对象（含新分配的 `id`，规则为「现有最大编号 + 1」，如 `R0601`）。随后在同一把锁内重建图谱与 BM25 索引；重建失败时回滚该条记录并返回 500。

### PUT `/api/recipes/<id>` — 更新菜谱

请求体同上；未提供的字段沿用原值（在原有记录基础上规整）。响应为更新后的菜谱对象；不存在 → 404。

### DELETE `/api/recipes/<id>` — 删除菜谱

响应 `{"ok": true}`；不存在 → 404。删除后自动重建索引。

---

## 5. 系统维护与静态资源

### POST `/api/rebuild` — 重建图谱与 BM25 索引

无需请求体。响应：

```json
{"ok": true, "stats": {"nodes": 742, "edges": 13002, "type_counter": {}, "rel_counter": {}}}
```

### GET `/`、`/index.html`、`/static/<file>`、`/favicon.ico`

- `/static/` 仅允许访问 `src/web/` 下的文件，路径解析后校验目录前缀，含 `..` 的越权访问返回 404；
- 缓存策略：首页与静态资源 `Cache-Control: no-cache`；favicon `public, max-age=3600`。

### 桌面桥接（非 HTTP，仅桌面窗口可用）

页面内通过 `window.pywebview.api` 调用，详见 `src/desktop/client.py` 的 `DesktopBridge`：

| 方法 | 参数 | 返回 |
|---|---|---|
| `get_app_info()` | — | `{app, name, tagline, version, desktop:true, port, base_url, root_dir, data_dir, python, platform}` |
| `open_data_dir()` | — | `{ok: true}` 或 `{ok: false, message}` |
| `open_external(url)` | 仅 `github.com/hhxpoint/rag-cooking-kg[/...]` 或 `hhxpoint.github.io` | `{ok: true}` 或 `{ok: false, message}` |
