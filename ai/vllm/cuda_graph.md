# vLLM CUDA Graph 机制与 GPU 预热

## 目录

- 第 1 章：模型启动与 GPU 资源准备
- 第 2 章：CUDA Graph 基础与执行模式
- 第 3 章：Attention Backend 与 CUDA Graph 支持能力
- 第 4 章：CUDA Graph Manager 初始化与候选生成
- 第 5 章：CUDA Graph Capture 流程
- 第 6 章：运行时 Graph 匹配与执行
- 第 7 章：Padding 与显存管理
- 第 8 章：核心调用链与源码索引

---

# 第 1 章 模型启动与 GPU 资源准备

## 1.1 启动阶段的主要工作

vLLM 在正式接收请求之前，需要完成模型执行预热、显存 Profiling、Kernel 初始化以及 CUDA Graph Capture 等工作。

主要涉及：

| 函数 | 职责 |
| --- | --- |
| `Worker.determine_available_memory()` | 测量模型执行过程中，除模型权重和 KV Cache 之外的额外 GPU 显存需求 |
| `GPUModelRunner.profile_run()` | 执行 Dummy Forward，测量模型运行时显存需求 |
| `GPUModelRunner.profile_cudagraph_memory()` | 测量 CUDA Graph 显存开销 |
| `Worker.compile_or_warm_up_model()` | 模型编译、Kernel 预热及 CUDA Graph Capture |
| `warmup_kernels()` | 对模型执行过程中涉及的 Kernel 进行预热 |

其中，`profile_run()` 和 `compile_or_warm_up_model()` 都会使用 Dummy Run，但目的不同：

- `profile_run()`：主要用于显存 Profiling。
- `compile_or_warm_up_model()`：主要用于模型编译、Kernel 预热和 CUDA Graph Capture。

## 1.2 GPU 显存 Profiling

入口：

`GPUModelRunner.profile_run()`

主要执行流程：

```text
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
    |      |       skip_attn=True,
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

注意：

`skip_attn=True` 不代表整个模型不执行，只是跳过 Attention 计算。此时 KV Cache 的显存预算尚未确定。

`_dummy_sampler_run()` 负责测量模型前向之后，Logits 和 Sampler 阶段的显存需求。

## 1.3 Dummy Run 的执行流程

`GPUModelRunner._dummy_run()` 会构造 Dummy 请求，并通过正常的模型执行入口完成前向计算。

```text
_dummy_run()
    |
    |-- 构造 SchedulerOutput
    |      根据最大的 Token 数量构建请求
    |
    +-- execute_model()
            |
            |-- finish_requests()
            |-- free_states()
            |-- add_requests()
            |-- update_requests()
            |-- prepare input / metadata
            |-- Model Forward
            |-- 保存 ExecuteModelState
```

这里的关键点是：

Dummy Run 并不是简单地直接调用模型 Forward，而是通过 `execute_model()` 进入 Model Runner 的执行流程。

## 1.4 Kernel Warmup

`kernel_warmup()` 可以归纳为四类动作：

| 类型 | 主要内容 |
| --- | --- |
| JIT 编译预热 | Triton、注册的 JIT Kernel、CuTeDSL |
| 算子预热 | GEMM、Router、MLA、Mamba、Attention 等 |
| 运行环境初始化 | KV Zeroing、通信 Workspace、Kernel Workspace |
| 性能优化准备 | FlashInfer Autotune，覆盖不同 Kernel 配置 |

Kernel Warmup 的主要目的：

1. 提前分配显存：避免正式请求到来时才申请大块临时内存。
2. 初始化内部资源：部分算子第一次执行时会初始化内部 Buffer 或辅助结构。
3. 提前发现配置问题：例如 Workspace 大小不足、设备不支持等。

### Workspace 类型

| Workspace | 用途 |
| --- | --- |
| GEMM Workspace | 矩阵乘法的临时计算空间 |
| Attention Workspace | Attention Kernel 的辅助计算空间 |
| AllReduce Workspace | GPU 通信和数据交换 |
| FlashInfer Workspace | FlashInfer 算子执行所需的临时缓冲区 |
| DeepGEMM Workspace | DeepGEMM 执行所需的临时资源 |

GPU 显存可以从以下几个部分理解：

```text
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
```

## 1.5 模型编译与预热整体流程

入口：

`Worker.compile_or_warm_up_model()`

```text
compile_or_warm_up_model()
    |
    |-- 计算 compile/warmup sizes
    |
    |-- _dummy_run(size)
    |      |
    |      +-- 模型编译、执行预热
    |
    |-- kernel_warmup()
    |      |
    |      +-- 模型可能使用的 GPU Kernel
    |      +-- Triton JIT Kernel
    |      +-- Attention Backend
    |      +-- 通信算子
    |      +-- Autotune / Workspace 初始化
    |
    |-- V2 warmup_kernels()
    |      |
    |      +-- 构造 SchedulerOutput
    |      +-- 走真实 Model Runner 执行入口
    |
    |-- capture_model()
    |      |
    |      +-- CUDA Graph Capture
    |      +-- 得到 cuda_graph_memory_bytes
    |
    |-- 计算 KV Cache 显存建议
    |
    |-- V1 Sampler Buffer 预分配
    |
    |-- Inductor / JIT 初始化
    |
    +-- GC / GPU Sync / Torch Runtime 收尾
