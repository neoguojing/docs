# 第 X 章：vLLM 模型加载与执行架构

## 1. 概述

vLLM 的模型加载过程并不是简单地读取模型权重并创建 PyTorch Module，而是一个由 Executor、Worker、GPUModelRunner、ModelLoader 和 Model Architecture 协同完成的过程。

整个过程可以分为以下几个阶段：

1. **Executor 初始化**：创建执行器，负责组织 Worker 的初始化。
2. **Worker 初始化**：初始化 GPU 设备、分布式通信环境、显存管理和 ModelRunner。
3. **模型架构解析**：根据 Hugging Face 模型配置中的 `architectures` 找到对应的 vLLM 模型实现。
4. **模型实例化**：创建多模态模型及其内部的 Transformer 网络结构。
5. **权重加载**：将 Checkpoint 中的权重加载到模型对应的 Parameter 和 Buffer。
6. **模型后处理**：执行权重后处理、模型状态初始化、Sampler 初始化及 Offloader 初始化。
7. **模型执行**：通过 GPUModelRunner 执行模型 Forward，生成 Logits，并通过 Sampler 生成 Token。

本章以 Gemma4 多模态模型为例，介绍 vLLM 的模型加载架构和关键实现。

### 1.1 涉及的核心源码

#### Executor 与 Worker

| 源码文件 | 核心职责 |
|---|---|
| `vllm/v1/executor/uniproc_executor.py` | 单进程 Executor 实现 |
| `vllm/v1/worker/gpu/model_runner.py` | GPU 模型加载和执行 |

#### Model Loader

| 源码文件 | 核心职责 |
|---|---|
| `vllm/model_executor/model_loader/__init__.py` | Model Loader 接口及加载器组织 |
| `vllm/model_executor/model_loader/default_loader.py` | 默认模型加载器 |
| `vllm/model_executor/model_loader/weight_utils.py` | 权重加载相关工具 |
| `vllm/model_executor/model_loader/utils.py` | 模型架构解析和初始化相关工具 |

#### Model Architecture

| 源码文件 | 核心职责 |
|---|---|
| `vllm/model_executor/models/gemma4_mm.py` | Gemma4 多模态模型 |
| `vllm/model_executor/models/gemma4.py` | Gemma4 语言模型 |
| `vllm/model_executor/models/utils.py` | 模型构建辅助工具 |

#### Model Layers

| 源码文件 | 核心职责 |
|---|---|
| `vllm/model_executor/layers/vocab_parallel_embedding.py` | 并行词表 Embedding |
| `vllm/model_executor/layers/linear.py` | 并行 Linear 层 |
| `vllm/model_executor/layers/layernorm.py` | LayerNorm / RMSNorm |
| `vllm/model_executor/layers/attention/attention.py` | Attention 层及后端选择 |

#### Sampling

| 源码文件 | 核心职责 |
|---|---|
| `vllm/v1/worker/gpu/sample/sampler.py` | Token 采样 |

---

## 2. 模型加载的整体执行链路

### 2.1 Executor 初始化

模型加载从 Executor 开始。

```text
Executor.__init__
    |
    v
UniProcExecutor._init_executor
    |
    +-- WorkerWrapperBase.init_worker
    |       |
    |       v
    |    Worker 初始化
    |
    +-- WorkerWrapperBase.init_device
    |       |
    |       v
    |    Worker.init_device
    |
    +-- WorkerWrapperBase.load_model
            |
            v
         Worker.load_model
            |
            v
         GPUModelRunner.load_model
```

这里的核心对象包括：

- `Executor`：执行器入口。
- `UniProcExecutor`：单进程执行器。
- `WorkerWrapperBase`：Worker 包装层。
- `Worker`：执行模型加载和 GPU 相关初始化。
- `GPUModelRunner`：负责模型加载及模型执行。

### 2.2 Worker 初始化

Worker 是模型执行过程中重要的 GPU 工作单元。

核心状态：

```python
# Device and model state
self.device: torch.device | None = None
self.model_runner: nn.Module | None = None
```

其中：

| 成员 | 作用 |
|---|---|
| `self.device` | 当前 Worker 使用的 GPU Device |
| `self.model_runner` | 模型运行器，负责模型加载和执行 |

Worker 初始化过程：

```text
WorkerWrapperBase.init_worker
    |
    v
Worker 初始化
    |
    v
WorkerWrapperBase.init_device
    |
    v
Worker.init_device()
    |
    +-- 设置 local_rank
    |
    +-- local_rank += dp_local_rank * tp_pp_world_size
    |
    +-- visible_device_index
    |
    +-- self.device = torch.device(
    |       f"cuda:{visible_device_index}"
    |   )
    |
    +-- init_worker_distributed_environment
    |       |
    |       v
    |    初始化分布式通信环境
    |
    +-- 清理显存
    |
    +-- init_workspace_manager
    |
    +-- 创建 GPUModelRunner
            |
            v
       GPUModelRunnerV2(
           self.vllm_config,
           self.device
       )
```

`local_rank` 用于确定当前 Worker 对应的本地设备位置。

其中：

```python
self.local_rank += dp_local_rank * tp_pp_world_size
```

根据 DP Local Rank 和 TP/PP World Size 调整本地 Rank。

设备初始化完成后，Worker 创建 `GPUModelRunnerV2`，将模型执行相关的工作交给 ModelRunner。

### 2.3 GPUModelRunner 加载模型

模型加载入口：

```text
WorkerWrapperBase.load_model
    |
    v
Worker.load_model
    |
    v
GPUModelRunnerV2.load_model
    |
    v
get_model_loader
    |
    v
DefaultModelLoader
    |
    v
model_loader.load_model
```

这里需要区分：

