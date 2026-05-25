# Agent 编码共享记忆 — 概览

> **定位**：**学习/实验项目**，探索「多 Agent + **同一份共享记忆**」的最小可行形态，**不是**生产级记忆平台。  
> **核心价值 — 共享记忆**：**Cursor 写入、Claude Code 能搜到；Claude Code 写入、Cursor 也能搜到。** 所有 Agent 读写**同一套**本地 Postgres 库，而不是各自会话里的私有上下文。  
> **目的**：用共享记忆补充 Agent 的**项目级技术知识**（bug 根因、架构决策、模块约束、API 契约），让改码前先检索、做完后再沉淀。

`shared-memory-mvp` = **编码 Agent 的共享记忆层**：本地 Postgres + pgvector，经 MCP / CLI 统一暴露 `memory_search`、`memory_save`、`memory_consolidate`。  
不是通用聊天记忆，也不替 Agent 写代码；它只做一件事——**让记忆在 Agent 之间真正共享**。

---

## 共享记忆是什么

| 对比 | 各 Agent 自带上下文 | **本项目的共享记忆** |
|------|---------------------|----------------------|
| 存储位置 | 单次聊天 / 各工具私有 | **一份**本地 `technical_docs` 表 |
| 跨工具 | Cursor 与 Claude Code **互不可见** | **写入即共享**，换工具仍能 `search` |
| 跨会话 | 新开会话常「失忆」 | 记忆持久，下次任务先 `memory_search` |
| 写入方 | 仅当前窗口 | `source: cursor` / `claude_code` 均可写，**读时不分来源** |

```text
  Cursor Agent ──save──┐
                       ├──►  Postgres（共享记忆库） ◄──search── 任意 Agent
  Claude Code Agent ──save──┘
```

**共享**的关键：`project` + 统一 metadata 契约 + 同一嵌入空间。只要 Agent 遵守 [MEMORY_CONTRACT.md](MEMORY_CONTRACT.md)，存进去的事实就能被**其他 Agent、其他会话**语义检索到。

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
    Embed[嵌入 API / 本地模型]
  end

  subgraph db [共享记忆库 · 单一数据源]
    PG[(Postgres)]
    Vec[pgvector 语义索引]
    Topics[topic_summaries 主题摘要]
  end

  Cursor -->|memory_search / save| MCP
  Claude -->|search / save / consolidate| CLI
  MCP --> Core
  CLI --> Core
  Core --> Embed
  Core --> PG
  PG --> Vec
  PG --> Topics
