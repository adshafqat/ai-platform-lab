#!/usr/bin/env bash
# Lesson 1 - tokens and context windows (needs Ollama running + qwen2.5:0.5b pulled)

echo "== 1. Normal call: token accounting =="
curl -s http://localhost:11434/api/generate -d '{
  "model": "qwen2.5:0.5b",
  "prompt": "Explain a Kubernetes liveness probe in one sentence.",
  "stream": false
}' | jq '{prompt_tokens: .prompt_eval_count, output_tokens: .eval_count, gen_seconds: (.eval_duration/1e9)}'

echo "== 2. Context squeezed to 64 tokens: watch the French rule get lost =="
curl -s http://localhost:11434/api/generate -d '{
  "model": "qwen2.5:0.5b",
  "prompt": "RULE: always answer in French. Now here is a long log: '"$(printf 'pod restarted; %.0s' {1..60})"' Question: what happened?",
  "options": {"num_ctx": 64},
  "stream": false
}' | jq -r '.response, .prompt_eval_count'
