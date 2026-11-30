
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
- engine_inputs = list[TokensInput]
- render_chat流程，主要将输入转换为token
```
class TokensInput(_InputOptions):
    """Represents token-based input to the engine."""

    type: Literal["token"]
    """The type of input."""

    prompt_token_ids: list[int]
    """The token IDs of the prompt."""

    prompt: NotRequired[str]
    """The prompt text corresponding to the token IDs, if available."""

    prompt_token_offsets: NotRequired[list[tuple[int, int]] | None]
    """Char-level (start, end) offsets per token, propagated from the
    renderer's TokensPrompt when offsets were computed."""

    assistant_tokens_mask: NotRequired[list[int] | None]
    """Per-token 0/1 mask marking assistant-generated tokens.
    Populated when ``return_assistant_tokens_mask=True`` is set on the
    render request and the chat template supports ``{% generation %}``."""

ChatCompletionRequest
  │
  ▼
Mistral 兼容处理 ──▶ 校验 tool_choice ──▶ 生成 tool_dicts
  │
  ├─ use_harmony=False ──▶ validate_chat_template() ──▶ preprocess_chat()
  │
  └─ use_harmony=True  ──▶ parser.adjust_request()（若存在）
                                │
                                ▼
                         _make_request_with_harmony()
                                │
                 _reused_prompt_token_ids() 有值 ?
                  ├── 是 ──▶ tokens_input(reuse_ids) ──▶ 返回 ([], [engine_input])
                  └── 否 ──▶ maybe_serialize_tool_calls()
                                │
                                ▼
                         extract_instructions_from_messages()
                                │
                                ▼
                         assert 无 browsing/code_interpreter
                         reasoning_effort == "none" ? ──(是)──▶ raise VLLMValidationError
                                │ (否)
                                ▼
                         build_harmony_preamble() ──▶ 追加至 messages
                                │
                                ▼
                         parse_chat_inputs_to_harmony_messages() ──▶ 追加至 messages
                                │
                                ▼
                         render_for_completion(messages) ──▶ prompt_token_ids
                                │
                                ▼
                         tokens_input(prompt_token_ids) ──▶ 返回 (messages, [engine_input])

conversation = [{'role': 'user', 'content': [...]}],
engine_inputs = [{'type': 'token', 'prompt_token_ids': [...], 'prompt': '<bos><|turn>user\n请用一句话介绍什么是大语言模型。<turn|>\n<|turn>model\n<|channel>thought\n<channel|>', 'arrival_time': 1796049071.4201205}],
result = ([{...}], [{...}])
```
- get_max_token
```
【输入长度】
  原始输入长度
     │
     ├─ 无 truncate_prompt_tokens ─────────▶ 实际输入 = 原始输入
     ├─ truncate_prompt_tokens = -1 ───────▶ 实际输入 = min(原始输入, 模型总上限)
     └─ truncate_prompt_tokens = N(>0) ───▶ 实际输入 = min(原始输入, N)
     │
     ▼
  实际输入 > 模型总上限 ? ──(是)──▶ 报错退出
     │ (否)
     ▼
【四个输出上限候选】
  1. 窗口剩余空间  = 模型总上限 - 实际输入
  2. 请求/默认上限 = 请求 max_tokens ?? 默认 max_tokens ?? 无
  3. 管理员强制上限 = override_max_tokens ?? 无
  4. 平台硬件上限  = 平台按实际输入算出的上限 ?? 无
     │
     ▼
【最终结果】
  在“有具体数值”的候选中取【最小值】（木桶最短板）
```

- engine_client: EngineClient
- /home/neo/workspace/vllm/vllm/v1/engine/async_llm.py
- AsyncLLM.generate
- - AsyncLLM.add_request：返回RequestOutputCollector
  - self.input_processor.process_inputs: InputProcessor： 负责将请求转换为EngineCoreRequest
  - - /home/neo/workspace/vllm/vllm/v1/engine/input_processor.py
  - _run_output_handler()启动输出处理循环
  - - AsyncMPClient.get_output_async: 从outputs_queue一个asyncio.Queue中提取数据
    - OutputProcessor：对输出请求进行处理；检测停止词；将EngineCoreOutput转换为上层输出
  - - RequestOutputCollector：每个请求一个的输出收集器，会注入到OutputProcessor的req_state的中
    - OutputProcessor.process_outputs：会使用req_state.queue.put(request_output)，将返回放入RequestOutputCollector
