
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
- EngineCore 进程
- - process_input_sockets 线程： 接收_send_input的消息，解码
  - - self.preprocess_add_request(req)
    -  self.input_queue.put_nowait： queue.Queue[tuple[EngineCoreRequestType, Any]]()
  - process_output_sockets线程:
  - -  从input_queue获取消息：self.output_queue = queue.Queue[tuple[int, EngineCoreOutputs] | bytes]()
    -  编码,zmq push 发送
  - run_busy_loop主线程：
  - - _process_input_queue
  - - - self.input_queue.get
    - - _handle_client_request：  self.scheduler.add_request(request) 向调度器添加请求
    - _maybe_publish_request_counts
    - _process_engine_step
    - - self.step_fn()
      -  self.output_queue.put_nowait(output)： 将模型输出放入队列
    - _maybe_publish_request_counts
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


                   Frontend / AsyncMPClient
                            |
             +--------------+---------------+
             |                              |
          请求发送                       输出接收
             |                              ^
             v                              |
    add_request_async()             output_socket
             |                              ^
             v                              |
       _send_input()                        |
             |                              |
             v                              |
   _send_input_message()                    |
             |                              |
             v                              |
    DEALER -> ROUTER                        |
             |                              |
             v                              |
=============================================
              EngineCore 进程
=============================================

       输入 IO 线程                    输出 IO 线程
             |                              ^
             v                              |
  process_input_sockets()        process_output_sockets()
             |                              ^
             |                              |
      zmq.Poller.poll()              output_queue.get()
             |                              ^
             v                              |
      recv_multipart()              (client_index, outputs)
             |                              ^
             v                              |
      解析 request_type              Engine Core 输出
             |                              ^
       +-----+------+                       |
       |     |      |                       |
      ADD  UTILITY  其他                    |
       |     |      |                       |
       v     v      v                       |
    解码器  特殊处理  解码器                  |
       |     |      |                       |
       v     |      +---- ABORT ------------+
 preprocess  |             |
       |     |             v
       |     |        aborts_queue
       |     |
       +-----+----------------------+
                                    |
                                    v
                              input_queue
                                    |
                                    v
                          Engine Core busy loop
                                    |
                                    v
                              Scheduler
                                    |
                                    v
                             模型执行 / 推理
                                    |
                                    v
                             Engine Core 输出
                                    |
                                    v
                               output_queue
                                    |
                                    v
                         process_output_sockets()
                                    |
                         +----------+----------+
                         |                     |
                  client_index >= 0      client_index == -1
                         |                     |
                         v                     v
                  MsgpackEncoder          MsgpackEncoder
                         |                     |
                         v                     v
                  PUSH -> 前端             PUSH -> Coordinator
                         |
                         v
                  AsyncMPClient
                         |
                         v
                   outputs_queue
                         |
                         v
                 上层输出分发逻辑
                         |
                         v
               RequestOutputCollector
                         |
                         v
                  async generate()

```

# vLLM 请求处理与 EngineCore 通信流程

## 1. 整体架构

核心源码：

| 文件 | 职责 |
|---|---|
| `vllm/entrypoints/openai/chat_completion/api_router.py` | OpenAI Chat Completion API 入口 |
| `vllm/entrypoints/openai/chat_completion/serving.py` | Chat Completion 请求处理、参数转换及生成结果 |
| `vllm/v1/engine/async_llm.py` | AsyncLLM 异步请求管理 |
| `vllm/v1/engine/input_processor.py` | 输入处理，将请求转换为 EngineCoreRequest |

整体调用链：

```text
OpenAI Chat Completion API
        |
        v
create_chat_completion()
        |
        v
render_chat_request()
        |
        v
engine_inputs: list[TokensInput]
        |
        v
engine_client.generate()
        |
        v
AsyncLLM.generate()
        |
        v
AsyncLLM.add_request()
        |
        +-- InputProcessor.process_inputs()
        |
        +-- OutputProcessor.add_request()
        |
        v
AsyncMPClient.add_request_async()
        |
        v
ZMQ DEALER -> ROUTER
        |
        v
