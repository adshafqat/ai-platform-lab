SOURCE = "vault-runbook.md"

RUNBOOK = """# Vault runbook (made-up example)

## Unseal Vault
After a restart, Vault starts sealed. Run vault operator unseal three times, each time with a different unseal key.

## Rotate the root token
To rotate the root token, first generate a quorum of unseal keys. Then run vault operator generate-root -init and share the nonce with the key holders.

## Check Vault health
Run vault status. Sealed should be false, and HA Mode should be active on one node.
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


def add_metadata(chunks, source):
    labelled = []
    for chunk in chunks:
        lines = chunk.strip().splitlines()
        heading = lines[0]
        body = lines[1:]
        if not body:
            print(f"skipped a title-only chunk: {heading}")
            continue
        labelled.append({
            "source": source,
            "section": heading.lstrip("# "),
            "text": chunk.strip(),
        })
    return labelled


chunks = add_metadata(heading_chunks(RUNBOOK), SOURCE)
print(f"Kept {len(chunks)} chunks\n")
for number, chunk in enumerate(chunks, start=1):
    print(f"--- chunk {number} ---")
    print(f"source : {chunk['source']}")
    print(f"section: {chunk['section']}")
    print(chunk["text"])
    print()
for chunk in chunks:
    if KEY_STEP in chunk["text"]:
        print(f">>> key step found in {chunk['source']}, section \"{chunk['section']}\"")