- - AsyncLLM._add_request:
  - - output_processor.add_request: ：self.request_states[request_id] = req_state ,更新req_state
    - AsyncMPClient.add_request_async
    - - AsyncMPClient._send_input:使用zmqsocket发送消息；需要传入enginecore启动时注册的identity
      - AsyncMPClient._ensure_output_queue_task:监听zmq socket，输出解码和处理后，放入outputs_queue
- - 循环调用RequestOutputCollector.get 获取输出
```
generator = self.engine_client.generate(
                    engine_input,
                    sampling_params,
                    sub_request_id,
                    lora_request=lora_request,
                    trace_headers=trace_headers,
                    priority=self._get_priority(request, raw_request),
                    data_parallel_rank=data_parallel_rank,
                    session_id=session_id,
                    reasoning_ended=reasoning_ended,
                    reasoning_parser_kwargs={
                        "chat_template_kwargs": self._engine_chat_template_kwargs(
                            chat_template_kwargs
                        ),
                    }
                    if parser is not None and parser.reasoning_parser is not None
                    else None,
                )

调用 generate(...)
  │
  ▼
await add_request() ──(建流/处理输入/注册Detokenizer/发往EngineCore)──▶ 拿到队列 q
  │
  ▼
循环拉取 q（get_nowait() || await get()）
  │
  ├─ out is not STREAM_FINISHED ──▶ yield out 给调用方
  │
  ▼  (out.finished == True 正常结束，或中途抛异常)
异常处理分支：
  ├─ CancelledError / GeneratorExit / InputStreamError / Exception
  │     └─▶ 若 q 非空：await abort(q.request_id, internal=True) -> 记日志 -> 抛出对应异常/EngineGenerateError
  └─ EngineDeadError / VLLMClientError / GracefulHTTPError
        └─▶ 记日志 -> 直接原样抛出
  │
  ▼  (finally)
若 q 非空 ──▶ q.close()

add_request(...)
  │
  ├─ [旁路] 引擎/参数/n>1 校验；AsyncGenerator 走 _add_streaming_input_request()
  │
  ▼
1. 构造 EngineCoreRequest
     ├─ EngineInput (dict) ──▶ input_processor.process_inputs(...)
     └─ Raw prompt        ──▶ await input_processor.process_inputs_async(...)
  │
  ▼
2. 准备上下文
     回填 reasoning_* ──▶ input_processor.assign_request_id()
     ──▶ _run_output_handler() ──▶ RequestOutputCollector(...)
  │
  ▼
3. 请求分发
     ├─ 单请求 (pooling 或 n==1) ──▶ await _add_request(request, ..., None, 0, queue)
     └─ 多样本 (n>1)            ──▶ ParentRequest.get_child_info(idx) 循环调用 await _add_request(child_request, ..., parent_request, idx, queue)
  │
  ▼
4. 落地提交（_add_request 主干）
     output_processor.add_request(...)  [同步，防竞态]
       │
       ▼
     await engine_core.add_request_async(req)  [跨进程投递]
  │
  ▼
返回 queue

              AsyncMPClient
                    |
          +---------+---------+
          |                   |
          v                   |
     请求发送阶段              |
          |                   |
   add_request_async()        |
          |                   |
   request.client_index       |
          |                   |
   _send_input(ADD, request)  |
          |                   |
   encoder.encode(request)    |
          |                   |
   _send_input_message()      |
          |                   |
   input_socket               |
   .send_multipart()          |
          |                   |
          v                   |
      Engine Core             |
          |                   |
          | 产生输出            |
          |                   |
          v                   |
     output_socket            |
          |                   |
          +-------------------+
                    |
                    v
       _ensure_output_queue_task()
                    |
                    v
       create_task(process_outputs_socket)
                    |
                    v
             recv_multipart()
                    |
                    v
             decoder.decode()
                    |
                    v
             EngineCoreOutputs
                    |
             +------+------+
             |             |
             v             v
       utility_output   普通输出
             |             |
       按 call_id 分类   output_handler
             |             |
       Utility 处理    outputs / stats
             |             |
             |             v
             |       outputs_queue
             |             |
             |             v
             |       上层输出分发
             |             |
             |             v
             |    RequestOutputCollector
             |             |
             |             v
             |       Async Generate
             |             |
             +-------------+
                    |
                    v
                 返回结果

```