EngineCore
        |
        +-- process_input_sockets()
        |
        +-- input_queue
        |
        +-- run_busy_loop()
        |       |
        |       v
        |    Scheduler
        |       |
        |       v
        |    模型执行
        |
        +-- output_queue
                |
                v
        process_output_sockets()
                |
                v
        ZMQ PUSH
                |
                v
        AsyncMPClient
                |
                v
        outputs_queue
                |
                v
        OutputProcessor
                |
                v
        RequestOutputCollector
                |
                v
        AsyncLLM.generate()
                |
                v
        Chat Completion 响应
```

---

## 2. Chat Completion 请求入口

核心函数：`create_chat_completion()`

执行流程：

```text
ChatCompletionRequest
        |
        v
初始化 parser
        |
        v
render_chat_request()
        |
        +-- 异常 -> ErrorResponse
        |
        v
生成 request_id / metadata / LoRA / DP rank
        |
        v
遍历 engine_inputs
        |
        +-- 计算 max_tokens
        |
        +-- 构造采样参数
        |
        +-- 记录日志
        |
        +-- 获取 trace / session
        |
        +-- BeamSearchParams
        |       |
        |       v
        |   self.beam_search()
        |
        +-- SamplingParams
                |
                v
          计算 reasoning_ended
                |
                v
          engine_client.generate()
                |
                v
       assert len(generators) == 1
                |
                v
        获取唯一 result_generator
                |
        +-------+--------+
        |                |
     stream=True     stream=False
        |                |
        v                v
  stream_generator   full_generator
        |                |
        v                v
  流式响应返回       await 完整响应
```

### 2.1 TokensInput

`engine_inputs` 类型为：

```python
list[TokensInput]
```

`TokensInput` 表示已经转换为 Token ID 的引擎输入。

```python
class TokensInput(_InputOptions):
    """Represents token-based input to the engine."""

    type: Literal["token"]

    prompt_token_ids: list[int]

    prompt: NotRequired[str]

    prompt_token_offsets: NotRequired[
        list[tuple[int, int]] | None
    ]

    assistant_tokens_mask: NotRequired[
        list[int] | None
    ]
```

| 字段 | 作用 |
|---|---|
| `type` | 输入类型，固定为 `token` |
| `prompt_token_ids` | Prompt 对应的 Token ID |
| `prompt` | Token ID 对应的原始文本（如果存在） |
| `prompt_token_offsets` | 每个 Token 对应的字符级 `(start, end)` 偏移 |
| `assistant_tokens_mask` | 每个 Token 的 0/1 标记，表示是否为 Assistant 生成的 Token |

补充：

- `prompt_token_offsets` 来自 renderer 的 `TokensPrompt`，在计算 offsets 时传递。
- `assistant_tokens_mask` 需要设置 `return_assistant_tokens_mask=True`，并且 Chat Template 支持 `{% generation %}`。

### 2.2 render_chat_request 输入转换

主要职责：将 Chat Completion 消息转换为引擎可以处理的 Token 输入。

```text
ChatCompletionRequest
        |
        v
Mistral 兼容处理
        |
        v
校验 tool_choice
        |
        v
生成 tool_dicts
        |
        +--------------------------+
        |                          |
   use_harmony=False          use_harmony=True
        |                          |
        v                          v
validate_chat_template()     parser.adjust_request()
        |                     (如果存在)
        v                          |
preprocess_chat()                 v
                         _make_request_with_harmony()
                                  |
                                  v
                         _reused_prompt_token_ids()
                                  |
                         +--------+--------+
                         |                 |
                        有值               无值
                         |                 |
                         v                 v
                    tokens_input()   maybe_serialize_tool_calls()
                         |                 |
                         v                 v
                    返回 engine_input  extract_instructions_from_messages()
                                           |
                                           v
                                    检查 browsing /
                                    code_interpreter
                                           |
                                           v
                                    reasoning_effort
                                    == "none" ?
                                           |
                                      是 -> 抛异常
                                           |
                                          否
                                           |
                                           v
                                    build_harmony_preamble()
                                           |
                                           v
                                    追加至 messages
                                           |
                                           v
                                    parse_chat_inputs_to_
                                    harmony_messages()
                                           |
                                           v
                                    追加至 messages
                                           |
                                           v
                                    render_for_completion()
                                           |
                                           v
                                    prompt_token_ids
                                           |
                                           v
                                    tokens_input()
                                           |
                                           v
                                    返回 engine_input
