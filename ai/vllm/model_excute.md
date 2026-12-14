- /home/neo/workspace/vllm/vllm/v1/worker/gpu/model_states/default.py
- /home/neo/workspace/vllm/vllm/v1/worker/gpu/cudagraph_utils.py
- /home/neo/workspace/vllm/vllm/v1/worker/gpu/block_table.py
- /home/neo/workspace/vllm/vllm/v1/attention/ops/triton_unified_attention.py
- /home/neo/workspace/vllm/vllm/v1/attention/ops/triton_reshape_and_cache_flash.py
- 
- EngineCoreProc.run_busy_loop
- - EngineCoreProc._process_engine_step
- - EngineCore.step_with_batch_queue
- - - scheduler_output = self.scheduler.schedule(self._should_throttle_prefills())
- - - exec_future = UniProcExecutor.execute_model(scheduler_output, non_block=True)
- - - - UniProcExecutor.collective_rpc
- - - - - WorkerWrapperBase.execute_model
- - - - - - self._apply_mm_cache
- - - - - - Worker(WorkerBase).execute_model
          - GPUModelRunner.execute_model
            - finish_requests(scheduler_output)
            - free_states(scheduler_output)
            - add_requests(scheduler_output)
            - update_requests(scheduler_output)
            - block_tables.apply_staged_writes()
            - gather_batch_req_state：GPU ModelRunner 执行本轮 Batch 所需的 BatchReqState，同时判断 Batch 是否包含 Prefill，以及是否属于 Uniform Decode
            - dispatch_cg_and_sync_dp
            - -1. 选择 CUDA Graph 执行模式：根据当前 Batch 的 Request 数、Token 数、Query 长度等，选择合适的 CUDAGraph 执行规格，或者退回 Eager。
              -  2. 协调 Data Parallel（DP）各个 Rank：确保所有 DP Rank 使用兼容的 Batch Shape，必要时统一 Padding，避免不同 Rank 执行不同形状的 CUDA Graph。
            - prepare_inputs(scheduler_output)
            - prepare_attn(input_batch)
            - - self.block_tables.gather_block_tables：根据当前 Batch 的 Request 索引，从全局 Block Tables 中收集对应 Request 的 KV Cache Block 映射，组成 Batch 级 Block Tables，并将 Padding 行清零
              - self.block_tables.compute_slot_mappings：compute_slot_mappings() 负责计算 Token 对应的 KV Cache 写入位置：slot_mappings[group_idx, token_idx]
            - model_state.preprocess_state(input_batch)： 核心是计算token的位置索引，返回一个tensor
            - build_slot_mappings_by_layer(...)： 每一层的名称：对应slotmap，一个group内的layer 共用一套位置
            - DefaultModelState.prepare_attn(...) 
            - model_state.prepare_inputs(...)
            - prepare_attn()
              |
              +-- 1. 确定 Batch 尺寸
              |      |
              |      +-- FULL CUDAGraph
              |      |     num_reqs = padded requests
              |      |     num_tokens = padded tokens
              |      |
              |      +-- Eager / PIECEWISE
              |            num_reqs = actual requests
              |            num_tokens = actual tokens
              |
              +-- 2. 准备 Query 起始位置
              |      |
              |      +-- query_start_loc_cpu
              |      +-- query_start_loc_gpu
              |
              +-- 3. 确定 Query / Sequence 长度
              |      |
              |      +-- max_query_len
              |      +-- seq_lens_cpu_upper_bound
              |      +-- max_seq_len
              |
              +-- 4. 处理多模态 Prefix LM（条件满足时）
              |      |
              |      +-- compute_mm_prefix_ranges()
              |
              +-- 5. 构建 Attention Metadata
              |      |
              |      +-- build_attn_metadata()
              |             |
              |             +-- Request 信息
              |             +-- Token 信息
              |             +-- Block Tables
              |             +-- Slot Mappings
              |             +-- Attention Groups
              |             +-- Position 信息
              |             +-- 多模态信息
              |
              +-- 6. 返回 attn_metadata
            - set_forward_context(...)
            - kv_connector.pre_forward(...)
            - self.model(**model_inputs)/self.cudagraph_manager.run_fullgraph
            - - CudaGraphManager.run_fullgraph
              - - self.graphs[desc].replay()
            - - 或是eager模式： model_output = self.model(**model_inputs)
              - - Gemma4ForConditionalGeneration.forward
                - - Gemma4Model.forward
                  - Gemma4DecoderLayer.forward
                  - - Gemma4Attention.forward
                    - - Attention.forward(q, k, v)
                      - - TritonAttentionImpl.do_kv_cache_update
                        - - triton_reshape_and_cache_flash
                        - TritonAttentionImpl.forward
                        - - unified_attention
            - kv_connector.finish_forward()
            - 保存 ExecuteModelState
