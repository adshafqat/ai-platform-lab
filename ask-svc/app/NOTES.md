on one terminal in ask-svc/app folder
RAG_LOG_PROMPT=1 uvicorn main:app --port 8000

on the other terminal
ask() { curl -s -X POST http://localhost:8000/v1/rag -H "Content-Type: application/json" -d "$1" | python3 -m json.tool; }


ask '{"question": "Is Vault sealed? How do I check it is OK?"}'