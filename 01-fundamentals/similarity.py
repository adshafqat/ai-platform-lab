import os
import numpy as np
from openai import OpenAI

client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")

# USE_PREFIX=0 python similarity.py  -> runs without the task prefixes
USE_PREFIX = os.getenv("USE_PREFIX", "1") == "1"

docs = [
    "Pod is in CrashLoopBackOff because the liveness probe fails on startup.",
    "Argo CD shows the application as OutOfSync after a manual kubectl edit.",
    "Vault token expired so the app cannot read database credentials.",
    "The quarterly invoice for the cloud subscription is overdue.",
    "Node disk pressure caused kubelet to evict several pods.",
]
query = "my container keeps restarting over and over"

def embed(texts, prefix):
    if not USE_PREFIX:
        prefix = ""
    r = client.embeddings.create(model="nomic-embed-text", input=[prefix + t for t in texts])
    return np.array([d.embedding for d in r.data])

D = embed(docs, "search_document: ")
q = embed([query], "search_query: ")[0]
print(f"prefixes: {USE_PREFIX}   dimensions: {D.shape[1]}\n")

# cosine similarity = dot product of unit-length vectors
D_n = D / np.linalg.norm(D, axis=1, keepdims=True)
q_n = q / np.linalg.norm(q)
scores = D_n @ q_n

for score, doc in sorted(zip(scores, docs), reverse=True):
    print(f"{score:.3f}  {doc}")
