from openai import OpenAI

# Same client you'd use for vLLM or Azure OpenAI. Only base_url and key change.
client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")  # Ollama ignores the key

def ask(temp, max_tokens=60):
    r = client.chat.completions.create(
        model="qwen2.5:0.5b",
        messages=[
            {"role": "system", "content": "You are a terse SRE."},
            {"role": "user", "content": "Give a name for a new Kubernetes namespace for a payments team."},
        ],
        temperature=temp,
        max_tokens=max_tokens,
    )
    c = r.choices[0]
    print(f"T={temp:<4} finish={c.finish_reason:<7} in={r.usage.prompt_tokens} out={r.usage.completion_tokens} | {c.message.content.strip()[:80]!r}")

for t in (0, 0, 0, 1.5, 1.5, 1.5):
    ask(t)

print("\n-- deliberately starve max_tokens --")
ask(0, max_tokens=5)
