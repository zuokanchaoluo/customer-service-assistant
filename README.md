# 智能客服助手

面向电商场景的中文客服演示项目。它用对话收集订单、物流和售后所需的信息，通过业务流程执行查询或更新，并在同一页面展示流程历史、槽位和事件。用订单列表里的快捷按钮，可以在同一轮对话中连续查看多笔订单。

![智能客服助手首页和会话调试面板](docs/images/chat-home.jpg)

## 功能

| 场景 | 体验方式 | 结果 |
| --- | --- | --- |
| 查订单 | 发送「查询我的订单」，依次点选同一列表中的两笔订单 | 返回订单明细、金额、演示收货信息和最近物流 |
| 查物流 | 发送「查询物流」，选择已发货订单 | 返回该订单的物流轨迹 |
| 查支持的快递 | 发送「支持哪些快递公司」 | 从 MySQL 读取演示快递公司 |
| 申请售后 | 发送「申请售后」，选择订单、类型并填写原因 | 支持仅退款、退货退款和换货。符合条件的申请写入「审核中」 |
| 修改收货信息、取消订单 | 发送「修改收货信息」或「取消订单」，按提示操作 | 将确认后的操作应用到满足当前流程条件的订单 |
| 商品知识问答 | 例如「示例轻量无线鼠标有什么特点？」 | 结合 Neo4j 商品关系和图检索生成答案 |
| 会话调试 | 打开右侧面板的「流程」「槽位」「事件」或「会话数据」 | 查看当前状态和流程执行记录 |

## 界面截图

下图均截自实际运行的本地页面。订单、商品、联系人、联系方式和地址由演示脚本生成。

### 连续查询订单

![同一个订单列表支持连续查看不同订单](docs/images/order-lookup.jpg)

### 售后申请

![选择售后类型并进入申请原因步骤](docs/images/after-sales.jpg)

## 快速启动

准备 Docker Desktop 或带 Compose v2 的 Docker Engine。Windows 使用 Linux 容器。首次构建需要访问镜像和 Python 软件包下载源。初次初始化约 400 MB 的中文嵌入模型，耗时取决于网络和设备。

### 1. 获取代码并准备配置

Windows PowerShell：

```powershell
git clone https://github.com/zuokanchaoluo/customer-service-assistant.git
Set-Location customer-service-assistant
Copy-Item .env.example .env
```

macOS 或 Linux：

```bash
git clone https://github.com/zuokanchaoluo/customer-service-assistant.git
cd customer-service-assistant
cp .env.example .env
```

编辑仓库根目录的 `.env`。给 MySQL 应用账户、MySQL 管理员和 Neo4j 分别设置本机专用密码。为便于在连接配置中使用，密码可用长度充足的随机字母、数字和下划线组合。将已开通的阿里云百炼 API 密钥填入 `DASHSCOPE_API_KEY`，使自然语言理解和知识问答可用。

| 变量 | 用途 | 示例文件中的值 |
| --- | --- | --- |
| `MYSQL_PASSWORD` | 应用访问 MySQL 的密码 | 留空，启动前填写 |
| `MYSQL_ROOT_PASSWORD` | MySQL 管理员密码 | 留空，启动前填写 |
| `NEO4J_PASSWORD` | Neo4j 本机账户密码 | 留空，启动前填写，至少 8 字符 |
| `DASHSCOPE_API_KEY` | 通义千问模型 API 密钥 | 留空，启动前填写 |
| `APP_PORT` | 页面在宿主机上的端口 | `5006` |
| `EMBEDDING_MODEL` | Sentence Transformers 模型标识或容器内模型目录 | `BAAI/bge-base-zh-v1.5` |

### 2. 启动服务

```bash
docker compose up -d --build
docker compose ps -a
```

`initialize` 会创建 MySQL 表和演示记录，在 Neo4j 中建立商品图谱，并创建向量与全文索引。它成功结束后，`app` 会启动。首次运行可以用下面的命令查看进度。

```bash
docker compose logs -f initialize app
```

