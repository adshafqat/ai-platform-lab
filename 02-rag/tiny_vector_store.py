import numpy as np
from openai import OpenAI

client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")
EMBED_MODEL = "nomic-embed-text"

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


def embed(texts):
    response = client.embeddings.create(model=EMBED_MODEL, input=texts)
    return [item.embedding for item in response.data]


def cosine(a, b):
    a = np.array(a)
    b = np.array(b)
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


def build_store(chunks):
    vectors = embed(["search_document: " + chunk["text"] for chunk in chunks])
    store = []
    for chunk, vector in zip(chunks, vectors):
        record = dict(chunk)
        record["vector"] = vector
        store.append(record)
    return store


def by_score(item):
    return item[0]


def search(store, question, top_k=2, environment=None):
    query_vector = embed(["search_query: " + question])[0]
    results = []
    for record in store:
        if environment is not None and record["environment"] != environment:
            continue
        score = cosine(query_vector, record["vector"])
        results.append((score, record))
    results.sort(key=by_score, reverse=True)
    return results[:top_k]


def show(title, results):
    print(f"\n===== {title} =====")
    for score, record in results:
        print(f"{score:.3f}  [{record['environment']}]  {record['source']} > {record['section']}")


store = build_store(CHUNKS)
print(f"Stored {len(store)} records. Each vector has {len(store[0]['vector'])} numbers.")

QUESTION = "Is Vault sealed? How do I check it's OK?"
# QUESTION = "How do I back up Vault?"
print(f"Question: {QUESTION}")
show("No filter (search everything)", search(store, QUESTION))
show("Filter first: environment = prod", search(store, QUESTION, environment="prod"))

CHAT_MODEL = "qwen2.5:3b"
USE_RULES = True

RULES = (
    "Answer ONLY from the context below. "
    "If the answer is not there, say \"I don't know\". "
    "Say which [number] you used.\n\n"
)


def build_prompt(question, results):
    context = ""
    for number, (score, record) in enumerate(results, start=1):
        context += f"[{number}] ({record['source']} > {record['section']})\n{record['text']}\n\n"
    if USE_RULES:
        return RULES + f"CONTEXT:\n{context}QUESTION: {question}"
    return f"CONTEXT:\n{context}QUESTION: {question}"


def answer(prompt):
    response = client.chat.completions.create(
        model=CHAT_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
    )
    return response.choices[0].message.content


results = search(store, QUESTION, environment="prod")
prompt = build_prompt(QUESTION, results)
print(f"\n===== Augmented prompt (rules on: {USE_RULES}) =====")
print(prompt)
print(f"\n===== Answer from {CHAT_MODEL} =====")
print(answer(prompt))

def build_messages(question, results):
    context = ""
    for number, (score, record) in enumerate(results, start=1):
        context += f"[{number}] ({record['source']} > {record['section']})\n{record['text']}\n\n"
    return [
        {"role": "system", "content": RULES.strip()},
        {"role": "user", "content": f"CONTEXT:\n{context}QUESTION: {question}"},
    ]


def answer_messages(messages):
    response = client.chat.completions.create(
        model=CHAT_MODEL,
        messages=messages,
        temperature=0,
    )
    return response.choices[0].message.content


messages = build_messages(QUESTION, results)
print("\n===== Messages (rules in the SYSTEM role) =====")
for message in messages:
    print(f"--- {message['role']} ---")
    print(message["content"])
print(f"\n===== Answer from {CHAT_MODEL} (rules in system role) =====")
print(answer_messages(messages))