- `GPUModelRunner`：负责调用模型加载流程。
- `DefaultModelLoader`：负责按照默认加载方式创建模型和加载权重。
- `BaseModelLoader`：提供模型加载的基础流程。

### 2.4 模型加载完整流程

```text
GPUModelRunner.load_model()
    |
    v
get_model_loader()
    |
    v
DefaultModelLoader
    |
    v
model_loader.load_model()
    |
    v
BaseModelLoader.load_model()
    |
    +-- BaseModelLoader.create_model()
    |       |
    |       v
    |    initialize_model()
    |       |
    |       v
    |    get_model_architecture()
    |       |
    |       v
    |    模型架构解析
    |       |
    |       v
    |    模型实例化
    |
    +-- BaseModelLoader.load_weights()
    |       |
    |       v
    |    模型权重加载
    |
    +-- BaseModelLoader.process_weights_after_loading()
    |       |
    |       v
    |    权重后处理
    |
    v
return model.eval()
```

模型加载可以归纳为两个核心阶段：

1. `create_model()`：构建模型网络结构。
2. `load_weights()`：将 Checkpoint 权重加载到模型参数中。

模型结构和模型权重是两个不同的概念。模型实例化首先创建 Parameter 和 Buffer，之后再将实际权重写入这些对象。

---

## 3. 模型架构解析与注册机制

### 3.1 模型预注册

vLLM 内置模型定义位于：

```text
vllm.model_executor.models/
```

例如：

```text
vllm/model_executor/models/
    |
    +-- gemma4_mm.py
            |
            +-- Gemma4ForConditionalGeneration
```

模型注册表负责维护模型架构名称与对应 Python 模块之间的映射关系。

模型预注册阶段：

```text
build_async_engine_client_from_engine_args
    |
    v
engine_args.create_engine_config
    |
    v
self.create_model_config()
    |
    v
ModelConfig()
    |
    v
get_model_arch_config
    |
    v
supports_multimodal_inputs
    |
    v
_create_processing_info
    |
    v
_get_model_cls
    |
    v
_LazyRegisteredModel
```

例如：

```python
_LazyRegisteredModel(
    module_name="vllm.model_executor.models.gemma4_mm",
    class_name="Gemma4ForConditionalGeneration",
)
```

此时：

- `module_name` 指向模型实现所在的 Python 模块。
- `class_name` 指向模型实现类。
- `_ModelRegistry.models` 保存模型架构与 Lazy Registered Model 之间的映射关系。

需要注意：这里注册的是模型类的查找信息，并不意味着已经完成模型实例化。

### 3.2 模型解析

模型架构解析主要依据 Hugging Face 配置中的：

```python
model_config.model
model_config.hf_config.architectures
```

例如：

```python
model_config.hf_config.architectures = [
    "Gemma4ForConditionalGeneration"
]
```

模型解析过程：

```text
ModelConfig
    |
    +-- HF Config
    |
    +-- architectures
    |
    v
_get_model_cls()
    |
    v
ModelRegistry.resolve_model_cls()
    |
    v
_LazyRegisteredModel.resolve()
    |
    v
importlib.import_module()
    |
    v
获取真实 Python Model Class
```

最终获得：

```python
Gemma4ForConditionalGeneration
```

### 3.3 模型实例化

模型解析完成后，GPUModelRunner 通过模型类创建模型实例。

```text
GPUModelRunner.load_model()
    |
    v
get_model()
    |
    v
Model Class(...)
    |
    v
构建模型网络结构
    |
    v
加载模型权重
```

模型注册、模型解析、模型实例化是三个不同阶段：

| 阶段 | 核心工作 |
|---|---|
| 模型注册 | 建立架构名称与模块的映射 |
| 模型解析 | 根据 HF architectures 找到真实 Python Class |
| 模型实例化 | 调用模型类构造函数，创建实际网络结构 |

---

## 4. Gemma4 多模态模型结构

### 4.1 Gemma4ForConditionalGeneration

Gemma4 多模态模型的入口类：

```python
Gemma4ForConditionalGeneration
```

对应源码：

```text
vllm/model_executor/models/gemma4_mm.py
```

该类负责组织多模态模型结构，包括 Vision、Audio 和 Language Model。

整体结构：

```text
Gemma4ForConditionalGeneration
│
├── vision_tower
│   └── Gemma4VisionModel
│       ├── patch_embedder
│       │   └── Gemma4VisionPatchEmbedder
│       │       └── input_proj
│       └── pooler
│           └── Gemma4VisionPooler
│
├── embed_vision
│   └── Gemma4MultimodalEmbedder
│       └── embedding_pre_projection_norm
│
├── audio_tower
│   └── Audio Encoder
│
├── embed_audio
│   └── Audio → Text Embedding
│
└── language_model
    └── Gemma4ForCausalLM
        ├── model
        │   ├── embed_tokens
        │   ├── Transformer Layers
        │   │   ├── Attention
        │   │   ├── MLP / MoE
        │   │   └── PLE
        │   └── norm
        │
        └── lm_head
```

其中：

- `vision_tower`：视觉编码器。
- `embed_vision`：视觉特征到语言模型特征空间的映射组件。
- `audio_tower`：音频编码器。
- `embed_audio`：音频特征映射组件。
- `language_model`：语言模型主体。

以上结构中，具体模块是否实际参与一次请求的执行，还取决于输入模态及对应执行路径。

### 4.2 init_vllm_registered_model

`Gemma4ForConditionalGeneration.__init__` 中通过：

```python
init_vllm_registered_model()
```

创建注册的语言模型。

```text
Gemma4ForConditionalGeneration.__init__
    |
    v
init_vllm_registered_model
    |
    +-- 模型注册表查找
    |
    +-- 获取 Gemma4ForCausalLM
    |
    +-- 实例化模型
            |
            v
       Gemma4ForCausalLM.__init__
            |
            +-- Gemma4Model
            +-- Embedding
            +-- Transformer Layers
            +-- Attention
            +-- MoE
            +-- LM Head
```