```
BatchReqState
req_ids	排序后的 Request ID
num_scheduled_tokens	每个 Request 本轮调度 Token 数
num_tokens	本轮 Batch 总 Token 数
idx_mapping_np	Request 对应的 CPU State 数组索引
prefill_len_np	每个 Request 的 Prefill 总长度
num_computed_prefill_tokens_np	已完成 Prefill 的 Token 数
is_prefilling_np	每个 Request 是否仍处于 Prefill
has_prefill	Batch 是否包含 Prefill Request

```



## TODO
- StagedWriteTensor
- BlockTables Done
- cudagraph_utils Done

## Input batch
## **InputBatch 关键字段**

统一示例：Batch 包含两个 Request。

- Request A：本轮执行 3 个 Token，已有 5 个 Token。
- Request B：本轮执行 2 个 Token，已有 8 个 Token。
- 本轮实际执行 5 个 Token，无 Padding。

| 数据分类               | 关键字段                   | 示例                                    | 作用 / 为什么这样设计                                               |
| ------------------ | ---------------------- | ------------------------------------- | ---------------------------------------------------------- |
| Request 元数据        | `req_ids`              | `["req_A", "req_B"]`                  | 标识本轮参与执行的 Request。                                         |
| Request 元数据        | `num_reqs`             | `2`                                   | 当前 Batch 的 Request 数量，用于确定 Batch 维度。                       |
| Request 元数据        | `idx_mapping`          | `[0, 1]`                              | 将 Batch 中的 Request 映射到内部 Request State 索引，便于批量读取状态。        |
| Token 元数据          | `num_scheduled_tokens` | `[3, 2]`                              | 分别表示 A、B 本轮调度的 Token 数，支持不同 Request 执行不同数量的 Token。         |
| Token 元数据          | `num_tokens`           | `5`                                   | 本轮实际执行的 Token 总数，即 `3 + 2`。                                |
| 输入 Tensor          | `input_ids`            | `[10, 11, 12, 20, 21]`                | 模型实际输入的 Token ID，将多个 Request 展平为连续 Tensor。                 |
| 输入 Tensor          | `positions`            | `[5, 6, 7, 8, 9]`                     | 每个输入 Token 的位置，用于 RoPE 等位置编码。                              |
| 输入 Tensor          | `seq_lens`             | `[8, 10]`                             | A、B 本轮执行时对应的序列长度信息，供 Attention 等计算使用。                      |
| Query / Logits 元数据 | `query_start_loc`      | `[0, 3, 5]`                           | 标记各 Request 在展平 Token Tensor 中的边界：A 为 `[0:3]`，B 为 `[3:5]`。 |
| Query / Logits 元数据 | `logits_indices`       | `[2, 4]`                              | 选择 A、B 各自最后一个 Token 对应的 Hidden State，供 LM Head 计算 Logits。  |
| Query / Logits 元数据 | `cu_num_logits`        | `[0, 1, 2]`                           | 每个 Request 需要的 Logits 行数的累计偏移；这里 A、B 各需要一行。                |
| 执行辅助信息             | `is_padding`           | `[False, False, False, False, False]` | 标记 Token 是否为 Padding；本例没有 Padding。用于区分真实输入和补齐数据。           |
| 执行辅助信息             | `fast_prefill`         | `None`                                | 本例未启用 Fast Prefill；启用时携带 Prefill 优化所需的辅助元数据。               |
| 执行辅助信息             | `prompt_lens`          | `[8, 10]`                             | 本例假设 Prompt 长度分别为 8、10，供 R-SWA 等特殊执行路径使用。                  |

