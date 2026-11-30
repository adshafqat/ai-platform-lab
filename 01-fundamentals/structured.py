from typing import Literal

from openai import OpenAI
from pydantic import BaseModel, Field, ValidationError

client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama",
                timeout=30.0, max_retries=1)
MODEL = "qwen2.5:0.5b"

# The contract. Literal[...] becomes an enum in the JSON schema.
class Triage(BaseModel):
    label: Literal["actionable", "noise"]
    severity: Literal["low", "medium", "high"]
    reason: str = Field(max_length=200)

ALERTS = [
    "etcd member etcd-2 disk usage 97%, fsync latency 800ms",
    "CPU on build agent reached 81% for 2 minutes during nightly build",
    "Certificate for api.internal expires in 3 days",
    "Pod log-shipper-7f9c restarted once, now Running",
    "Argo CD app payments OutOfSync for 45 minutes, auto-sync disabled",
]

SYSTEM = ("You triage infrastructure alerts for an SRE team. "
          "Reply with JSON only: label, severity and a short reason.")

def free_text(alert):
    r = client.chat.completions.create(
        model=MODEL, temperature=0, max_tokens=60,
        messages=[{"role": "system", "content": "Classify the alert as actionable or noise."},
                  {"role": "user", "content": alert}])
    return r.choices[0].message.content.strip()

def structured(alert, max_tokens=150, retries=1):
    schema = Triage.model_json_schema()
    for attempt in range(retries + 1):
        r = client.chat.completions.create(
            model=MODEL, temperature=0, max_tokens=max_tokens,
            messages=[{"role": "system", "content": SYSTEM},
                      {"role": "user", "content": alert}],
            response_format={"type": "json_schema",
                             "json_schema": {"name": "triage", "schema": schema}})
        c = r.choices[0]
        if c.finish_reason == "length":          # truncated JSON is broken JSON
            print(f"   attempt {attempt}: truncated")
            continue
        try:
            return Triage.model_validate_json(c.message.content)
        except ValidationError as e:
            print(f"   attempt {attempt}: invalid -> {e.errors()[0]['msg']}")
    return None                                    # caller decides what "failed" means

if __name__ == "__main__":      # so "from structured import Triage" doesn't run the loop
    failures = 0
    for a in ALERTS:
        print(f"\nALERT: {a}")
        print(f"  free text : {free_text(a)[:90]!r}")
        t = structured(a)
        if t is None:
            failures += 1
            print("  structured: FAILED -> route to human queue (fail closed)")
        else:
            print(f"  structured: {t.label:<10} {t.severity:<6} {t.reason[:60]}")
    print(f"\nfailures: {failures}/{len(ALERTS)}")   # in production this is a metric, not a print