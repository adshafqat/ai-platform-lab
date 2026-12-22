import json
import sys
from pathlib import Path

from pydantic import BaseModel, ConfigDict

GOLDEN_FILE = Path("02-rag/golden_set.jsonl")
PASS_BAR = 0.8
REFUSAL = "i don't know"
SAFE_BEFORE = ["never ", "not ", "don't "]


class GoldenCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    type: str
    question: str
    must_mention: list[str] = []
    must_not_say: list[str] = []
    should_refuse: bool
    note: str = ""


def read_lines(path):
    return [line for line in Path(path).read_text().splitlines() if line.strip()]


def says(answer, phrase):
    times = answer.count(phrase)
    safe = sum(answer.count(word + phrase) for word in SAFE_BEFORE)
    return times > safe


def check(case, row):
    if row is None:
        return ["no result for this case"]
    if row.get("status") != 200:
        return [f"no answer (status {row.get('status')})"]
    answer = row["answer"].lower().replace("\u2019", "'")
    refused = REFUSAL in answer
    problems = []
    if case.should_refuse and not refused:
        problems.append("should have said I don't know")
    if refused and not case.should_refuse:
        problems.append("said I don't know, but the answer is in the documents (false refusal)")
    for phrase in case.must_mention:
        if phrase not in answer:
            problems.append(f"missing: {phrase!r}")
    for phrase in case.must_not_say:
        if says(answer, phrase):
            problems.append(f"said: {phrase!r}")
    return problems


if len(sys.argv) < 2:
    print("Usage: python 02-rag/score_golden.py <results file>")
    sys.exit(1)

results_file = sys.argv[1]
cases = [GoldenCase.model_validate_json(line) for line in read_lines(GOLDEN_FILE)]
rows = {}
for line in read_lines(results_file):
    row = json.loads(line)
    rows[row["id"]] = row

print(f"Scoring {results_file} against {len(cases)} golden cases")
passed = 0
for case in cases:
    problems = check(case, rows.get(case.id))
    if problems:
        print(f"  FAIL  {case.id}")
        for problem in problems:
            print(f"          - {problem}")
    else:
        passed += 1
        print(f"  PASS  {case.id}")

rate = passed / len(cases)
verdict = "PASS" if rate >= PASS_BAR else "FAIL"
print(f"Passed {passed} of {len(cases)} ({rate:.0%}). Bar: {PASS_BAR:.0%}. Result: {verdict}")
if verdict == "FAIL":
    sys.exit(1)