```

需要注意：

- `kernel_warmup()`：负责 Kernel 和相关运行环境的预热。
- V2 `warmup_kernels()`：构造 `SchedulerOutput`，通过真实 Model Runner 执行入口进行预热。
- `capture_model()`：负责 CUDA Graph Capture。

三者属于不同层次的准备工作。

---

# 第 2 章 CUDA Graph 基础与执行模式

## 2.1 CUDA Graph 是什么

CUDA Graph 将一系列 GPU 操作组织成一张计算图，Capture 阶段记录操作及其执行依赖，Replay 阶段重复执行已经捕获的 GPU 操作。

CUDA Graph 主要记录：

| 内容 | 含义 |
| --- | --- |
| Node | 需要执行什么 GPU 操作 |
| Edge | GPU 操作之间的依赖关系 |
| Parameters | Kernel 函数句柄、Grid/Block 维度、参数等 |
| Pointers | Kernel 参数中使用的 GPU 内存地址 |

核心理解：

**CUDA Graph 录制的是 GPU 操作及其使用的内存地址。**

因此，Replay 时需要满足捕获图所依赖的内存和执行约束。

## 2.2 CUDAGraphMode

vLLM 主要涉及以下 CUDA Graph 模式：

| 模式 | 含义 | 作用 |
| --- | --- | --- |
| `NONE` | 不使用 CUDA Graph | 普通 PyTorch 执行 |
| `PIECEWISE` | 分段 CUDA Graph | 对模型计算图进行分段捕获 |
| `FULL` | 完整 CUDA Graph | 整个模型执行过程进行 Graph Capture |
| `FULL_DECODE_ONLY` | Decode 使用 FULL | Decode 完整捕获，Prefill 不使用 FULL |
| `FULL_AND_PIECEWISE` | FULL + PIECEWISE | Decode 使用 FULL，其他场景使用 PIECEWISE |

模式选择和实际 Capture 是两个阶段：

- 模式选择：确定允许使用哪些 Graph 模式。
- Capture：根据模式真正创建对应的 Graph。

## 2.3 FULL 与 PIECEWISE

| 对比项 | FULL | PIECEWISE |
| --- | --- | --- |
| 捕获范围 | 整个模型 Forward | 模型计算图分段捕获 |
| 实现方式 | `torch.cuda.CUDAGraph()` | Torch Compile 分段图或 Breakable Graph |
| 保存位置 | `graphs` 字典 | 不保存在 `graphs` 字典中 |
| Request 数量约束 | 可能需要固定 Request 容量 | `num_reqs=None` 时不限制 Request 数量匹配 |

两种模式的主要区别在于 Graph 的捕获范围以及对应的输入约束。

---

# 第 3 章 Attention Backend 与 CUDA Graph 支持能力

## 3.1 为什么 Attention Backend 会影响 CUDA Graph

在 vLLM 中，Attention Backend 能否支持 CUDA Graph，核心取决于 Attention Kernel 是否能够在 CUDA Graph Capture / Replay 机制下稳定执行，以及是否满足不同 Batch 形态的约束。

模式选择时，需要区分：

1. Backend 是否支持 FULL CUDA Graph。
2. Backend 是否支持 Uniform Batch CUDA Graph。
3. Backend 是否只能支持 PIECEWISE CUDA Graph。
4. Backend 实现是否满足 Capture 时的 CUDA 操作约束。

其中，`AttentionCGSupport` 是 vLLM 对 Backend Graph 支持能力的抽象描述，不是 CUDA 本身提供的属性。

## 3.2 Attention Backend 的实现检查因素

| 因素 | 具体要求 | 原因 |
| --- | --- | --- |
| Kernel Capture 兼容性 | Attention Kernel 能在 CUDA Graph Capture 中执行 | Capture 期间不能出现不支持的 CUDA 操作 |
| Shape 稳定性 | Replay 时输入 Tensor 的形状、布局满足捕获约束 | Replay 不能随意改变执行图中的 Tensor 结构 |
| Batch 支持 | 支持不同 Request 数量、Token 数量的执行场景 | FULL Graph 需要覆盖不同 Batch 规模 |
| Query Length | 支持 Decode Query Length 为 1 或多个 Token | Speculative Decode 可能一次处理多个 Query Token |
| 内存地址稳定性 | Replay 使用的 Tensor / Buffer 地址满足 Graph 生命周期要求 | Graph 节点会引用捕获时的内存地址 |
| 动态控制流 | Kernel 执行不能依赖 Capture 后无法改变的 Python 控制流 | Replay 不会重新执行 Python 代码 |
| Workspace 管理 | 临时 Buffer、Workspace 生命周期与 Graph Replay 兼容 | 避免访问失效或被覆盖的内存 |

注意：这是一份从 CUDA Graph 机制推导出的实现检查清单，并不是 `AttentionCGSupport` 枚举逐项对应的字段。

## 3.3 AttentionCGSupport 支持等级

| `AttentionCGSupport` | 支持场景 | 典型限制 |
| --- | --- | --- |
| `ALWAYS` | Prefill、Mixed、Decode | 支持不同 Query Length |
| `UNIFORM_BATCH` | Query Length 相同的 Batch | 不支持任意混合 Query Length |
| `UNIFORM_SINGLE_TOKEN_DECODE` | 单 Token Decode | 要求每个 Request 的 Query Length = 1 |
| `NEVER` | 不支持 FULL Graph | 需要其他执行方式 |

其中，`UNIFORM_SINGLE_TOKEN_DECODE` 和 `UNIFORM_BATCH` 的区别：

- `UNIFORM_BATCH`：要求 Batch 内 Query Length 一致。
- `UNIFORM_SINGLE_TOKEN_DECODE`：要求每个 Request 的 Query Length 都是 1。

---

# 第 4 章 CUDA Graph Manager 初始化与候选生成

## 4.1 初始化入口

源码：

`vllm/v1/worker/gpu/model_runner.py`

在 `GPUModelRunner` 初始化过程中，首先确定 CUDA Graph 模式和尺寸，再创建 Graph Manager。

```text
GPUModelRunner 初始化
    |
    v
