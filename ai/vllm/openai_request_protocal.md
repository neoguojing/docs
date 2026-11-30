# **vLLM ChatCompletionRequest 参数分类与说明**

基于提供的 `ChatCompletionRequest` 源码，将参数按照功能划分为 **9 个类别**。重点区分请求控制、采样策略、Prompt 构造、工具调用、调度控制以及调试参数。

## **1. 请求基础参数（Request Basics）**

控制请求的基本内容、模型选择和生成长度。

| 参数                      | 类型          | 默认值   | 说明                                            |
| ----------------------- | ----------- | ----- | --------------------------------------------- |
| `messages`              | list        | 必填    | 对话消息列表，包含 system/user/assistant 等角色           |
| `model`                 | str \| None | None  | 指定使用的模型                                       |
| `max_tokens`            | int \| None | None  | 最大生成 Token 数，已废弃，推荐使用 `max_completion_tokens` |
| `max_completion_tokens` | int \| None | None  | 最大生成 Token 数                                  |
| `n`                     | int         | 1     | 每个请求生成多少个候选结果                                 |
| `stop`                  | StopParam   | []    | 遇到指定字符串时停止生成                                  |
| `stop_token_ids`        | list[int]   | []    | 遇到指定 Token ID 时停止生成                           |
| `min_tokens`            | int         | 0     | 最少生成 Token 数                                  |
| `ignore_eos`            | bool        | False | 是否忽略 EOS Token，继续生成                           |

**理解：** 这一组主要定义请求输入和输出边界。

## **2. 采样与生成策略（Sampling Parameters）**

控制模型如何从概率分布中选择下一个 Token，是影响生成结果最重要的一组参数。

| 参数                   | 类型          | 默认值   | 说明                             |
| -------------------- | ----------- | ----- | ------------------------------ |
| `temperature`        | float       | None  | 温度参数，控制采样随机性                   |
| `top_p`              | float       | None  | 核采样，只从累计概率达到 P 的候选集合中采样        |
| `top_k`              | int         | None  | 只从概率最高的 K 个 Token 中采样          |
| `min_p`              | float       | None  | 过滤概率低于最高 Token 概率一定比例的候选 Token |
| `frequency_penalty`  | float       | 0.0   | 根据 Token 已出现频率施加惩罚             |
| `presence_penalty`   | float       | 0.0   | 根据 Token 是否出现过施加惩罚             |
| `repetition_penalty` | float       | None  | 重复 Token 惩罚系数                  |
| `use_beam_search`    | bool        | False | 是否启用 Beam Search               |
| `length_penalty`     | float       | 1.0   | Beam Search 的长度惩罚系数            |
| `seed`               | int \| None | None  | 随机种子，用于控制采样随机性                 |
| `bad_words`          | list[str]   | []    | 禁止生成的词语或字符串                    |
| `allowed_token_ids`  | list[int]   | None  | 限制允许生成的 Token ID               |
| `logit_bias`         | dict        | None  | 对指定 Token ID 的 Logits 进行偏置调整   |
| `watermarking`       | bool        | True  | 是否启用水印机制                       |

**几个核心概念：**

- Temperature：控制整体采样随机性。
- Top-K：限制候选 Token 数量。
- Top-P：按照概率累计值动态筛选候选集合。
- Penalty：降低重复内容出现的概率。
- Beam Search：保留多个候选生成路径进行搜索。

## **3. 推理与思考控制（Reasoning）**

用于控制支持 Reasoning 的模型的思考过程。

| 参数                      | 类型                        | 默认值  | 说明                                             |
| ----------------------- | ------------------------- | ---- | ---------------------------------------------- |
| `reasoning_effort`      | Literal                   | None | 推理强度，可选 none、minimal、low、medium、high、xhigh、max |
| `thinking_token_budget` | ThinkingTokenBudget       | None | 思考 Token 预算                                    |
| `include_reasoning`     | bool                      | True | 是否包含推理内容                                       |
| `repetition_detection`  | RepetitionDetectionParams | None | 检测输出中的重复 N-gram 模式，检测到后提前终止生成                  |

注意：`reasoning_effort` 的实际效果取决于模型及对应的推理实现。`max` 在源码注释中注明是 DeepSeek V4 系列特有值。

## **4. 工具调用与结构化输出（Tools & Structured Output）**

控制模型是否调用工具，以及输出格式。

| 参数                    | 类型                      | 默认值  | 说明             |
| --------------------- | ----------------------- | ---- | -------------- |
| `tools`               | list                    | None | 提供给模型的工具定义     |
| `tool_choice`         | Literal / Object        | none | 工具选择策略         |
| `parallel_tool_calls` | bool                    | True | 是否允许并行工具调用     |
| `response_format`     | AnyResponseFormat       | None | 指定响应格式，例如 JSON |
| `structured_outputs`  | StructuredOutputsParams | None | 结构化输出控制参数      |

