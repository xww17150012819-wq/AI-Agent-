# DeepSeek Harness 接入

知识中台的生成式任务统一通过 DeepSeek Harness Python SDK 执行。FastAPI 在应用生命周期内维护一个 Runtime，业务代码只依赖 `ModelRuntime` 接口。

## 初始化

1. 安装 Harness 可选依赖：`pip install -e '.[harness]'`。
2. 将 `harness/cordis.patch.yml.example` 复制为 `<KH_HARNESS_DSH_HOME>/cordis.patch.yml`。
3. 确认配置中的 `local-openai` 和 `qwen4-35b-a3b` 与本地模型服务一致。
4. 设置 `KH_MODEL_RUNTIME=harness` 后启动 FastAPI。

生产环境不得切换为 `direct`。`direct` 仅用于本地诊断。Harness Workspace 应使用空目录；应用传给 Harness 的提示明确禁止终端、文件和浏览器工具。

## Embedding

DeepSeek Harness 当前公开的 Agent SDK 没有 embedding 操作，因此向量生成通过隔离的 `EmbeddingGateway` 访问 `KH_EMBEDDING_BASE_URL`。该路径不参与聊天、图谱抽取或答案生成。
