- /home/neo/workspace/vllm/vllm/v1/attention/selector.py
- /home/neo/workspace/vllm/vllm/platforms/cuda.py
- /home/neo/workspace/vllm/vllm/v1/attention/backend.py
- /home/neo/workspace/vllm/vllm/v1/attention/backends/triton_attn.py
- self.attn_backend = get_attn_backend: TritonAttentionBackend
- - vllm_config.attention_config： 会设置backend
  - _cached_get_attn_backend
  - - cuda.py：CudaPlatformBase.get_attn_backend_cls
    - cuda.py：_get_attn_backend_class ： vllm.v1.attention.backends.triton_attn.TritonAttentionBackend
- self.attn_backend.supports_alibi_sqrt()： 是否支持alibi位置编码 通常在 Attention Score 计算阶段加入 Bias
- TritonAttentionBackend.get_impl_cls()： class TritonAttentionImpl(AttentionImpl):
- self.impl = TritonAttentionImpl()
- self.backend = 'TRITON_ATTN':'vllm.v1.attention.backends.triton_attn.TritonAttentionBackend'
```
attention_config = AttentionConfig(backend=<AttentionBackendEnum.TRITON_ATTN: 'vllm.v1.attention.backends.triton_attn.TritonAttentionBackend'>,
minimax_m3_msa_decode_backend='triton',
backend_per_kind={},
flash_attn_version=None,
flash_attn_max_num_splits_for_cuda_graph=32,
tq_max_kv_splits_for_cuda_graph=32,
use_trtllm_attention=None,
disable_flashinfer_q_quantization=False,
mla_prefill_backend=None,
use_prefill_query_quantization=False,
indexer_kv_dtype='auto',
hisparse_config=None,
use_non_causal=False,
sparse_mla_force_mqa=False,
flex_attn_block_m=None,
flex_attn_block_n=None,
flex_attn_q_block_size=None,
flex_attn_kv_block_size=None)
```

```
                       上层 Attention 调用与调度
                                  |
                                  | 选择 Backend
                                  v
                    +--------------------------+
                    |      AttentionBackend    |
                    |--------------------------|
                    | 能力声明 / 约束校验       |
                    | supported_dtypes         |
                    | supported_kv_cache_dtypes |
                    | supports_xxx()           |
                    | validate_configuration() |
                    | customize_spec()         |
                    | get_preferred_block_size()|
                    +------------+-------------+
                                 |
                   具体 Backend 继承
                                 |
                                 v
                    +--------------------------+
                    |   TritonAttentionBackend |
                    |--------------------------|
                    | 覆盖支持能力              |
                    | get_name()               |
                    | get_impl_cls()           |
                    | get_builder_cls()        |
                    | customize_spec()         |
                    +------------+-------------+
                                 |
                  +--------------+---------------+
                  |                              |
             获取执行类                      获取元数据构建类
                  |                              |
                  v                              v
       +----------------------+       +--------------------------+
       |    AttentionImpl     |       | Metadata Builder         |
       |----------------------|       |--------------------------|
       | AttentionImplBase    |       | TritonAttentionMetadata  |
       |      继承            |       | Builder                  |
       +----------+-----------+       +--------------------------+
                  |
                  | 具体实现继承
                  v
       +----------------------+
       |   TritonAttentionImpl|
       |----------------------|
       | __init__()           |
       | forward()            |
       | KV Cache 更新        |
       | RoPE / Quant 等融合   |
       +----------------------+

AttentionImpl
    |
    v
TritonAttentionImpl
    |
    +-- Attention 结构
    |     +-- num_heads
    |     +-- num_kv_heads
    |     +-- head_size
    |     +-- num_queries_per_kv
    |
    +-- Attention 算法配置
    |     +-- scale
    |     +-- alibi_slopes
    |     +-- use_alibi_sqrt
    |     +-- sliding_window
    |     +-- logits_soft_cap
    |     +-- attn_type
    |
    +-- KV Cache 配置
    |     +-- kv_cache_dtype
    |     +-- _kv_quant_mode
    |     +-- _is_per_token_head_quant
    |
    +-- Kernel / 平台配置
          +-- fp8_dtype
          +-- use_td
          +-- sinks
          +-- chunk_lookback
```
# **vLLM AttentionBackendEnum 分类与特性**

首先明确：`AttentionBackendEnum` 是 **Attention 后端注册与选择枚举**，不是 Attention 算法本身的枚举。