`tool_choice` 主要有以下几种模式：

| 值               | 说明           |
| --------------- | ------------ |
| `none`          | 不调用工具        |
| `auto`          | 模型自主决定是否调用工具 |
| `required`      | 要求模型调用工具     |
| NamedToolChoice | 指定调用某个工具     |

## **5. Prompt 与 Chat Template 控制**

控制消息如何转换为模型实际接收的 Prompt。

| 参数                       | 类型      | 默认值   | 说明                          |
| ------------------------ | ------- | ----- | --------------------------- |
| `echo`                   | bool    | False | 是否将最后一条同角色消息前置到新消息中         |
| `add_generation_prompt`  | bool    | True  | 是否在 Chat Template 后追加生成提示   |
| `continue_final_message` | bool    | False | 将最后一条消息处理为未结束状态，让模型继续生成该消息  |
| `add_special_tokens`     | bool    | False | 是否额外添加 BOS 等特殊 Token        |
| `chat_template`          | str     | None  | 自定义 Jinja Chat Template     |
| `chat_template_kwargs`   | dict    | None  | 传递给 Template Renderer 的额外参数 |
| `truncate_prompt_tokens` | int     | None  | 限制 Prompt Token 数量          |
| `truncation_side`        | Literal | None  | 截断方向：left 或 right           |

其中：

- `add_generation_prompt=True`：在对话结束后添加 Assistant 生成起始标记。
- `continue_final_message=True`：不结束最后一条消息，让模型继续补全。
- 两者不能同时使用。
- `truncation_side=right`：保留前 N 个 Token。
- `truncation_side=left`：保留后 N 个 Token。

## **6. 多模态与 RAG 参数（Multimodal & RAG）**

控制图片、视频、音频等多模态输入，以及 RAG 文档输入。

| 参数                    | 类型         | 默认值  | 说明                              |
| --------------------- | ---------- | ---- | ------------------------------- |
| `documents`           | list[dict] | None | 提供给模型的 RAG 文档，建议包含 title、text   |
| `media_io_kwargs`     | dict       | None | 按模态传递媒体 IO 处理参数                 |
| `mm_processor_kwargs` | dict       | None | 传递给 HuggingFace Processor 的额外参数 |

理解：

- `documents`：为模型提供外部检索文档。
- `media_io_kwargs`：控制媒体数据读取和处理。
- `mm_processor_kwargs`：控制多模态 Processor 的行为。

## **7. Token 输出与概率信息（Token & Logprobs）**

主要用于模型调试、生成结果分析和 Token 级别的信息获取。

| 参数                              | 类型        | 默认值   | 说明                                |
| ------------------------------- | --------- | ----- | --------------------------------- |
| `logprobs`                      | bool      | False | 是否返回生成 Token 的 Log Probability    |
| `top_logprobs`                  | int       | 0     | 返回每个位置概率最高的若干 Token               |
| `prompt_logprobs`               | int       | None  | 返回 Prompt Token 的 Log Probability |
| `logprob_token_ids`             | list[int] | None  | 指定需要返回概率的 Token ID                |
| `return_token_ids`              | bool      | None  | 是否返回生成 Token ID                   |
| `return_tokens_as_token_ids`    | bool      | None  | 是否将 Token 表示为 `token_id:{id}` 字符串 |
| `return_token_offsets`          | bool      | False | 返回 Token 在文本中的字符起止位置              |
| `return_prompt_text`            | bool      | None  | 返回 Chat Template 渲染后的 Prompt      |
| `return_assistant_tokens_mask`  | bool      | False | 返回 Assistant 生成 Token 的掩码         |
| `skip_special_tokens`           | bool      | True  | 是否过滤特殊 Token                      |
| `spaces_between_special_tokens` | bool      | True  | 解码时特殊 Token 之间是否添加空格              |
| `include_stop_str_in_output`    | bool      | False | 输出中是否保留停止字符串                      |

**特别关注：**

如果需要调试 vLLM 的 Tokenization 和 Prompt 构造流程，可以重点使用：

- `return_prompt_text`
- `return_token_ids`
- `return_token_offsets`
- `return_assistant_tokens_mask`

注意：`return_token_offsets` 仅支持 `/v1/completions/render` 和 `/v1/chat/completions/render`，并且对 Tokenizer 类型有要求，不是普通生成接口都支持。

## **8. 请求调度与会话管理（Scheduling & Session）**

这一组与 vLLM 请求管理、调度和多请求关联有关。

