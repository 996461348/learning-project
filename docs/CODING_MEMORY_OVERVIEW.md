# Agent 编码共享记忆 — 概览

> **定位**：**学习/实验项目**，探索「多 Agent + **同一份共享记忆**」的最小可行形态  
> **核心价值 — 共享记忆**：**Cursor 写入、Claude Code 能搜到；Claude Code 写入、Cursor 也能搜到。** 所有 Agent 读写**同一套**本地 Postgres 库，而不是各自会话里的私有上下文。  
> **目的**：用共享记忆补充 Agent 的**项目级技术知识**（bug 根因、架构决策、模块约束、API 契约），让改码前先检索、做完后再沉淀。

`shared-memory-mvp` = **编码 Agent 的共享记忆层**：本地 **Postgres + pgvector**（语义检索）+ **Neo4j**（实体关系图），经 MCP / CLI 统一暴露检索、写入、巩固与图扩展工具。  
不是通用聊天记忆，也不替 Agent 写代码；它只做一件事——**让记忆在 Agent 之间真正共享，并能沿实体/符号关系扩展召回**。

---

## 共享记忆是什么

| 对比 | 各 Agent 自带上下文 | **本项目的共享记忆** |
|------|---------------------|----------------------|
| 存储位置 | 单次聊天 / 各工具私有 | **一份**本地 `technical_docs` 表 + Neo4j 图 |
| 跨工具 | Cursor 与 Claude Code **互不可见** | **写入即共享**，换工具仍能 `search` |
| 跨会话 | 新开会话常「失忆」 | 记忆持久，下次任务先 `memory_search` |
| 写入方 | 仅当前窗口 | `source: cursor` / `claude_code` 均可写，**读时不分来源** |
| 关系推理 | 只能靠语义相似 | **Neo4j** 沿 `entities` / `symbols` / `refs` 多跳关联 |

```text
  Cursor Agent ──save──┐
                       ├──►  Postgres（正文 + 向量） ◄──search── 任意 Agent
  Claude Code Agent ──save──┘         │
                                      │ 同步
                                      ▼
                               Neo4j（实体/符号/文件/主题图）
```

**共享**的关键：`project` + 统一 metadata 契约 + 同一嵌入空间 + 图节点与 Postgres 记忆 id 对齐。只要 Agent 遵守 [MEMORY_CONTRACT.md](MEMORY_CONTRACT.md)，存进去的事实就能被**其他 Agent、其他会话**语义检索到，并可通过图找到**共享同一实体**的其它记忆。

---

## 为什么 Agent 需要共享记忆

单 Agent、单会话往往「失忆」；换工具后更是从零开始。  
而真正影响改码质量的信息，很少完整写在代码里：

| Agent 常遇到的问题 | 记忆层能补什么 |
|--------------------|----------------|
| 重复排查同一个 401、连接池、缓存误用 | 已确认的 `bugfix` 根因与勿做事项 |
| 违反「不要直连 Redis」等隐性规则 | `decision` / `constraint` |
| 改错目录（如动了 `legacy/*`） | `refs`、`symbols`、模块禁区 |
| 客户端漏字段、错误码对不上 | `api_contract` |
| 只记得 JWT bug，漏掉同实体的架构决策 | **图扩展**：共享 `JWT` 实体的其它记忆 |
| Prompt 塞不下整段项目史 | 按任务检索 Top-K，再注入 Agent 上下文 |

本项目把这些信息存成 **结构化共享记忆**，供任意接入的 Agent **先搜再改、做完再存**——**写一次，全员可查**。

---

## 项目架构（Agent 视角）

```mermaid
flowchart TB
  subgraph agents [编码 Agent]
    Cursor[Cursor Agent + MCP]
    Claude[Claude Code Agent + CLI]
  end

  subgraph app [shared-memory-mvp]
    MCP[memory_mcp.py]
    CLI[memory_cli.py]
    Core[memory_core 检索/写入]
    Graph[memory_core/graph Neo4j]
    Embed[嵌入 local / api / hash]
  end

  subgraph db [共享记忆库]
    PG[(Postgres + pgvector)]
    Neo[(Neo4j 实体图)]
    Topics[topic_summaries]
  end

  Cursor -->|memory_search / save / graph_expand| MCP
  Claude -->|search / save / graph-expand| CLI
  MCP --> Core
  CLI --> Core
  Core --> Embed
  Core --> PG
  Core --> Graph
  Graph --> Neo
  PG --> Topics
```

### 组件与 Agent 的关系

