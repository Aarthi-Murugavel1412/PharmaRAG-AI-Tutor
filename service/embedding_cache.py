"""Bounded caches keyed by model identity and exact text."""

from collections import OrderedDict
from threading import RLock

from scripts.reindex_knowledge_base import embed_texts


class DocumentEmbeddingCache:
    def __init__(self, capacity: int = 256):
        self.capacity = capacity
        self.values = OrderedDict()
        self.lock = RLock()

    def embed(self, texts: list[str], base_url: str, model: str) -> list[list[float]]:
        keys = [(base_url, model, text) for text in texts]
        found = {}
        with self.lock:
            for key in keys:
                if key in self.values:
                    found[key] = self.values[key]
                    self.values.move_to_end(key)
        missing = list(dict.fromkeys(key for key in keys if key not in found))
        if missing:
            vectors = embed_texts([key[2] for key in missing], base_url, model)
            with self.lock:
                for key, vector in zip(missing, vectors):
                    found[key] = self.values[key] = tuple(vector)
                    self.values.move_to_end(key)
                while len(self.values) > self.capacity:
                    self.values.popitem(last=False)
        return [list(found[key]) for key in keys]


document_embeddings = DocumentEmbeddingCache()
