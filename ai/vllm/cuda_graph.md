- /home/neo/workspace/vllm/vllm/v1/worker/gpu/model_runner.py
- initialize_kv_cache
```
self.cudagraph_manager = ModelCudaGraphManager(
    self.vllm_config,
    self.device,
    cudagraph_mode,
    decode_query_len=self.decode_query_len,
    lora_capture_cases=self.lora_capture_cases,
    varlen_decode=self.adaptive_verification is not None,
    ubatch_runner=self.ubatch_runner,
)
```
- /home/neo/workspace/vllm/vllm/v1/worker/gpu_worker.py： 以下均在kv cache初始化时调用
- /home/neo/workspace/vllm/vllm/v1/worker/gpu/warmup.py: warmup_kernels
- /home/neo/workspace/vllm/vllm/v1/worker/gpu/model_runner.py
  - Worker.determine_available_memory： 模型执行过程中，除模型权重和 KV Cache 之外，需要额外占用多少 GPU 显存
  - - GPUModelRunner.profile_run
    - - GPUModelRunner._dummy_run
      - GPUModelRunner._dummy_sampler_run： 这个函数负责测量模型前向之后，Logits 和 Sampler 阶段的显存需求
    - GPUModelRunner.profile_cudagraph_memory
    - - GPUModelRunner.capture_model
      - - ModelCudaGraphManager.capture
```
profile_run()
    |
    |-- 1. 多模态 Profiling（如果支持 MM）
    |      |
    |      |-- 创建 MultiModalBudget
    |      |-- get_dummy_encoder_profile_inputs()
    |      |-- profile_encoder_cache()
    |
    |-- 2. 执行模型 Dummy Forward
    |      |
    |      |-- _dummy_run(
    |      |       max_num_tokens,
    |      |       skip_attn=True, skip_attn=True 不代表整个模型不执行，只是跳过 Attention 计算；kV Cache 的显存预算尚未确定
    |      |       is_profile=True
    |      |   )
    |
    |-- 3. 最后一个 PP Rank 执行后处理
    |      |
    |      |-- 没有 PoolingRunner
    |      |       _dummy_sampler_run()
    |      |
    |      |-- 有 PoolingRunner
    |              _dummy_pooler_run()
    |
    |-- 4. GPU synchronize
    |-- 5. 释放 Tensor
    |-- 6. reset_encoder_cache()
    |-- 7. gc.collect()
```
- - Worker.compile_or_warm_up_model
  - - GPUModelRunner._dummy_run
  - - warmup_kernels
  - - GPUModelRunner.capture_model
    - GPUModelRunner._dummy_sampler_run： 这个函数负责测量模型前向之后，Logits 和 Sampler 阶段的显存需求
    - 
- ModelCudaGraphManager
- - self.graphs: dict[BatchExecutionDescriptor, torch.cuda.CUDAGraph] = {}
- - Warmup： 它主要是让 CUDA、PyTorch 和相关 Kernel 提前完成初始化，避免在 Capture 期间出现不允许的操作
  - CUDA Graph 录制的是 GPU 操作及其使用的内存地址