resolve_cudagraph_mode_and_sizes()
    |
    |-- AttentionCGSupport
    |-- CompilationMode
    |-- FULL / PIECEWISE / NONE
    |
    v
ModelCudaGraphManager.__init__()
    |
    |-- 初始化 Graph Pool
    |-- 初始化 LoRA Dispatch Map
    |-- _init_candidates()
    |
    v
建立 Graph 候选集合
```

初始化阶段主要考虑：

- Attention Backend 的支持能力。
- CompilationMode。
- FULL / PIECEWISE / NONE 等执行模式。
- Mixed Batch、Decode、Speculative Decode。
- Piecewise Capture 支持情况。
- Model Runner 版本及 Mamba 等特殊约束。

## 4.2 核心类与数据结构

| 类 / 字段 | 作用 |
| --- | --- |
| `CudaGraphManager` | 通用 CUDA Graph 生命周期管理 |
| `ModelCudaGraphManager` | 负责模型输入、Attention Metadata 和输出管理 |
| `BatchExecutionDescriptor` | 描述 Graph 对应的 Batch 形状 |
| `AttentionState` | 保存 Attention Metadata 和 Slot Mappings |
| `graphs` | FULL Graph 实例映射 |
| `_capture_descs` | 按模式组织的 Capture 清单 |
| `_candidates` | 运行时 Graph 候选索引 |
| `pool` | CUDA Graph 内存池 |

`ModelCudaGraphManager` 中：

```python
self.graphs: dict[BatchExecutionDescriptor, torch.cuda.CUDAGraph] = {}
```

## 4.3 BatchExecutionDescriptor

`BatchExecutionDescriptor` 是 CUDA Graph 候选描述的核心数据结构。

| 字段 | 含义 |
| --- | --- |
| `cg_mode` | Graph 模式：FULL / PIECEWISE |
| `num_tokens` | 捕获 Token 数量 / Graph Token 容量 |
| `num_reqs` | 捕获 Request 数量 / Graph Request 容量 |
| `uniform_token_count` | 每个 Request 的 Token 数量 |
| `max_query_len` | 单 Request 最大 Query Length |
| `num_active_loras` | 活跃 LoRA 数量 |
| `num_ubatches` | Microbatch 数量 |

其中：

- `num_tokens` 决定输入规模。
- `num_reqs` 决定 Request 容量，FULL 需要考虑 Request Padding。
- `uniform_token_count` 用于区分 Uniform Decode。
- `max_query_len` 用于约束 Varlen Decode。
- `num_active_loras` 用于匹配 LoRA Graph。
- `num_ubatches` 用于匹配 DBO 执行方式。

`num_reqs=None` 表示不限制 Request 数量匹配，典型用于 PIECEWISE。

## 4.4 候选 Graph 如何生成

入口：

`ModelCudaGraphManager._init_candidates()`

根据 `cudagraph_capture_sizes` 生成不同 Batch 形状的 `BatchExecutionDescriptor`。

主要分为：

| 类型 | 形状生成规则 |
| --- | --- |
| Mixed Batch | 根据 Token 数量生成，FULL 还需要考虑 Request 数量 |
| Uniform Decode | `round_up(num_tokens, decode_query_len)`，计算对应 Request 数量 |
| Varlen Decode | 不要求统一 Query Length，设置 `max_query_len` |
| LoRA | 为不同 `num_active_loras` 生成候选 |
| DBO | 为符合条件的 FULL Graph 生成 `num_ubatches` 变体 |

两个索引的区别：

- `_capture_descs`：决定需要 Capture 哪些 Graph。
- `_candidates`：运行时根据 Token 数量和 LoRA 档位快速查找候选。

## 4.5 Uniform Decode 与 Varlen Decode

两者主要区别在于 Batch 内每个 Request 的 Query Length 是否一致。

### Uniform Decode

```python
uniform_token_count = decode_query_len
num_tokens = round_up(num_tokens, decode_query_len)
```

要求 Query Length 一致。

### Varlen Decode

```python
uniform_token_count = None
max_query_len = decode_query_len
```

允许每个 Request 的 Query Length 不同，通过 `max_query_len` 约束最大 Query Length。

---

# 第 5 章 CUDA Graph Capture 流程

## 5.1 Capture 整体流程

入口：

`CudaGraphManager.capture()`

```text
ModelCudaGraphManager.capture()
    |
    |-- prepare_inputs_to_capture()
    |      |
    |      |-- Dummy InputBatch
    |      |-- Dummy Block Tables
    |      |-- Slot Mappings
    |      |-- Attention Metadata
    |
    |-- Warmup
    |
    |-- PIECEWISE Capture
    |
    +-- FULL Capture
