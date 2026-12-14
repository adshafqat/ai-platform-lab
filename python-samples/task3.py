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

chunks=convert_text_into_chunks(RUNBOOK)
for chunk in chunks:
    print(f"{chunk}")

vectors = embed(["search_document: " + chunk[0] for chunk in chunks])

for vector in vectors:
    print(f"{len(vector)}")

# I have calculated vector, the next step for me is to check what macthes with question and return that result.