# 下一稿 · 四平台内容复盘台

> 同时运营公众号、小红书、知乎、B站？把四个平台的数据放到一起复盘：一眼看清哪篇真的带来了粉丝和客户、哪篇只是看着热闹，并直接告诉你**下一篇该怎么改**。
> 编排层是 **Dify 工作流**（意图分发 + 知识库 + Text-to-SQL + 图表），事实来自 **MySQL**，结论有 **复盘 SOP 与指标口径** 作为依据，前端是一个本地即可运行的单页工作台。

> 🌐 **在线演示（Vercel）**：<https://next-draft-omega.vercel.app>　｜　汇报页：<https://next-draft-omega.vercel.app/deck>
> 线上是演示版：总览数字来自本地库导出的快照，汇报可正常翻页；「问 AI」需要本机 Dify + MySQL，线上默认未接入（配置公网 Dify 后可用，详见 [`deploy/README.md`](./deploy/README.md)）。

[![License: MIT](https://img.shields.io/badge/License-MIT-3557F6.svg)](./LICENSE)
![Dify](https://img.shields.io/badge/Dify-Workflow-1C64F2.svg)
![MySQL](https://img.shields.io/badge/MySQL-8.0-00758F.svg)
![ECharts](https://img.shields.io/badge/ECharts-5.5-E43961.svg)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)

## ✨ 为什么做这个项目

内容发出去之后，最难的不是"看数据"，而是三件事：

- **数据散在四个后台**：公众号、小红书、知乎、B站各看各的，没有一处能横向比较"哪个选题真的带来了线索"；
- **看完数字不知道下一句写什么**：报表告诉你"完读率 24%"，但不告诉你"下一篇先改标题还是先改开头"；
- **凭感觉归因**：没有统一的指标口径和复盘方法，同一个问题每次判断都不一样。

所以「下一稿」把一条完整的**复盘闭环**做成了一个能跑起来、能演示的产品：

- 📊 **四个平台一处看**：总览页的曝光、阅读、新增粉丝、咨询线索和三条复盘结论，全部由数据库实时算出，不是写死的演示数字
- 🗣 **一句话查数并直接出图**：问"各选题标签的阅读量和涨粉率对比"，工作流自动生成 SQL → 查库 → 算指标，前端把回答里的 `echarts` 配置渲染成可交互图表
- 📚 **结论有依据**：Dify 知识库里放了 4 份文档——①指标口径与平台规则 ②标题与开头钩子 ③复盘诊断 SOP ④选题配比与发布时段（混合检索 + 重排），回答会标出依据哪份文档、命中了哪条 SOP 场景
- 🧭 **复盘落到"下一篇"**：诊断类问题按 SOP 输出"异常现象 → 命中场景 → 2～3 条具体动作"，例如把结论前置到前 10 个字、拆段、换封面
- 🖋 **编辑部批注台视觉**：亮色纸感一页到底——顶部品牌与数据状态栏、首屏稿件叠层、复盘总览（一屏看完结论与数字）、问 AI（聊天框撑满一屏）、内容体检瀑布流稿件墙与编辑批注单居中弹窗；同时支持 `#copilot` / `#contents` 直达对应视图
- 🖥 **产品汇报入口**：首屏右下角「产品汇报」链接，新窗口打开 10 页翻页汇报（`/deck`，内容即 `01-prd文档/下一稿_产品汇报_编辑部版.html`，改那一份即可同步）
- 🔍 **每一步可解释**：右侧"这个结论是怎么得出的"取自真实的节点执行记录（查了多少行、检索了哪些文档、是否完成）；SQL 与工作流节点收进默认折叠的「技术细节」
- 🔒 **只读 + 双保险**：SQL 先在代码节点过安全校验（仅 SELECT/WITH、禁多语句、自动补 LIMIT），再由 Dify 内置 `db_query` 工具用 MySQL 只读账号执行；查库失败自动重试 1 次并降级为失败提示，流程不中断、回答不编数；Dify 密钥只存在服务端，不进网页

## 🧭 项目思路：一张图看懂完整链路

核心思路：**前端负责把业务讲清楚，本地服务负责把密钥挡住，Dify 负责编排，MySQL 与知识库负责给事实和依据**。用户只问一句话，剩下的事由下面这条链路自动完成：

```mermaid
flowchart TD
    Q(["① 用户打开「下一稿」"]) --> FE

    FE["② 网页工作台 · 单页 HTML<br/>复盘总览 · 问 AI · 内容体检<br/>数字滚动 / 图表入场 / 回答逐字显示"]
    FE -->|"GET /api/overview"| OV["总览聚合查询 · 固定只读 SQL<br/>KPI · 30 天趋势 · 选题对比 · 平台占比 · 异常清单"]
    OV --> DB
    FE -->|"POST /api/chat（只发问题）"| WS["③ 本地服务 web_server.py<br/>密钥只存服务端 · 转发 Dify<br/>SSE 原样流式透传"]
    WS -->|"POST /v1/chat-messages · streaming"| INTENT["④ Dify 工作流：意图识别 · LLM<br/>只输出 JSON：意图 + 是否需要 SOP"]
    INTENT --> PARSE["解析意图 JSON · 代码节点"]
    PARSE --> ROUTER{"三路意图分发"}

    ROUTER -->|"查数 / 做诊断"| GEN["Text-to-SQL · LLM<br/>表结构 + 指标口径 → 抽取 SQL"]
    GEN --> SAFE{"SQL 安全校验 · 代码节点<br/>仅允许 SELECT / WITH · 禁多语句与写操作<br/>补齐 LIMIT · 违规返回占位结果"}
    SAFE --> TOOL["SQL 查询工具（db_query）<br/>只读账号直连 MySQL"]
    TOOL --> DB[("MySQL · 自媒体复盘库<br/>accounts · contents<br/>content_metrics_daily · content_conversions")]
    TOOL --> SOPQ["构造 SOP 检索词 · 代码节点<br/>拼接异常现象与复盘关键词"]
    SOPQ --> KBSOP["知识检索：复盘 SOP · Top 4"]
    KBSOP --> ANALYZE["数据分析 + SOP + ECharts · LLM<br/>数据结论 + 修改动作 + 图表配置"]
    ANALYZE --> ANS3["回复节点（数据分析）"]

    ROUTER -->|"规则 / 口径问答"| RAGQ["改写 RAG 检索词 · 代码节点<br/>口语问题 → 补知识库术语（如加微信→线索 CTA）"]
    RAGQ --> KBRULE["知识检索：运营规则与指标口径 · Top 4"]
    KBRULE --> KBANS["知识库问答 · LLM<br/>回答并标注依据文档"]
    KBANS --> ANS2["回复节点（RAG）"]

    ROUTER -->|"其他 / 自我介绍"| CHAT["通用问答 · LLM"]
    CHAT --> ANS1["回复节点（通用问答）"]

    KBSOP -.-> KB[("Dify 知识库<br/>混合检索 + gte-rerank-v2<br/>指标口径 · 标题文案 · 复盘 SOP · 选题矩阵")]
    KBRULE -.-> KB

    ANS1 -->|"SSE：node_started / message / node_finished / workflow_finished"| RENDER
    ANS2 --> RENDER
    ANS3 --> RENDER
    RENDER["⑤ 前端流式渲染<br/>Markdown 排版 · 提取 echarts 配置画图<br/>三步依据取自真实节点执行记录<br/>SQL 与工作流节点收进「技术细节」折叠区"]

    classDef front fill:#fdf3ee,stroke:#f0562b,color:#1a1a18;
    classDef proxy fill:#eef1f6,stroke:#4a5d7e,color:#1a1a18;
    classDef data fill:#eef5f1,stroke:#1f4d3d,color:#1a1a18;
    classDef answer fill:#fff6e5,stroke:#d9a441,color:#1a1a18;
    class FE,RENDER,OV front;
    class WS,SAFE proxy;
    class DB,KB data;
    class ANS1,ANS2,ANS3,TOOL answer;
```

按编号读这张图就够了：

1. **网页工作台**：三个标签页——复盘总览（KPI、趋势、选题对比、平台占比、待改内容清单）、问 AI（流式回答 + 图表 + 依据）、内容体检（逐篇诊断）。总览页的每个数字都由 `GET /api/overview` 用固定只读 SQL 实时算出。
2. **本地服务**：只做两件事——把总览数据聚合给网页；把问题转发给 Dify 并把 SSE 原样流回浏览器。Dify 访问密钥只存在服务端 `web_server.env`，网页里拿不到。
3. **Dify 工作流（17 个节点）**：先由 LLM 判断意图并输出 JSON，再由代码节点解析、三路分发：
   - **查数 / 诊断**：Text-to-SQL 生成查询 → 代码节点做安全校验（只放行 SELECT/WITH、拦截写操作与多语句、自动补 LIMIT）→ 内置 `db_query` 工具用只读账号查 MySQL（失败自动重试 1 次并降级为失败提示，不中断流程）→ 把异常现象拼成 SOP 检索词 → 知识检索复盘 SOP（Top 4，节点级重排）→ LLM 输出"结论表格 + 修改动作 + ECharts 图表配置"；即使 SQL 被拦截或查库失败，也会带着占位结果继续走完，不会让流程报错。
   - **规则 / 口径问答**：代码节点先做检索词改写（把“没人加微信”“收藏多”这类口语补成“线索转化率 CTA”“收藏率”等知识库术语，命中症状词时再补 SOP 关键词）→ 知识检索（运营规则与指标口径）Top 4 → LLM 基于检索片段作答并标注依据；检索结果没覆盖的平台或做法，要求先声明“这部分知识库未覆盖”再给非知识库的通用建议。
   - **其他 / 自我介绍**：LLM 按"下一稿"的业务定位简短作答，并给出可以怎么问的例子。
4. **知识库**：4 份文档——`01_多平台推荐机制与指标口径`（各平台推荐权重、CTR/完读率/涨粉率等统一公式、健康度阈值）、`02_高点击标题与开头钩子指南`（三类标题公式、前 3 行钩子、标题党雷区）、`03_内容复盘分析SOP`（4 类异常场景决策树与标准输出模板）、`04_选题矩阵与发布时间建议`（4:4:2 选题配比、各平台黄金时段、一鱼多吃改写）——高质量索引 + `hybrid_search` + `gte-rerank-v2` 重排，两个知识检索节点均取 Top 4 并开启节点级重排。
5. **回到网页**：回答逐字出现、Markdown 排版；遇到 `echarts` 代码块直接渲染成可交互图表；右侧"这个结论是怎么得出的"三条依据来自真实的节点执行记录；SQL 和节点耗时放进默认折叠的「技术细节」。

更细的搭建步骤与逐节点提示词见 [`01-prd文档/dify_prompts_and_setup.md`](./01-prd文档/dify_prompts_and_setup.md)，产品文档见 [`01-prd文档/prd_1_mvp.md`](./01-prd文档/prd_1_mvp.md)，逐节点说明见 [`01-prd文档/工作流/工作流节点说明.md`](./01-prd文档/工作流/工作流节点说明.md)。

## 🚀 快速开始（本地）

### 0. 环境准备

- Docker 中运行的 Dify（用到 `langgenius/tongyi/tongyi` 模型与内置工具插件 `junjiem/db_query`）
- MySQL 8（默认 `127.0.0.1:3306`）
- Python 3.10+（只依赖标准库与 `pymysql`）

### 1. 建库并灌入模拟数据

```bash
mysql -uroot -p -e "CREATE DATABASE self_media_analytics DEFAULT CHARSET utf8mb4;"
mysql -uroot -p self_media_analytics < 02-数据库和知识库/Mysql数据/schema.sql
mysql -uroot -p self_media_analytics < 02-数据库和知识库/Mysql数据/mock_data.sql
```

> 也可以用 `python 02-数据库和知识库/Mysql数据/generate_mock_data.py` 重新生成一套带预设业务剧情的模拟数据：4 个平台账号、48 篇内容、近 30 天共 773 条按日指标、294 条转化记录。

### 2. 建只读账号

```sql
CREATE USER 'dify_reader'@'%' IDENTIFIED BY '请换一个只读密码';
GRANT SELECT ON self_media_analytics.* TO 'dify_reader'@'%';
FLUSH PRIVILEGES;
```

### 3. 建 Dify 知识库

1. 新建知识库，导入 `02-数据库和知识库/RAG知识库/` 下的 4 份 Markdown（文件名即文档名，Dify 里的文档名请与本地保持一致，引用来源才看得懂）：

| 文档 | 回答什么问题 | 里面写了什么 |
|---|---|---|
| `01_多平台推荐机制与指标口径.md` | “这个指标怎么算 / 多少算好 / 小红书和公众号看数据有什么区别？” | 四个平台的统一指标公式（CTR、完读率、互动率、涨粉率、线索率）、各平台推荐权重差异、健康度基准表 |
| `02_高点击标题与开头钩子指南.md` | “标题怎么改 / 开头怎么写才留人？” | 避坑型 / 数字实操型 / 反常识型三类标题公式、开头前 3 行钩子写法、标题党雷区 |
| `03_内容复盘分析SOP.md` | “数据异常了，下一步先改什么？” | 4 类异常场景的诊断决策树（高曝光低点击、高点击低完读、高互动低涨粉、高涨粉低线索）+ 标准复盘输出模板 |
| `04_选题矩阵与发布时间建议.md` | “下周发什么 / 几点发 / 一篇内容怎么分发四个平台？” | 4:4:2 选题配比、各平台黄金发布时段与避坑时段、一鱼多吃改写顺序 |
2. 索引方式选高质量（Embedding），召回设置：`hybrid_search` + `gte-rerank-v2` + `top_k = 8`（工作流内两个知识检索节点均取 Top 4 且开启节点级重排）；
3. 记下知识库名即可；工作流导入后在两个「知识检索」节点里重新选择这个知识库（导出文件里的知识库 ID 属于导出环境，换实例后无法直接解析）。

### 4. 导入并发布 Dify 工作流

在 Dify 导入 [`03-项目代码/self_media_analytics_dify_workflow.yml`](./03-项目代码/self_media_analytics_dify_workflow.yml)（已脱敏，最新 17 节点版），改以下四处后发布：

- **SQL 查询工具节点**：地址 `host.docker.internal`、端口 `3306`、账号 `dify_reader`、密码填第 2 步的密码、库名 `self_media_analytics`
- **两个知识检索节点**：重新选择你建好的知识库（导出的 DSL 里是原环境的知识库 ID，导入后需重选一次）
- **LLM 节点模型**：改成你环境里可用的模型（本项目实测 `qwen4-max`）
- 发布后在「访问 API」创建应用密钥，填进下一步的 `web_server.env`

### 5. 启动网页服务

```bash
git clone https://github.com/wanchenghhh/next-draft.git
cd next-draft
cp 03-项目代码/web_server.env.example 03-项目代码/web_server.env      # 填入 DIFY_APP_API_KEY
python 03-项目代码/web_server.py
```

打开 <http://127.0.0.1:8001>（也可以直接双击 `03-项目代码/启动下一稿.bat`）。总览数据直连 MySQL（只读账号在 `03-项目代码/sql_api.env`，被 `web_server.py` 读取）；"问 AI" 会真实调用 Dify 工作流。"问 AI" 之外的两个标签页、总览数字和图表都无需再起别的服务。

> **给局域网其他同学看**：`web_server.env` 里 `WEB_HOST=0.0.0.0`（默认）时，同一 Wi-Fi / 同一网段的设备可以用 `http://<你的局域网IP>:8001` 打开，启动日志会列出本机可用的局域网地址；只想本机访问就改成 `WEB_HOST=127.0.0.1`。开放期间网内设备都能调用 `/api/chat` 消耗 Dify 额度，演示完可改回。若开启了系统防火墙，需放行 TCP `8001` 入站。

`03-项目代码/sql_api.py` 是可选的备用链路：早期用 HTTP 请求节点调 8000 端口执行 SQL，现已换成 Dify 内置的 `db_query` 工具；想用 HTTP 方式时再启动它即可（`cp 03-项目代码/sql_api.env.example 03-项目代码/sql_api.env`）。

## 🧪 实测样例

真实 Dify 工作流 + 真实 MySQL 跑出来的结果（用时随模型与机器波动）：

| 提问 | 走的链路 | 结果 | 用时 |
|---|---|---|---|
| 小红书和公众号在内容诊断指标上有什么区别？高曝光低点击先改什么？ | 规则问答（RAG） | 命中《多平台推荐机制与指标口径》+《内容复盘分析 SOP》，答出 CTR 阈值与"先改标题、封面、前 10 字" | 约 10s |
| 我最近小红书笔记收藏挺多但几乎没人加我微信，问题一般出在哪？ | 规则问答（RAG，检索词改写） | 把“加微信/收藏多”补成“线索转化率 CTA/收藏率 + SOP 关键词”，命中《内容复盘分析 SOP》场景 4，给出“低门槛交付物 CTA”改法 | 约 12s |
| 近 30 天各选题标签的总阅读量和涨粉率对比，用柱状图展示 | 查数 → 图表 | 避坑清单涨粉率 4.03% 最高；ECharts JSON 合法 | 约 21s |
| 按日期统计近 30 天全部平台日总曝光量、日新增粉丝趋势，画折线图 | 查数 → 图表 | 30 天按日聚合，累计曝光 315,847、新增粉丝 965 | 约 24s |
| 各平台带来的总转化线索占比是多少？用饼图展示 | 查数 → 图表 | 小红书 65.74%、B站 13.15%、公众号 12.11%、知乎 9% | 约 12s |
| 找出近 30 天阅读量前 5 但完读率低于 30% 的内容，并结合复盘 SOP 给出优化建议 | 查数 + SOP 联动 | 找到 3 篇"标题夸大"内容，命中 SOP 场景 2，逐篇给出改标题 / 前置结论 / 拆段的动作 | 约 28s |

## 🗂 项目结构

```text
多平台复盘助手/
├─ 03-项目代码/                      # 产品代码（进 Git 仓库）
│  ├─ web/index.html                # 单页工作台（编辑部批注台 · 一页到底）：首页页头与首屏 / 复盘总览 / 问 AI / 内容体检
│  ├─ web_server.py                 # 本地服务：/api/overview、/api/chat（代理 Dify，SSE 透传）、/deck（产品汇报）
│  ├─ sql_api.py                    # 可选：只读 SQL HTTP 接口（备用链路）
│  ├─ self_media_analytics_dify_workflow.yml  # Dify 工作流 DSL（17 节点，最新导出、已脱敏）
│  ├─ web_server.env(.example)      # Dify 地址 / 密钥 / 端口
│  ├─ sql_api.env(.example)         # MySQL 只读账号（web_server.py 也读它）
│  └─ 启动下一稿.bat                  # 一键启动本地服务并打开 8001
├─ 01-prd文档/                       # 文档与图标
│  ├─ prd_1_mvp.md                 # PRD（v1.3，与当前线上 17 节点工作流对齐）
│  ├─ dify_prompts_and_setup.md     # 部署、联调与逐节点配置说明
│  ├─ 下一稿_产品汇报_编辑部版.html    # 10 页翻页汇报（/deck 直接读取这一份）
│  ├─ 下一稿.docx                    # 早期产品讲解稿（保留，含旧路径描述）
│  ├─ 工作流/                        # 工作流节点说明.md
│  ├─ 验收记录/                      # 5 条提问的执行记录与回答
│  └─ 品牌图标/                      # SVG / 多尺寸 PNG / favicon.ico / 预览图
├─ 02-数据库和知识库/
│  ├─ RAG知识库/                     # 4 份文档：指标口径 / 标题钩子 / 复盘 SOP / 选题排期
│  └─ Mysql数据/                     # schema.sql + mock_data.sql + generate_mock_data.py（造数脚本）
├─ 00-小组汇报摸鱼流/                 # 小组汇报资料（另一个项目，仅本地）
├─ deploy/                            # Vercel 线上演示版（独立部署包：静态前端 + 快照接口 + 可选的 Dify 代理）
│  ├─ public/index.html              # 复制自 03-项目代码/web/index.html
│  ├─ public/deck.html               # 复制自 01-prd文档/下一稿_产品汇报_编辑部版.html
│  ├─ api/overview.js                # GET /api/overview → data/overview.json（本地库快照）
│  ├─ api/chat.js                    # POST /api/chat → 配置 DIFY_BASE_URL 后透传 SSE，否则 503 提示
│  └─ data/overview.json             # 总览快照（由本地 /api/overview 导出）
├─ README.md
└─ LICENSE
```

> Git 仓库只提交产品代码（`03-项目代码/`）、线上演示版（`deploy/`）和 README；`01-prd文档/`、`02-数据库和知识库/`、`00-小组汇报摸鱼流/` 等资料只留在本地（见 `.gitignore`）。

## 🛠 常见问题

- **局域网 IP 打不开（127.0.0.1 能开、`192.168.x.x` 打不开）**：确认 `web_server.env` 的 `WEB_HOST=0.0.0.0` 并重启了 `web_server.py`；确认同事和设备在同一 Wi-Fi / 同一网段；Windows 防火墙开启时需放行 TCP 8001 入站（公用网络可执行 `netsh advfirewall firewall add rule name="next-draft-8001" dir=in action=allow protocol=TCP localport=8001`，需管理员权限）。
- **问 AI 一直转圈 / 连接失败**：确认 `web_server.py` 在运行、`web_server.env` 里填的是你自己 Dify 应用的密钥，且 Dify 处于启动状态。
- **图表没画出来**：确认回答里有 `echarts` 代码块且是合法 JSON；页面通过 CDN 加载 ECharts、marked、Tailwind，离线环境需改成自己托管。
- **总览页报错 / 空白**：检查 `03-项目代码/sql_api.env` 里的 `DB_USER` / `DB_PASSWORD` / `DB_NAME` 是否与实际一致（总览查询用只读账号即可）。
- **SQL 查询工具报错**：Dify 在容器里，访问宿主机 MySQL 要用 `host.docker.internal`，并确认 MySQL 允许该账号远程连接、3306 端口已放行。
- **回答里出现"该问题未通过安全校验"**：说明模型写的 SQL 被代码节点拦下了（非只读语句、多语句等），这属于预期保护；换个问法或看「技术细节」里的原始 SQL。
- **回答里出现"查询未成功"**：说明 `SQL查询` 工具节点重试后仍失败（MySQL 不可达或只读账号配置有误），工作流已降级为失败提示并正常结束（`partial-succeeded`）；检查数据库连接后重新提问即可。
- **回答里出现"知识库未检索到相关依据"或"这部分知识库未覆盖"**：属于预期行为——知识库只有四个平台（公众号/小红书/知乎/B站）的规则文档，问抖音等其他平台或文档没写的操作时，模型会先声明边界，再给标了“非知识库依据”的通用建议。

## 🗺 Roadmap

- [ ] 导入各平台真实导出数据（CSV / 开放接口），替代模拟数据
- [ ] 定时生成每周复盘报告，推送到飞书 / 企微
- [ ] 多账号、多业务线切换
- [ ] 复盘报告导出为 PDF / 长图
- [ ] 登录态与团队协作

## 📄 License

[MIT](./LICENSE)

> 模拟数据均为虚构；工作流会查询数据库，请务必使用只读账号并做最小权限控制。