```

kernel_warmup() 可以归纳为四类动作：
1. JIT 编译预热：Triton、注册的 JIT Kernel、CuTeDSL。
2. 算子预热：GEMM、Router、MLA、Mamba、Attention 等。
3. 运行环境初始化：KV Zeroing、通信 Workspace、Kernel Workspace。
4. 性能优化准备：FlashInfer Autotune，覆盖不同 Kernel 配置。

GPU Memory
+--------------------------------+
| Model Weights                  |
+--------------------------------+
| KV Cache                       |
+--------------------------------+
| Activations                    |
+--------------------------------+
| Workspace                      |
|                                |
|  GEMM 临时缓冲区                |
|  Attention 临时缓冲区           |
|  Reduce 临时缓冲区              |
+--------------------------------+

Workspace	用途
GEMM Workspace	矩阵乘法的临时计算空间
Attention Workspace	Attention Kernel 的辅助计算空间
AllReduce Workspace	GPU 通信和数据交换
FlashInfer Workspace	FlashInfer 算子执行所需的临时缓冲区
DeepGEMM Workspace	DeepGEMM 执行所需的临时资源

主要有三个原因：
1. 提前分配显存：避免正式请求到来时才申请大块临时内存。
2. 初始化内部资源：部分算子第一次执行时会初始化内部 Buffer 或辅助结构。
3. 提前发现配置问题：例如 Workspace 大小不足、设备不支持等。

compile_or_warm_up_model()
          |
          |-- 计算 compile/warmup sizes
          |
          |-- _dummy_run(size)
          |     |
          |     +-- 模型编译、执行预热
          |
          |-- kernel_warmup() 在 CUDA Graph Capture 之前，对模型可能使用的 GPU Kernel、Triton JIT Kernel、Attention Backend 和通信算子进行预热、编译、Autotune 及 Workspace 初始化
          |
          |-- V2 warmup_kernels()：构造 SchedulerOutput，走真实 Model Runner 执行入口
          |
          |-- capture_model()
          |     |
          |     +-- CUDA Graph Capture
          |     +-- 得到 cuda_graph_memory_bytes
          |
          |-- 计算 KV Cache 显存建议
          |
          |-- V1 Sampler Buffer 预分配
          |
          |-- Inductor / JIT 初始化
          |
          +-- GC / GPU Sync / Torch Runtime 收尾

_dummy_run()
    |
    |-- 构造 SchedulerOutput： 用最大的token数量构建请求
    |
    |-- execute_model()
            |
            |-- finish_requests()
            |-- free_states()
            |-- add_requests()
            |-- update_requests()
            |-- prepare input / metadata
            |-- Model Forward
            |-- 保存 ExecuteModelState

CUDA Graph 主要记录的是：
1. 节点（Node）：需要执行什么 GPU 操作。
2. 边（Edge）：操作之间有什么依赖关系。
3. 节点参数（Parameters）：Kernel 的函数句柄、Grid/Block 维度、参数等。
4. 内存引用（Pointers）：Kernel 参数中使用的 GPU 内存地址。

BatchExecutionDescriptor:
cg_mode	Graph 模式	FULL / PIECEWISE
num_tokens	捕获 Token 数量	决定输入规模
num_reqs	捕获 Request 数量	FULL 需要考虑 Request Padding
uniform_token_count	每个 Request 的 Token 数量	区分 Uniform Decode
max_query_len	单 Request 最大 Query Length	约束 Varlen Decode
num_active_loras	活跃 LoRA 数量	匹配 LoRA Graph
num_ubatches	Microbatch 数量	匹配 DBO 执行方式

GPUModelRunner 初始化
    |
    v
resolve_cudagraph_mode_and_sizes()
    |
    +-- AttentionCGSupport
    +-- CompilationMode
    +-- FULL / PIECEWISE / NONE
    |
    v
CudaGraphManager.__init__()
    |
    +-- 初始化 Graph Pool
    +-- 初始化 LoRA Dispatch Map
    +-- _init_candidates()
    |       |
    |       +-- Decode Graph Descriptors
    |       +-- Mixed Graph Descriptors
    |       +-- Varlen / Uniform Decode
    |       +-- LoRA / DBO 扩展
    |       +-- 构建 _candidates
    |
    v
ModelCudaGraphManager.capture()
    |
    +-- prepare_inputs_to_capture()
    |       |
    |       +-- Dummy InputBatch
    |       +-- Dummy Block Tables
    |       +-- Slot Mappings
    |       +-- Attention Metadata
    |
    +-- Warmup
    |
    +-- PIECEWISE Capture
    |
    +-- FULL Capture
    |
    v
运行时 Model Forward
    |
    v
dispatch()
    |
    +-- 匹配成功
    |       |
    |       +-- FULL -> run_fullgraph()
    |       |
    |       +-- PIECEWISE -> run_pw_graph()
    |
    +-- 匹配失败
            |
            +-- NONE -> 普通模型执行
```
```
1. CUDAGraphMode 有哪些模式？
vLLM 中主要有以下模式（具体枚举定义以当前代码版本为准）：
Mode	含义	作用
NONE	不使用 CUDA Graph	普通 PyTorch 执行
PIECEWISE	分段 CUDA Graph	对模型计算图进行分段捕获
FULL	完整 CUDA Graph	整个模型执行过程进行 Graph Capture
FULL_DECODE_ONLY	Decode 使用 FULL	Decode 完整捕获，Prefill 不使用 FULL
FULL_AND_PIECEWISE	FULL + PIECEWISE	同时支持完整图和分段图
```