这里体现了多模态模型和语言模型之间的组合关系：

- `Gemma4ForConditionalGeneration` 是多模态模型入口。
- `Gemma4ForCausalLM` 是语言模型主体。

### 4.3 Gemma4ForCausalLM

对应源码：

```text
vllm/model_executor/models/gemma4.py
```

主要结构：

```text
Gemma4ForCausalLM
│
├── model: Gemma4Model
│   ├── embed_tokens
│   ├── layers
│   │   ├── Gemma4DecoderLayer
│   │   │   ├── self_attn
│   │   │   ├── mlp / moe
│   │   │   └── norms
│   │   └── ...
│   └── norm
│
├── lm_head: ParallelLMHead
│
├── logits_processor: LogitsProcessor
│
└── MoE metadata
    ├── moe_layers
    ├── num_moe_layers
    ├── num_logical_experts
    ├── num_physical_experts
    └── num_routed_experts
```

核心组件：

| 组件 | 作用 |
|---|---|
| `Gemma4Model` | Transformer 主体 |
| `embed_tokens` | Token Embedding |
| `layers` | Decoder Layers |
| `norm` | 最终归一化 |
| `ParallelLMHead` | 将最终 Hidden States 映射为词表维度 Logits |
| `LogitsProcessor` | 处理模型最终产生的 Logits |
| MoE metadata | 记录 MoE 层及 Expert 相关信息 |

**重点：ParallelLMHead 与 Tensor Parallel 的关系。**

不能只把 `ParallelLMHead` 理解为普通 Linear 矩阵乘法。需要关注它如何组织词表维度的并行切分，以及如何与 Tensor Parallel 协作。

本章暂不展开其内部计算细节。

---

## 5. Gemma4Model 网络结构

### 5.1 Gemma4Model 整体组成

`Gemma4Model` 是 Gemma4 的 Transformer 主体。

主要组件：

```text
Gemma4Model
│
├── embed_tokens
│
├── PLE
│   ├── embed_tokens_per_layer
│   │   └── VocabParallelEmbedding
│   │
│   ├── per_layer_model_projection
│   │   └── ColumnParallelLinear
│   │
│   ├── per_layer_projection_norm
│   │   └── RMSNorm
│   │
│   └── Scale Buffers
│
├── layers
│   ├── Gemma4DecoderLayer[0]
│   ├── Gemma4DecoderLayer[1]
│   ├── ...
│   └── Gemma4DecoderLayer[N-1]
│
├── norm
│   └── RMSNorm
│
├── self_decoder
│   └── Gemma4SelfDecoderLayers
│
├── cross_decoder
│   └── Gemma4CrossDecoderLayers
│
├── Fast Prefill Buffers
│
└── make_empty_intermediate_tensors
```

主要功能：

| 组件 | 作用 |
|---|---|
| `embed_tokens` | 普通 Token Embedding |
| PLE | Per-Layer Embeddings |
| `layers` | Decoder Layer 列表 |
| `norm` | 最终 RMSNorm |
| `self_decoder` | Self Decoder 执行组织 |
| `cross_decoder` | Cross Decoder 执行组织 |
| Fast Prefill Buffers | Prefill 过程中使用的缓冲区 |
| `make_empty_intermediate_tensors` | 为 Pipeline Parallel 数据传递创建中间 Tensor |

Fast Prefill Buffers 需要特别关注 CUDA Graph 对执行过程中内存地址稳定性的要求。

`make_empty_intermediate_tensors` 则与 Pipeline Parallel 的中间数据传递有关。

### 5.2 make_layers：构建 Decoder Layers

Gemma4 使用 `make_layers` 组织 Decoder Layer。

调用结构：

```text
make_layers(num_hidden_layers, layer_fn, prefix)
                  |
                  v
       获取当前 PP Rank 信息
                  |
                  v
       get_pp_indices(...)
                  |
                  v
       start_layer, end_layer
                  |
                  v
       构建 ModuleList
                  |
       +----------+----------+
       |          |          |
       v          v          v
  前置占位层   当前 Rank 层   后置占位层
  PPMissing   layer_fn()    PPMissing
       |          |          |
       |          v          |
       |      get_offloader  |
       |      .wrap_modules  |
       |          |          |
       |          v          |
       |       模块卸载管理    |
       |          |          |
       +----------+----------+
                  |
                  v
          torch.nn.ModuleList
                  |
                  v
       返回 start_layer、end_layer、
              modules
```

核心参数：

| 参数 | 作用 |
|---|---|
| `num_hidden_layers` | 模型总层数 |
| `layer_fn` | 创建单层 Decoder Layer 的函数 |
| `prefix` | 模块名称前缀 |

核心函数：

- `get_pp_indices()`：根据当前 Pipeline Parallel Rank 获取负责的层范围。
- `layer_fn()`：创建当前 Rank 负责的实际模型层。
- `get_offloader().wrap_modules()`：对模块进行 Offloader 包装。

返回结果：

- `start_layer`
- `end_layer`
- `modules`

需要区分：前置和后置的 `PPMissing` 是用于表示非当前 Pipeline Parallel Rank 所负责的层，不是实际参与当前 Rank 计算的 Decoder Layer。

---

## 6. Gemma4DecoderLayer 结构

`Gemma4DecoderLayer` 将 Attention、MLP、MoE、PLE 和各类 LayerNorm 组合在一起。

主要组件：

- `self_attn`
- `mlp`
- `input_layernorm`
- `post_attention_layernorm`
- `pre_feedforward_layernorm`
- `post_feedforward_layernorm`
- PLE 相关组件