```

Capture 阶段需要准备模型执行所需的输入、Attention Metadata 和相关运行上下文。

## 5.2 输入与 Attention Metadata 准备

`create_forward_fn()` 负责准备模型执行环境。

主要工作：

- 准备 `input_ids`、`positions` 和 Dummy Inputs。
- 准备 Dummy Block Tables、Slot Mappings。
- 调用 `prepare_inputs_to_capture()` 构造 Attention Metadata。
- 设置 `is_padding`，标记 Capture 使用的 Dummy Rows。
- 通过 `set_forward_context()` 设置执行上下文。
- 保存模型输出到固定 Buffer。

FULL 和 PIECEWISE 都会构造 Attention Metadata，但 `for_capture` 参数不同：

| 模式 | `for_capture` | 原因 |
| --- | --- | --- |
| FULL | `True` | Attention 及相关算子需要生成可捕获 Metadata |
| PIECEWISE | `False` | 部分 Attention Backend 不支持生成可捕获的 Prefill Metadata |

## 5.3 Warmup 与正式 Capture

主要执行流程：

```text
遍历 _capture_descs
    |
    v
create_forward_fn(desc, warmup=True)
    |
    v
Warmup
    |
    v
重新创建 forward_fn
    |
    v
正式 Capture
    |
    |-- PIECEWISE
    |      |
    |      +-- Torch Compile / Breakable Graph
    |
    +-- FULL
           |
           |-- torch.cuda.CUDAGraph()
           |-- with torch.cuda.graph(...)
           |-- forward_fn(NONE)
           +-- 保存到 graphs[desc]