在 vLLM 中，**Attention Backend 能否支持 CUDA Graph，核心取决于它的 Attention Kernel 是否能够在 CUDA Graph Capture / Replay 机制下稳定执行，以及是否满足不同 Batch 形态的约束。**

结合你前面看的 `resolve_cudagraph_mode_and_sizes()`，需要重点区分：

1. Backend 是否支持 FULL CUDA Graph。
2. Backend 是否支持 Uniform Batch CUDA Graph。
3. Backend 是否只能支持 PIECEWISE CUDA Graph。
4. Backend 的实现是否满足 Capture 时的 CUDA 操作约束。

其中，`AttentionCGSupport` 是 vLLM 对 Backend Graph 支持能力的抽象描述，不是 CUDA 本身提供的属性。

## **1. Attention Backend 需要满足哪些条件？**

主要关注以下几个方面。

| 因素                 | 具体要求                                         | 为什么                                     |
| ------------------ | -------------------------------------------- | --------------------------------------- |
| Kernel Capture 兼容性 | Attention Kernel 能在 CUDA Graph Capture 中执行   | Capture 期间不能出现不支持的 CUDA 操作              |
| Shape 稳定性          | Replay 时输入 Tensor 的形状、布局满足捕获约束               | CUDA Graph Replay 不能随意改变执行图中的 Tensor 结构 |
| Batch 支持           | 支持不同 Request 数量、Token 数量的执行场景                | FULL Graph 需要覆盖不同 Batch 规模              |
| Query Length       | 支持 Decode Query Length 为 1 或多个 Token         | Speculative Decode 可能一次处理多个 Query Token |
| 内存地址稳定性            | Replay 使用的 Tensor / Buffer 地址满足 Graph 生命周期要求 | Graph 节点会引用捕获时的内存地址                     |
| 动态控制流              | Kernel 执行不能依赖 Capture 后无法改变的 Python 控制流      | Replay 不会重新执行 Python 代码                 |
| Workspace 管理       | 临时 Buffer、Workspace 生命周期与 Graph Replay 兼容    | 避免重放时访问失效或被覆盖的内存                        |

注意：这是一份从 CUDA Graph 机制推导出的实现检查清单，并不是 `AttentionCGSupport` 枚举逐项对应的字段。

## **2. vLLM 实际使用的四个支持等级**

这是最重要的部分。根据 vLLM CUDA Graph 设计文档，支持等级如下：