### 6.1 Attention 与 MLP 主干

```text
Input Hidden States
        |
        v
input_layernorm
        |
        v
Gemma4Attention
        |
        v
post_attention_layernorm
        |
        v
Attention Residual / Fusion
        |
        v
pre_feedforward_layernorm
        |
        v
Gemma4MLP
        |
        v
post_feedforward_layernorm
        |
        v
Residual Connection
        |
        v
Output Hidden States
```

### 6.2 PLE 与 Decoder Layer 融合

当 PLE 启用时，Decoder Layer 除了接收主干 Hidden States，还会接收当前层对应的 `per_layer_input`。

```text
Gemma4DecoderLayer
        |
        +------------------------------------------+
        |                                          |
        v                                          v
hidden_states                              per_layer_input
[B, H]                                     [B, D]
        |                                          |
        v                                          v
input_layernorm                         per_layer_input_gate
        |                                      H -> D
        |                                          |
        |                                          v
        |                                      Gate / GELU
        |                                          |
        |                                          v
        |                                per_layer_projection
        |                                      D -> H
        |                                          |
        |                                          v
        |                                post_per_layer_input_norm
        |                                          |
        |                                          v
        |                                     PLE 输出 [B,H]
        |                                          |
        v                                          |
Gemma4Attention                                    |
        |                                          |
        v                                          |
post_attention_layernorm                           |
        |                                          |
        +--------------------+---------------------+
                             |
                             v
                         残差 / 融合
                             |
                             v
                  pre_feedforward_layernorm
                             |
                             v
                         Gemma4MLP
                             |
                             v
                  post_feedforward_layernorm
                             |
                             v
                       残差连接
                             |
                             v
                    Output Hidden States
```

这里的 PLE 融合与 Attention、MLP 主干属于 Decoder Layer 内部的不同计算组成。

具体执行顺序和融合位置应以对应版本的 `Gemma4DecoderLayer.forward()` 为准。

---

## 7. Gemma4Attention 结构与参数

对应源码：

```text
vllm/model_executor/layers/attention/attention.py
```

Gemma4 的 Attention 实现位于模型文件中，并通过 vLLM 的 Attention 层和 Attention Backend 机制完成底层计算。

### 7.1 Gemma4Attention 网络结构

Gemma4Attention 包含普通 Attention 层和 KV Sharing 层两种结构。

```text
                       Input Hidden States
                    [B, S, hidden_size]
                              |
              hidden_size = config.hidden_size
                              |
                 +------------+------------+
                 |                         |
                 v                         v
          普通 Attention 层           KV Sharing 层
                 |                         |
          QKVParallelLinear          ColumnParallelLinear
                 |                         |
           +-----+-----+                   Q
           |     |     |                   |
           Q     K     V                  Q Norm
           |     |     |                   |
           |     |     |                   |
           |   K Norm  V Norm              |
           |     |     |                   |
           +-----+-----+                   |
                 |                         |
                 +------------+------------+
                              |
                              v
                          Q Norm / K Norm
                         V Norm (普通层)
                              |
                              v
                             RoPE
                     +--------+--------+
                     |                 |
                     Q                 K
                     |                 |
              rope_parameters    rope_parameters
              max_position       max_position
                     |                 |
                     +--------+--------+
                              |
                              v
                          Attention
                    +-------------------+
                    |                   |
                    |     Q × K^T       |
                    |         |         |
                    |    Scaling=1.0    |
                    |         |         |
                    |      Softmax      |
                    |         |         |
                    |       × V         |
                    |                   |
                    +-------------------+
                              |
                              v
                       Attention Output
                 [B, S, num_heads × head_dim]
                              |
                              v
                         O Projection
                       RowParallelLinear
                              |
                              v
                       hidden_size 输出
                              |
                              v
                       Output Hidden States
                       [B, S, hidden_size]
```

核心组件：

| 组件 | 作用 |
|---|---|
| `QKVParallelLinear` | 组织 Q/K/V 投影，并支持 Tensor Parallel 下的 Head 切分 |
| `ColumnParallelLinear` | 按输出维度进行并行切分 |
| `RowParallelLinear` | 按输入维度进行并行切分，必要时进行跨 GPU 结果归约 |
| Q Norm | Query 归一化 |
| K Norm | Key 归一化 |
| V Norm | 普通 Attention 层中的 Value 归一化 |
| RoPE | 旋转位置编码 |
| `Attention` | vLLM Attention 层 |
| `get_attn_backend` | 选择 Attention Backend |

普通 Attention 层负责生成 Q/K/V。

KV Sharing 层则具有不同的 KV 获取方式，其 Query 仍然由当前层计算。

### 7.2 Attention 关键参数

Attention Backend 的选择通过：

```python
get_attn_backend()
```

完成。

需要关注的输入参数：

| 参数 | 含义 |
|---|---|
| `head_size` | 每个 Attention Head 的维度 |
| `dtype` | 计算数据类型 |
| `kv_cache_dtype` | KV Cache 数据类型 |
| `use_mla` | 是否使用 MLA |
| `has_sink` | 是否包含 Attention Sink |
| `use_mm_prefix` | 是否使用多模态 Prefix |
| `use_per_head_quant_scales` | 是否使用 Per-Head 量化 Scale |
| `attn_type` | Attention 类型 |
| `has_sliding_window` | 是否使用 Sliding Window |

整体选择关系：

```text
get_attn_backend()
    |
    +-- head_size
    +-- dtype
    +-- kv_cache_dtype
    +-- use_mla
    +-- has_sink
    +-- use_mm_prefix
    +-- use_per_head_quant_scales
    +-- attn_type
    +-- has_sliding_window
             |
             v
       AttentionBackend
```

这些参数共同参与 Attention Backend 的选择。

---

## 8. PLE：Per-Layer Embeddings

