import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

URL = os.getenv("BURST_URL", "http://localhost:8001/v1/chat/completions")
MODEL = os.getenv("BURST_MODEL", "Qwen/Qwen2.5-0.5B-Instruct")
N = int(sys.argv[1]) if len(sys.argv) > 1 else 1
MAX_TOKENS = 20


def one(i):
    body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": f"Request {i}: in one sentence, what does a Kubernetes Service do?"}],
        "temperature": 0,
        "max_tokens": MAX_TOKENS,
    }
    started = time.perf_counter()
    response = httpx.post(URL, json=body, timeout=600)
    response.raise_for_status()
    seconds = time.perf_counter() - started
    tokens = response.json()["usage"]["completion_tokens"]
    return seconds, tokens


print(f"Sending {N} request(s) at once to {URL} ({MODEL})")
started = time.perf_counter()
with ThreadPoolExecutor(max_workers=N) as pool:
    results = list(pool.map(one, range(1, N + 1)))
wall = time.perf_counter() - started

total_tokens = sum(tokens for _, tokens in results)
fastest = min(seconds for seconds, _ in results)
slowest = max(seconds for seconds, _ in results)
print(f"  {total_tokens} tokens in {wall:.1f} s wall clock")
print(f"  throughput: {total_tokens / wall:.2f} tokens/s (all requests together)")
print(f"  each answer took {fastest:.1f} to {slowest:.1f} s")
