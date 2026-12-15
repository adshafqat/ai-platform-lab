import numpy as np
from openai import OpenAI

client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")
EMBED_MODEL = "nomic-embed-text"

RUNBOOK = """# Vault runbook (made-up example)

## Unseal Vault
After a restart, Vault starts sealed. Run vault operator unseal three times, each time with a different unseal key.

## Rotate the root token
To rotate the root token, first generate a quorum of unseal keys. Then run vault operator generate-root -init and share the nonce with the key holders.

## Check Vault health
Run vault status. Sealed should be false, and HA Mode should be active on one node.

## Back up Vault
Run vault operator raft snapshot save backup.snap and copy the file off the node.
"""

QUESTION = "Could you explain the vault unseal process"

def convert_text_into_chunks(runbook):
    chunks = []
    for line in runbook.splitlines(): 
        if line.startswith('## ') or line.startswith('# ')  or len(line.strip()) == 0:
            line = ""
        else:
            chunks.append(line.strip())
    return chunks

def embed(chunks):
    response = client.embeddings.create(model=EMBED_MODEL, input=chunks)
    return [item.embedding for item in response.data]

def cosine(a, b):
    a = np.array(a)
    b = np.array(b)
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))

def by_score(item):
    return item[0]

# Reason I am passing chunk so it can map with vector in response
def search(chunks, chunk_vectors, question, top_k=2):
    results = []
    for text, vector in zip(chunks, chunk_vectors):
        score = cosine(question, vector)
        results.append((score, text))
        
    results.sort(key=by_score, reverse=True)
    return results[:top_k]

chunks=convert_text_into_chunks(RUNBOOK)
for chunk in chunks:
    print(f"{chunk}")

result_vectors = embed(["search_document: " + chunk for chunk in chunks])

for vector in result_vectors:
    print(f"{len(vector)}")

question_vector = embed([f"search_query: {QUESTION}"])[0]

print(f"{len(question_vector)}")

results = search(chunks,result_vectors,question_vector)

for score, text in results:
    print(f"[{score:.4f}] {text}")

# pass this result by making this into rule, context and question to a model so it can generate proper results