### 8.1 PLE 基本概念

PLE 全称：

**Per-Layer Embeddings**

PLE 为每个 Decoder Layer 提供额外的层专属输入，与 Transformer 主干 Hidden States 融合，补充当前层的特征信息。

它的特点是：

- 增加模型参数。
- 为不同 Decoder Layer 提供独立的层级输入。
- 将额外的 PLE 特征与主干 Hidden States 融合。

### 8.2 PLE 输入生成

```text
Token IDs
   |
   v
embed_tokens_per_layer
   |
   v
PLE Embeddings
[Batch, Seq, Layers, 256]

Hidden States
[Batch, Seq, 5376]
   |
   v
per_layer_model_projection
5376 -> Layers × 256
   |
   v
per_layer_projection_norm
   |
   v
与 PLE Embeddings 融合
   |
   v
PLE Inputs
[Batch, Seq, Layers, 256]
```

相关组件：

| 组件 | 作用 |
|---|---|
| `embed_tokens_per_layer` | 为 Token 生成 Per-Layer Embedding |
| `per_layer_model_projection` | 将主干 Hidden States 投影到各层 PLE 特征维度 |
| `per_layer_projection_norm` | PLE 投影结果归一化 |

### 8.3 Decoder Layer 内的 PLE 融合

每一层取出属于自己的 PLE Input，与主干 Hidden States 融合。

```text
                       PLE Inputs
                 [Batch, Seq, Layers, 256]
                            |
                            | 取当前 layer_idx
                            v
                    PLE Input [256]
                            |
                            |
Hidden States                |
[5376]                       |
    |                        |
    v                        |
per_layer_input_gate         |
Linear: 5376 -> 256          |
    |                        |
    v                        |
   GELU                      |
    |                        |
    +-----------+------------+
                |
                v
        Element-wise Mul (×)
                |
                v
       per_layer_projection
          Linear: 256 -> 5376
                |
                v
       post_per_layer_input_norm
             RMSNorm
                |
                v
          Residual Add <------- Hidden States
                |
                v
       Updated Hidden States [5376]
```

### 8.4 PLE 关键维度

| 变量 / 模块 | 输入维度 | 输出维度 | 作用 |
|---|---|---|---|
| `per_layer_inputs` | — | `[N, 256]` | 当前层 PLE 输入 |
| `hidden_states` | `[N, 5376]` | `[N, 5376]` | Transformer 主干输入 |
| `per_layer_input_gate` | 5376 | 256 | 生成 PLE Gate |
| `GELU` | 256 | 256 | Gate 激活 |
| Element-wise Mul | 256 × 256 | 256 | Gate 与 PLE 相乘 |
| `per_layer_projection` | 256 | 5376 | 投影回主干维度 |
| `post_per_layer_input_norm` | 5376 | 5376 | RMSNorm |
| Residual Add | 5376 + 5376 | 5376 | 融合回主干 |

其中：

```text
N = Batch × Seq
```

表格中的维度省略了 Batch 和 Seq 维度。

### 8.5 PLE 核心公式

\[
H' = H + \operatorname{RMSNorm}
\left(
W_o(\operatorname{GELU}(W_g H)\odot P)
\right)
\]

其中：