```

Harmony 分支中的关键处理：

1. `parser.adjust_request()`：调整请求（如果 parser 提供该方法）。
2. `_reused_prompt_token_ids()`：检查是否可以复用已有 Prompt Token。
3. `maybe_serialize_tool_calls()`：处理 Tool Calls 序列化。
4. `extract_instructions_from_messages()`：提取指令。
5. 检查是否包含 `browsing` / `code_interpreter`。
6. `reasoning_effort == "none"` 时抛出 `VLLMValidationError`。
7. `build_harmony_preamble()`：构造 Harmony 前缀。
8. `parse_chat_inputs_to_harmony_messages()`：转换消息。
9. `render_for_completion()`：生成 `prompt_token_ids`。

两种返回情况：

```python
# 复用已有 Token ID
return [], [engine_input]

# 正常解析和渲染
return messages, [engine_input]
```

示例：

```python
conversation = [
    {
        "role": "user",
        "content": [...]
    }
]

engine_inputs = [
    {
        "type": "token",
        "prompt_token_ids": [...],
        "prompt": (
            "<bos><|turn>user\n"
            "请用一句话介绍什么是大语言模型。"
            "<turn|>\n"
            "<|turn>model\n"
            "<|channel>thought\n"
            "<channel|>"
        ),
        "arrival_time": 1796049071.4201205
    }
]
```

---

## 3. max_tokens 计算

核心函数：`get_max_token`

### 3.1 输入长度处理

```text
原始输入长度
    |
    +-- truncate_prompt_tokens 未设置
    |       |
    |       v
    |   实际输入 = 原始输入
    |
    +-- truncate_prompt_tokens = -1
    |       |
    |       v
    |   实际输入 = min(原始输入, 模型总上限)
    |
    +-- truncate_prompt_tokens = N (>0)
            |
            v
        实际输入 = min(原始输入, N)
```

随后检查：

```text
实际输入 > 模型总上限 ?
        |
        +-- 是 -> 报错退出
        |
        +-- 否 -> 继续计算输出上限
```

### 3.2 输出 Token 上限

存在四个候选上限：

| 候选 | 计算方式 |
|---|---|
| 窗口剩余空间 | 模型总上限 - 实际输入长度 |
| 请求/默认上限 | 请求 `max_tokens` ?? 默认 `max_tokens` ?? 无 |
| 管理员强制上限 | `override_max_tokens` ?? 无 |
| 平台硬件上限 | 平台根据实际输入计算的上限 ?? 无 |

最终规则：

```text
max_tokens = 所有有效数值候选中的最小值
```

即取最严格的输出限制。

---

## 4. AsyncLLM 请求处理

核心文件：

`vllm/v1/engine/async_llm.py`

核心接口：

- `AsyncLLM.generate()`
- `AsyncLLM.add_request()`
- `AsyncLLM._add_request()`
- `_run_output_handler()`

### 4.1 AsyncLLM.generate()

上层调用：

```python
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
    reasoning_parser_kwargs=...,
)
```

执行流程：

```text
generate()
    |
    v
await add_request()
    |
    +-- 建立请求
    +-- 处理输入
    +-- 注册 Detokenizer
    +-- 发送请求至 EngineCore
    |
    v
获得 RequestOutputCollector (q)
    |
    v
循环拉取输出
    |
    +-- q.get_nowait()
    |
    +-- await q.get()
    |
    v
判断输出
    |
    +-- out != STREAM_FINISHED
    |       |
    |       v
    |    yield out
    |
    +-- out.finished == True
            |
            v
         正常结束
```

异常处理：

| 异常 | 处理 |
|---|---|
| `CancelledError` | 请求取消处理 |
| `GeneratorExit` | Generator 退出处理 |
| `InputStreamError` | 输入流异常处理 |
| `Exception` | 通用异常处理 |
| `EngineDeadError` | 记录日志，原样抛出 |
| `VLLMClientError` | 记录日志，原样抛出 |
| `GracefulHTTPError` | 记录日志，原样抛出 |

前四类异常的处理：

```text
异常发生
    |
    v
如果 q 非空
    |
    v
await abort(q.request_id, internal=True)
    |
    v
记录日志
    |
    v
抛出对应异常 / EngineGenerateError
```

最后执行：

```python
finally:
    if q is not None:
        q.close()
