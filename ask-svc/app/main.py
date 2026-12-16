import logging, os, time

from fastapi import FastAPI, HTTPException
from openai import APIError, APITimeoutError, OpenAI
from pydantic import BaseModel, Field
from rag import router as rag_router

# 12-factor: everything that differs per environment comes from env vars
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:0.5b")
LLM_API_KEY = os.getenv("LLM_API_KEY", "ollama")   # later: injected from Vault, never baked in
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "256"))

# The SDK's default timeout is 10 minutes. Far too long for a web request.
client = OpenAI(base_url=LLM_BASE_URL, api_key=LLM_API_KEY, timeout=30.0, max_retries=1)

log = logging.getLogger("ask-svc")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

app = FastAPI(title="ask-svc", version="0.1.0")
app.include_router(rag_router)

SYSTEM = "You are a concise platform engineering assistant. If you are not sure, say so."

class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)   # input limit enforced before we pay for tokens

class AskResponse(BaseModel):
    answer: str
    model: str
    finish_reason: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int

@app.get("/healthz")
def healthz():
    # liveness: "is this process alive?" Must NOT depend on the LLM.
    return {"status": "ok"}

@app.get("/readyz")
def readyz():
    # readiness: "can I serve traffic?" (see the check question before copying this pattern)
    try:
        client.models.list()
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"LLM backend unreachable: {type(e).__name__}")
    return {"status": "ready", "model": LLM_MODEL}

@app.post("/v1/ask", response_model=AskResponse)
def ask(req: AskRequest):
    t0 = time.perf_counter()
    try:
        r = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[{"role": "system", "content": SYSTEM},
                      {"role": "user", "content": req.question}],
            temperature=0,
            max_tokens=MAX_TOKENS,
        )
    except APITimeoutError:
        raise HTTPException(status_code=504, detail="LLM backend timed out")
    except APIError as e:
        raise HTTPException(status_code=502, detail=f"LLM backend error: {type(e).__name__}")

    c = r.choices[0]
    ms = int((time.perf_counter() - t0) * 1000)
    # Log usage, never the question text: prompts can contain secrets or personal data
    log.info("ask model=%s finish=%s in=%d out=%d ms=%d",
             LLM_MODEL, c.finish_reason, r.usage.prompt_tokens, r.usage.completion_tokens, ms)
    return AskResponse(answer=c.message.content.strip(), model=LLM_MODEL,
                       finish_reason=c.finish_reason, prompt_tokens=r.usage.prompt_tokens,
                       completion_tokens=r.usage.completion_tokens, latency_ms=ms)
