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

## SchedulerOutput
| 字段名 | 类型注解 | 默认值 / `make_empty` | 说明 |
| --- | --- | --- | --- |
| `scheduled_new_reqs` | `list[NewRequestData]` | `[]` | 本步首次被调度的请求完整数据列表；Worker 端缓存，后续步无需重复下发。 |
| `scheduled_cached_reqs` | `CachedRequestData` | `CachedRequestData.make_empty()` | 本步再次被调度的存量请求增量变更（diff），降低序列化与通信开销。 |
| `num_scheduled_tokens` | `dict[str, int]` | `{}` | 映射 `req_id -> 本步调度的 token 数量`。 |
| `total_num_scheduled_tokens` | `int` | `0` | 本步所有请求调度的 token 总数，等于 `sum(num_scheduled_tokens.values())`。 |
| `scheduled_spec_decode_tokens` | `dict[str, list[int]]` | `{}` | 映射 `req_id -> 本步调度的投机解码草稿 token ID 列表`；无草稿 token 的请求不包含在内。 |
| `scheduled_encoder_inputs` | `dict[str, list[int]]` | `{}` | 映射 `req_id -> 本步需送入编码器（如视觉编码器）的多模态输入下标列表`。 |
| `num_common_prefix_blocks` | `list[int]` | `[]` | 每个 KV cache 分组中所有已调度请求的公共前缀 block 数量，可用于级联注意力（Cascade Attention）。 |
| `finished_req_ids` | `set[str]` | `set()` | 上一步到本步之间已结束的请求 ID 集合，通知 Worker 释放对应缓存状态。 |
| `free_encoder_mm_hashes` | `list[str]` | `[]` | 待从编码器缓存（EC Cache）中释放的多模态内容哈希列表。 |
| `scheduled_encoder_input_stats` | `ScheduledEncoderInputStats | None` | `None` | 编码器输入调度的统计指标对象。 |
| `preempted_req_ids` | `set[str] | None` | `None` | 本步被抢占的请求 ID 集合（主要供 V2 ModelRunner 使用）。 |
| `has_structured_output_requests` | `bool` | `False` | 本步已调度请求中是否存在启用结构化输出的请求（主要在异步调度场景设置）。 |
| `pending_structured_output_tokens` | `bool` | `False` | 已调度请求是否已具备计算语法位掩码所需的全部输出 token。 |
| `num_invalid_spec_tokens` | `dict[str, int] | None` | `None` | 用于修正投机解码接受率统计的无效草稿 token 计数。 |
| `kv_connector_metadata` | `KVConnectorMetadata | None` | `None` | KV Cache Connector 元数据（用于 P/D 分离等跨节点/外部 KV 传输）。 |
| `has_sync_kv_loads` | `bool` | `False` | 本步是否存在需同步加载 KV（`load_async=False`）的已调度请求。 |
| `ec_connector_metadata` | `ECConnectorMetadata | None` | `None` | Encoder Cache Connector 元数据（用于 E/P/D 等编码器缓存传输）。 |
| `ec_manager_metadata` | `EncoderCacheManagerMetadata | None` | `None` | Encoder Cache Manager 元数据。 |
| `new_block_ids_to_zero` | `list[int] | None` | `None` | 本步新分配的 block ID 列表；Worker 需在使用前清零显存，防止残留 `NaN` 或脏数据污染 Attention 或 SSM 计算。 |
| `kv_cache_block_copies` | `list[KVCacheBlockCopy] | None` | `None` | 写时复制（CoW） block 拷贝指令列表，在清零新 block 之后、前向计算之前执行。 |
| `block_table_updates` | `dict[str, tuple[list[int], ...]] | None` | `None` | 完整替换增量追加 block ID 的块表行映射。 |
| `kv_connector_block_state` | `KVConnectorBlockState | None` | `None` | 调度器内部状态；到达 Worker 时始终为 `None`。 |
| `num_spec_tokens_to_schedule` | `int` | `0` | 动态投机解码下，调度器为下一步选定的最优草稿 token 数量。 |