### **展平后的 Batch**

```
Request A                Request B
[10, 11, 12]             [20, 21]
      |                       |
      +-----------+-----------+
                  |
              input_ids
       [10, 11, 12, 20, 21]

query_start_loc = [0, 3, 5]
                   |  |  |
                   0  3  5
```

### **Logits 提取**

```
Hidden States:
[H0, H1, H2, H3, H4]
         |        |
         A        B

logits_indices = [2, 4]
cu_num_logits  = [0, 1, 2]

Selected Hidden States:
[H2, H4]
    |
  LM Head
    |
  Logits
```

**核心设计：** Request 元数据负责定位请求，Token 元数据负责描述本轮执行规模，输入 Tensor 提供模型数据，Query / Logits 元数据负责描述变长边界和采样位置，辅助字段负责适配 Padding 与特殊执行路径。

## GPUModelRunner
- self.req_states = RequestState
-  self.model_state.
-  self.block_tables.append_block_ids
```
Worker.execute_model(scheduler_output)
        |
        v
① 等待上一步 PP Send 完成
   _pp_send_work.wait()
        |
        v
② 判断是否执行 Forward
   total_num_scheduled_tokens > 0
        |
        +-------------------------------+
        |                               |
        v                               v
③ PP + SP 开启                    ④ 普通执行
   enable_sp                         跳过 SP 准备
        |
        v
   计算 Batch Execution 描述
   _determine_batch_execution_and_padding()
        |
        v
   确定 residual 是否需要 All-Gather
        |
        v
⑤ 当前 Rank 不是 PP 首节点？
        |
        v
   irecv_tensor_dict()
   接收上一个 PP Rank 的中间张量
        |
        v
   AsyncIntermediateTensors
        |
        v
⑥ ModelRunner 执行
   model_runner.execute_model()
        |
        +-------------------------------+
        |                               |
        v                               v
   返回最终输出                    返回 IntermediateTensors
   ModelRunnerOutput                    |
   AsyncModelRunnerOutput               v
   或 None                         ⑦ 判断 PP Rank
        |                               |
        v                               v
      return                       非最后一个 PP Rank
                                        |
                                        v
                                ⑧ 异步发送中间张量
                                isend_tensor_dict()
                                        |
                                        v
                                保存 Device Handles
                                _pp_send_work
                                        |
                                        v
                                      return
```

