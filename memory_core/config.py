import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    env_file = ROOT / ".env"
    if not env_file.is_file():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


_load_dotenv()


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.lower() in ("1", "true", "yes")


EMBED_DIM = int(os.environ.get("EMBED_DIM", "1024"))
EMBEDDER_MODE = os.environ.get("EMBEDDER_MODE", "local").lower()
EMBEDDER_URL = os.environ.get("EMBEDDER_URL", "http://127.0.0.1:8888/v1/embeddings")
EMBED_API_BASE = os.environ.get("EMBED_API_BASE", "https://api.siliconflow.cn/v1")
EMBED_API_KEY = os.environ.get("EMBED_API_KEY", "")
EMBED_MODEL = os.environ.get("EMBED_MODEL", "Qwen/Qwen3-VL-Embedding-8B")
FASTEMBED_MODEL = os.environ.get("FASTEMBED_MODEL", "intfloat/multilingual-e5-large")

# P1: hybrid + rerank (rerank API off by default when no key — 本机团队无需外网)
HYBRID_ENABLED = _env_bool("HYBRID_ENABLED", True)
_rerank_default = bool(os.environ.get("RERANK_API_KEY", "").strip())
RERANK_ENABLED = _env_bool("RERANK_ENABLED", _rerank_default)
RERANK_API_BASE = os.environ.get("RERANK_API_BASE", EMBED_API_BASE)
RERANK_API_KEY = os.environ.get("RERANK_API_KEY", EMBED_API_KEY)
RERANK_MODEL = os.environ.get("RERANK_MODEL", "BAAI/bge-reranker-v2-m3")

# P1: topic consolidation (LLM via OpenAI-compatible chat API)
CONSOLIDATE_MIN_MEMORIES = int(os.environ.get("CONSOLIDATE_MIN_MEMORIES", "3"))
LLM_API_BASE = os.environ.get("LLM_API_BASE", EMBED_API_BASE)
LLM_API_KEY = os.environ.get("LLM_API_KEY", EMBED_API_KEY)
LLM_MODEL = os.environ.get("LLM_MODEL", "Qwen/Qwen2.5-7B-Instruct")

_pg_pass = os.environ.get("PG_PASSWORD", "memory_dev")
PG_HOST = os.environ.get("PG_HOST", "localhost")
_pg_port = os.environ.get("PG_PORT", "5432")
_pg_db = os.environ.get("PG_DATABASE", "agent_data")

PG_CONNECT_TIMEOUT = int(os.environ.get("PG_CONNECT_TIMEOUT", "5"))
PG_POOL_SIZE = int(os.environ.get("PG_POOL_SIZE", "8"))

PG_CONN = os.environ.get(
    "PG_CONN",
    f"postgresql://postgres:{_pg_pass}@{PG_HOST}:{_pg_port}/{_pg_db}",
)

# 本机团队：所有人须共用同一嵌入配置，否则检索失效
TEAM_EMBED_PROFILE = os.environ.get(
    "TEAM_EMBED_PROFILE",
    f"{EMBEDDER_MODE}:{EMBED_DIM}:{FASTEMBED_MODEL}",
)

# Neo4j graph (方案 B)
GRAPH_ENABLED = _env_bool("GRAPH_ENABLED", True)
GRAPH_SEARCH_ENABLED = _env_bool("GRAPH_SEARCH_ENABLED", True)
GRAPH_EXPAND_DEPTH = int(os.environ.get("GRAPH_EXPAND_DEPTH", "1"))
GRAPH_EXPAND_LIMIT = int(os.environ.get("GRAPH_EXPAND_LIMIT", "10"))
NEO4J_URI = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.environ.get("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.environ.get("NEO4J_PASSWORD", "memory_dev")
