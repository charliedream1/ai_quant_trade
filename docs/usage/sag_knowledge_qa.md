# SAG2 知识库与单文档问答

## 选择检索范围

打开「知识库问答」后选择整个知识库、当前会话的资料，或指定一份文档。选择 SAG2、证据筛选方法和轮数。点击「准备 SAG2 本地索引」可提前生成索引，提问时也会为当前范围准备索引。总轮数包含首轮 BM25 召回。

## C 版排序与 Python 回退

软件包附带上游 C 排序扩展源码和适配后的 Python 检索代码。Windows 在可用 `cl` 的 Visual Studio 开发者终端构建。Linux 使用 `cc`。在应用的 Python 环境执行：

```console
python -m src.knowledge.sag2_source.native_rank
```

可用 `--compiler gcc` 或 `--compiler clang` 选择编译器。扩展保存在 `ALL_IN_ONE_TOOLS_DIR` 指定的工具目录下，默认使用 `.tools`。系统优先加载 C，扩展缺失、加载失败或查询失败时自动通过 Python 使用 SQLite FTS5 的 BM25。两条路径共用索引。将 `KB_SAG2_RANK_BACKEND=python` 写入启动进程环境可直接使用 Python。

## 选择证据筛选方法

自动模式按 JEV、重排、向量相似度及 BM25 尝试。也可显式选择。JEV 使用 `KB_JEV_BASE_URL`、`KB_JEV_MODEL` 和可选的 `KB_JEV_API_KEY`。向量和重排服务各用其对应的本地环境变量。建索引时在本地处理文档。提问时外部筛选服务只能收到当前范围内获准的候选。

## 查看引用与接口

点击引用可打开原文和片段。接口 `POST /api/v1/kb/sag2/index` 准备索引，`POST /api/v1/kb/qa` 可选择 `retrieval_backend=sag2`。查看 `rank_backend` 与 `rank_fallback_reason`，确认实际排序路径。zvec-grep 仍可通过 `retrieval_backend=local` 使用。[知识库操作](knowledge.md) · [检索原理](../principles/knowledge_retrieval.md)