```

关键点：

1. 先 Capture PIECEWISE，再 Capture FULL。
2. Warmup 与正式 Capture 使用重新创建的 `forward_fn`，避免复用 Warmup 修改过的 Attention State。
3. FULL 使用 `torch.cuda.graph()` 上下文捕获整个 Forward。
4. PIECEWISE 依赖 Torch Compile 分段图或 Breakable Graph，不保存在 `graphs` 字典中。

注意：

`forward_fn(NONE)` 不代表没有 Capture。真正的 Capture 由外层 `torch.cuda.graph()` 上下文完成。

---

# 第 6 章 运行时 Graph 匹配与执行

## 6.1 运行时执行流程

模型运行时，通过 `dispatch()` 根据实际 Batch 特征选择 Graph。

```text
运行时 Model Forward
    |
    v
dispatch()
    |
    |-- 匹配成功
    |      |
    |      |-- FULL
    |      |      +-- run_fullgraph()
    |      |
    |      +-- PIECEWISE
    |             +-- run_pw_graph()
    |
    +-- 匹配失败
           |
           +-- NONE
                  +-- 普通模型执行
```

## 6.2 dispatch() 匹配流程

入口：

`CudaGraphManager.dispatch()`

参数：

```python
dispatch(
    num_reqs,
    num_tokens,
    uniform_token_count,
    num_active_loras,
    max_query_len,
    num_ubatches,
)
```

匹配过程：

```text
计算 effective_loras
    |
    v
key = (num_tokens, effective_loras)
    |
    v
_c​​andidates[key]
    |
    v
遍历候选 Descriptor
    |
    v
_is_compatible()
    |
    |-- 匹配成功 -> 返回 Descriptor
    |
    +-- 没有匹配 -> 返回 NONE
```

## 6.3 _is_compatible() 匹配条件

| 条件 | 要求 |
| --- | --- |
| `uniform_token_count` | Descriptor 未限制，或必须相等 |
| `max_query_len` | Descriptor 上限大于等于实际值 |
| `num_reqs` | Descriptor 容量大于等于实际值 |
| `num_tokens` | Descriptor 容量大于等于实际值 |
| `num_active_loras` | 必须相等 |
| `num_ubatches` | 必须相等 |

因此：

**Graph 不是按 Request ID 选择，而是按整个 Batch 的运行时形状匹配。**

匹配失败不会临时 Capture，而是返回 `NONE`，回退 Eager。

## 6.4 Graph 执行

| 方法 | 作用 |
| --- | --- |
| `run_fullgraph()` | 同步 Offloader 后调用 `graph.replay()` |
| `run_pw_graph()` | 执行 Torch Compile Piecewise Graph 或 Breakable Graph |
| Eager Forward | 未匹配 Graph 时直接执行模型 |

FULL Graph 的输出保存在固定 Buffer 中，Replay 后根据实际 Token 数量切片返回。

---

# 第 7 章 Padding 与显存管理

## 7.1 CUDA Graph Padding

CUDA Graph 需要固定输入形状，因此 Capture 时会构造 Dummy Batch，运行时也可能需要对齐到更大的 Graph。

例如：

```text
实际 Batch:
[T1 T2 T3 T4 T5]