```

---

## 5. AsyncLLM.add_request()

`add_request()` 负责请求准备、输入处理、状态注册和请求分发。

### 5.1 整体流程

```text
add_request()
    |
    v
旁路检查
    |
    +-- 引擎 / 参数 / n > 1 校验
    |
    +-- AsyncGenerator
    |       |
    |       v
    |   _add_streaming_input_request()
    |
    v
1. 构造 EngineCoreRequest
    |
    +-- EngineInput (dict)
    |       |
    |       v
    |   input_processor.process_inputs()
    |
    +-- Raw prompt
            |
            v
        await input_processor.process_inputs_async()
    |
    v
2. 准备上下文
    |
    +-- 回填 reasoning_*
    |
    +-- input_processor.assign_request_id()
    |
    +-- _run_output_handler()
    |
    +-- 创建 RequestOutputCollector
    |
    v
3. 请求分发
    |
    +-- 单请求 (pooling 或 n == 1)
    |       |
    |       v
    |   await _add_request(
    |       request, ..., None, 0, queue
    |   )
    |
    +-- 多样本 (n > 1)
            |
            v
        ParentRequest.get_child_info(idx)
            |
            v
        循环调用 _add_request()
            |
            v
        child_request
    |
    v
4. _add_request() 主干
    |
    +-- output_processor.add_request()
    |       |
    |       v
    |   注册 req_state
    |
    +-- await engine_core.add_request_async(req)
            |
            v
        跨进程投递
    |
    v
返回 RequestOutputCollector
```

### 5.2 关键对象及职责

| 对象 / 函数 | 职责 |
|---|---|
| `EngineCoreRequest` | EngineCore 接收的请求对象 |
| `InputProcessor` | 将上层输入转换为 EngineCoreRequest |
| `process_inputs()` | 处理 EngineInput |
| `process_inputs_async()` | 异步处理 Raw prompt |
| `assign_request_id()` | 分配请求 ID |
| `OutputProcessor` | 管理输出请求状态 |
| `RequestOutputCollector` | 单个请求对应的输出收集器 |
| `ParentRequest` | 管理 n > 1 的父子请求 |
| `_add_request()` | 注册请求并发送至 EngineCore |
| `AsyncMPClient` | 负责跨进程请求发送和输出接收 |

### 5.3 OutputProcessor 与 RequestOutputCollector

请求注册：

```python
output_processor.add_request(...)
```

内部维护：

```python
self.request_states[request_id] = req_state
```

`RequestOutputCollector`：

- 每个请求对应一个输出收集器。
- 在 `OutputProcessor` 的 `req_state` 中关联。
- 用于将异步输出传递给对应的 `generate()`。

输出处理：

```python
# OutputProcessor.process_outputs()

req_state.queue.put(request_output)
```

即将请求输出放入对应的 `RequestOutputCollector` 队列。

注意：`output_processor.add_request()` 是同步执行的，目的是避免请求状态注册与输出到达之间的竞态。

---

## 6. AsyncMPClient 跨进程通信

核心职责：

1. 将请求发送给 EngineCore。
2. 监听 EngineCore 输出 Socket。
3. 解码输出并分类处理。
4. 将普通输出放入 `outputs_queue`。
5. 由 OutputProcessor 分发到对应请求。

### 6.1 请求发送链路

```text
AsyncMPClient
    |
    v
add_request_async()
    |
    v
request.client_index
    |
    v
_send_input(ADD, request)
    |
    v
encoder.encode(request)
    |
    v
_send_input_message()
    |
    v
input_socket.send_multipart()
    |
    v
EngineCore
```

关键函数：

| 函数 / 属性 | 职责 |
|---|---|
| `add_request_async()` | 异步提交请求 |
| `request.client_index` | 标识请求所属客户端 |
| `_send_input()` | 组织请求发送 |
| `encoder.encode()` | 编码请求 |
| `_send_input_message()` | 发送消息 |
| `input_socket` | 请求发送 Socket |
| `send_multipart()` | ZMQ 多帧消息发送 |

### 6.2 输出接收链路

```text
EngineCore
    |
    v
output_socket
    |
    v
AsyncMPClient._ensure_output_queue_task()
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
    +----------------------+
    |                      |
 utility_output         普通输出
    |                      |
    v                      v
按 call_id 分类       output_handler
    |                      |
    v                      v
