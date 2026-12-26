# Start Ollama model for embadding RAG_CHAT_BASE_URL=http://localhost:8001/v1 RAG_CHAT_MODEL=Qwen/Qwen2.5-0.5B-Instruct uvicorn main:app --port 8000
# Start vLLM using docker docker run --rm --name vllm   -p 8001:8000   --shm-size=4g   -v ~/.cache/huggingface:/root/.cache/huggingface   -e VLLM_CPU_KVCACHE_SPACE=2   -e VLLM_CPU_OMP_THREADS_BIND=0-2   vllm/vllm-openai-cpu:latest-x86_64   Qwen/Qwen2.5-0.5B-Instruct   --enforce-eager   --dtype bfloat16   --max-model-len 4096
# Test with curl curl -s -X POST http://localhost:8000/v1/rag   -H "Content-Type: application/json"   -d '{"question": "Is Vault sealed? How do I check it is OK?"}' | python3 -m json.tool

import logging
import math
import os

from fastapi import APIRouter, HTTPException
from openai import OpenAI
from pydantic import BaseModel, Field

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("ask-svc.rag")

BASE_URL = os.getenv("RAG_BASE_URL", "http://localhost:11434/v1")
EMBED_MODEL = os.getenv("RAG_EMBED_MODEL", "nomic-embed-text")
CHAT_MODEL = os.getenv("RAG_CHAT_MODEL", "qwen2.5:3b")
ENVIRONMENT = os.getenv("RAG_ENVIRONMENT", "prod")
TOP_K = 2

# Embeddings always use BASE_URL (Ollama).
client = OpenAI(base_url=BASE_URL, api_key="ollama", timeout=120, max_retries=0)

# Chat can use a different inference server (e.g. vLLM). If RAG_CHAT_BASE_URL
# is not set, chat goes to BASE_URL, so behaviour is unchanged.
CHAT_BASE_URL = os.getenv("RAG_CHAT_BASE_URL", BASE_URL)
CHAT_TIMEOUT = float(os.getenv("RAG_CHAT_TIMEOUT", "120"))
chat_client = OpenAI(base_url=CHAT_BASE_URL, api_key="ollama", timeout=CHAT_TIMEOUT, max_retries=0)

RULES = (
    "Answer ONLY from the context below. "
    "If the answer is not there, say \"I don't know\". "
    "Say which [number] you used."
)

CHUNKS = [
    {"source": "vault-prod-runbook.md", "section": "Check Vault health", "environment": "prod",
     "text": "## Check Vault health\nRun vault status on vault-0 in the vault-prod namespace. Sealed should be false. If it is sealed, page the on-call key holders. Never restart the pod."},
    {"source": "vault-dev-runbook.md", "section": "Check Vault health", "environment": "dev",
     "text": "## Check Vault health\nRun vault status on vault-0 in the vault-dev namespace. Sealed should be false. If it is sealed, just delete the pod; dev data is throwaway."},
    {"source": "vault-prod-runbook.md", "section": "Rotate the root token", "environment": "prod",
     "text": "## Rotate the root token\nGenerate a quorum of unseal keys, then run vault operator generate-root -init and share the nonce with the key holders."},
    {"source": "platform-prod-runbook.md", "section": "Pod keeps restarting", "environment": "prod",
     "text": "## Pod keeps restarting\nRun oc describe pod and look for CrashLoopBackOff or OOMKilled. Check the last logs with oc logs --previous."},
    {"source": "argocd-dev-notes.md", "section": "App out of sync", "environment": "dev",
     "text": "## App out of sync\nIf an Argo CD app shows OutOfSync, check whether auto-sync is disabled, then sync it manually from the UI."},
]

STORE = []


def embed(texts):
    response = client.embeddings.create(model=EMBED_MODEL, input=texts)
    return [item.embedding for item in response.data]


def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


def get_store():
    if not STORE:
        vectors = embed(["search_document: " + chunk["text"] for chunk in CHUNKS])
        for chunk, vector in zip(CHUNKS, vectors):
            record = dict(chunk)
            record["vector"] = vector
            STORE.append(record)
        log.info("rag: store built with %d records", len(STORE))
    return STORE


def by_score(item):
    return item[0]


def search(question):
    query_vector = embed(["search_query: " + question])[0]
    results = []
    for record in get_store():
        if record["environment"] != ENVIRONMENT:
            continue
        results.append((cosine(query_vector, record["vector"]), record))
    results.sort(key=by_score, reverse=True)
    return results[:TOP_K]


def build_messages(question, results):
    context = ""
    for number, (score, record) in enumerate(results, start=1):
        context += f"[{number}] ({record['source']} > {record['section']})\n{record['text']}\n\n"
    return [
        {"role": "system", "content": RULES},
        {"role": "user", "content": f"CONTEXT:\n{context}QUESTION: {question}"},
    ]


class RagRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class RagResponse(BaseModel):
    answer: str
    sources: list[str]
    environment: str


router = APIRouter()


@router.post("/v1/rag", response_model=RagResponse)
def rag(request: RagRequest):
    try:
        results = search(request.question)
    except Exception:
        log.exception("rag: search failed")
        raise HTTPException(status_code=503, detail="Search is unavailable. Try again later.")

    if not results:
        log.error("no '%s' documents found; check RAG_ENVIRONMENT and the labels", ENVIRONMENT)
        raise HTTPException(
            status_code=503,
            detail="No documents are configured for this environment. This is a server problem, not your question.",
        )

    sources = [f"{record['source']} > {record['section']}" for score, record in results]
    messages = build_messages(request.question, results)
    if os.getenv("RAG_LOG_PROMPT") == "1":
        log.info("rag: messages sent to the model: %s", messages)

    try:
        response = chat_client.chat.completions.create(model=CHAT_MODEL, messages=messages, temperature=0)
    except Exception:
        log.exception("rag: model call failed")
        raise HTTPException(status_code=502, detail="The model did not answer. Nothing was guessed.")

    log.info("rag: environment=%s chat_base_url=%s sources=%s", ENVIRONMENT, CHAT_BASE_URL, sources)
    return RagResponse(
        answer=response.choices[0].message.content,
        sources=sources,
        environment=ENVIRONMENT,
    )