Graph:
[T1 T2 T3 T4 T5 PAD PAD PAD]
```

主要涉及：

| 字段 | 作用 |
| --- | --- |
| `num_tokens` | Graph 的 Token 容量 |
| `num_reqs` | Graph 的 Request 容量 |
| `input_buffers.is_padding` | 标记 Dummy Rows |
| `slot_mappings` | 为 Graph 输入准备对应的 Slot Mapping |

## 7.2 Padding 统计

源码通过 `make_cudagraph_stats()` 记录：

```python
num_unpadded_tokens = num_tokens
num_padded_tokens = batch_desc.num_tokens
num_paddings = batch_desc.num_tokens - num_tokens
```

注意：

1. FULL Graph 可能需要 Request Padding。
2. PIECEWISE 的 `num_reqs=None` 表示不需要按固定 Request 数量 Padding。
3. Uniform Decode 还存在 Query Length 对齐。
4. Varlen Decode 不要求各 Request 的 Query Length 一致，但仍可能有 Graph Token 对齐。

## 7.3 CUDA Graph 显存 Profiling

入口：

`GPUModelRunner.profile_cudagraph_memory()`

该函数在正式 KV Cache 分配前估算 Graph 显存：

```text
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

主要特点：

- FULL Graph 只采样部分 Graph，再估算总开销。
- PIECEWISE 等按实际情况测量。
- 测量结果用于 KV Cache 容量规划，为 Graph 显存预留空间。

---

# 第 8 章 核心调用链与源码索引

## 8.1 CUDA Graph 整体调用链

```text
GPUModelRunner 初始化
    |
    v
resolve_cudagraph_mode_and_sizes()
    |
    |-- 根据 Attention Backend 能力确定模式
    |
    v
ModelCudaGraphManager
    |
    |-- _init_candidates()
    |      |
    |      +-- 生成 BatchExecutionDescriptor
    |      +-- 建立 _capture_descs / _candidates
    |
    |-- capture()
    |      |
    |      +-- 准备 Dummy Inputs / Attention Metadata
    |      +-- Warmup
    |      +-- Capture FULL / PIECEWISE
    |
    v
运行时 Forward
    |
    v
dispatch()
    |
    |-- FULL       -> Graph Replay
    |-- PIECEWISE  -> Piecewise Graph 执行
    +-- NONE       -> Eager Forward
```

## 8.2 核心函数索引

| 阶段 | 关键函数 | 核心职责 |
| --- | --- | --- |
| 模式决策 | `resolve_cudagraph_mode_and_sizes()` | 决定 Graph 模式及 Capture Sizes |
| 候选生成 | `_init_candidates()` | 生成 Descriptor 和候选索引 |
| Capture | `CudaGraphManager.capture()` | Warmup、Capture |
| 输入准备 | `prepare_inputs_to_capture()` | Dummy Batch、Block Tables、Attention Metadata |
| 运行时选择 | `dispatch()` | 查找候选 Graph |
| 兼容判断 | `_is_compatible()` | 判断 Batch 形状是否匹配 |
| FULL 执行 | `run_fullgraph()` | Graph Replay |
| PIECEWISE 执行 | `run_pw_graph()` | 执行分段 Graph |
| 显存估算 | `profile_cudagraph_memory()` | 估算 Graph 显存 |

## 8.3 相关源码文件

| 文件 | 关注内容 |
| --- | --- |
| `vllm/v1/worker/gpu/model_runner.py` | Model Runner、Profiling、CUDA Graph 管理及执行 |
| `vllm/v1/worker/gpu_worker.py` | Worker 显存测量、模型编译与预热 |
| `vllm/v1/worker/gpu/warmup.py` | `warmup_kernels()` |

## 8.4 最终总结

整个 CUDA Graph 机制可以归纳为四个核心问题：

1. **能不能 Capture？**

   `resolve_cudagraph_mode_and_sizes()`，根据 Backend 能力等因素决定。

2. **Capture 哪些形状？**

   `_init_candidates()`，生成 `BatchExecutionDescriptor`。

3. **如何 Capture？**

   `capture()`，准备输入、Warmup、正式捕获。

4. **运行时用哪个？**

   `dispatch()`，根据 Batch 特征匹配 Graph，失败则 Eager。

最重要的设计思想：

**启动阶段预先 Capture 一组不同 Batch Shape 的 Graph；运行阶段根据实际 Batch 特征进行匹配和 Replay。**

这样既避免了运行时动态 Capture 的开销，也通过有限的 Graph Shape 覆盖不同请求组合。
