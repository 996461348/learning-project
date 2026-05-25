# 本机团队部署指南

同一局域网内多人共用**一台** Postgres（共享记忆库），各自 Cursor / Claude Code 通过 MCP / CLI 读写。

## 角色分工

| 角色 | 机器 | 做什么 |
|------|------|--------|
| **记忆库主机** | 一台常开 PC / NAS | 跑 `docker compose`，暴露 `5432` |
| **开发者** | 各笔记本 | 克隆仓库、跑 `setup`，`.env` 里 `PG_HOST` 指向主机 IP |

## 1. 记忆库主机（一次性）

```powershell
cd C:\path\to\shared-memory-mvp
.\scripts\setup.ps1
```

确认健康：

```powershell
.\.venv\Scripts\python.exe servers\memory_cli.py health
```

记下 `team_profile` 字段（如 `local:1024:intfloat/multilingual-e5-large`），**全队 `.env` 必须一致**。

### 防火墙

- Windows：入站规则放行 **TCP 5432**（仅内网网段）
- Docker 已映射 `5432:5432`，无需改 compose

## 2. 开发者机器

```powershell
git clone https://github.com/996461348/shared-memory-mvp.git
cd shared-memory-mvp
.\scripts\setup.ps1 -SkipDocker
```

编辑 `.env`（与主机对齐）：

```env
PG_HOST=192.168.1.100
PG_PASSWORD=memory_dev
EMBEDDER_MODE=local
EMBED_DIM=1024
FASTEMBED_MODEL=intfloat/multilingual-e5-large
RERANK_ENABLED=false
```

然后：

```powershell
.\.venv\Scripts\python.exe scripts\init_db.py
.\.venv\Scripts\python.exe scripts\demo_validation.py
```

## 3. Cursor

仓库内已含 `.cursor/mcp.json`。**重启 Cursor** 后应看到 MCP `shared-memory`。

若 MCP 红灯：在项目根执行 `.\scripts\run_mcp.ps1` 看报错；多为 Postgres 未启动或 `.env` 中 `PG_HOST` 错误。

## 4. Claude Code

```powershell
.\.venv\Scripts\python.exe servers\memory_cli.py search "认证" 5 --project YourRepo
```

## 5. 全队契约

- 写入必须带 `project`（仓库名）、`kind`、`source` —— 见 [MEMORY_CONTRACT.md](MEMORY_CONTRACT.md)
- **禁止**每人改 `EMBED_DIM` / `EMBEDDER_MODE` 而不重置库
- 换嵌入配置后：主机执行 `python scripts/reset_db.py`，全队重新 `init_db` + 重灌记忆

## 6. 故障排查

| 现象 | 处理 |
|------|------|
| `connection refused` | 检查主机 Docker、`PG_HOST`、防火墙 |
| `Embedding unavailable` | `EMBEDDER_MODE=local` 首次需下载模型；或暂用 `hash` 仅测链路 |
| 搜不到同事写的记忆 | 核对 `project` 名、`EMBED_DIM` 是否与主机一致 |
| MCP 无工具 | 重启 Cursor；确认打开的是本仓库根目录 |

```powershell
.\.venv\Scripts\python.exe scripts\self_check.py
docker compose -f docker/docker-compose.yml ps
```
