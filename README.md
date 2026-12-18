# 企业知识中台

Vue 3 + Element Plus + FastAPI 的企业知识检索与 RAG 平台。当前版本提供 SQLite 零配置开发模式；生产适配 MySQL、Elasticsearch、Redis、MinIO 和 OpenAI-compatible 模型服务。**仓库已内置 DeepSeek Harness 接入代码（direct / harness 双模式），服务器运行时通过环境变量注入 SDK、模型地址与密钥，不包含 JDK / Neo4j 安装包 / 运行缓存 / .env。**。

## 已实现

- 账号密码登录、JWT 会话和管理员用户管理；
- 文档上传、SHA-256 去重、异步处理状态、文本/Markdown 切片和资产管理；
- 本地关键词检索、同步问答与 SSE 流式问答；
- SQL 节点/边图谱、有界 BFS、人工编辑与节点合并接口；
- 系统应用中心；
- MySQL/ES/Redis/MinIO 容器与 ES CJK mapping 配置。
- **Harness 接入层（providers/harness.py、models.py、backend/harness/README.md）**：默认保留 direct 模式（直连 OpenAI 兼容接口），可切换 KH_MODEL_RUNTIME=harness 走 Harness 轨迹调用；适配 local-openai / 自定义 Provider，兼容流式、工具调用与 Embedding 独立接口；
已接入 OpenAI 兼容对话/Embedding、Elasticsearch 混合查询、MinIO 对象存储和 Celery 任务入口。**默认仍使用 filesystem + local search + background task，填充外部服务即可运行。**

当前已接入 OpenAI-compatible 对话/Embedding、Elasticsearch 混合查询、MinIO 对象存储和 Celery 任务入口。默认仍使用 `filesystem + local search + background task`，无需外部服务即可运行。

## 本地启动
当前 Git 仓库仅包含 Harness 代码与配置示例，已排除：JDK、Neo4j 安装包、Harness 运行缓存、.env 密钥配置。
服务器部署需额外准备：Harness SDK（按 backend/harness/README.md 安装）、模型服务地址（KH_LLM_BASE_URL）、API Key（或 local-openai 占位）、KH_MODEL_RUNTIME=harness|direct 等环境变量。
推荐：内网部署 Harness + 本地 Qwen（OpenAI 兼容），避免公网暴露模型。

要求：Python 3.10+、Node.js 20+。

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
cp .env.example .env
uvicorn app.main:app --reload
```

另一个终端：

```bash
cd frontend
npm install
npm run dev
```

打开 `http://localhost:5173`，开发账号为 `admin / Admin@123`。首次启动会自动创建 SQLite 表和演示数据。生产环境必须修改 `KH_SECRET_KEY` 和初始管理员密码。

API 文档：`http://localhost:8000/docs`；健康检查：`http://localhost:8000/health/ready`。

## 生产依赖

```bash
docker compose -f deploy/docker-compose.local.yml up -d
```

生产参数通过 `KH_` 前缀环境变量注入。不要把模型密钥、MinIO 密钥或数据库密码提交到仓库。

启用生产能力的核心参数：

```env
KH_OBJECT_STORE=minio
KH_SEARCH_BACKEND=elasticsearch
KH_TASK_MODE=celery
KH_MODEL_ENABLED=true
KH_DATABASE_URL=mysql+pymysql://knowledge:password@localhost:3306/knowledge
```

初始化 ES 索引后创建别名：

```bash
curl -X PUT http://localhost:9200/kh_chunks_v1 \
  -H 'Content-Type: application/json' \
  --data-binary @deploy/elasticsearch/chunks-index.json
curl -X POST http://localhost:9200/_aliases \
  -H 'Content-Type: application/json' \
  -d '{"actions":[{"add":{"index":"kh_chunks_v1","alias":"kh_chunks_current"}}]}'
```

Celery Worker：

```bash
cd backend
.venv/bin/celery -A app.tasks.celery_app.celery_app worker -l info
```
