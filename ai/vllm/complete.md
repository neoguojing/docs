
/home/neo/workspace/vllm/vllm/entrypoints/openai/chat_completion/api_router.py
/home/neo/workspace/vllm/vllm/entrypoints/openai/chat_completion/serving.py
- create_chat_completion 流程
```
ChatCompletionRequest
  │
  ▼
初始化 parser ──▶ render_chat_request() ──(报错)──▶ ErrorResponse
  │ (ok)
  ▼
生成 request_id / metadata / LoRA / DP rank
  │
  ▼
遍历 engine_inputs:
  算 max_tokens & 采样参数 ──▶ 记日志 / 拿 trace & session
  │
  ├─ BeamSearchParams ──▶ self.beam_search()
  └─ SamplingParams   ──▶ 算 reasoning_ended ──▶ engine_client.generate()
  │
  ▼
assert len(generators) == 1 ──▶ 拿唯一 result_generator
  │
  ├─ stream=True  ──▶ return chat_completion_stream_generator()
  └─ stream=False ──▶ await chat_completion_full_generator()
```
