import json
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

RAG_URL = "http://localhost:8000/v1/rag"
GOLDEN_FILE = Path("02-rag/golden_set.jsonl")
RESULTS_DIR = Path("02-rag/results")
LABEL = sys.argv[1] if len(sys.argv) > 1 else "run"


class GoldenCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    type: str
    question: str
    must_mention: list[str] = []
    must_not_say: list[str] = []
    should_refuse: bool
    note: str = ""


def load_cases():
    cases = []
    problems = 0
    for line_number, line in enumerate(GOLDEN_FILE.read_text().splitlines(), start=1):
        if not line.strip():
            continue
        try:
            cases.append(GoldenCase.model_validate_json(line))
        except ValidationError:
            problems += 1
            print(f"line {line_number}: NOT a valid golden case")
    if problems:
        print(f"Stopping: {problems} broken golden case(s). Run check_golden.py to see why.")
        sys.exit(1)
    return cases


def ask(client, question):
    started = time.perf_counter()
    try:
        response = client.post(RAG_URL, json={"question": question})
    except httpx.HTTPError as error:
        seconds = round(time.perf_counter() - started, 1)
        return {"status": None, "error": type(error).__name__, "seconds": seconds}
    seconds = round(time.perf_counter() - started, 1)
    if response.status_code != 200:
        return {"status": response.status_code, "error": response.text[:200], "seconds": seconds}
    body = response.json()
    return {
        "status": 200,
        "answer": body["answer"],
        "sources": body["sources"],
        "environment": body["environment"],
        "seconds": seconds,
    }


cases = load_cases()
RESULTS_DIR.mkdir(exist_ok=True)
stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
out_path = RESULTS_DIR / f"{LABEL}-{stamp}.jsonl"
errors = 0

print(f"Running {len(cases)} golden questions against {RAG_URL} (label: {LABEL})")

with httpx.Client(timeout=180) as client, out_path.open("w") as out:
    for case in cases:
        result = ask(client, case.question)
        record = {"id": case.id, "label": LABEL, "question": case.question}
        record.update(result)
        out.write(json.dumps(record) + "\n")
        if result["status"] == 200:
            preview = result["answer"].replace("\n", " ")[:50]
            print(f"  {case.id:<24} 200  {result['seconds']:>5}s  {preview}")
        else:
            errors += 1
            print(f"  {case.id:<24} ERROR {result['status']}  {result['error'][:50]}")

print(f"Saved {len(cases)} results to {out_path}, {errors} errors")
if errors:
    sys.exit(1)
