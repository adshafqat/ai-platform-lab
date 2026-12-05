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


def heading_chunks(text):
    chunks = []
    current = ""
    for line in text.splitlines(keepends=True):
        if line.startswith("## ") and current.strip():
            chunks.append(current)
            current = ""
        current = current + line
    if current.strip():
        chunks.append(current)
    return chunks


chunks = heading_chunks(RUNBOOK)
print(f"Cut at headings: {len(chunks)} chunks")
# print(f"{chunks}")

for number, chunk in enumerate(chunks, start=1):
    print(f"--- chunk {number} ({len(chunk)} characters) ---")
    print(chunk)
for number, chunk in enumerate(chunks, start=1):
    if KEY_STEP in chunk:
        print(f">>> the whole key step is inside chunk {number}")