```
GPUModelRunner.execute_model：
                  SchedulerOutput
                        |
                        v
              Request State Management
                        |
                        v
              Batch Dispatch / DP Sync
                        |
                        v
                  prepare_inputs
                        |
                        v
                +---------------+
                |   InputBatch  |
                +---------------+
                        |
              +---------+---------+
              |                   |
              v                   v
        prepare_attn        preprocess_state
              |                   |
              v                   v
       Block Tables          Mamba State
       Slot Mappings
              |
              v
       Attention Metadata
              |
              v
        Build Model Inputs
              |
              v
        PP Intermediate Tensors
              |
              v
         Forward Context
              |
              v
        +------------------+
        |  Model Execution |
        +------------------+
         |        |       |
         v        v       v
       Eager   Piecewise  Full Graph
         |        |       |
         +--------+-------+
                  |
                  v
            Model Forward
                  |
                  v
          KV Connector Finish
                  |
                  v
           Process Model Output
                  |
          +-------+-------+
          |               |
          v               v
       Last Rank      Non-last Rank
          |               |
          v               v
      Hidden States  IntermediateTensors
          |               |
          v               v
      Postprocess     PP Send
```
```
Gemma4Model.forward()
│
├── 1. Fast Prefill 分支
│   ├── fast_prefill_forward()
│   ├── norm()
│   └── return hidden_states
│
└── 2. Normal Forward 分支
    │
    ├── 3. 初始化 Hidden States
    │   │
    │   ├── PP First Rank
    │   │   ├── inputs_embeds != None
    │   │   │   ├── hidden_states = inputs_embeds
    │   │   │   └── project_per_layer_inputs()
    │   │   │
    │   │   └── inputs_embeds == None
    │   │       ├── embed_input_ids()
    │   │       ├── get_per_layer_inputs()
    │   │       └── project_per_layer_inputs()
    │   │
    │   └── PP Non-First Rank
    │       └── 从 intermediate_tensors 获取数据
    │
    ├── 4. Transformer Layers
    │   └── for layer in self.layers
    │       ├── 提取当前 Layer 对应的 PLE
    │       ├── layer.forward()
    │       └── 收集 aux_hidden_states
    │
    ├── 5. PP 非最后一个 Rank
    │   └── 返回 IntermediateTensors
    │
    └── 6. PP 最后一个 Rank
        ├── Final Norm
        ├── 判断是否返回 aux_hidden_states
        └── return hidden_states

                    hidden_states
                          │
                          ▼
                  is_kv_shared_layer?
                     /         \
                   Yes          No
                    │            │
                    ▼            ▼
                 q_proj       qkv_proj
                    │            │
                    ▼            ▼
                  Q计算       Q / K / V
                    │            │
                    ▼            ▼
                 q_norm       q_norm
                    │         k_norm
                    │         v_norm
                    │            │
                    ▼            ▼
                rotary_emb    rotary_emb
                 (Q, None)     (Q, K)
                    │            │
                    ▼            ▼
              attn(Q,None,None) attn(Q,K,V)
                    │            │
                    └─────┬──────┘
                          │
                          ▼
                       o_proj
                          │
                          ▼
                        output

Gemma4Attention.forward()
        │
        ├── qkv_proj / q_proj
        ├── QKV Norm
        ├── RoPE
        │
        ▼
self.attn(q, k, v)
        │
        ▼
Attention.forward()
        │
        ├── Query Quantization（可选）
        ├── Output Tensor 分配
        ├── Q/K/V Shape 变换
        ├── KV Cache Update（有条件）: TritonAttentionImpl.do_kv_cache_update
        │
        ▼
unified_attention_with_output: TritonAttentionImpl.forward
        │
        ▼
Attention Backend / Kernel
        │
        ▼
Attention Output
```

```
TritonAttentionImpl.forward()
          │
          ▼
  output_block_scale 检查
          │
          ▼
   attn_metadata is None?
       │          │
      Yes         No
       │          │
       ▼          ▼
  output.fill_(0)  use_cascade 检查
                      │
                      ▼
               num_actual_tokens
                      │
                      ▼
                 Attention Type
                 /           \
             Encoder        Decoder
                │              │
                ▼              ▼
        _forward_encoder   KV Cache 处理
                               │
                    ┌──────────┴──────────┐
                    │                     │
               Per-token-head         普通量化/
               Quantization           非量化路径
                    │                     │
                    └──────────┬──────────┘
                               │
                               ▼
                       拆分 K/V Cache
                               │
                               ▼
                       提取 Attention Metadata
                               │
                               ▼
                       unified_attention()
                               │
                               ▼
                            output

do_kv_cache_update()
    |
    +-- Encoder / Encoder-only
    |      不使用 KV Cache，直接返回
    |
    +-- Per-Token-Head Quant
    |      |
    |      +-- 获取 K/V Cache
    |      +-- 获取 K/V Scale Cache
    |      +-- triton_reshape_and_cache_flash_per_token_head_quant()
    |
    +-- 普通 KV Cache
           |
           +-- transpose KV Cache
           +-- split K/V Cache
           +-- 必要时转换为 FP8 视图
           +-- triton_reshape_and_cache_flash()
```