| 组件 | Agent 如何使用 |
|------|----------------|
| `servers/memory_mcp.py` | Cursor：`memory_search`、`memory_save`、`memory_consolidate`、`memory_graph_expand`、`memory_health` |
| `servers/memory_cli.py` | Claude Code：`search` / `save` / `consolidate` / `graph-expand` / `health` |
| `memory_core/search.py` | Hybrid 检索 + rerank + **图邻居合并**（`search_modes` 含 `graph`） |
| `memory_core/store.py` | 写入 Postgres 后 **同步 Neo4j**（`graph_sync` 字段） |
| `memory_core/graph/` | `sync` 建图、`query` 多跳扩展、`normalize` 实体名归一 |
| `memory_core/summaries.py` | 同主题多条记忆巩固为摘要 |
| `docs/MEMORY_CONTRACT.md` | **Agent 与人都应遵守**的保存/检索契约 |

---

## Neo4j 图记忆（方案 B · 已实现）

### 图模型

| 节点 | 来源 | 说明 |
|------|------|------|
| `Project` | `metadata.project` | 仓库边界 |
| `Memory` | `technical_docs.id` | 与 Postgres 主键一致 |
| `Entity` | `metadata.entities[]` | 如 `JWT`、`CacheService` |
| `Symbol` | `metadata.symbols[]` | 如 `JwtService.verify` |
| `File` | `metadata.refs[]` 解析路径 | 如 `src/auth/jwt.py` |
| `Topic` | `metadata.topics[]` | 如 `auth` |

| 边 | 含义 |
|----|------|
| `HAS_MEMORY` | Project → Memory |
| `MENTIONS` | Memory → Entity / Symbol / File / Topic |
| `DEFINED_IN` | Symbol → File（同条记忆内推断） |

### 写入时同步

`memory_save` 成功后调用 `sync_memory_to_graph`：

- Neo4j 不可达：**Postgres 仍成功**，`warnings` 提示仅向量库可用  
- 返回体含 `graph_sync: { status, nodes }`  

**务必填写** `entities` / `symbols` / `refs`，否则图退化为孤立点，扩展无效。

### 检索时扩展

1. **自动（默认开启）**：`memory_search` 在向量 Top-K 后，沿共享实体 **1 跳**拉邻居，合并进 `results`（`via_graph: true`，可选 `graph_reason: shared Entity:JWT`）。  
2. **显式**：`memory_graph_expand` / `graph-expand` —— 按 `memory_id` 或 `symbol` 扩展。

```powershell
python servers/memory_cli.py graph-expand MyRepo --symbol JwtService.verify
python servers/memory_cli.py graph-expand MyRepo --memory-id 42 --depth 1
```

### 运维命令

```powershell
docker compose -f docker/docker-compose.yml up -d
python scripts/init_neo4j.py          # 约束 + 等待就绪
python scripts/init_neo4j.py --rebuild # 从 Postgres 全量重建图
python scripts/demo_graph_validation.py
```

本机团队部署见 [LOCAL_TEAM_SETUP.md](LOCAL_TEAM_SETUP.md)。环境变量见 `.env.example` 中 `NEO4J_*`、`GRAPH_*`。

---

## Agent 应记住什么（`kind`）

只保存对**后续 Agent 改码**有直接帮助的四类事实：

| `kind` | Agent 何时写入 | 例子 |
|--------|----------------|------|
| `bugfix` | 根因与修复已确认 | `JWT 401 因 clock skew，verify leeway=60s` |
| `decision` | 架构/实现方案已定 | `禁止业务层直连 Redis，走 CacheService` |
| `constraint` | 模块边界、禁区 | `legacy/billing 只读，新逻辑在 billing/v2` |
| `api_contract` | 接口/字段/错误码约定 | `CreateOrder 必须带 idempotency_key` |

**不要**让 Agent 保存：闲聊、未证实猜测、可从代码一眼看出的事实、整段日志原文、外部网页爬取内容。

---

## Agent 写入格式

### Content（给 Agent 读的自然语言摘要）

```markdown
## 标题
- **背景**：为何需要记住（Agent 改码时的情境）
- **结论**：以后应怎么做
- **影响范围**：模块、文件、调用方
- **勿做**：Agent 容易再犯的错
```

### Metadata（给检索 + 图同步）

```json
{
  "source": "cursor",
  "project": "repo-name",
  "topics": ["auth", "jwt"],
  "entities": ["JWT", "JwtService"],
  "kind": "bugfix",
  "refs": ["src/auth/jwt.py#L42"],
  "symbols": ["JwtService.verify"]
}
```

| 字段 | 向量检索 | 图记忆 |
|------|----------|--------|
| `project` | 隔离仓库 | Project 节点边界 |
| `topics` | 过滤 | Topic 节点 |
| `kind` | 过滤 + 加权 | 存在 Memory 节点属性 |
| `entities` | 词法/过滤 | **扩展枢纽**（共享实体的其它记忆） |
| `refs` / `symbols` | 精准召回 | File / Symbol 节点 |

---

## 推荐 Agent 工作流

### 1. 开始非平凡任务 → `memory_search`