| 参数           | 类型          | 默认值  | 说明                      |
| ------------ | ----------- | ---- | ----------------------- |
| `priority`   | int         | 0    | 请求优先级，数值越小越优先           |
| `request_id` | str         | UUID | 请求唯一标识，不指定时自动生成         |
| `session_id` | str \| None | None | 会话标识，同一会话的多个请求可以共享      |
| `user`       | str \| None | None | 用户标识，源码明确注明 vLLM 会忽略此参数 |

这里需要区分：

- `request_id`：标识一次推理请求。
- `session_id`：标识一组相关请求，例如同一个 Agent 会话。
- `priority`：影响请求调度，需要服务端启用 Priority Scheduling 才能使用非零值。

## **9. 流式传输、缓存与扩展参数**

控制流式响应、KV Cache 传输和自定义扩展。

| 参数                            | 类型            | 默认值   | 说明                                         |
| ----------------------------- | ------------- | ----- | ------------------------------------------ |
| `stream`                      | bool          | False | 是否启用流式输出                                   |
| `stream_options`              | StreamOptions | None  | 流式输出的附加配置                                  |
| `stream_interval`             | int           | None  | 每多少个 Token 聚合成一个流式输出 Chunk                 |
| `cache_salt`                  | str           | None  | Prefix Cache 的盐值，用于隔离不同用户的缓存前缀             |
| `kv_transfer_params`          | dict          | None  | KV Cache 分离式服务的传输参数                        |
| `ec_transfer_params`          | dict          | None  | Encoder Cache 分离式服务的传输参数                   |
| `vllm_xargs`                  | dict          | None  | 自定义扩展参数，支持字符串、数字及其列表                       |
| `routed_experts_prompt_start` | int           | 0     | 跳过前 N 个 Prompt Token 的 Routed Experts 数据返回 |

## **10. 总体分类汇总**

按照功能和源码阅读方向，可以整理为以下结构：

| 分类                | 核心职责                  | 参数数量 |
| ----------------- | --------------------- | ---- |
| 请求基础参数            | 请求内容、模型、生成长度          | 9    |
| 采样与生成策略           | 控制 Token 生成行为         | 15   |
| 推理与思考控制           | Reasoning 控制          | 4    |
| 工具调用与结构化输出        | Tool Calling、JSON 等   | 5    |
| Prompt 与 Template | Prompt 构造、截断          | 8    |
| 多模态与 RAG          | 媒体输入、文档输入             | 3    |
| Token 与 Logprobs  | Token、概率及调试信息         | 13   |
| 调度与会话管理           | 请求优先级、请求身份            | 4    |
| 流式、缓存与扩展          | Stream、KV Transfer、扩展 | 7    |

分类是按照参数主要用途整理的，一个参数可能同时影响多个处理环节；数量按照表格中的字段统计。

## **11. 结合 vLLM 源码，建议重点关注的参数**

如果目的是研究 vLLM 从 API 请求到 Engine 执行的完整链路，我建议优先研究以下参数：

| 优先级 | 参数                                | 重点研究内容                |
| --- | --------------------------------- | --------------------- |
| P0  | `messages`                        | Chat 消息如何转换为 Prompt   |
| P0  | `model`                           | 模型选择与路由               |
| P0  | `max_completion_tokens`           | 最大生成长度如何传递            |
| P0  | `temperature` / `top_p` / `top_k` | SamplingParams 构造     |
| P0  | `stop` / `stop_token_ids`         | 停止条件处理                |
| P0  | `stream`                          | 流式与非流式执行区别            |
| P1  | `priority`                        | Scheduler 请求调度        |
| P1  | `request_id`                      | 请求生命周期追踪              |
| P1  | `tools` / `tool_choice`           | Tool Calling 的处理流程    |
| P1  | `chat_template`                   | Tokenizer 与 Prompt 构造 |
| P1  | `kv_transfer_params`              | KV Cache 分离式部署        |
| P2  | `cache_salt`                      | Prefix Cache 隔离       |
| P2  | `return_token_ids`                | Token 输出与调试           |
| P2  | `repetition_detection`            | 重复生成检测                |

**最重要的理解：**

`ChatCompletionRequest` 是 API 层的请求参数定义，并不意味着所有参数最终都会直接传递给模型。

可以按照以下思路继续追踪：

```
ChatCompletionRequest
        |
        v
API 请求参数解析
        |
        v
Chat Template / Tokenizer
        |
        v
Prompt + SamplingParams
        |
        v
EngineCore / Scheduler
        |
        v
ModelRunner
        |
        v
模型推理与 Token Sampling
        |
        v
输出处理 / Streaming
```

这里需要注意，以上是逻辑处理关系，不代表每个参数都会经过所有节点。具体参数会根据功能进入不同的处理路径。
