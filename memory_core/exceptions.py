class MemoryError(Exception):
    """Base error for shared memory operations."""


class EmbeddingError(MemoryError):
    """Embedding model unavailable or wrong dimension."""


class StorageError(MemoryError):
    """Database read/write failed."""