它解决的是：同一种 Attention 计算需求，可以根据 GPU 厂商、GPU 架构、模型结构、KV Cache 布局和性能要求，选择不同的 Kernel 实现。

可以从五个维度分类：

1. **通用 Dense Attention**：FlashAttention、Triton、FlashInfer。
2. **硬件厂商专用 Attention**：ROCm、XPU、CPU、NVIDIA HPC。
3. **MLA / Sparse MLA**：针对 Multi-head Latent Attention 及其稀疏变体。
4. **特殊模型 Attention**：DeepSeek V4、MiniMax M3 等模型专用实现。
5. **特殊用途 Attention**：ViT、无 Attention、Flex Attention、TurboQuant 等。

注意：一个 Backend 名称不代表它支持所有 Attention 场景。实际选择还取决于 Prefill/Decode、Head Dimension、Block Size、数据类型、KV Cache 格式以及 GPU Compute Capability。

## **一、Backend 分类总表**

下面按照计算算法、硬件平台和模型架构分类。表中的限制是架构层面的主要限制，不等于完整的 `validate_configuration()` 条件。

| 分类                | Backend 枚举                    | 核心特性                                                                              | 主要局限性                                                                |
| ----------------- | ----------------------------- | --------------------------------------------------------------------------------- | -------------------------------------------------------------------- |
| **通用 Dense**      | `FLASH_ATTN`                  | 基于 FlashAttention（FA2/FA3/FA4）；优化 QK 计算、Softmax、PV 计算及显存访问；适合标准 MHA/GQA/MQA       | 受 GPU 架构、Head Size、dtype、KV Block Size、Attention Mask 等限制            |
| 通用 Dense          | `TRITON_ATTN`                 | 使用 Triton 编写 Attention Kernel；灵活，适合不同 Attention 形态                                | 通常需要 JIT 编译；性能取决于 Kernel 调优，不一定优于专用 CUDA Kernel                      |
| 通用 Dense          | `FLASHINFER`                  | 面向高性能 LLM 推理；支持 Paged KV Cache、Prefill/Decode 等场景；有专门的 Decode Kernel              | 依赖 NVIDIA GPU 和对应 Kernel；Head Size、Block Size、Compute Capability 有限制 |
| 通用 Dense          | `FLEX_ATTENTION`              | 基于 PyTorch FlexAttention；适合可编程 Attention Mask 和灵活 Attention 模式                    | 通用性较好，但性能及支持范围取决于编译器和 Kernel 实现                                      |
| 通用 Dense          | `TRITON_FLASH_ATTN`           | 组合 Triton + FlashAttention；不同 Attention 请求路由到不同实现                                 | 需要两个子 Backend 的能力兼容；存在特定 GPU、Mask、KV 布局限制                            |
| 通用 Dense          | `TRITON_FLASHINFER`           | 组合 Triton + FlashInfer；例如多模态双向图像 Attention 使用 Triton，因果文本 Attention 使用 FlashInfer | 依赖组合后端的共同约束；部分 CUDA Graph、Context Parallelism 等场景不支持                 |
| **KV 特殊变体**       | `FLASH_ATTN_DIFFKV`           | FlashAttention 路线的 DiffKV 专用实现                                                    | 不是通用 FlashAttention 的直接替代品，受特定 KV 表示和模型配置约束                          |
| KV 特殊变体           | `TRITON_ATTN_DIFFKV`          | Triton 路线的 DiffKV 专用实现                                                            | 同样受 DiffKV 数据布局及 Kernel 支持范围约束                                       |
| **AMD ROCm**      | `ROCM_ATTN`                   | AMD GPU 专用 Attention 实现                                                           | 依赖 ROCm/HIP 环境；不同 GPU 架构和数据类型支持不同                                    |
| AMD ROCm          | `ROCM_AITER_FA`               | 基于 AMD AITER 的 FlashAttention 实现                                                  | 依赖 AITER 及支持的 AMD GPU；并非所有模型配置都适用                                    |
| AMD ROCm          | `ROCM_AITER_UNIFIED_ATTN`     | AITER Unified Attention，提供统一 Attention Kernel 实现                                  | 受 AITER 算子、GPU 架构及 Attention 类型限制                                    |
| **AMD MLA**       | `ROCM_AITER_MLA`              | AMD AITER 实现 MLA，针对 Latent KV Cache 计算优化                                          | 只适合对应 MLA 数据结构，不是标准 MHA/GQA 后端                                       |
| AMD MLA           | `ROCM_AITER_TRITON_MLA`       | 结合 AITER/Triton 实现 MLA                                                            | 受 ROCm 平台、MLA 形状和 Kernel 支持限制                                        |
| AMD MLA           | `ROCM_AITER_MLA_SPARSE`       | AMD 平台稀疏 MLA 实现                                                                   | 需要模型提供对应稀疏 Attention 语义及元数据                                          |
| **Intel XPU**     | `XPU_MLA_SPARSE`              | Intel XPU 平台稀疏 MLA 实现                                                             | 仅适用于对应 XPU 和 Sparse MLA 场景                                           |
| **NVIDIA MLA**    | `FLASH_ATTN_MLA`              | FlashAttention 路线的 MLA 实现                                                         | 需要符合 MLA 的 Q/KV 结构和 GPU Kernel 支持条件                                  |
| NVIDIA MLA        | `FLASHINFER_MLA`              | FlashInfer MLA 实现；针对 MLA Decode 优化                                                | 受 GPU Compute Capability、Head Size、KV Block Size 等约束                 |
| NVIDIA MLA        | `TRITON_MLA`                  | Triton 实现 MLA；适合灵活的 MLA Kernel 场景                                                 | 性能依赖 Triton Kernel 优化；不一定达到专用 CUDA Kernel 的性能                        |
| NVIDIA MLA        | `CUTLASS_MLA`                 | 使用 CUTLASS 实现 MLA，利用 NVIDIA GPU 矩阵计算能力                                            | 需要匹配 CUTLASS Kernel 支持的硬件及数据格式                                       |
| NVIDIA MLA        | `FLASHMLA`                    | DeepSeek MLA 专用高性能 Attention Kernel                                               | GPU 架构要求较高，部分实现对 KV Block Size 和 MLA 维度有严格限制                         |
| NVIDIA MLA        | `TOKENSPEED_MLA`              | 面向 NVIDIA 新一代 GPU 的 MLA 优化实现                                                      | 支持的硬件和 MLA Head 维度有限                                                 |
| **Sparse MLA**    | `FLASHINFER_MLA_SPARSE`       | FlashInfer 稀疏 MLA 实现，针对稀疏 KV 访问和 Decode 优化                                        | 需要稀疏索引、KV 布局等符合实现要求                                                  |
| Sparse MLA        | `FLASHINFER_MLA_SPARSE_SM120` | 面向 SM120 的专用 Sparse MLA 实现                                                        | 强依赖 SM120 GPU 架构                                                     |
| Sparse MLA        | `FLASHINFER_MLA_SPARSE_SM90`  | 面向 SM90 的 Sparse MLA 实现                                                           | 强依赖 SM90 GPU 架构                                                      |
| Sparse MLA        | `FLASH_ATTN_MLA_SPARSE`       | FlashAttention 路线的 Sparse MLA                                                     | 依赖稀疏 MLA 模型结构、数据格式及硬件支持                                              |
| Sparse MLA        | `FLASHMLA_SPARSE`             | FlashMLA 稀疏 MLA 优化实现                                                              | 主要服务于对应 DeepSeek 风格稀疏 MLA，兼容性受限                                      |
| **DeepSeek V4**   | `FLASHMLA_SPARSE_DSV4`        | DeepSeek V4 模型驱动的 FlashMLA Sparse 实现                                              | 与 V4 模型特定稀疏 Attention 结构绑定                                           |
| DeepSeek V4       | `FLASHINFER_MLA_SPARSE_DSV4`  | DeepSeek V4 NVIDIA FlashInfer Sparse 实现                                           | 依赖 NVIDIA 平台及 V4 特定模型结构                                              |
| DeepSeek V4       | `ROCM_FLASHMLA_SPARSE_DSV4`   | DeepSeek V4 AMD ROCm/AITER Sparse 实现                                              | 依赖 AMD ROCm 和对应 V4 实现                                                |
| **DeepSeek V4.1** | `FLASHMLA_SPARSE_DSV41`       | V4.1 专用 FlashMLA Sparse 实现                                                        | 与 V4.1 模型层和数据结构绑定，不能简单复用 V4 后端                                       |
| DeepSeek V4.1     | `FLASHINFER_MLA_SPARSE_DSV41` | V4.1 NVIDIA FlashInfer Sparse 实现                                                  | 依赖 NVIDIA GPU 和 V4.1 特定实现                                            |
| **MiniMax M3**    | `MINIMAX_M3_SPARSE`           | MiniMax M3 模型专用 Sparse Attention                                                  | 依赖 M3 特定的稀疏 Attention 结构                                             |
| MiniMax M3        | `CUTLASS_MSA`                 | 使用 CUTLASS 实现 MiniMax M3 的 MSA（Multi-head Sparse Attention）                       | 依赖 NVIDIA GPU 和对应 MSA 数据结构                                           |
| MiniMax M3        | `TRITON_MSA`                  | 使用 Triton 实现 MiniMax M3 MSA                                                       | 灵活性较好，但受 Triton Kernel 性能和配置限制                                       |
| **其他 NVIDIA**     | `B12X`                        | B12x Paged Attention 专用实现                                                         | 主要面向特定模型/硬件场景，Head Size 和数据类型受限                                      |
| 其他 NVIDIA         | `HPC_ATTN`                    | 腾讯 HPC-OPS 算子实现                                                                   | 仅支持 Hopper（如 H20/H200），目前限制 Hy3 模型，Block Size 必须为 64                 |
| **CPU**           | `CPU_ATTN`                    | CPU 标准 Attention 实现                                                               | CPU 计算性能及 SIMD 能力限制，吞吐量通常不及 GPU 专用 Kernel                            |
| CPU MLA           | `CPU_MLA`                     | CPU 平台 MLA 实现                                                                     | 只适合 MLA，Head Size 和 Block Size 有特定要求                                 |
| CPU MLA           | `AMX_MLA`                     | 利用 Intel AMX 指令优化 MLA                                                             | 依赖支持 AMX 的 Intel CPU，适用范围较窄                                          |
| **特殊用途**          | `TORCH_SDPA`                  | PyTorch 原生 Scaled Dot Product Attention                                           | 此枚举仅用于 ViT Encoder Attention，不是通用 Decoder Backend                    |
| 特殊用途              | `NO_ATTENTION`                | 空 Attention 实现                                                                    | 不执行实际 Attention 计算，只适用于不需要 Attention 的特殊层                            |
| 特殊用途              | `TURBOQUANT`                  | 面向量化 Attention 的特殊实现                                                              | 依赖量化格式及对应 Kernel 支持，不是所有模型和 KV Cache 配置都适用                           |
| **扩展机制**          | `CUSTOM`                      | 第三方自定义 Backend 占位符                                                                | 默认没有实际实现，必须先注册 Backend 才能使用                                          |