```powershell
python servers/memory_cli.py search "登录偶发 401" 5 --project MyRepo --kind bugfix
python servers/memory_cli.py search "认证" 5 --project MyRepo --symbol JwtService.verify
```

关注 `search_modes`（含 `vector` / `hybrid` / `graph`）、`topic_context`、`results[].graph_reason`。

### 2. 改某符号前 → `memory_graph_expand`（可选）

```powershell
python servers/memory_cli.py graph-expand MyRepo --symbol JwtService.verify
```

### 3. 完成任务 → `memory_save`

确认 `graph_sync.status == success`；若 skipped，检查 Neo4j 与 `entities`。

### 4. 同主题记忆够多 → `memory_consolidate`

同一 `project` + `topic` 下记忆 ≥ `CONSOLIDATE_MIN_MEMORIES`（默认 3）时合并为 `topic_summaries`。

---

## 共享记忆给 Agent 带来的收益

1. **真正的跨 Agent 共享**：一方 `memory_save`，另一方 `memory_search` 即可接力。  
2. **跨会话不丢**：共享库持久存在。  
3. **减少重复探索**：多 Agent 不重复踩同一坑。  
4. **约束全员可见**：`decision` / `constraint` 写入后全员可检索。  
5. **图扩展补漏**：语义没搜到的**同实体**记忆，可能通过 Neo4j 1 跳进入 Top-K。  
6. **省上下文窗口**：Top-K + 主题摘要替代冗长聊天历史。

---

## 验证共享记忆是否生效

| 剧本 | 验证方式 | 通过标准 |
|------|----------|----------|
| A 接力修 Bug | Cursor `save` → Claude `search` | Top 含根因 |
| B 决策不丢 | 存 `decision` → 另一 Agent 实现 | 实现符合决策 |
| C 模块禁区 | 存 `constraint` → 加功能 | 未动禁止目录 |
| D API 契约 | 存 `api_contract` → 写客户端 | 字段/错误码一致 |
| **E 图扩展** | 两条记忆共享 `entities` 含 `JWT` → `graph-expand` 从一条扩到另一条 | `expand_via_shared_JWT_entity` 通过 |

自动化：

```powershell
python scripts/demo_validation.py      # 跨工具向量共享
python scripts/demo_graph_validation.py # Neo4j 图扩展
pytest tests/test_graph.py -v          # 需 Postgres + Neo4j
```

---

## 当前能力边界（Agent 使用者须知）

| 已有（Phase 1 + P1 + 图） | 尚无 / 简化 |
|---------------------------|-------------|
| Postgres + pgvector 向量检索 | 全自动后台巩固守护进程 |
| Hybrid + rerank + `topic_summaries` | 与官方 Claude/Cursor **内置**会话记忆合并 |
| **Neo4j 图同步 + 1 跳扩展 + graph_expand** | 3 跳以上复杂图推理、LLM 自动抽三元组 |
| `memory_search` 自动合并图邻居 | `entity_aliases` 配置表（仅轻量 `canonical_name`） |
| MCP + CLI 双入口 | 多租户、审计、高可用 SLA |
| 本机团队一键 `setup.ps1` | 真·双 Agent 子进程 E2E |
| `hash` 烟雾 / `local` 本机语义 | `hash` **无语义**，生产请用 `local` 或 `api` |
| 4096 维 API 嵌入 | 高维无 HNSW 时靠精确扫描 |

---

## 后期待改进（路线图）

### P0 — Agent 行为与可信度

- [ ] **强制「先搜再改」**：规则写死非平凡任务先 `memory_search`
- [ ] **任务结束提示存记忆**
- [ ] **跨工具子进程 E2E**
- [ ] **敏感主题必检**

### P1+ — 检索与知识质量

- [x] Hybrid 检索 + `decision`/`constraint` 加权
- [x] Rerank API + 词法 fallback
- [x] `topic_summaries` 与 `memory_consolidate`
- [x] **Neo4j 图记忆（方案 B）**
- [ ] 检索结果「为何命中」覆盖向量命中（不仅是图）
- [ ] `entity_aliases` 配置化（JWT ↔ jwt ↔ JsonWebToken）

### P2 — 治理与规模化

- [ ] `trust` / `source` 权重
- [ ] 记忆过期与归档
- [ ] 4096 维降维 / HNSW 规模化
- [ ] Git hook、检索指标

### P3 — 能力扩展

- [ ] 图记忆 2～3 跳策略可配置 + 可视化（Neo4j Browser）
- [ ] 多 Agent 并发写入冲突与合并
- [ ] CI / PR 联动提取记忆候选

---

## 一句话总结

`shared-memory-mvp` 是 **编码 Agent 共享记忆**：**Postgres 负责语义，Neo4j 负责关系**——同一项目里，谁写入带 `entities` 的 bugfix/决策，谁都能在下次检索时被向量召回，或被图扩展「顺带想起」关联记忆。