[image](https://www.google.com/s2/favicons?domain=https://github.com\&sz=32)

GitHub+1



| `AttentionCGSupport`          | 支持场景                   | 典型限制                            |
| ----------------------------- | ---------------------- | ------------------------------- |
| `ALWAYS`                      | Prefill、Mixed、Decode   | 支持不同 Query Length               |
| `UNIFORM_BATCH`               | Query Length 相同的 Batch | 不支持任意混合 Query Length            |
| `UNIFORM_SINGLE_TOKEN_DECODE` | 单 Token Decode         | 要求每个 Request 的 Query Length = 1 |
| `NEVER`                       | 不支持 FULL Graph         | 需要其他执行方式                        |

注意：`UNIFORM_SINGLE_TOKEN_DECODE` 和 `UNIFORM_BATCH` 的区别非常关键。

# **vLLM CUDA Graph 源码总结**

**核心职责：** CUDA Graph 管理器负责 Graph 的模式确定、候选形状生成、Capture、运行时匹配、Replay，以及显存开销估算。

## **1. 整体架构**

```
GPUModelRunner 初始化
       |
       v
resolve_cudagraph_mode_and_sizes()
       |
       | 根据 Attention Backend 能力确定模式
       v
ModelCudaGraphManager
       |
       +-- _init_candidates()
       |      生成 BatchExecutionDescriptor
       |      建立 _capture_descs / _candidates
       |
       +-- capture()
       |      准备 Dummy Inputs / Attention Metadata
       |      Warmup
       |      Capture FULL / PIECEWISE
       |
       v
运行时 Forward
       |
       v
dispatch()
       |
       +-- FULL       -> Graph Replay
       +-- PIECEWISE  -> Piecewise Graph 执行
       +-- NONE       -> Eager Forward
```

## **2. 核心类与数据结构**

| 类 / 字段                     | 作用                                    |
| -------------------------- | ------------------------------------- |
| `CudaGraphManager`         | 通用 CUDA Graph 生命周期管理                  |
| `ModelCudaGraphManager`    | 负责模型输入、Attention Metadata 和输出管理       |
| `BatchExecutionDescriptor` | 描述 Graph 对应的 Batch 形状                 |
| `AttentionState`           | 保存 Attention Metadata 和 Slot Mappings |
| `graphs`                   | FULL Graph 实例映射                       |
| `_capture_descs`           | 按模式组织的 Capture 清单                     |
| `_candidates`              | 运行时 Graph 候选索引                        |
| `pool`                     | CUDA Graph 内存池                        |

`BatchExecutionDescriptor` 是整个机制的核心：

| 字段                    | 含义                   |
| --------------------- | -------------------- |
| `cg_mode`             | FULL / PIECEWISE     |
| `num_tokens`          | Graph Token 容量       |
| `num_reqs`            | Graph Request 容量     |
| `uniform_token_count` | 每个请求统一的 Query Length |
| `max_query_len`       | 单请求 Query Length 上限  |
| `num_active_loras`    | 活跃 LoRA 档位           |
| `num_ubatches`        | Micro Batch 数量       |

其中 `num_reqs=None` 表示不限制 Request 数量匹配（典型用于 PIECEWISE）。

## **3. Graph 模式选择**

模式由 `resolve_cudagraph_mode_and_sizes()` 决定，主要考虑：

- Attention Backend 的 `AttentionCGSupport` 能力。
- 是否支持 Mixed Batch、Decode、Speculative Decode。
- 是否支持 Piecewise Capture。
- Model Runner 版本及 Mamba 等特殊约束。

主要模式：

| 模式                   | 作用                              |
| -------------------- | ------------------------------- |
| `NONE`               | 不使用 CUDA Graph                  |
| `FULL`               | 整个模型 Forward Capture            |
| `PIECEWISE`          | 模型分段 Capture                    |
| `FULL_DECODE_ONLY`   | 仅 Decode 使用 FULL                |
| `FULL_AND_PIECEWISE` | Decode 使用 FULL，其他场景使用 PIECEWISE |

注意：模式决策与实际 Capture 是两个阶段。

## **4. 候选 Graph 如何生成？**

入口：`_init_candidates()`

根据 `cudagraph_capture_sizes` 生成不同 Batch 形状的 `BatchExecutionDescriptor`。

主要分为：

| 类型             | 形状生成规则                                                   |
| -------------- | -------------------------------------------------------- |
| Mixed Batch    | 根据 Token 数量生成，FULL 还需要考虑 Request 数量                      |
| Uniform Decode | `round_up(num_tokens, decode_query_len)`，计算对应 Request 数量 |
| Varlen Decode  | 不要求统一 Query Length，设置 `max_query_len`                    |
| LoRA           | 为不同 `num_active_loras` 生成候选                              |
| DBO            | 为符合条件的 FULL Graph 生成 `num_ubatches` 变体                   |

两个索引的区别：

- `_capture_descs`：决定需要 Capture 哪些 Graph。
- `_candidates`：运行时根据 Token 数量和 LoRA 档位快速查找候选。

### **Uniform Decode 与 Varlen Decode**

```
Uniform:
uniform_token_count = decode_query_len
num_tokens = round_up(num_tokens, decode_query_len)

Varlen:
uniform_token_count = None
max_query_len = decode_query_len
```

Uniform 要求 Query Length 一致；Varlen 允许每个 Request 的 Query Length 不同。

## **5. Capture 流程**

入口：`CudaGraphManager.capture()`

```
遍历 _capture_descs
       |
       v
create_forward_fn(desc, warmup=True)
       |
       v
Warmup
       |
       v
重新创建 forward_fn： 实际上是直接调用传入的模型
       |
       v
正式 Capture
       |
       +-- PIECEWISE
       |      Torch Compile / Breakable Graph
       |
       +-- FULL
              torch.cuda.CUDAGraph()
              with torch.cuda.graph(...)
              forward_fn(NONE)
              保存到 graphs[desc]
```

关键点：

1. 先 Capture PIECEWISE，再 Capture FULL。
2. Warmup 与正式 Capture 使用重新创建的 `forward_fn`，避免复用 Warmup 修改过的 Attention State。
3. FULL 使用 `torch.cuda.graph()` 上下文捕获整个 Forward。
4. PIECEWISE 依赖 Torch Compile 分段图或 Breakable Graph，不保存在 `graphs` 字典中。

**注意：** `forward_fn(NONE)` 不代表没有 Capture。真正的 Capture 由外层 `torch.cuda.graph()` 上下文完成。

## **6. 模型输入与 Attention Metadata**

`ModelCudaGraphManager.capture()` 通过 `create_forward_fn()` 准备模型执行环境。

主要工作：

- 准备 `input_ids`、`positions` 和 Dummy Inputs。
- 准备 Dummy Block Tables、Slot Mappings。
- 调用 `prepare_inputs_to_capture()` 构造 Attention Metadata。
- 设置 `is_padding`，标记 Capture 使用的 Dummy Rows。
- 通过 `set_forward_context()` 设置执行上下文。
- 保存模型输出到固定 Buffer。

FULL 和 PIECEWISE 的 Attention Metadata 都会构造，但 `for_capture` 不同：

| 模式        | `for_capture` | 原因                                              |
| --------- | ------------- | ----------------------------------------------- |
| FULL      | `True`        | Attention 及相关算子需要生成可捕获 Metadata                 |
| PIECEWISE | `False`       | 部分 Attention Backend 不支持生成可捕获的 Prefill Metadata |

## **7. 运行时如何选择 Graph？**

入口：`CudaGraphManager.dispatch()`

输入参数：

```
dispatch(    num_reqs,    num_tokens,    uniform_token_count,    num_active_loras,    max_query_len,    num_ubatches,)
```

匹配过程：

```
计算 effective_loras
       |
       v
key = (num_tokens, effective_loras)
       |
       v
_candidates[key]
       |
       v
遍历候选 Descriptor
       |
       v
_is_compatible()
       |
       +-- 匹配成功 -> 返回 Descriptor
       |
       +-- 没有匹配 -> 返回 NONE
```

`_is_compatible()` 主要检查：

| 条件                    | 要求                   |
| --------------------- | -------------------- |
| `uniform_token_count` | Descriptor 未限制，或必须相等 |
| `max_query_len`       | Descriptor 上限大于等于实际值 |
| `num_reqs`            | Descriptor 容量大于等于实际值 |
| `num_tokens`          | Descriptor 容量大于等于实际值 |
| `num_active_loras`    | 必须相等                 |
| `num_ubatches`        | 必须相等                 |

因此，**Graph 不是按 Request ID 选择，而是按整个 Batch 的运行时形状匹配。**

匹配失败不会临时 Capture，而是返回 `NONE`，回退 Eager。

粘贴的文本 (1)(20261210-063012).txt



## **8. Padding 机制**

CUDA Graph 需要固定输入形状，因此 Capture 时会构造 Dummy Batch，运行时也可能需要对齐到更大的 Graph。

例如：

```
实际 Batch:
[T1 T2 T3 T4 T5]

Graph:
[T1 T2 T3 T4 T5 PAD PAD PAD]
```

主要涉及：

- `num_tokens`：Graph 的 Token 容量。
- `num_reqs`：Graph 的 Request 容量。
- `input_buffers.is_padding`：标记 Dummy Rows。
- `slot_mappings`：为 Graph 输入准备对应的 Slot Mapping。

源码通过 `make_cudagraph_stats()` 记录：

```
num_unpadded_tokens = num_tokensnum_padded_tokens = batch_desc.num_tokensnum_paddings = batch_desc.num_tokens - num_tokens
```

注意：

- FULL Graph 可能需要 Request Padding。
- PIECEWISE 的 `num_reqs=None` 表示不需要按固定 Request 数量 Padding。
- Uniform Decode 还存在 Query Length 对齐。
- Varlen Decode 不要求各 Request 的 Query Length 一致，但仍可能有 Graph Token 对齐。

粘贴的文本 (1)(20261210-063012).txt

## **9. 执行与显存管理**

### **执行**

| 方法                | 作用                                                 |
| ----------------- | -------------------------------------------------- |
| `run_fullgraph()` | 同步 Offloader 后调用 `graph.replay()`                  |
| `run_pw_graph()`  | 执行 Torch Compile Piecewise Graph 或 Breakable Graph |
| Eager Forward     | 未匹配 Graph 时直接执行模型                                  |

FULL Graph 的输出保存在固定 Buffer 中，Replay 后根据实际 Token 数量切片返回。

### **显存 Profiling**

`profile_cudagraph_memory()` 在正式 KV Cache 分配前估算 Graph 显存：

```
创建临时最小 KV Cache
       |
       v
临时 Capture Graph
       |
       v
统计 Graph 显存开销
       |
       v
估算 FULL Graph 总开销
       |
       v
释放临时 Graph / KV Cache / Pool
```

FULL Graph 只采样部分 Graph，再估算总开销；PIECEWISE 等按实际情况测量。目的是为 KV Cache 容量规划预留 Graph 显存。

粘贴的文本 (1)(20261210-063012).txt



## **10. 核心调用链与源码定位**

| 阶段           | 关键函数                                 | 核心职责                                        |
| ------------ | ------------------------------------ | ------------------------------------------- |
| 模式决策         | `resolve_cudagraph_mode_and_sizes()` | 决定 Graph 模式及 Capture Sizes                  |
| 候选生成         | `_init_candidates()`                 | 生成 Descriptor 和候选索引                         |
| Capture      | `CudaGraphManager.capture()`         | Warmup、Capture                              |
| 输入准备         | `prepare_inputs_to_capture()`        | Dummy Batch、Block Tables、Attention Metadata |
| 运行时选择        | `dispatch()`                         | 查找候选 Graph                                  |
| 兼容判断         | `_is_compatible()`                   | 判断 Batch 形状是否匹配                             |
| FULL 执行      | `run_fullgraph()`                    | Graph Replay                                |
| PIECEWISE 执行 | `run_pw_graph()`                     | 执行分段 Graph                                  |
| 显存估算         | `profile_cudagraph_memory()`         | 估算 Graph 显存                                 |

## **11. 最终理解**

整个 CUDA Graph 机制可以归纳为四个问题：

1. **能不能 Capture？** —— `resolve_cudagraph_mode_and_sizes()`，由 Backend 能力等因素决定。
2. **Capture 哪些形状？** —— `_init_candidates()`，生成 `BatchExecutionDescriptor`。
3. **如何 Capture？** —— `capture()`，准备输入、Warmup、正式捕获。
4. **运行时用哪个？** —— `dispatch()`，根据 Batch 特征匹配 Graph，失败则 Eager。

最重要的设计思想：

**启动阶段预先 Capture 一组不同 Batch Shape 的 Graph；运行阶段根据实际 Batch 特征进行匹配和 Replay。**

这既避免了运行时动态 Capture 的开销，也通过有限的 Graph Shape 覆盖不同请求组合。