| 符号 | 含义 | 维度 |
|---|---|---|
| \(H\) | 主干 Hidden States | 5376 |
| \(P\) | 当前层 PLE Input | 256 |
| \(W_g\) | Gate 投影 | 5376 → 256 |
| \(W_o\) | PLE 输出投影 | 256 → 5376 |
| \(H'\) | 融合后的 Hidden States | 5376 |

### 8.6 当前配置下的 PLE 状态

当前 Gemma4 配置：

```text
hidden_size_per_layer_input = 0
```

因此：

- PLE 的层级输入维度为 0。
- PLE 融合支路实际关闭。
- 上述 PLE 结构描述的是 PLE 启用时的计算过程，并非当前模型实际执行的计算路径。

---

## 9. Self Decoder、Cross Decoder 与 YOCO

### 9.1 基本概念

Self Decoder 和 Cross Decoder 是 Gemma4 中与 KV Cache 组织有关的结构。

两者的主要区别在于 KV Cache 的生成和复用方式。

| 类型 | Q | K/V | KV Cache |
|---|---|---|---|
| Self Decoder | 自己计算 | 自己计算 | 自己生成 |
| Cross Decoder | 自己计算 | 复用前面层 | 共享 KV |

Self Decoder：

```text
Self Decoder

Layer 0 → Layer 1 → ... → Layer N

  生成 KV      生成 KV
```

Cross Decoder：

```text
Cross Decoder

Layer N+1 → Layer N+2 → ...

   自己计算 Q，复用前面层的 KV
```

Cross Decoder 不是传统 Encoder-Decoder 架构中的 Cross Attention，而是 YOCO 结构中的跨层 KV 复用。

### 9.2 Self Decoder 与 Cross Decoder 的划分

根据模型配置：

```python
first_kv_shared_layer_idx = (
    num_hidden_layers - num_kv_shared_layers
)

self_decoder = layers[:first_kv_shared_layer_idx]

cross_decoder = layers[first_kv_shared_layer_idx:]
```

例如：

```text
num_hidden_layers = 60
num_kv_shared_layers = 20
```

那么：

```text
Self Decoder：

Layer 0 ~ Layer 39

Cross Decoder：

Layer 40 ~ Layer 59
```

### 9.3 当前 Gemma4 配置

当前配置：

| 配置 | 当前值 | 结果 |
|---|---:|---|
| `num_hidden_layers` | 60 | 60 层 |
| `num_kv_shared_layers` | 0 | 全部属于 Self Decoder |
| `hidden_size_per_layer_input` | 0 | PLE 关闭 |

因此，当前模型实际情况：

- **PLE：** 不启用。
- **Self Decoder：** 60 层。
- **Cross Decoder：** 0 层。
- **KV 跨层共享：** 不启用。

---

## 10. 权重加载机制

模型实例化完成后，vLLM 开始将 Checkpoint 权重加载到模型中。

涉及的主要源码：

```text
vllm/model_executor/model_loader/
    |
    +-- __init__.py
    |
    +-- default_loader.py
    |
    +-- weight_utils.py
    |
    +-- utils.py
```

### 10.1 模型参数与 Checkpoint 权重

权重加载涉及三类核心对象。

#### Checkpoint 权重

```python
weights: Iterable[tuple[str, torch.Tensor]]
```

例如：

```text
(
    "embed_tokens.weight",
    tensor(...)
)
```

这是 Checkpoint 中的权重名称和对应 Tensor。

#### 模型参数

```python
self.named_parameters()
```

返回类似：

```text
(
    "embed_tokens.weight",
    Parameter(...)
)
```

这些是模型通过 PyTorch Module 注册的 Parameter。

#### 模型 Buffer

```python
self.named_buffers()
```

返回模型注册的非训练状态 Tensor：

```text
(
    "buffer_name",
    Tensor(...)
)
```

Buffer 也可能参与权重加载过程，具体取决于模型实现。

三者的区别：

| 对象 | 来源 | 作用 |
|---|---|---|
| `weights` | Checkpoint | 提供待加载权重 |
| `named_parameters()` | 模型 Module | 提供模型参数 |
| `named_buffers()` | 模型 Module | 提供注册的非训练状态 Tensor |

### 10.2 BaseModelLoader 加载流程

```text
BaseModelLoader.load_model()
    |
    +-- BaseModelLoader.create_model()
    |       |
    |       v
    |    initialize_model()
    |       |
    |       v
    |    构建模型结构
    |
    +-- BaseModelLoader.load_weights()
    |       |
    |       v
    |    模型权重加载
    |
    +-- BaseModelLoader.process_weights_after_loading()
    |       |
    |       v
    |    权重后处理
    |
    v
return model.eval()
```

其中：

- `create_model()`：构建模型结构。
- `load_weights()`：加载模型权重。
- `process_weights_after_loading()`：执行权重加载后的处理。
- `model.eval()`：将模型切换为 Evaluation 模式。

### 10.3 AutoWeightsLoader

Gemma4 多模态模型通过：

```python
Gemma4ForConditionalGeneration.load_weights()
```

调用：

```python
AutoWeightsLoader.load_weights()
```

核心调用关系：

```text
Gemma4ForConditionalGeneration
        |
        v
    load_weights()
        |
        v
AutoWeightsLoader.load_weights()
        |
        v
AutoWeightsLoader._load_module()
        |
        v
递归解析子模块
        |
        +-- vision_tower
        |
        +-- embed_vision
        |
        +-- language_model
                |
                v
        对应子模块 load_weights()
                |
                v
           参数加载
```

`AutoWeightsLoader._load_module()` 会根据模块结构递归处理子模块。

子模块可以拥有自己的 `load_weights()` 实现，也可以继续使用递归加载方式。

### 10.4 Gemma4 多模态模型的模块树

模型实例化后，可以通过 Module 层级理解权重加载的目标。

```text
Gemma4ForConditionalGeneration
        |
        +-- vision_tower
        |      |
        |      +-- patch_embedder
        |      |      |
        |      |      +-- input_proj
        |      |
        |      +-- pooler
        |
        +-- embed_vision
        |      |
        |      +-- embedding_pre_projection_norm
        |
        +-- language_model
               |
               +-- Gemma4ForCausalLM
                      |
                      +-- model
                      |    |
                      |    +-- embed_tokens
                      |    |
                      |    +-- layers
                      |    |    |
                      |    |    +-- 0
                      |    |    |    |
                      |    |    |    +-- self_attn
                      |    |    |    |
                      |    |    |    +-- mlp
                      |    |    |
                      |    |    +-- 1 ...
                      |    |
                      |    +-- norm
                      |
                      +-- lm_head
```

例如：

```python
child_modules = {
    "vision_tower": Gemma4VisionModel(...),
    "embed_vision": Gemma4MultimodalEmbedder(...),
    "language_model": Gemma4ForCausalLM(...),
}
```

其中：

- `vision_tower`：包含视觉编码器相关模块。
- `embed_vision`：包含视觉特征映射模块。
- `language_model`：包含完整的语言模型。

### 10.5 AutoWeightsLoader 的递归加载结构

```text
Gemma4ForConditionalGeneration
        |
        | load_weights()
        v
     _load_module()
        |
        +-- vision_tower
        |      |
        |      +-- 自定义 load_weights 或递归
        |
        +-- embed_vision
        |      |
        |      +-- 自定义 load_weights 或递归
        |
        +-- language_model
               |
               +-- 自定义 load_weights 或递归
                      |
                      v
                  _load_param()
                      |
                      v
                 weight_loader
                      |
                      v
                 Tensor 写入
```

这里需要关注两个层次：

1. `_load_module()`：负责模块层级的递归处理。
2. `_load_param()`：负责具体参数的匹配和加载。

最终通过对应的 `weight_loader` 将 Checkpoint Tensor 写入模型参数。

### 10.6 参数级权重映射

例如语言模型中的参数：

```text
Root
 |
 +-- language_model
        |
        +-- model
        |    |
        |    +-- embed_tokens
        |    |      |
        |    |      +-- weight
        |    |             |
        |    |             v
        |    |         _load_param()
        |    |
        |    +-- layers
        |         |
        |         +-- 0
        |         |    |
        |         |    +-- self_attn
        |         |    |      |
        |         |    |      +-- qkv_proj
        |         |    |      +-- o_proj
        |         |    |
        |         |    +-- mlp
        |         |           |
        |         |           +-- gate_up_proj
        |         |
        |         +-- 1 ...
        |
        +-- lm_head
               |
               +-- weight
                      |
                      v
                  _load_param()
```

例如，Checkpoint 中的：

```text
embed_tokens.weight
```

需要找到模型中对应的 Embedding Parameter，并完成加载。

对于 Attention、MLP 等模块，也需要按照模型定义的参数名称和权重加载规则完成映射。

### 10.7 default_weight_loader

默认权重加载函数：

```python
default_weight_loader(
    param: torch.Tensor,
    loaded_weight: torch.Tensor,
) -> None
```

它负责将加载的权重复制到模型参数。

基本逻辑是：

```text
param
模型中已创建的 Parameter
       |
       |
loaded_weight
Checkpoint 中的 Tensor
       |
       v
weight_loader
       |
       v
param.data.copy_(loaded_weight)
```

对于标量 Tensor，还需要处理形状匹配问题。

当：

```python
param.numel() == 1
and loaded_weight.numel() == 1
```

会通过：

```python
loaded_weight.view(param.shape)
```

调整待加载 Tensor 的形状，再进行复制。

需要注意：

- `param` 是模型中已经创建的参数。
- `loaded_weight` 是从 Checkpoint 读取的权重。
- `copy_()` 执行 Tensor 数据复制。
- 具体参数是否直接使用默认 Loader，取决于模型中对应参数的 `weight_loader` 定义。

---

## 11. 模型加载后的初始化

模型权重加载完成后，GPUModelRunner 还需要完成其他运行时组件的初始化。

整体流程：

```text
BaseModelLoader.load_model()
        |
        v
BaseModelLoader.process_weights_after_loading()
        |
        v
return model.eval()
        |
        v
GPUModelRunner
        |
        +-- self.model_state = init_model_state()
        |       |
        |       v
        |    ModelState
        |
        +-- 设置 Sampler
        |       |
        |       v
        |    Token Sampling
        |
        +-- get_offloader().post_init()
        |
        +-- current_platform.update_block_size_for_backend(
                self.vllm_config
            )
```

### 11.1 ModelState

```python
self.model_state = init_model_state()
```

用于初始化模型状态对象。

具体状态字段及其管理逻辑需要结合 `ModelState` 的实现继续分析。

### 11.2 Sampler

Sampler 对模型输出的 Logits 进行采样，将其转换为 Token。

需要明确：

**Sampler 不属于 Transformer 网络本身，而属于模型生成控制层。**

基本关系：

```text
Transformer
    |
    v
Logits
    |
    v
Sampler
    |
    v
Token
```

对应源码：

```text
vllm/v1/worker/gpu/sample/sampler.py
```

### 11.3 Offloader

```python
get_offloader().post_init()
```

用于完成 Offloader 的后初始化工作。

前面 `make_layers()` 中的：

```python
get_offloader().wrap_modules()
```

则参与模型模块的包装。

这里需要区分模块包装与模型加载完成后的 Offloader 初始化。

### 11.4 Attention Backend Block Size 更新

```python
current_platform.update_block_size_for_backend(
    self.vllm_config
)
```

用于根据当前 Platform 和 Attention Backend 更新 Block Size 配置。

这里的 Block Size 与 Attention Backend 的选择存在关联。

---

## 12. 模型执行与生成链路

模型加载完成后，进入模型执行阶段。

整体关系：

```text
GPUModelRunner.execute_model()
    |
    v
模型 Forward
    |
    v
Gemma4ForConditionalGeneration.forward()
    |
    v
Transformer Layers
    |
    v
Logits
    |
    v
Sampler
    |
    v
生成 Token
```

模型执行涉及三个不同层次：

| 层次 | 主要职责 |
|---|---|
| GPUModelRunner | 组织模型执行 |
| Model Architecture | 执行模型 Forward |
| Sampler | 将 Logits 转换为生成 Token |

对于 Gemma4 多模态模型，模型入口为：

```python
Gemma4ForConditionalGeneration.forward()
```

其内部组织 Vision、Audio 和 Language Model 相关组件。

对于语言模型主体，主要由：

```text
Gemma4ForCausalLM
    |
    v
Gemma4Model
    |
    v
Gemma4DecoderLayer
    |
    v
Attention / MLP / Norm
```

完成 Transformer 计算。

---

## 13. JIT Kernel 与模型执行准备

### 13.1 什么是 Kernel

Kernel 可以理解为 GPU 上执行的一段计算程序。

在 vLLM 中，Attention、矩阵乘法、归一化等计算会使用不同的 GPU Kernel 实现。

### 13.2 什么是 JIT Kernel

JIT Kernel 可以理解为 GPU 上动态生成的专用计算程序。

相同的 Kernel 源码可以根据不同配置编译出不同版本，例如：

- dtype
- shape
- GPU 架构

因此，Kernel 的编译结果可能因执行配置不同而不同。

### 13.3 JitWarmupRegistry

`JitWarmupRegistry` 的作用是：

**提前收集需要编译的 JIT Kernel，避免正式推理时才临时进行编译。**

基本流程：

```text
Worker / ModelRunner 初始化
        |
        v
选择需要使用的 Kernel
        |
        v
收集 JIT 编译需求
        |
        v
JitWarmupRegistry
        |
        v
Kernel 编译预热
        |
        v
正式推理阶段使用编译后的 Kernel
```

其核心价值是将一部分 Kernel 编译工作提前到初始化阶段。

需要注意，JIT Warmup 是 Kernel 编译准备机制，不等同于模型权重加载，也不等同于模型网络结构实例化。

---

## 14. 本章总结：vLLM 模型加载架构

### 14.1 完整架构关系

```text
                 Executor
                    |
                    v
              UniProcExecutor
                    |
                    v
              WorkerWrapperBase
                    |
                    v
                  Worker
                    |
          +---------+----------+
          |                    |
          v                    v
      init_device          load_model
          |                    |
          v                    v
    GPU Device           GPUModelRunner
    Distributed Env            |
    Workspace Manager          v
                         get_model_loader
                                |
                                v
                         DefaultModelLoader
                                |
                                v
                         BaseModelLoader
                                |
                  +-------------+-------------+
                  |                           |
                  v                           v
             create_model                 load_weights
                  |                           |
                  v                           v
          initialize_model              AutoWeightsLoader
                  |                           |
                  v                           v
          get_model_architecture          _load_module
                  |                           |
                  v                           v
          ModelRegistry                 _load_param
                  |                           |
                  v                           v
          Lazy Model Resolve              weight_loader
                  |                           |
                  v                           v
        Gemma4ForConditionalGeneration    Parameter
                  |
          +-------+--------+
          |                |
          v                v
      Vision / Audio   Gemma4ForCausalLM
                           |
                           v
                      Gemma4Model
                           |
                           v
                   Gemma4DecoderLayer
                           |
                 +---------+---------+
                 |                   |
                 v                   v
              Attention             MLP
                 |
                 v
             Attention Backend

                         |
                         v
               process_weights_after_loading
                         |
                         v
                     model.eval()
                         |
                         v
                   GPUModelRunner
                         |
              +----------+-----------+
              |          |           |
              v          v           v
          ModelState   Sampler    Offloader
              |
              v
         execute_model
              |
              v
          Model Forward
              |
              v
            Logits
              |
              v
           Sampler
              |
              v
          Generated Token
```

### 14.2 关键类与职责

| 类 | 所属模块 | 核心职责 |
|---|---|---|
| `UniProcExecutor` | `v1/executor` | 单进程执行器 |
| `Worker` | `v1/worker` | GPU Worker 初始化 |
| `GPUModelRunnerV2` | `v1/worker/gpu` | 模型加载与执行 |
| `DefaultModelLoader` | `model_loader` | 默认模型加载器 |
| `BaseModelLoader` | `model_loader` | 模型创建和权重加载流程 |
| `ModelRegistry` | `model_executor/models` | 模型架构注册和解析 |
| `_LazyRegisteredModel` | `model_executor/models` | 延迟解析模型类 |
| `Gemma4ForConditionalGeneration` | `models/gemma4_mm.py` | 多模态模型入口 |
| `Gemma4ForCausalLM` | `models/gemma4.py` | 语言模型入口 |
| `Gemma4Model` | `models/gemma4.py` | Transformer 主体 |
| `Gemma4DecoderLayer` | `models/gemma4.py` | Decoder Layer |
| `Gemma4Attention` | `models/gemma4.py` | Gemma4 Attention 实现 |
| `Attention` | `layers/attention/attention.py` | vLLM Attention 层 |
| `Sampler` | `v1/worker/gpu/sample` | Logits 采样与 Token 生成 |
| `AutoWeightsLoader` | `model_loader` | 自动递归权重加载 |

### 14.3 本章需要建立的核心认知

1. **Executor 不直接定义模型网络结构。** 它负责组织 Worker 的初始化和执行。

2. **Worker 是 GPU 侧的执行单元。** 它负责设备、分布式环境及 ModelRunner 的初始化。

3. **GPUModelRunner 是模型加载和执行的重要入口。** 它通过 ModelLoader 创建模型并完成加载。

4. **ModelRegistry 负责模型架构解析。** 它根据 HF Config 中的 `architectures` 找到实际的模型实现类。

5. **Model Class 负责构建网络结构。** 例如 Gemma4 多模态模型由 Vision、Audio 和 Language Model 组成。

6. **Model Loader 负责权重加载。** Checkpoint 中的 Tensor 通过参数名称和对应的 `weight_loader` 映射到模型 Parameter。

7. **模型层由 vLLM 通用组件和模型专用组件共同组成。** 例如 Gemma4Attention 使用并行 Linear 和 vLLM Attention 层。

8. **Sampler 不属于 Transformer。** 它负责将模型输出的 Logits 转换成 Token。

9. **JIT Kernel 预热与模型加载是不同的工作。** 前者负责计算 Kernel 的编译准备，后者负责模型结构创建和权重加载。

10. **模型配置决定具体结构是否启用。** 当前 Gemma4 配置下，PLE 和 Cross Decoder 均未启用。

---

## 15. 后续源码阅读方向

围绕本章建立的模型加载链路，后续可以继续深入以下模块：

| 方向 | 核心对象 | 重点 |
|---|---|---|
| 模型权重加载 | `AutoWeightsLoader`、`weight_loader` | 参数映射、权重切分和融合加载 |
| Tensor Parallel | `ParallelLMHead`、`QKVParallelLinear`、`RowParallelLinear` | 权重切分、通信和结果归约 |
| Attention | `Attention`、`AttentionBackend` | Backend 选择与执行 |
| GPU 执行 | `GPUModelRunner.execute_model` | 模型 Forward 的实际调用链 |
| Sampling | `Sampler` | Logits 处理和 Token 采样 |
| KV Cache | Attention、KV Cache 管理组件 | KV 分配、存储和读取 |
| JIT Kernel | `JitWarmupRegistry` | Kernel 收集、预热与编译 |
| Pipeline Parallel | `make_layers`、`PPMissing` | 模型层的 Rank 分配与中间 Tensor 传递 |

本章完成的是从 Executor、Worker、ModelRunner 到模型实例化和权重加载的整体架构梳理。后续可以分别沿着权重加载、Attention 执行和 GPUModelRunner 执行三个方向继续深入源码。