| 地址 | 用途 |
| --- | --- |
| [http://127.0.0.1:5006/inspect](http://127.0.0.1:5006/inspect) | 聊天和会话调试 |
| [http://127.0.0.1:5006/health](http://127.0.0.1:5006/health) | 服务就绪检查，`agent_ready` 为 `true` 时可用 |
| [http://127.0.0.1:5006/docs](http://127.0.0.1:5006/docs) | FastAPI 接口文档 |

如修改了 `APP_PORT`，访问地址中的端口也一起替换。默认仅在宿主机回环地址上开放页面。`/inspect` 支持自由切换演示账户并查看调试状态，接入真实用户前需配置服务认证并限制调试入口。

### 3. 体验演示数据

默认用户 ID 为 `1001`。页面顶部也可切换到 `1002`，两者使用各自的演示订单。

| 订单 | 初始状态 | 适用场景 |
| --- | --- | --- |
| `DEMO-ORDER-01` | 已签收 | 查询和售后 |
| `DEMO-ORDER-02` | 已发货 | 查询和物流 |
| `DEMO-ORDER-03` | 待发货 | 查询、修改收货信息和取消 |
| `DEMO-ORDER-04` | 已签收 | 切换到演示用户 `1002` 后查询 |

售后会复核账户归属、订单状态和 7 天期限。示例签收时间相对数据库首次初始化生成。成功提交后，订单转为「售后中」。申请和订单更新使用同一数据库事务，并阻止重复提交。

### 4. 停止和维护

```bash
docker compose down
```

此命令停止容器并保留命名卷。修改代码后可再次执行 `docker compose up -d --build`。如需恢复一份全新的演示数据，可以在确认用的都是演示数据以后执行 `docker compose down -v` 再启动。这个操作会清空项目的 MySQL、Neo4j 和模型缓存卷。

## 架构

```mermaid
flowchart LR
    UI["浏览器聊天与会话调试"] --> WS["FastAPI / WebSocket"]
    WS --> Agent["LangGraph 对话编排"]
    Agent --> LLM["通义千问理解与命令生成"]
    Agent --> Flow["YAML 流程与槽位"]
    Flow --> Actions["Python 业务动作"]
    Actions --> MySQL["MySQL 订单、物流与售后"]
    Agent --> GraphRAG["商品图检索"]
    GraphRAG --> Neo4j["Neo4j 全文与向量索引"]
```

- 订单、物流和售后通过可配置的 Flow 组织。Agent 将按钮选择或自然语言转换为命令，再按当前步骤校验和执行。
- 订单列表里的查询按钮绑定了查询流程和订单 ID，流程结束后可从同一列表继续查看其他订单。
- GraphRAG 使用 BGE 中文嵌入和 Neo4j 图关系。动态知识问答需要可用的百炼密钥。默认模型参考 [BAAI 模型卡](https://huggingface.co/BAAI/bge-base-zh-v1.5)。
- 浏览器通过 WebSocket 收发消息，并在处理期间显示等待状态。默认使用内存会话存储，应用重启后聊天状态会重新开始。业务数据保留在数据库卷中。

## 目录结构

```text
customer-service-assistant/
├── support_assistant/        对话引擎、命令解析、流程策略、Web 服务和页面
├── demo/
│   ├── actions/              查询订单与物流、变更订单、提交售后
│   ├── addons/               演示数据库与图谱初始化、GraphRAG 和索引
│   ├── data/flows/           业务流程 YAML
│   ├── domain/               槽位、回复模板和动作声明
│   ├── config.yml            对话管线与策略
│   └── endpoints.yml         模型、Neo4j 和 MySQL 的环境变量引用
├── docs/images/              从实际页面截取的演示图片
├── .env.example              无凭据的配置模板
├── compose.yaml              应用与数据库编排
├── Dockerfile                应用镜像
└── requirements.txt          Python 依赖
```

## 改动验证

1. 打开 `/inspect`，查询「支持哪些快递公司」，确认出现示例快递。
2. 查询「查询我的订单」，在同一列表点选 `DEMO-ORDER-01` 和 `DEMO-ORDER-02`，确认各自返回对应详情。
3. 输入「申请售后」，选择签收订单和一种售后类型，提交任意演示原因。确认回复显示「审核中」。在新对话再次查询该笔订单，检查订单和售后状态。
4. 输入「示例轻量无线鼠标有什么特点？」，核对回复是否引用演示图谱中的「静音按键」。该测试需要能调用通义千问。

## 常见问题

| 现象 | 排查方式 |
| --- | --- |
| 页面打不开 | 执行 `docker compose ps -a`。确认初始化服务已正常退出、`app` 为 `healthy`，并检查 `APP_PORT` 是否已经被其他应用占用 |
| 初始化较久 | 查看 `docker compose logs initialize`。首次会下载 BGE 模型并构建 Neo4j 索引，后续可复用模型缓存卷 |
| 自然语言没有回复 | 核对密钥、百炼模型权限和容器网络。准确的预置短语与订单按钮走确定性流程，主要用于区分模型调用与数据库故障 |
| 没有符合条件的售后订单 | 检查账户、签收时间和订单状态。示例数据会随时间超过 7 天期限 |
| 修改密码后数据库连不上 | 已初始化的数据库卷保留原密码。需要在数据库中变更账户密码，或对纯演示环境按上面的重置步骤初始化新卷 |

## 来源和数据

对话框架和初始电商流程源自尚硅谷智能客服教学示例。原对话框架的安装配置标注了 MIT。这个版本保留来源说明，并包含目录改名、亮色调试界面、Docker 部署、售后修复、重复订单查询修复和虚构演示数据。

仓库使用 `.env.example` 说明环境变量。真实密钥、本机连接配置、原始课程资料、原业务备份、运行日志和模型权重保存在发布内容之外。
