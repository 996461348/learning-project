# 自检报告（Agent 共享记忆层）

> 本项目为**学习/实验**实现，用于探索 **多 Agent 共用一份本地共享记忆**，非生产 SLA。

## 已实现能力

| 项 | 对 Agent 的意义 |
|----|-----------------|
| MCP + CLI 同一 Postgres 库 | **共享记忆**跨 Cursor / Claude Code 读写 |
| 独立 MVP 目录 | 专注共享记忆链路，结构精简 |
| Schema 按句执行 | 降低 Agent 环境初始化失败率 |
| `EMBED_DIM` 校验 | 避免 Agent 检索时向量维度静默错误 |
| `hash` 模式 | 无模型即可验证 Agent 读写链路 |
| `api` / `local` / `gateway` | Agent 真实语义检索 |
| Hybrid + rerank + `topic_summaries` | 提升 Agent Top-K 质量、提供主题摘要 |
| 空输入拒绝 | 防止 Agent 误写空记忆 |
| `self_check.py` / `demo_validation.py` | 快速确认 Agent 可用后端 |

## 当前限制（Agent 使用者须知）

- **学习项目**：无多租户、无审计、无高可用；大规模记忆需自行评估性能
- 无 Neo4j：Agent 无法做实体关系多跳推理
- `hash` 无语义，仅 smoke；Agent 生产检索请用 `api` 或 `local`
- 4096 维无 HNSW，记忆量大时检索变慢
- 自动化测试**未完全覆盖**「子进程 A 存 → 子进程 B 搜」的真·**共享记忆** E2E
- Rerank API 若返回非标准 JSON，会 fallback 到词法排序
- Windows 集成测试依赖 Docker Desktop

## 后期待改进（与 OVERVIEW 对齐）

1. **P0**：Cursor/Claude 规则强制 Agent「先搜再改」；跨进程 CLI E2E  
2. **P1+**：实体别名、命中解释、多厂商 rerank 兼容  
3. **P2**：`trust` 权重、记忆过期、降维/HNSW、检索指标  
4. **P3**：图记忆、自动巩固循环等能力扩展

详见 [CODING_MEMORY_OVERVIEW.md#后期待改进路线图](CODING_MEMORY_OVERVIEW.md#后期待改进路线图)。

## 自检命令

```powershell
python scripts/self_check.py
pytest tests/ -v
# Docker 启动后：
python scripts/init_db.py
python scripts/demo_validation.py
```
