# Agent 共享记忆契约（Memory Contract）

本仓库为**学习项目**。本契约保证 **Cursor / Claude Code 等 Agent 写入同一套共享记忆、并能互相检索**——格式统一，才能跨工具、跨会话真正「共享」。

## 共享记忆原则

1. **同一 `project`**：不同仓库的记忆互不污染；同一仓库的所有 Agent 共用该 `project` 下的记忆池。  
2. **写入即共享**：`memory_save` 后，任意 Agent 的 `memory_search` 都能命中（同一 `EMBED_DIM`）。  
3. **`source` 只记录作者**：`cursor` / `claude_code` 标识谁写入，**检索时不应按 source 过滤**（除非调试）。  
4. **先搜再改、做完再存**：避免重复踩坑，也让共享记忆持续增长。

## Agent 工作流

| 时机 | Agent 动作 |
|------|------------|
| 开始非平凡改码任务 | `memory_search`（从**共享库**拉上下文） |
| 完成 bugfix / decision / constraint / api_contract | `memory_save`（写入**共享库**） |
| 同 `project`+`topic` 记忆足够多 | `memory_consolidate`（生成主题摘要，仍存共享库） |

## Content 模板（写入 Agent 可读摘要）

```markdown
## 标题
- **背景**：
- **结论**：
- **影响范围**：
- **勿做**：（可选）
```

## Metadata（供共享检索过滤）

```json
{
  "source": "cursor",
  "project": "repo-name",
  "topics": ["auth"],
  "entities": ["JWT"],
  "kind": "bugfix",
  "refs": ["src/auth/jwt.py#L10"],
  "symbols": ["JwtService.verify"]
}
```

- `project`：**必填**，共享记忆的项目边界  
- `source`：`cursor` | `claude_code`（谁写入，不影响他人读取）  
- `kind`：`bugfix` | `decision` | `constraint` | `api_contract`  
- `refs` / `symbols`：强烈建议，便于各 Agent 按文件/符号召回同一条共享记忆

## Claude Code Agent（CLI）

```bash
python servers/memory_cli.py search "query" 5 --project repo-name --kind bugfix --symbol JwtService.verify
python servers/memory_cli.py save "content" "{\"source\":\"claude_code\",\"project\":\"repo-name\",\"topics\":[\"auth\"],\"entities\":[\"JWT\"],\"kind\":\"bugfix\",\"refs\":[\"src/auth/jwt.py#L10\"],\"symbols\":[\"JwtService.verify\"]}"
python servers/memory_cli.py consolidate repo-name auth
python servers/memory_cli.py health
```

## Cursor Agent（MCP）

同逻辑：`memory_search` / `memory_save` / `memory_consolidate` / `memory_health` —— 与 CLI **同一共享库**。

更完整的共享记忆说明见 [CODING_MEMORY_OVERVIEW.md](CODING_MEMORY_OVERVIEW.md)。