参考：vLLM 官方 [Attention Backend Feature Support](https://docs.vllm.ai/en/stable/design/attention_backends/?utm_source=chatgpt.com) 和 [Backend Registry](https://docs.vllm.ai/en/stable/api/vllm/v1/attention/backends/registry/?utm_source=chatgpt.com)。

[image](https://www.google.com/s2/favicons?domain=https://docs.vllm.ai\&sz=32)

vLLM+2



## **二、理解这些 Backend 的关键区别**

### **1. FlashAttention、FlashInfer、Triton 的区别**

这三个是理解 vLLM Attention Kernel 的重点。

| 对比维度      | FlashAttention           | FlashInfer                         | Triton               |
| --------- | ------------------------ | ---------------------------------- | -------------------- |
| 核心定位      | 高性能 Attention 算法与 Kernel | LLM 推理专用 Kernel 库                  | GPU Kernel 编程框架      |
| 主要优势      | 高效计算 Attention，降低显存访问    | 优化 Prefill、Decode 和 Paged KV Cache | 灵活实现不同 Attention 算法  |
| Kernel 实现 | CUDA 专用 Kernel           | CUDA/CUTLASS 等专用 Kernel            | Triton JIT Kernel    |
| 适用场景      | 标准 Attention             | LLM 推理、Paged Attention             | 特殊 Mask、定制 Attention |
| 主要取舍      | 支持范围受具体 FA 版本限制          | 依赖预编译 Kernel 和硬件支持                 | 灵活但需要关注编译和性能调优       |

特别注意：

- FlashAttention 是一种算法及其高性能实现路线。
- FlashInfer 更偏向 LLM 推理场景的 Kernel 库。
- Triton 是编写 GPU Kernel 的编程体系，不是一种 Attention 算法。

### **2. 为什么 MLA 有这么多 Backend？**

MLA 与标准 MHA/GQA 的 KV Cache 结构不同。

标准 Attention：

```
Q, K, V
   |
   v
QK^T
   |
   v
Softmax
   |
   v
Attention * V
   |
   v
Output
```

MLA：

```
              Q
              |
              v
       QK^T / Attention
              ^
              |
       Latent KV Cache
              |
       Compressed KV
```

MLA 需要处理 Latent KV、RoPE 维度拆分等特殊结构，因此不能直接认为标准 FlashAttention Backend 都能支持 MLA。

进一步区分：

- `FLASHMLA`：MLA 专用实现。
- `FLASHMLA_SPARSE`：在 MLA 基础上支持稀疏 Attention。
- `FLASHINFER_MLA`：FlashInfer 的 MLA 实现。
- `TRITON_MLA`：Triton 的 MLA 实现。
- `CUTLASS_MLA`：CUTLASS 的 MLA 实现。

### **3. Backend 实际选择流程**

```
              Attention Layer
                     |
                     v
             AttentionBackendEnum
                     |
                     v
             Backend Registry
                     |
                     v
          获取 Backend 实际实现类
                     |
                     v
        validate_configuration()
                     |
          +----------+----------+
          |                     |
          v                     v
      配置兼容              配置不兼容
          |                     |
          v                     v
     选择 Backend          尝试下一个 Backend
          |
          v
   Backend.get_impl()
          |
          v
   AttentionImpl
          |
          v
   AttentionMetadata
          |
          v
   Attention Kernel
          |
          v
      GPU 计算
```

官方文档明确：自动选择时会按照优先级遍历 Backend，并验证模型 dtype、Head Size、GPU Compute Capability 等条件；手动指定不兼容的 Backend 则会报错。

[image](https://www.google.com/s2/favicons?domain=https://docs.vllm.ai\&sz=32)

vLLM+1



## **三、结合你的 vLLM 源码学习，建议重点关注**

| 优先级 | 源码/Backend             | 阅读重点                                        |
| --- | ---------------------- | ------------------------------------------- |
| P0  | `AttentionBackendEnum` | Backend 注册、枚举、类路径解析、动态覆盖                    |
| P0  | `FLASH_ATTN`           | 标准 Attention 的 Backend、Impl、Metadata、Kernel |
| P0  | `TRITON_ATTN`          | Triton Kernel 如何实现 Attention                |
| P0  | `FLASHINFER`           | Paged KV Cache 如何传递给 Attention Kernel       |
| P1  | `FLASHMLA`             | MLA 的 KV Cache 结构及计算过程                      |
| P1  | `TRITON_MLA`           | MLA 与标准 Attention 的实现差异                     |
| P1  | `FLASH_ATTN_MLA`       | MLA 专用 Kernel 与标准 FlashAttention 的区别        |
| P2  | `*_SPARSE`             | 稀疏索引、KV 访问和稀疏 Attention 计算                  |
| P2  | `*_DIFFKV`             | 特殊 KV 表示及其读写路径                              |
| P2  | `TRITON_FLASH_ATTN`    | 多 Backend 组合和运行时路由机制                        |

**一个重要的阅读提醒：** 上表中的 DiffKV、TurboQuant 和模型专用 Backend，不能仅凭枚举名称确定其具体数据布局或算法细节，需要继续阅读对应的 `Backend`、`Impl` 和 Kernel 源码。

# **get_attn_backend() 函数解析**

## 构建 AttentionSelectorConfig**

```
attn_selector_config = AttentionSelectorConfig(    head_size=head_size,    dtype=dtype,    kv_cache_dtype=cast(CacheDType | None, kv_cache_dtype),    block_size=block_size,    use_mla=use_mla,    has_sink=has_sink,    use_sparse=use_sparse,    use_mm_prefix=use_mm_prefix,    use_per_head_quant_scales=use_per_head_quant_scales,    attn_type=attn_type,    has_sliding_window=has_sliding_window,    use_non_causal=vllm_config.attention_config.use_non_causal,    use_batch_invariant=envs.VLLM_BATCH_INVARIANT,    use_kv_connector=use_kv_connector,    use_pcp=vllm_config.parallel_config.prefill_context_parallel_size > 1,    use_adaptive_verification=use_adaptive_verification,    use_dcp=vllm_config.parallel_config.decode_context_parallel_size > 1,    use_rswa=(        vllm_config.model_config is not None        and vllm_config.model_config.rswa_window is not None    ),)
```

这是整个函数最关键的配置汇总步骤。

将输入参数和全局配置统一转换成一个 Backend Selector 能够理解的配置对象。

### **配置分类表**

| 配置维度         | 字段                          | 来源                 | 作用                       |
| ------------ | --------------------------- | ------------------ | ------------------------ |
| Attention 形状 | `head_size`                 | 函数参数               | Head Dimension 兼容性       |
| Attention 形状 | `dtype`                     | 函数参数               | 计算精度兼容性                  |
| KV Cache     | `kv_cache_dtype`            | 函数参数               | KV 存储格式兼容性               |
| KV Cache     | `block_size`                | Cache Config       | Paged KV Cache 兼容性       |
| Attention 算法 | `use_mla`                   | 函数参数               | MLA 路径                   |
| Attention 算法 | `use_sparse`                | 函数参数               | Sparse 路径                |
| Attention 算法 | `has_sink`                  | 函数参数               | Sink 支持                  |
| Attention 算法 | `has_sliding_window`        | 函数参数               | Sliding Window 支持        |
| Attention 算法 | `use_mm_prefix`             | 函数参数               | 多模态 Prefix 支持            |
| Attention 算法 | `use_per_head_quant_scales` | 函数参数               | Per-Head 量化支持            |
| Attention 模式 | `attn_type`                 | 函数参数               | Encoder/Decoder 类型       |
| Attention 模式 | `use_non_causal`            | 全局配置               | 非因果 Attention            |
| 执行模式         | `use_batch_invariant`       | 环境变量               | Batch Invariant 模式       |
| KV 传输        | `use_kv_connector`          | KV Transfer Config | KV 传输场景                  |
| 并行策略         | `use_pcp`                   | Parallel Config    | Prefill Context Parallel |
| 并行策略         | `use_dcp`                   | Parallel Config    | Decode Context Parallel  |
| 推理策略         | `use_adaptive_verification` | Speculative Config | 自适应验证                    |
| 模型结构         | `use_rswa`                  | Model Config       | RSWA 支持                  |

特别注意三个并行概念：

- `use_pcp`：Prefill Context Parallel，Prefill 阶段的上下文并行。
- `use_dcp`：Decode Context Parallel，Decode 阶段的上下文并行。
- `use_rswa`：根据模型是否配置 RSWA Window 判断是否启用相应机制。

**这里的&#x20;**`AttentionSelectorConfig`**&#x20;是 Backend 能力筛选条件的集合，不是 Attention Kernel 的运行时 Metadata。**

## **五、Backend 优先级覆盖机制**

这是另一个非常重要的设计。

```
attention_config = vllm_config.attention_configbackend = attention_config.backend
```

首先读取全局 Backend。

例如：

```
attention_config.backend = FLASH_ATTN
```

但后面还有一个覆盖机制：

```
if attention_config.backend_per_kind:
  kind = get_attn_spec_kind(        use_mla=use_mla,        has_sliding_window=has_sliding_window,        attn_type=attn_type,    )
  backend = attention_config.backend_per_kind.get(kind.value, backend)
```

### **全局 Backend 与 Per-Kind Backend**

```
            attention_config
                   |
          +--------+--------+
          |                 |
          v                 v
    backend             backend_per_kind
    全局默认                 |
          |                 v
          |           get_attn_spec_kind()
          |                 |
          |                 v
          |           获取 KV Spec Kind
          |                 |
          |                 v
          |           查询对应 Backend
          |                 |
          +--------+--------+
                   |
                   v
             最终 Backend
```

优先级：

| 配置情况                            | 最终使用的 Backend    |
| ------------------------------- | ---------------- |
| 没有 `backend_per_kind`           | 全局 Backend       |
| 有 `backend_per_kind`，且 Kind 匹配  | Per-Kind Backend |
| 有 `backend_per_kind`，但 Kind 不匹配 | 全局 Backend       |

例如：

```
backend = FLASH_ATTNbackend_per_kind = {    "attention": FLASHINFER,    "sliding_window": TRITON_ATTN,    "mla": FLASHMLA,}
```

这里仅用于说明路由逻辑，实际 Key 需要以 `KVCacheSpecKind` 枚举为准。

设计目的：

**同一个模型中，不同 KV Cache Group 可以使用不同 Attention Backend，而不必强制整个模型使用同一个 Backend。**

注意，`get_attn_spec_kind()` 的分类条件只有 MLA、Sliding Window 和 Attention Type；它并不是依据所有 Selector Config 字段进行分类。
