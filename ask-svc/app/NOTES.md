on one terminal in ask-svc/app folder
RAG_LOG_PROMPT=1 uvicorn main:app --port 8000

on the other terminal
ask() { curl -s -X POST http://localhost:8000/v1/rag -H "Content-Type: application/json" -d "$1" | python3 -m json.tool; }


ask '{"question": "Is Vault sealed? How do I check it is OK?"}'


Start Ollama model for embadding 
RAG_CHAT_BASE_URL=http://localhost:8001/v1 RAG_CHAT_MODEL=Qwen/Qwen2.5-0.5B-Instruct uvicorn main:app --port 8000

Start vLLM using docker 
docker run --rm --name vllm   -p 8001:8000   --shm-size=4g   -v ~/.cache/huggingface:/root/.cache/huggingface   -e VLLM_CPU_KVCACHE_SPACE=2   -e VLLM_CPU_OMP_THREADS_BIND=0-2   vllm/vllm-openai-cpu:latest-x86_64   Qwen/Qwen2.5-0.5B-Instruct   --enforce-eager   --dtype bfloat16   --max-model-len 4096

Test with curl 
curl -s -X POST http://localhost:8000/v1/rag   -H "Content-Type: application/json"   -d '{"question": "Is Vault sealed? How do I check it is OK?"}' | python3 -m json.tool


kind export kubeconfig --name ai-lab

kubectl get nodes
kubectl get pods