```

### 组件与 Agent 的关系

| 组件 | Agent 如何使用 |
|------|----------------|
| `servers/memory_mcp.py` | Cursor 侧：`memory_search`、`memory_save`、`memory_consolidate`、`memory_health` |
| `servers/memory_cli.py` | Claude Code 侧：等价 CLI 子命令 |
| `memory_core/search.py` | Agent 查询入口：Hybrid 检索 + 可选 rerank + `topic_context` |
| `memory_core/store.py` | Agent 写入入口：强校验 embedding，幂等 `content_hash` |
| `memory_core/summaries.py` | 同主题多条记忆巩固为摘要，减少 Agent 每次读的条数 |
| `docs/MEMORY_CONTRACT.md` | **Agent 与人都应遵守**的保存/检索契约 |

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

### Metadata（给检索管线过滤）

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

| 字段 | 对 Agent 检索的意义 |
|------|---------------------|
| `project` | 隔离不同仓库，避免 Agent 串项目 |
| `topics` | 按技术域过滤（`auth`、`billing`） |
| `kind` | 让 Agent 只拉决策/约束/bugfix |
| `refs` / `symbols` | 改某文件/函数前精准召回 |

---

## 推荐 Agent 工作流

### 1. 开始非平凡任务 → `memory_search`

Agent（或规则）在改代码前先查：

```powershell
python servers/memory_cli.py search "登录偶发 401" 5 --project MyRepo --kind bugfix
python servers/memory_cli.py search "认证" 5 --project MyRepo --symbol JwtService.verify
```

检索结果中的 `topic_context`（若有）适合作为**高层背景**；`results` 适合作为**具体事实**注入 prompt。

### 2. 完成任务 → `memory_save`

确认 bugfix / decision / constraint / api_contract 后写入，便于**下一个 Agent 会话**或**另一个工具**接力。

### 3. 同主题记忆够多 → `memory_consolidate`

同一 `project` + `topic` 下记忆 ≥ `CONSOLIDATE_MIN_MEMORIES`（默认 3）时，可合并为 `topic_summaries`，减轻 Agent 每次读的 token 量。

---

## 共享记忆给 Agent 带来的收益

1. **真正的跨 Agent 共享**：一方 `memory_save`，另一方 `memory_search` 即可接力，无需复制粘贴聊天记录。  
2. **跨会话不丢**：共享库持久存在，新会话仍从同一记忆池检索。  
3. **减少重复探索**：多个 Agent 不会各自从零排查同一 401、同一架构坑。  
4. **约束全员可见**：`decision` / `constraint` 写入共享库后，任何接手的 Agent 都能遵守。  
5. **省上下文窗口**：用共享记忆 Top-K 替代把历史对话塞进 prompt。

---

## 验证共享记忆是否生效

重点不是「某个 Agent 能搜到」，而是 **A 写入、B 能搜到**（工具/会话可不同）：

| 剧本 | 共享记忆验证方式 | 通过标准 |
|------|------------------|----------|
| A 接力修 Bug | Cursor `save` → **另一工具/新会话** Claude 仅 `search` | Top 结果含根因，方案与共享记忆一致 |
| B 决策不丢 | 存 `decision` → 另一 Agent 实现相关功能 | 搜到决策且实现符合 |
| C 模块禁区 | 存 `constraint` → Agent 加功能 | 不修改禁止目录 |
| D API 契约 | 存 `api_contract` → Agent 写客户端 | 字段/错误码符合约定 |

> 说明：当前自动化测试以 **core + 单进程** 为主；**真·双 Agent 子进程 E2E** 仍在待办（见下文）。

---

## 当前能力边界（Agent 使用者须知）

| 已有（Phase 1 + P1） | 尚无 / 简化 |
|----------------------|-------------|
| Postgres + pgvector 向量检索 | Neo4j 实体图、多跳关系推理 |
| Hybrid（向量 + 词法 RRF）+ rerank（API + fallback） | 全自动后台巩固守护进程 |
| 轻量 `topic_summaries` + `memory_consolidate` | 全量 Tier-3 记忆生命周期管理 |
| **MCP + CLI 双入口写同一库**（共享记忆已打通） | 与官方 Claude/Cursor **内置**会话记忆自动合并 |
| `hash` 模式可验证链路 | `hash` **无语义**，仅 smoke，Agent 生产检索请用 `api`/`local` |
| 4096 维 API 嵌入 | 高维下无 HNSW，靠精确扫描（小规模够用） |

---

## 后期待改进（路线图）

以下按**对 Agent 体验影响**大致排序，供学习与迭代时参考。

### P0 — Agent 行为与可信度

- [ ] **强制「先搜再改」**：在 `.cursor/rules`、Claude Code 指令中写死非平凡任务必须先 `memory_search`
- [ ] **任务结束提示存记忆**：对 bugfix / decision / constraint / api_contract 自动提醒 `memory_save`
- [ ] **跨工具子进程 E2E**：进程 A `save` → 进程 B `search`，自动化证明**共享记忆**而非同进程 mock
- [ ] **敏感主题必检**：`legacy`、`security`、`db migration` 等触发检索门禁

### P1+ — 检索与知识质量（部分已实现，可继续打磨）

- [x] Hybrid 检索 + `decision`/`constraint` 加权
- [x] Rerank API + 词法 fallback
- [x] `topic_summaries` 与 `memory_consolidate`
- [ ] Rerank / 嵌入 API 响应格式更稳健（多厂商兼容）
- [ ] 检索结果附「为何命中」简短说明，方便 Agent 引用
- [ ] `entity_aliases`：同一实体的多种写法归一，减少 Agent 搜漏

### P2 — Agent 治理与规模化

- [ ] `trust` / `source` 权重：降低外部或非验证内容对 Agent 的影响
- [ ] 记忆过期与归档策略，避免陈旧事实误导 Agent
- [ ] 4096 维降维或 halfvec / 外部向量库 + HNSW，支撑更大记忆库
- [ ] 可选 Git hook：提交前提示 Agent 是否应 `memory_save`
- [ ] 观测：检索命中率、Agent 是否遵循契约的简易指标

### P3 — 能力扩展（学习延伸）

- [ ] 图记忆（实体关系）与更完整的自动巩固循环，评估是否值得引入
- [ ] 多 Agent 并发写入冲突与合并策略
- [ ] 与 CI / PR 评论联动，自动提取可存记忆候选（需人工或 Agent 确认）

---

## 一句话总结

`shared-memory-mvp` 是学习用的 **编码 Agent 共享记忆**：**一份本地库、多个 Agent 共用**——谁写入 bugfix/决策/约束，谁都能在下次检索时「想起」同一项目的技术事实。  
能力仍在演进；生产环境请自行评估局限，并优先完成 P0 的共享记忆 E2E 验证。