### NewRequestData
> `NewRequestData` 用于承载**首次被调度**的请求初始状态与上下文信息，随 `SchedulerOutput.scheduled_new_reqs` 发送给 Worker / ModelRunner，以便在执行端建立本地缓存并启动首轮计算，后续调度步则只需通过 `CachedRequestData` 增量同步变化。

| 字段名 | 类型注解 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `req_id` | `str` | 无（必填） | 请求的唯一标识符，用于在调度器与 Worker 缓存之间关联请求状态。 |
| `prompt_token_ids` | `list[int] | None` | 无（必填） | 输入 prompt 的 token ID 序列；纯 embedding 输入等场景可能为 `None`。 |
| `mm_features` | `list[MultiModalFeatureSpec]` | 无（必填） | 多模态特征规格列表（如图像、音频等多模态输入对应的特征元数据与占位信息）。 |
| `sampling_params` | `SamplingParams | None` | 无（必填） | 生成式任务的采样参数配置；Pooling 任务时通常为 `None`。 |
| `pooling_params` | `PoolingParams | None` | 无（必填） | Pooling 类任务（如 embedding / rerank）的参数配置；生成式任务时通常为 `None`。 |
| `block_ids` | `tuple[list[int], ...]` | 无（必填） | 各 KV cache 分组（或层级/组）为该请求分配的物理 block ID 列表元组，用于构建初始块表。 |
| `num_computed_tokens` | `int` | 无（必填） | 起始已计算的 token 数量（如命中前缀缓存或恢复场景下的已有计算进度）。 |
| `lora_request` | `LoRARequest | None` | 无（必填） | 请求绑定的 LoRA 适配器请求信息，供执行端加载或路由对应权重。 |
| `prompt_embeds` | `torch.Tensor | None` | `None` | 直接传入的 prompt 嵌入张量，用于跳过标准 token embedding 查找或提供自定义向量输入。 |
| `prompt_is_token_ids` | `list[bool] | None` | `None` | 混合输入模式下的位置掩码，指明各位置使用 `prompt_token_ids` 还是 `prompt_embeds`。 |
| `prefill_token_ids` | `list[int] | None` | `None` | 预填充阶段使用的 token ID 序列，仅供 V2 ModelRunner 使用。 |

### CachedRequestData
> `CachedRequestData` 用于承载**存量已缓存请求在当前调度步的增量变更**，随 `SchedulerOutput.scheduled_cached_reqs` 发送给 Worker / ModelRunner，避免重复下发静态 prompt、采样参数等已缓存的请求数据。

---

### 1. 字段清单与说明

| 字段名 | 类型注解 | 说明 |
| --- | --- | --- |
| `req_ids` | `list[str]` | 本步被调度的存量请求 ID 列表；后续多个按请求对齐的列表字段均按此下标顺序一一对应。 |
| `resumed_req_ids` | `set[str]` | 本步恢复执行的请求 ID 集合（如抢占后恢复或挂起后重入）。不在该集合中的请求，其 `new_block_ids` 会**追加**到原有 block ID 后；在集合中的请求，则直接用 `new_block_ids` **替换**原有 block ID。 |
| `new_token_ids` | `list[list[int]]` | 按 `req_ids` 对齐的新生成 token ID 列表；仅在启用流水线并行（PP）时使用，未启用 PP 时为空。 |
| `all_token_ids` | `dict[str, list[int]]` | 仅供 MRV1（ModelRunner V1）使用：针对**上一步未被调度**的请求，将完整 token ID 序列透传给 connector；不包含上一步刚被调度的请求。 |
| `new_block_ids` | `list[tuple[list[int], ...] | None]` | 按 `req_ids` 对齐的新分配 KV block ID（按 KV cache 分组组织为元组）；结合 `resumed_req_ids` 决定是追加还是替换块表。 |
| `num_computed_tokens` | `list[int]` | 按 `req_ids` 对齐的各请求当前已计算的 token 总数。 |
| `num_output_tokens` | `list[int]` | 按 `req_ids` 对齐的各请求当前已生成的输出 token 数量。 |

---
