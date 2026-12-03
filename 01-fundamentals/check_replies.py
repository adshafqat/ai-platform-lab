from typing import Literal

from pydantic import BaseModel, Field, ValidationError


class Triage(BaseModel):
    label: Literal["actionable", "noise"]
    severity: Literal["low", "medium", "high"]
    reason: str = Field(max_length=200)


REPLIES = {
    "a etcd disk 97%":       '{"label": "actionable", "severity": "high", "reason": "etcd disk nearly full"}',
    "b etcd disk 97%":       '{"label": "Actionable", "severity": "high", "reason": "disk full"}',
    "c pod restarted once":  '{"label": "noise", "severity": "urgent", "reason": "single restart"}',
    "d cert expires in 3d":  '{"label": "noise", "severity": "low", "reason": "certificate is fine"}',
    "e Argo CD OutOfSync":   '{"label": "actionable", "sev',
}

for name, reply in REPLIES.items():
    try:
        t = Triage.model_validate_json(reply)
        print(f"{name:<22} PASSED    label={t.label}, severity={t.severity}")
    except ValidationError as e:
        print(f"{name:<22} REJECTED  {e.errors()[0]['msg']}")