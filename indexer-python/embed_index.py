import os
import hashlib
import json
import orjson
import faiss
import tiktoken
from typing import List, Dict, Any, Iterator
from collections import deque
from openai import OpenAI
from dotenv import load_dotenv

# Config
VECTOR_DB = os.environ.get("VECTOR_DB", "faiss").lower()  # or 'weaviate'
INDEX_NAME = os.environ.get("INDEX_NAME", "windchill-api-v1")
EMBED_MODEL = os.environ.get("EMBED_MODEL", "text-embedding-3-large")
JSONL_PATH = os.environ.get("JSONL_PATH", "windchill_api_index.jsonl")
SUMMARY_PATH = os.environ.get("SUMMARY_PATH", "windchill_index_summary.json")
CHUNK_TOKENS = int(os.environ.get("CHUNK_TOKENS", 600))
CHUNK_OVERLAP = int(os.environ.get("CHUNK_OVERLAP", 50))
MAX_EMBED_BATCH = int(os.environ.get("MAX_EMBED_BATCH", 128))
INDEX_ONLY_LAST_RUN = os.environ.get("INDEX_ONLY_LAST_RUN", "false").lower() == "true"

load_dotenv()

client = OpenAI()
enc = tiktoken.get_encoding("cl100k_base")


def iterate_jsonl(path: str) -> Iterator[Dict[str, Any]]:
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except Exception:
                continue


def iterate_last_n_jsonl(path: str, n: int) -> Iterator[Dict[str, Any]]:
    if not os.path.exists(path) or n <= 0:
        return
    q: deque[str] = deque(maxlen=n)
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            q.append(line)
    for line in q:
        line = line.strip()
        if not line:
            continue
        try:
            yield json.loads(line)
        except Exception:
            continue


def chunk_text(text: str, max_tokens: int, overlap: int) -> List[str]:
    toks = enc.encode(text)
    chunks = []
    start = 0
    while start < len(toks):
        end = min(len(toks), start + max_tokens)
        chunk = enc.decode(toks[start:end])
        chunks.append(chunk)
        if end == len(toks):
            break
        start = end - overlap
        if start < 0:
            start = 0
    return chunks


def build_chunk_payload(item: Dict[str, Any]) -> List[Dict[str, Any]]:
    base = {
        "id": item["id"],
        "package": item.get("package", ""),
        "class": item.get("class", ""),
        "method": item.get("method", ""),
        "signature": item.get("signature", ""),
        "source_path": item.get("source_path", ""),
    }
    text_blocks = [
        f"{item.get('package','')}.{item.get('class','')}::{item.get('method','')} - {item.get('signature','')}",
        f"Return: {item.get('return_type','')}",
        f"Params: {', '.join([p['type']+' '+p['name'] for p in item.get('params',[])])}",
        f"Doc: {item.get('doc_summary','N/A')}",
        f"Responsibilities: {', '.join(item.get('responsibilities', []))}",
        f"Example: {item.get('example_snippet','')}",
        f"See also: {', '.join(item.get('see_also', []))}",
        f"Source: {item.get('source_path','')}",
    ]
    text = "\n".join([t for t in text_blocks if t])
    chunks = chunk_text(text, CHUNK_TOKENS, CHUNK_OVERLAP)
    payloads = []
    for idx, ch in enumerate(chunks):
        pid = f"{item['id']}::chunk::{idx}"
        payloads.append({"id": pid, "text": ch, **base})
    return payloads


def embed_texts(texts: List[str]) -> List[List[float]]:
    resp = client.embeddings.create(model=EMBED_MODEL, input=texts)
    return [d.embedding for d in resp.data]


class FaissIndex:
    def __init__(self, dim: int, path: str):
        self.dim = dim
        self.path = path
        if os.path.exists(path):
            self.index = faiss.read_index(path)
        else:
            self.index = faiss.IndexFlatL2(dim)
        self.ids: List[str] = []
        self.meta: List[Dict[str, Any]] = []

    def add(self, embeddings: List[List[float]], payloads: List[Dict[str, Any]]):
        import numpy as np
        if not embeddings:
            return
        vecs = np.array(embeddings, dtype="float32")
        self.index.add(vecs)
        self.ids.extend([p["id"] for p in payloads])
        self.meta.extend(payloads)

    def save(self):
        faiss.write_index(self.index, self.path)
        with open(self.path + ".meta.json", "wb") as f:
            f.write(orjson.dumps({"ids": self.ids, "meta": self.meta}))


def main():
    # Determine source generator
    source_iter: Iterator[Dict[str, Any]]
    n_last = 0
    if INDEX_ONLY_LAST_RUN:
        try:
            with open(SUMMARY_PATH, "r", encoding="utf-8") as f:
                summary = json.load(f)
                n_last = int(summary.get("indexed_count", 0))
        except Exception:
            n_last = 0
    if INDEX_ONLY_LAST_RUN and n_last > 0:
        print(f"Indexing only last {n_last} records from JSONL (based on summary.indexed_count)")
        source_iter = iterate_last_n_jsonl(JSONL_PATH, n_last)
    else:
        if INDEX_ONLY_LAST_RUN:
            print("indexed_count not found in summary or zero; indexing all records.")
        source_iter = iterate_jsonl(JSONL_PATH)

    # Stream process JSONL and embed in batches
    pending_payloads: List[Dict[str, Any]] = []
    pending_texts: List[str] = []
    total_chunks = 0
    faiss_index = None

    for item in source_iter:
        payloads = build_chunk_payload(item)
        total_chunks += len(payloads)
        for p in payloads:
            pending_payloads.append(p)
            pending_texts.append(p["text"])
            if len(pending_texts) >= MAX_EMBED_BATCH:
                embs = embed_texts(pending_texts)
                if faiss_index is None:
                    dim = len(embs[0]) if embs else 1536
                    faiss_index = FaissIndex(dim, f"{INDEX_NAME}.faiss")
                faiss_index.add(embs, pending_payloads)
                pending_payloads = []
                pending_texts = []

    # flush any remaining
    if pending_texts:
        embs = embed_texts(pending_texts)
        if faiss_index is None:
            dim = len(embs[0]) if embs else 1536
            faiss_index = FaissIndex(dim, f"{INDEX_NAME}.faiss")
        faiss_index.add(embs, pending_payloads)

    if faiss_index is not None:
        faiss_index.save()
        print(f"FAISS index saved: {INDEX_NAME}.faiss")
    else:
        print("No chunks to embed.")

    # update summary with total_chunks
    try:
        with open(SUMMARY_PATH, "r", encoding="utf-8") as f:
            summary = json.load(f)
    except Exception:
        summary = {}
    summary["total_chunks"] = total_chunks
    with open(SUMMARY_PATH, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)


if __name__ == "__main__":
    main()