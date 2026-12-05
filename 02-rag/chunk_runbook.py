RUNBOOK = """# Vault runbook (made-up example)

## Unseal Vault
After a restart, Vault starts sealed. Run vault operator unseal three times, each time with a different unseal key.

## Rotate the root token
To rotate the root token, first generate a quorum of unseal keys. Then run vault operator generate-root -init and share the nonce with the key holders.

## Check Vault health
Run vault status. Sealed should be false, and HA Mode should be active on one node.
"""

KEY_STEP = "Then run vault operator generate-root -init"
 

def fixed_chunks(text, size, overlap=0):
    chunks = []
    start = 0
    while start < len(text):
        chunks.append(text[start:start + size])
        if start + size >= len(text):
            break
        start = start + size - overlap
    return chunks


def show(title, chunks):
    print(f"\n===== {title}: {len(chunks)} chunks =====")
    for number, chunk in enumerate(chunks, start=1):
        print(f"--- chunk {number} ({len(chunk)} characters) ---")
        print(chunk)

    for number, chunk in enumerate(chunks, start=1):
        if KEY_STEP in chunk:
            print(f">>> the whole key step is inside chunk {number}")
            return
    print(">>> the key step was CUT IN TWO: no chunk holds all of it")


print(f"The runbook is {len(RUNBOOK)} characters long.")

show("No overlap", fixed_chunks(RUNBOOK, size=150))

print("#########Break########")


show("With overlap", fixed_chunks(RUNBOOK, size=150, overlap=30))