Utility 处理          outputs / stats
                           |
                           v
                     outputs_queue
                           |
                           v
                     OutputProcessor
                           |
                           v
                 RequestOutputCollector
                           |
                           v
                    Async Generate
                           |
                           v
                       返回结果
```

补充：

- `outputs_queue` 是 `asyncio.Queue`。
- `AsyncMPClient.get_output_async()` 从 `outputs_queue` 中异步获取数据。
- Utility 输出根据 `call_id` 分类处理。
- 普通输出进入 `output_handler`，处理 outputs / stats。
- `OutputProcessor` 进一步完成请求级输出分发。

---

## 7. EngineCore 进程内部架构

EngineCore 主要包含三个执行部分：

| 执行部分 | 职责 |
|---|---|
| `process_input_sockets` 线程 | 接收并解码前端请求 |
| `process_output_sockets` 线程 | 从输出队列取出结果并发送 |
| `run_busy_loop` 主线程 | 处理输入队列、调度请求、执行模型 |

### 7.1 输入线程：process_input_sockets

接收前端 `_send_input()` 发送的消息。

```text
ZMQ input_socket
      |
      v
zmq.Poller.poll()
      |
      v
recv_multipart()
      |
      v
解析 request_type
      |
      +-- ADD
      |    |
      |    v
      |  解码器
      |    |
      |    v
      |  preprocess_add_request(req)
      |    |
      |    v
      |  input_queue.put_nowait()
      |
      +-- UTILITY
      |    |
      |    v
      |  特殊处理
      |
      +-- 其他
           |
           v
         解码器
           |
           v
         特殊请求处理
```

其中：

```python
self.input_queue = queue.Queue[
    tuple[EngineCoreRequestType, Any]
]()
```

ADD 请求经过：

```python
self.preprocess_add_request(req)
```

最终放入：

```python
self.input_queue.put_nowait(...)
```

### 7.2 主线程：run_busy_loop

负责实际的请求处理和调度。

```text
run_busy_loop()
      |
      v
_process_input_queue()
      |
      v
input_queue.get()
      |
      v
_handle_client_request()
      |
      v
scheduler.add_request(request)
      |
      v
_maybe_publish_request_counts()
      |
      v
_process_engine_step()
      |
      v
self.step_fn()
      |
      v
output_queue.put_nowait(output)
      |
      v
_maybe_publish_request_counts()
```

核心职责：

- 从 `input_queue` 获取请求。
- 通过 `_handle_client_request()` 将请求添加到 Scheduler。
- `scheduler.add_request(request)` 完成请求注册。
- `_process_engine_step()` 推进引擎执行。
- `self.step_fn()` 执行一步引擎计算。
- 将输出放入 `output_queue`。

### 7.3 输出线程：process_output_sockets

从 EngineCore 输出队列获取数据，编码后发送。

```python
self.output_queue = queue.Queue[
    tuple[int, EngineCoreOutputs] | bytes
]()
```

处理流程：

```text
output_queue.get()
      |
      v
获取 (client_index, outputs)
      |
      v
编码
      |
      v
ZMQ PUSH 发送
```

---

## 8. ZMQ 通信架构

### 8.1 请求与响应方向

前端使用 DEALER，EngineCore 输入端使用 ROUTER。

```text
          Frontend / AsyncMPClient
                     |
          +----------+----------+
          |                     |
        请求发送              输出接收
          |                     ^
          v                     |
   add_request_async()     output_socket
          |                     ^
          v                     |
     _send_input()              |
          |                     |
          v                     |
  _send_input_message()         |
          |                     |
          v                     |
      DEALER -> ROUTER           |
          |                     |
========================================
             EngineCore
