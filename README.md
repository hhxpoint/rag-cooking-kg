# 食鉴 · 烹饪知识图谱工作台

> 课程设计《基于 RAG 的烹饪知识图谱构建与推理系统》的 v2.0 成品形态：一款**本地优先、离线可运行**的烹饪知识图谱**桌面客户端**——从菜谱生成、知识抽取、图谱构建、混合检索、确定性推理，到原生窗口界面、可追溯问答与数据管理，全部在本机完成。

![Python](https://img.shields.io/badge/Python-3.8%2B-3776AB?logo=python&logoColor=white)
![Desktop](https://img.shields.io/badge/Desktop-pywebview%20%2B%20WebView2-C1743F)
![License](https://img.shields.io/badge/License-MIT-5E806C)
![Graph](https://img.shields.io/badge/Knowledge%20Graph-742%20nodes%20%2F%2013%2C002%20edges-4C6E9E)
![Offline](https://img.shields.io/badge/Runtime-Offline%20Friendly-B98225)

---

## 目录

- [亮点](#亮点)
- [界面预览](#界面预览)
- [快速开始](#快速开始)
- [功能清单](#功能清单)
- [系统架构](#系统架构)
- [目录结构](#目录结构)
- [实验与指标](#实验与指标)
- [测试与验证](#测试与验证)
- [演示视频与文档](#演示视频与文档)
- [数据与可复现性](#数据与可复现性)
- [License](#license)

---

## 亮点

- **正式的原生桌面客户端**：`pywebview + WebView2` 原生窗口，暖纸底色 + 铜橙主色 + 深咖侧栏，浅色 / 深色双主题，单实例、窗口状态记忆、原生菜单栏图标；同时保留浏览器模式（`--web`）。
- **完整可运行的 Windows 便携版**：`python scripts/build_desktop.py` 一键打包为 `ShiJian.exe` 便携目录，无需本机 Python（Release 提供 zip）。
- **知识图谱 + RAG 混合检索**：自实现 BM25 稀疏文本召回 + 图谱结构化召回两路融合，支持别名查询扩展与 RRF；742 节点 / 13,002 边 / 7 类实体 / 8 类关系。
- **确定性推理**：食材替代按显式替代 + 口味 / 功效 / 营养 / 性味相似度打分，并对过敏与相克施加强惩罚；饮食禁忌覆盖过敏源、忌口、体质 / 人群、相克四类规则。
- **可追溯生成**：抽取式作答，每条结论可回溯到检索上下文或规则输出，评测幻觉率 0；桌面端每条回答可展开「检索线索」查看 BM25 引用与图谱事实。
- **零外部服务依赖**：只用 Python 标准库 + NetworkX（可选 jieba、pywebview），不接大模型 API，不依赖数据库、GPU 或联网。
- **完整课程设计交付**：约 1.77 万字课程设计报告、5 张灰度学术图、评测 CSV/JSON、3 分钟真实界面演示视频全部可复现。

---

## 界面预览

| 系统概览 | 知识图谱 |
|---|---|
| ![系统概览](docs/screenshots/app-overview.png) | ![知识图谱](docs/screenshots/app-graph.png) |

| 节点详情 | 图谱问答（含检索线索） |
|---|---|
| ![节点详情](docs/screenshots/app-graph-node.png) | ![图谱问答](docs/screenshots/app-qa-trace.png) |

| 食材替代推理 | 饮食禁忌校验 |
|---|---|
| ![食材替代](docs/screenshots/app-substitute.png) | ![禁忌校验](docs/screenshots/app-taboo.png) |

| 菜谱管理 | 深色主题 |
|---|---|
| ![菜谱管理](docs/screenshots/app-admin.png) | ![深色主题](docs/screenshots/app-dark.png) |

<details>
<summary>更多截图（真实桌面窗口 / 新增表单 / 设置页）</summary>

| 真实桌面窗口 | 新增菜谱弹窗 | 设置与关于 |
|---|---|---|
| ![桌面窗口](docs/screenshots/app-desktop.png) | ![新增表单](docs/screenshots/app-admin-form.png) | ![设置](docs/screenshots/app-settings.png) |

</details>

---

## 快速开始

### 方式一：Windows 便携版（推荐给只想使用的用户）

1. 从 [Releases](https://github.com/hhxpoint/rag-cooking-kg/releases/latest) 下载 `ShiJian-Windows-x64.zip` 并解压；
2. 双击 `ShiJian.exe` 即可启动（无需安装 Python；Windows 10 1903+ / 11 自带 WebView2 运行时）。

### 方式二：从源码启动桌面客户端

```bash
pip install -r requirements.txt      # networkx 必需；pywebview 为桌面窗口；jieba 可选
python desktop.py                    # 原生桌面窗口
# 或者双击 run.bat / 运行 ./run.sh（自动检查依赖、重建缺失数据、失败回退浏览器）
```

常用参数：`python desktop.py --web`（浏览器模式）、`--port 8010`（指定端口）、`--devtools`（开启 WebView 调试）、`--new-instance`（允许多窗口）。

### 方式三：浏览器模式 / 纯服务

```bash
python src/api/server.py             # 独立 HTTP 服务：http://127.0.0.1:8000
```

### 一键构建与复现

```bash
python scripts/build_all.py          # 数据 → 图谱 → BM25 索引
python src/rag/evaluate.py           # 26 题对比实验 → experiments/summary.json, results.csv
python src/rag/ablation.py           # 8 组消融实验 → experiments/ablation.json, ablation.csv
python scripts/make_charts.py        # 5 张纯灰度学术图 → report/assets/
python scripts/build_report.py       # 重建课程设计报告 docx
```

---

## 功能清单

**桌面客户端（`src/web/` + `src/desktop/`）**

- [x] 系统概览：图谱规模统计卡、实体 / 关系分布、评测结果与 A–H 消融条形表、快速开始入口
- [x] 知识图谱：实体搜索联想、1 / 2 跳子图、类型筛选、缩放 / 拖拽 / 适应画布、悬停高亮邻居与关系标签、双击展开邻居、节点详情面板（属性 + 出 / 入边）、导出 PNG
- [x] 图谱问答：对话式多轮界面、用户画像（过敏源 / 人群体质）快捷芯片、意图徽标、结构化答案、依据芯片跳转菜谱、检索线索展开、复制回答
- [x] 食材替代：原生 `datalist` 联想、来源食材属性画像、候选卡片（显式推荐 / 属性相似度标签、得分条、理由）
- [x] 禁忌校验：风险等级横幅徽标、警告卡片（级别 / 类型 / 详情）、调整建议、未收录食材提示
- [x] 菜谱管理：搜索、分页、查看 / 新增 / 编辑 / 删除弹窗，写操作自动重建图谱与索引
- [x] 设置与关于：浅 / 深主题、数据与索引信息、重建索引、打开数据目录、快捷键、评测摘要、外链
- [x] 原生桌面外壳：pywebview 窗口、应用图标、单实例找回、窗口尺寸 / 位置记忆、桌面桥接（数据目录 / 外链白名单）、冻结日志与错误弹窗
- [x] 稳健启动器：依赖自动安装、数据缺失自动重建、WebView2 / pywebview 缺失自动回退浏览器
- [x] Windows 便携版打包脚本（PyInstaller onedir，自动收集 webview / pythonnet / clr_loader）

**领域核心（`src/`，与 v1.0 兼容并增强）**

- [x] 菜谱数据生成（600 条规范菜谱、63 个食材 / 调料主表词条、40 组别名、16 对相克）
- [x] Schema 定义与规则抽取、可插拔 LLM Few-shot 抽取接口（默认离线）
- [x] 知识图谱构建、持久化、查询与热重建
- [x] BM25 文本检索（分词自动降级；索引产物字节级可复现）
- [x] 图谱结构化召回、两路拼接 / RRF 融合、别名查询扩展、意图路由
- [x] 抽取式生成与引用溯源（`citations / graph_facts / entities`）
- [x] 食材替代推理、饮食禁忌校验（四类规则 + 风险定级 + 调整建议）
- [x] 对比实验（26 题）与 8 组消融实验、课程设计报告、演示视频生成脚本
- [x] 课程设计报告与演示视频脚本

---

## 系统架构

```mermaid
flowchart LR
  A[菜谱数据生成 600 条] --> B[规则 / LLM Few-shot 抽取]
  B --> C[知识图谱 742 节点 / 13,002 边]
  C --> D[图谱查询与推理]
  A --> E[BM25 文本索引]
  F[桌面端界面 pywebview / 浏览器] --> G[内嵌 HTTP 服务 127.0.0.1]
  G --> H[意图路由 / 查询扩展]
  H --> E
  H --> D
  D --> I[两路融合与上下文组装]
  E --> I
  I --> J[抽取式生成]
  J --> K[可追溯答案 / 引用]
  D --> L[食材替代 / 禁忌校验]
  L --> K
```

| 层 | 目录 | 职责 |
|---|---|---|
| 桌面层 | `desktop.py`、`src/desktop/` | 内嵌服务、原生窗口、桌面桥接、单实例、窗口状态、打包日志 |
| 展示层 | `src/web/` | 桌面端单页应用（`index.html` + `app.css` + `app.js` + 本地 D3） |
| 服务层 | `src/api/server.py` | 标准库 HTTP REST API、参数规整、读写锁、静态资源 |
| 检索层 | `src/rag/` | BM25、图谱召回、融合、生成、评测、消融 |
| 推理层 | `src/reasoning/` | 食材替代、饮食禁忌校验 |
| 图谱层 | `src/kg/` | 构图、存储、查询、图统计 |
| 抽取层 | `src/extraction/` | Schema、规则抽取、可插拔 LLM Few-shot 抽取 |
| 数据层 | `src/data_generator.py`、`data/` | 生成规范菜谱、食材主表、别名表、禁忌对 |

---

## 目录结构

```text
rag-cooking-kg/
├── desktop.py                 # 桌面客户端入口（python desktop.py）
├── run.bat / run.sh           # 一键启动（委托 scripts/launch.py）
├── requirements.txt
├── assets/                    # 品牌图标（icon.png / icon.ico）与项目组成图
├── data/                      # 数据集与构建产物（raw_recipes / graph / bm25 / 主表 / 别名 / 相克）
├── src/
│   ├── version.py             # 应用版本与名称
│   ├── runtime_paths.py       # 源码 / 打包通用的路径解析
│   ├── data_generator.py
│   ├── extraction/            # schema / rule_extractor / llm_extractor
│   ├── kg/                    # build_graph / graph_store
│   ├── reasoning/             # substitute / taboo
│   ├── rag/                   # vector_store / retriever / generator / evaluate / ablation
│   ├── api/server.py          # REST 服务（可独立运行，也可被桌面客户端内嵌）
│   ├── desktop/client.py      # pywebview 客户端与桌面桥接
│   └── web/                   # index.html / app.css / app.js / d3.v7.min.js / icon.png
├── scripts/                   # launch / build_all / health_check / make_charts / build_report /
│                              # make_demo_video / build_desktop
├── experiments/               # 对比实验与消融实验逐题数据
├── report/                    # 课程设计报告 docx 与灰度图表
├── tests/                     # 30 项自动化测试（冒烟 / 推理 / API / 桌面桥接）
├── docs/
│   ├── 功能说明.md            # 功能、架构、推理规则、桌面集成、测试详解
│   ├── API接口.md             # HTTP API 与桌面桥接接口文档
│   ├── 开发记录.md            # 演进时间线、问题排查、设计决策、验证记录
│   ├── 桌面客户端说明.txt     # 便携版使用说明（打包时复制到 dist）
│   ├── screenshots/           # 桌面端截图与评测图
│   └── demo.mp4               # 新界面演示视频（无声，约 3 分钟）
├── 交付说明.md                # 课程设计交付清单（含 v2.0 说明）
├── README.md
└── LICENSE
```

---

## 实验与指标

> 数据来自仓库内 `experiments/` 的真实运行结果，可用脚本复现，并在桌面端「系统概览 → 评测结果」中可视化展示。

| 实验 | 结论 |
|---|---|
| 对比实验（26 题） | 图谱增强 RAG 准确率 **88.5%** vs 纯文本 RAG **38.5%**（+50.0 pt） |
| 对比实验（26 题） | 答案完整度 **86.5%** vs **38.5%**；两者幻觉率均为 **0** |
| 消融实验（8 组） | 准确率主要增幅来自「意图路由 + 规则推理」（A 38.5% → B 88.5%） |
| 消融实验（8 组） | 图谱关系事实将证据召回率由 **38.5% → 73.1%**（D → E） |
| 消融实验（8 组） | 别名扩展（G）与 RRF（H）在本测试集上未带来额外提升，报告如实分析 |

![对比实验](docs/screenshots/experiment.png)

指标定义、公式、复杂度分析与相关工作总结见 `report/课程设计报告.docx`。

---

## 测试与验证

```bash
python -m unittest discover -s tests -v    # 30 项：数据冒烟 / 推理规则 / API / 桌面桥接
python -m pytest tests -q                  # 同样支持 pytest
```

- `tests/test_smoke.py`：数据与图谱规模、评测指标、别名与相克数据
- `tests/test_reasoning.py`：替代打分排序、过敏惩罚、别名一致、禁忌四类规则与风险定级
- `tests/test_api.py`：全部接口行为、静态资源与路径穿越、子图截断无悬空边、问答意图、菜谱 CRUD 与恢复
- `tests/test_desktop.py`：桌面桥接、外链白名单、窗口状态读写与钳制

服务健康自检（零依赖，22 / 23 项）：

```bash
python src/api/server.py &
python scripts/health_check.py --base http://127.0.0.1:8000
python scripts/health_check.py --base http://127.0.0.1:8000 --with-crud
```

桌面端与打包产物的人工验收步骤见 [`docs/功能说明.md`](docs/功能说明.md#13-测试与验收) 与 [`docs/开发记录.md`](docs/开发记录.md#7-验证记录)。

---

## 演示视频与文档

- 演示视频（新界面 / 960×720 / 约 3 分钟 / 无声）：[`docs/demo.mp4`](docs/demo.mp4)
- 培训 / 复习入口：[`docs/功能说明.md`](docs/功能说明.md)（功能与架构详解）、[`docs/API接口.md`](docs/API接口.md)、[`docs/开发记录.md`](docs/开发记录.md)
- 课程设计报告：`report/课程设计报告.docx`（约 1.77 万字、25 张三线表、5 张灰度图）
- 交付清单与运行说明：[`交付说明.md`](交付说明.md)
- 视频由 `scripts/make_demo_video.py` 对**真实运行界面**（`?demo=N` 驱动）逐帧截图合成，非模拟画面：

```bash
python src/api/server.py &
python scripts/make_demo_video.py --out docs/demo.mp4 --scale 0.75 --fps 12
```

---

## 数据与可复现性

- 所有数据由 `src/data_generator.py` 确定性生成，随机种子固定；
- 图谱、BM25、别名表、相克表均可由 `scripts/build_all.py` 重建，且 `bm25.pkl` 重建结果字节级稳定；
- 菜谱管理中的写操作会原子写入 `data/raw_recipes.json` 并自动重建图谱与索引；
- 不依赖外部 API、数据库或 GPU；换机器后按“快速开始”即可复现；
- 数据集为课程设计自建 / 合成数据，不含真实用户隐私。

---

<!-- project-chart:start -->

## Project Composition

<a href="assets/project-composition.svg"><img src="assets/project-composition.svg" alt="File type composition of hhxpoint/rag-cooking-kg" width="100%"></a>

<sub>53 files by type · snapshot 2026-12-02</sub>
<!-- project-chart:end -->

## License

MIT License，详见 [LICENSE](LICENSE)。

如果这个项目对你有帮助，欢迎 Star / Fork；课程设计引用请注明来源。
