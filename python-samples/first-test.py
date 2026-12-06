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

KEY_STEP = "Then run vault operator generate-root -init"

from dataclasses import dataclass

@dataclass
class Value:
    heading: str = ""
    subject: str = ""

def calculate_chunks(runbook):
    chunks: list[Value] = []
    value = None
    for line in runbook.splitlines(runbook):
        
        if line.startswith("## "):
            value = Value()
            chunks.append(value)
            value.heading = line.strip()
        else:
            if(value!=None):
                value.subject = value.subject + line.strip()
    return chunks

results=calculate_chunks(RUNBOOK)
keystep_chunk = 0
for i in range(len(results)):
    print(f"Chunk {i + 1} Heading: {results[i].heading}")
    print(f"Chunk {i + 1} Body: {results[i].subject}")
    if KEY_STEP in results[i].subject:
        keystep_chunk = i + 1

print(f"Found KeyStep in Chunck: {keystep_chunk}")