========================================

       输入 IO 线程             输出 IO 线程
            |                       ^
            v                       |
  process_input_sockets()  process_output_sockets()
            |                       ^
            v                       |
      zmq.Poller.poll()       output_queue.get()
            |                       ^
            v                       |
      recv_multipart()       (client_index, outputs)
            |                       ^
            v                       |
      解析 request_type       Engine Core 输出
            |                       ^
       +----+------+                |
       |    |      |                |
      ADD UTILITY 其他              |
       |    |      |                |
       v    v      v                |
     解码 特殊处理 解码               |
       |                           |
       v                           |
 preprocess                        |
       |                           |
       +---------------------------+
                   |
                   v
               input_queue
                   |
                   v
           Engine Core busy loop
                   |
                   v
                Scheduler
                   |
                   v
              模型执行 / 推理
                   |
                   v
              Engine Core 输出
                   |
                   v
               output_queue
                   |
                   v
        process_output_sockets()
                   |
          +--------+--------+
          |                 |
   client_index >= 0   client_index == -1
          |                 |
          v                 v
    MsgpackEncoder     MsgpackEncoder
          |                 |
          v                 v
      PUSH -> 前端      PUSH -> Coordinator
          |
          v
      AsyncMPClient
          |
          v
      outputs_queue
          |
          v
      上层输出分发
          |
          v
  RequestOutputCollector
          |
          v
    async generate()
```

### 8.2 client_index 的作用

EngineCore 输出线程根据 `client_index` 区分发送目标：

| 条件 | 处理 |
|---|---|
| `client_index >= 0` | 使用 `MsgpackEncoder` 编码，通过 PUSH 发送给前端 |
| `client_index == -1` | 使用 `MsgpackEncoder` 编码，通过 PUSH 发送给 Coordinator |

### 8.3 ABORT 请求

ABORT 属于其他请求类型的处理分支：

```text
ABORT
  |
  v
对应解码 / 处理
  |
  v
aborts_queue
```

与 ADD 请求不同，ABORT 进入 `aborts_queue`，而 ADD 请求经过预处理后进入 `input_queue`。

---

## 9. 核心队列与数据流总结

| 队列 | 所属位置 | 作用 |
|---|---|---|
| `input_queue` | EngineCore | 保存前端发来的待处理请求，类型为 `queue.Queue` |
| `output_queue` | EngineCore | 保存引擎产生的输出，类型为 `queue.Queue` |
| `aborts_queue` | EngineCore | 保存 ABORT 请求 |
| `outputs_queue` | AsyncMPClient | 保存从 EngineCore 接收并处理后的输出，类型为 `asyncio.Queue` |
| `RequestOutputCollector.queue` | 请求级输出收集器 | 保存当前请求对应的输出 |

### 9.1 请求方向

```text
ChatCompletionRequest
    |
    v
TokensInput
    |
    v
EngineCoreRequest
    |
    v
AsyncMPClient
    |
    v
ZMQ
    |
    v
input_queue
    |
    v
Scheduler
    |
    v
模型执行
```

### 9.2 输出方向

```text
模型执行
    |
    v
EngineCoreOutputs
    |
    v
output_queue
    |
    v
process_output_sockets()
    |
    v
ZMQ PUSH
    |
    v
AsyncMPClient
    |
    v
outputs_queue
    |
    v
OutputProcessor
    |
    v
RequestOutputCollector
    |
    v
AsyncLLM.generate()
    |
    v
Chat Completion
```

## 10. 核心类职责速查

| 类 / 组件 | 核心职责 |
|---|---|
| `ChatCompletionRequest` | 接收 OpenAI Chat Completion 请求 |
| `TokensInput` | 表示 Token 化后的引擎输入 |
| `InputProcessor` | 输入转换及请求 ID 处理 |
| `EngineCoreRequest` | EngineCore 请求对象 |
| `AsyncLLM` | 异步请求生命周期管理 |
| `AsyncMPClient` | 前端与 EngineCore 的跨进程通信 |
| `OutputProcessor` | 输出请求状态管理及结果分发 |
| `RequestOutputCollector` | 收集单个请求的异步输出 |
| `ParentRequest` | 管理多样本请求及其子请求 |
| `EngineCore` | 接收请求、驱动调度和模型执行 |
| `Scheduler` | 请求调度，接收 `add_request()` 注册的请求 |

**核心理解：**

vLLM 的请求处理分为三个层次：

1. **API / Frontend 层**：完成 Chat Template 渲染、Token 转换、采样参数处理和请求生命周期管理。
2. **AsyncMPClient 通信层**：通过 ZMQ 将 `EngineCoreRequest` 发送到 EngineCore，并异步接收输出。
3. **EngineCore 执行层**：通过输入线程、主线程和输出线程协作，完成请求接收、Scheduler 调度、模型执行和结果回传。

请求和输出通过两条独立的数据通路传递，最终由 `OutputProcessor` 和 `RequestOutputCollector` 将引擎输出关联回对应的上层请求。
