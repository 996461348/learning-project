# shared-memory-mvp

**编码 Agent 共享记忆**（学习/实验项目）

> **一份记忆，多个 Agent 共用** —— Cursor 与 Claude Code 读写**同一** Postgres + pgvector 库；不再把 bug 根因、架构决策锁死在某个聊天窗口里。

为 **Cursor、Claude Code** 等编码 Agent 补充可检索的**项目级共享技术记忆**（bug 根因、架构决策、模块约束、API 契约）。

| 谁写入 | 谁可读 | 存储 |
|--------|--------|------|
| Cursor（MCP `memory_save`） | Claude Code（CLI `search`） | 同一 `technical_docs` |
| Claude Code（CLI `save`） | Cursor（MCP `memory_search`） | 同一嵌入索引 |

Phase 1+：**共享记忆** + **Neo4j 图扩展**（MCP + CLI → Postgres + Neo4j）；无生产级后台巩固进程。

| Agent 入口 | 共享记忆工具 |
|------------|----------------|
| Cursor | MCP：`memory_search` / `memory_save` / `memory_consolidate` / `memory_graph_expand` / `memory_health` |
| Claude Code | CLI：`search` / `save` / `consolidate` / `graph-expand` / `health` |

架构、工作流、待改进见 [docs/CODING_MEMORY_OVERVIEW.md](docs/CODING_MEMORY_OVERVIEW.md)。

## 快速开始（一键）

```powershell
cd c:\Users\zfy\Desktop\shared-memory-mvp
.\scripts\setup.ps1
```

等价于：创建 venv → 安装依赖 → 复制 `.env` → 启动 Docker Postgres → `init_db` → 自检 → 健康探测。

手动步骤见下方；**本机团队多人共用一台库**见 [docs/LOCAL_TEAM_SETUP.md](docs/LOCAL_TEAM_SETUP.md)。

<details>
<summary>手动安装</summary>

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements-dev.txt
copy .env.example .env

docker compose -f docker/docker-compose.yml up -d
python scripts/init_db.py
python scripts/self_check.py
pytest tests/ -v
python scripts/demo_validation.py
```

</details>

## API 嵌入（共享记忆语义检索推荐）

```env
EMBEDDER_MODE=api
EMBED_DIM=4096
EMBED_API_BASE=https://api.siliconflow.cn/v1
EMBED_MODEL=Qwen/Qwen3-VL-Embedding-8B
EMBED_API_KEY=your-api-key
```

切换嵌入维度后：`python scripts/reset_db.py`（**所有 Agent 需共用同一 `EMBED_DIM`**，否则共享检索失效）

## 共享记忆常用命令

```powershell
# Cursor 用 MCP；Claude Code 用 CLI —— 操作的是同一库
python servers/memory_cli.py health
python servers/memory_cli.py search "query" 5 --project MyRepo --kind bugfix
python servers/memory_cli.py save "fact" "{\"source\":\"claude_code\",\"project\":\"MyRepo\",\"topics\":[\"auth\"],\"kind\":\"bugfix\"}"
python servers/memory_cli.py consolidate MyRepo auth
```

## 文档

- [docs/LOCAL_TEAM_SETUP.md](docs/LOCAL_TEAM_SETUP.md) — **本机团队**：一台 Postgres，多人 MCP/CLI
- [docs/CODING_MEMORY_OVERVIEW.md](docs/CODING_MEMORY_OVERVIEW.md) — **共享记忆**架构、Agent 工作流、路线图
- [docs/MEMORY_CONTRACT.md](docs/MEMORY_CONTRACT.md) — 跨 Agent 统一写入/检索契约
- [docs/SELF_CHECK.md](docs/SELF_CHECK.md) — 自检与共享记忆相关限制

## 目录结构

```
memory_core/     # 共享记忆：嵌入、存储、检索
servers/         # MCP（Cursor）+ CLI（Claude Code）→ 同一库
docker/          # Postgres
scripts/         # init_db, self_check, consolidate_topics, demo
tests/
.cursor/         # MCP + Agent 规则（先搜共享记忆再改码）
```
