import json
from collections import Counter

from pydantic import BaseModel, ConfigDict, ValidationError


class GoldenCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    type: str
    question: str
    must_mention: list[str] = []
    must_not_say: list[str] = []
    should_refuse: bool
    note: str = ""


cases = []
problems = 0

with open("02-rag/golden_set.jsonl") as file:
    for line_number, line in enumerate(file, start=1):
        if not line.strip():
            continue
        try:
            cases.append(GoldenCase.model_validate_json(line))
        except ValidationError as error:
            problems += 1
            print(f"line {line_number}: NOT a valid golden case")
            print(error)

print(f"{len(cases)} golden cases loaded, {problems} problems")
print("by type:", dict(Counter(case.type for case in cases)))

refuse = sum(case.should_refuse for case in cases)
print(f"should answer: {len(cases) - refuse}, should refuse: {refuse}")

for case in cases:
    if not case.should_refuse and not case.must_mention:
        print(f"warning: {case.id} should answer but has nothing in must_mention")
