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

EMBED_DIM = int(os.environ.get("EMBED_DIM", "1024"))
EMBEDDER_MODE = os.environ.get("EMBEDDER_MODE", "local").lower()
EMBEDDER_URL = os.environ.get("EMBEDDER_URL", "http://127.0.0.1:8888/v1/embeddings")
EMBED_API_BASE = os.environ.get("EMBED_API_BASE", "https://api.siliconflow.cn/v1")
EMBED_API_KEY = os.environ.get("EMBED_API_KEY", "")
EMBED_MODEL = os.environ.get("EMBED_MODEL", "Qwen/Qwen3-VL-Embedding-8B")
FASTEMBED_MODEL = os.environ.get("FASTEMBED_MODEL", "intfloat/multilingual-e5-large")

# P1: hybrid + rerank
HYBRID_ENABLED = os.environ.get("HYBRID_ENABLED", "true").lower() in ("1", "true", "yes")
RERANK_ENABLED = os.environ.get("RERANK_ENABLED", "true").lower() in ("1", "true", "yes")
RERANK_API_BASE = os.environ.get("RERANK_API_BASE", EMBED_API_BASE)
RERANK_API_KEY = os.environ.get("RERANK_API_KEY", EMBED_API_KEY)
RERANK_MODEL = os.environ.get("RERANK_MODEL", "BAAI/bge-reranker-v2-m3")

# P1: topic consolidation (LLM via OpenAI-compatible chat API)
CONSOLIDATE_MIN_MEMORIES = int(os.environ.get("CONSOLIDATE_MIN_MEMORIES", "3"))
LLM_API_BASE = os.environ.get("LLM_API_BASE", EMBED_API_BASE)
LLM_API_KEY = os.environ.get("LLM_API_KEY", EMBED_API_KEY)
LLM_MODEL = os.environ.get("LLM_MODEL", "Qwen/Qwen2.5-7B-Instruct")

_pg_pass = os.environ.get("PG_PASSWORD", "memory_dev")
_pg_host = os.environ.get("PG_HOST", "localhost")
_pg_port = os.environ.get("PG_PORT", "5432")
_pg_db = os.environ.get("PG_DATABASE", "agent_data")

PG_CONN = os.environ.get(
    "PG_CONN",
    f"postgresql://postgres:{_pg_pass}@{_pg_host}:{_pg_port}/{_pg_db}",
)
