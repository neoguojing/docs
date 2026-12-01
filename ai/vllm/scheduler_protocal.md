## Request
| 属性名 | 类型注解 | 说明 |
| --- | --- | --- |
| `request_id` | `str` | 请求的唯一标识符 |
| `client_index` | `int` | 发起请求的客户端索引 |
| `priority` | `int` | 请求调度优先级 |
| `sampling_params` | `SamplingParams | None` | 生成式模型采样参数 |
| `pooling_params` | `PoolingParams | None` | Pooling 模型参数 |
| `lora_request` | `LoRARequest | None` | LoRA 适配器请求对象 |
| `structured_output_request` | `StructuredOutputRequest | None` | 结构化输出约束请求对象 |
| `arrival_time` | `float` | 请求到达时间戳 |
| `status` | `RequestStatus` | 请求当前状态 |
| `events` | `list[EngineCoreEvent]` | 引擎核心事件列表 |
| `stop_reason` | `int | str | None` | 请求停止原因 |
| `kv_transfer_params` | `dict[str, Any] | None` | P/D 分离架构 KV 传输参数 |
| `ec_transfer_params` | `dict[str, Any] | None` | E/P/D 架构编码器缓存传输参数 |
| `max_tokens` | `int` | 最大生成 token 数 |
| `kv_cache_report_mode` | `str` | KV cache 状态上报模式 |
| `prompt_token_ids` | `list[int] | None` | 输入 prompt 的 token ID 列表 |
| `prompt_embeds` | `torch.Tensor | None` | 输入 prompt 的嵌入张量 |
| `prompt_is_token_ids` | `list[bool] | None` | 混合模式下的 token/embed 位置掩码 |
| `_prompt_embeds_per_block_hashes` | `dict[tuple[int, int], bytes]` | 按 block 切片缓存的 `prompt_embeds` 哈希 |
| `num_prompt_tokens` | `int` | 输入 prompt 的总 token 数 |
| `_output_token_ids` | `list[int]` | 已生成的输出 token ID 列表（内部可变） |
| `_all_token_ids` | `list[int]` | 输入与输出完整 token ID 列表（内部可变） |
| `num_output_placeholders` | `int` | 异步调度中的输出占位符数量 |
| `num_stale_output_tokens` | `int` | 抢占时仍在处理中的过期输出 token 数 |
| `drop_stale_output` | `bool` | 同 step 抢占并恢复时是否丢弃过期输出 |
| `num_in_flight_tokens` | `int` | 异步/PP 提前推进但尚未处理的 token 数 |
| `next_decode_eligible_step` | `int` | V2+PP+异步模式下允许下次 decode 的步数门限 |
| `last_sched_seq` | `int` | 最近一次被调度的序列步号 |
| `spec_token_ids` | `list[int]` | 投机采样草稿 token ID 列表 |
| `num_computed_tokens` | `int` | 已完成计算的 token 数量 |
| `cache_salt` | `str | None` | 前缀缓存哈希加盐字符串 |
| `mm_features` | `list[MultiModalFeatureSpec]` | 多模态特征规格列表 |
| `output_token_ids` | `ConstantList[int]` | 输出 token ID 的只读视图 |
| `all_token_ids` | `ConstantList[int]` | 完整 token ID 的只读视图 |
| `trace_headers` | `Mapping[str, str] | None` | 链路追踪请求头 |
| `session_id` | `str | None` | 会话 ID |
| `is_prefill_chunk` | `bool` | 是否为非最终 prefill 分块 |
| `shared_prefix_boundary` | `int` | 混合/Mamba 模型稀疏前缀缓存的块对齐边界 |
| `num_nans_in_logits` | `int` | Logits 中出现 `NaN` 的计数 |
| `num_preemptions` | `int` | 请求被调度器抢占的次数 |
| `prefill_stats` | `PrefillStats | None` | 预填充阶段统计信息 |
| `spec_decode_metrics` | `RequestSpecDecodeMetrics | None` | 单请求投机采样统计指标 |
| `block_hashes` | `list[BlockHash]` | KV block 哈希列表 |
| `_block_hasher` | `Callable[[Request], list[BlockHash]] | None` | 计算 KV block 哈希的函数 |
| `skip_reading_prefix_cache` | `bool` | 是否跳过读取前缀缓存 |
| `resumable` | `bool` | 流式输出是否支持恢复 |
| `streaming_queue` | `deque[StreamingUpdate | None] | None` | 流式输出更新队列 |
| `abort_immediately` | `bool` | 加入调度器后是否立即中止 |
