`RequestOutput` 与 `CompletionOutput` 构成推理引擎向调用方返回结果的两层输出协议：**`RequestOutput` 代表单个请求的整体输出与状态**，**`CompletionOutput` 代表该请求下某一条生成序列（`n > 1` 时会有多条）的具体内容与结束信息**。

---

## RequestOutput 字段说明

| 字段名 | 类型 | 核心说明 |
| --- | --- | --- |
| `request_id` | `str` | 请求的唯一标识符。 |
| `prompt` | `str | None` | 请求的输入提示词文本；编码器-解码器模型中对应解码器输入提示词。 |
| `prompt_token_ids` | `list[int] | None` | 提示词对应的 token ID 序列；编码器-解码器模型中对应解码器输入 token ID。 |
| `prompt_logprobs` | `PromptLogprobs | None` | 按请求时各 prompt token 返回的对数概率（未请求时通常为 `None`）。 |
| `outputs` | `list[CompletionOutput]` | 该请求对应的生成序列输出列表（单序列生成通常为 1 项，并行采样 `n > 1` 时有多项）。 |
| `finished` | `bool` | 整个请求是否已完成；流式场景下中间增量通常为 `False`，全部结束时为 `True`。 |
| `metrics` | `RequestStateStats | None` | 请求维度的统计指标（如时间、吞吐/延迟相关统计）。 |
| `lora_request` | `LoRARequest | None` | 请求使用的 LoRA 适配器信息。 |
| `encoder_prompt` | `str | None` | 编码器-解码器模型中的编码器输入提示词；纯解码器模型为 `None`。 |
| `encoder_prompt_token_ids` | `list[int] | None` | 编码器输入提示词对应的 token ID 序列；纯解码器模型为 `None`。 |
| `num_cached_tokens` | `int | None` | 前缀缓存（Prefix Cache）命中的 token 数量。 |
| `num_cache_creation_tokens` | `int | None` | 本次请求新写入本地前缀缓存的 prompt token 数量。 |
| `kv_transfer_params` | `dict[str, Any] | None` | 分布式/分离式推理中远程 KV Cache 传输参数。 |
| `ec_transfer_params` | `dict[str, Any] | None` | 编码器-解码器或相关架构中远程 Encoder Cache 传输参数。 |
| `**kwargs` | `Any` | 前向兼容参数位；传入未识别的额外关键字参数时会触发单次告警日志并忽略，保证旧版本兼容性。 |

---

## CompletionOutput 字段说明

| 字段名 | 类型 | 核心说明 |
| --- | --- | --- |
| `index` | `int` | 该条输出在当前请求结果列表中的序号（`0` 到 `n - 1`）。 |
| `text` | `str` | 当前返回的生成文本（全量模式为累计文本，增量/delta 模式为新增片段）。 |
| `token_ids` | `GenericSequence[int]` | 对应生成文本的 token ID 序列。 |
| `cumulative_logprob` | `float | None` | 已生成序列的累计对数概率。 |
| `logprobs` | `SampleLogprobs | None` | 每个生成位置上候选高概率词的对数概率详情（未请求时为 `None`）。 |
| `routed_experts` | `np.ndarray | None` | MoE 模型路由专家记录，形状通常为 `[seq_len, layer_num, topk]`。 |
| `finish_reason` | `str | None` | 当前序列结束的原因（如停止词、长度上限、中止等）；未结束时通常为 `None`。 |
| `stop_reason` | `int | str | None` | 触发停止的具体停止字符串或停止 token ID；因 EOS 等其他原因结束时通常为 `None`。 |
| `lora_request` | `LoRARequest | None` | 该输出序列关联的 LoRA 请求信息。 |
| `sampling_mask` | `SamplingMask | None` | 后处理阶段每个生成 token 的可选采样支持集（掩码）。 |
| `spec_decode_metrics` | `RequestSpecDecodeMetrics | None` | 投机采样（Speculative Decoding）接受率等单序列指标；通常在序列结束且启用对应统计开关时填充。 |

1 outputs?" query="Explain how RequestOutput.add merges CompletionOutput items when streaming deltas with n > 1."/>
