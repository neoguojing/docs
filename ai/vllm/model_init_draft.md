- /home/neo/workspace/vllm/vllm/v1/executor/uniproc_executor.py
- /home/neo/workspace/vllm/vllm/v1/worker/gpu/model_runner.py
- /home/neo/workspace/vllm/vllm/model_executor/model_loader/__init__.py
- /home/neo/workspace/vllm/vllm/v1/worker/gpu/sample/sampler.py
- /home/neo/workspace/vllm/vllm/model_executor/model_loader/default_loader.py
- /home/neo/workspace/vllm/vllm/model_executor/models/gemma4_mm.py
- /home/neo/workspace/vllm/vllm/model_executor/models/gemma4.py
- /home/neo/workspace/vllm/vllm/model_executor/layers/vocab_parallel_embedding.py
- /home/neo/workspace/vllm/vllm/model_executor/layers/linear.py
- /home/neo/workspace/vllm/vllm/model_executor/layers/layernorm.py
- /home/neo/workspace/vllm/vllm/model_executor/layers/attention/attention.py
- /home/neo/workspace/vllm/vllm/model_executor/models/utils.py
- /home/neo/workspace/vllm/vllm/model_executor/model_loader/weight_utils.py
- vllm.model_executor.models: 内置支持的模型定义路径
```
JIT Kernel 可以理解为 GPU 上动态生成的专用计算程序。相同的 Kernel 源码可以针对不同 dtype、shape、GPU 架构等配置编译出不同版本。JitWarmupRegistry 就是提前收集这些编译需求，避免正式推理时再临时编译。
```
- Executor.__init__
- UniProcExecutor._init_executor
- - WorkerWrapperBase.init_worker ：
- - 初始化：class Worker(WorkerBase):类 
```
  Worker 核心参数
  # Device and model state
  self.device: torch.device | None = None
  self.model_runner: nn.Module | None = None
```
- - WorkerWrapperBase.init_device ： 
- - - Worker.init_device() 
- - - - 设置self.local_rank 
- - - - self.local_rank += dp_local_rank * tp_pp_world_size
- - - -  self.device = torch.device(f"cuda:{visible_device_index}")： 设置device
- - - - init_worker_distributed_environment 初始化分布式通信环境
- - - - 清理显存
- - - - init_workspace_manager
- - - - self.model_runner: GPUModelRunner = GPUModelRunnerV2( elf.vllm_config, self.device)
- - WorkerWrapperBase.load_model()
- - - Worker.load_model: 
- - - GPUModelRunnerV2.load_model
- - - - get_model_loader： DefaultModelLoader
- - - - model_loader.load_model
- - - - BaseModelLoader.load_model
- - - - - BaseModelLoader.create_model
- - - - - - initialize_model: /home/neo/workspace/vllm/vllm/model_executor/model_loader/utils.py
- - - - - - - get_model_architecture： 依据model_config.model（模型名称），model_config.hf_config.architectures=Gemma4ForConditionalGeneration 等hash值，在
- - - - - - - vllm.model_executor.models.gemma4_mm.Gemma4ForConditionalGeneration 获取类的type
- - - - - - - Gemma4ForConditionalGeneration() : 初始化 组装多模态模型（Vision、Audio、Language）
- - - - - - - - init_vllm_registered_model()
- - - - - - - - - initialize_model:  vllm.model_executor.models.gemma4.Gemma4ForCausalLM
                - Gemma4ForCausalLM() 组装语言模型（Transformer、LM Head、Logits、MoE 信息）
                - - Gemma4Model() 创建 Transformer 主体，包括 Embedding、Decoder Layers、PLE、YOCO 和 Norm
                  - - self.self_decoder = Gemma4SelfDecoderLayers：将 Embedding、PLE 和 Self Decoder Layer 组织成一个编译执行单元
                    - Gemma4DecoderLayer：它把 Attention、MLP、MoE、PLE 和各类 LayerNorm 组合在一起
                    - - self.self_attn = Gemma4Attention
                      - - QKVParallelLinear： Q/K/V 权重组织 GQA 的 Head 分配 Tensor Parallel 切分
                        - RowParallelLinear： 按照输入维度切分，并在需要时进行跨 GPU 结果归约
                        - class Attention(nn.Module, AttentionLayerBase):
                        - - get_attn_backend
                      -  self.mlp = Gemma4MLP
- - - - - BaseModelLoader.load_weights
        - - Gemma4ForConditionalGeneration.load_weights
          - AutoWeightsLoader.load_weights
          - - AutoWeightsLoader._load_module： 递归调用，解析每层，子模块也有自己的权重加载函数
            - - Gemma4Model.load_weights
              - default_weight_loader : weight_loader(param, loaded_weight) 执行参数复制
- - - - - BaseModelLoader.process_weights_after_loading
- - - - - return model.eval()
- - - - self.model_state = init_model_state ModelState
- - - - 设置Sampler： 对模型数处的logits，进行采样，转换为token；不属于transfoer，属于生成控制层
- - - - get_offloader().post_init()
- - current_platform.update_block_size_for_backend(self.vllm_config) ： 根新blocksize
- /home/neo/workspace/vllm/vllm/model_executor/model_loader/utils.py
- initialize_model

```
 weights: Iterable[tuple[str, torch.Tensor] ： checkpoint 权重 格式 ：'embed_tokens.weight': tensor[]
self.named_parameters() ： tuple["embed_tokens.weight", Parameter] 格式：
self.named_buffers() ： 模型注册的非训练状态 Tensor，也可以被加载:tuple[str, Tensor]
child_modules = {'vision_tower': Gemma4VisionModel(
 (patch_embedder): Gemma4VisionPatchEmbedder(
 (input_proj): R... )
 )
 (pooler): Gemma4VisionPooler()
 ),
'embed_vision': Gemma4MultimodalEmbedder(
 (embedding_pre_projection_norm): RMSNorm(hidden_size=1152...=1152,
output_features=5376,
bias=False)
 ), 'language_model': Gemma4ForCausalLM(
 (model): Gemma4Model(
 (embed_tokens): VocabParallelEmbedding...62144,
scale=1.0,
logits_as_input=False)
 )}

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

```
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


```
Gemma4Attention：
                       Input Hidden States
                    [B, S, hidden_size]
                              |
              hidden_size = config.hidden_size
                              |
                 ┌────────────┴────────────┐
                 |                         |
          普通 Attention 层           KV Sharing 层
                 |                         |
          QKVParallelLinear          ColumnParallelLinear
                 |                         |
           ┌─────┼─────┐                   Q
           |     |     |                   |
           Q     K     V                  Q Norm
           |     |     |                   |
           |     |     |                   |
           |     K Norm                   |
           |     |     |                   |
           |     V Norm                   |
           |     |     |                   |
           └─────┼─────┘                   |
                 |                         |
                 └────────────┬────────────┘
                              |
                         Q Norm / K Norm
                         V Norm (普通层)
                              |
                              v
                            RoPE
                     ┌────────┴────────┐
                     |                 |
                     Q                 K
                     |                 |
                     |                 |
              rope_parameters    rope_parameters
              max_position       max_position
                     |                 |
                     └────────┬────────┘
                              |
                              v
                         Attention
                    ┌───────────────────┐
                    │                   │
                    │  Q × K^T          │
                    │      |            │
                    │   Scaling=1.0     │
                    │      |            │
                    │   Softmax        │
                    │      |            │
                    │   × V            │
                    │                   │
                    └───────────────────┘
                              |
                              |
                    Attention Output
                 [B, S, num_heads × head_dim]
                              |
                              v
                       O Projection
                     RowParallelLinear
                              |
                     hidden_size 输出维度
                              |
                              v
                       Output Hidden States
                       [B, S, hidden_size]

Gemma4DecoderLayer
输入
  |
  +------------------------------------------+
  |                                          |
  v                                          v
hidden_states                         per_layer_input
[B, H]                                [B, D]
  |                                          |
  |                                          |
  v                                          v
input_layernorm                    per_layer_input_gate
  |                                    H -> D
  |                                          |
  |                                          v
  |                                  Gate / Gating
  |                                          |
  |                                          v
  |                                  per_layer_projection
  |                                      D -> H
  |                                          |
  |                                          v
  |                                post_per_layer_input_norm
  |                                          |
  |                                          |
  |                                          v
  |                                  PLE 输出 [B, H]
  |                                          |
  |                                          |
  v                                          |
Gemma4Attention                               |
  |                                          |
  v                                          |
post_attention_layernorm                     |
  |                                          |
  +-------------------+----------------------+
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
                  输出 Hidden States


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
       |      卸载到CPu等
       |          |          |
       +----------+----------+
                  |
                  v
          torch.nn.ModuleList
                  |
                  v
       返回 start_layer、end_layer、
              modules

Gemma4Model
│
├── embed_tokens
│
├── PLE
│   ├── embed_tokens_per_layer： VocabParallelEmbedding() 支持tp模式处理
│   ├── per_layer_model_projection： ColumnParallelLinear（）
│   ├── per_layer_projection_norm ： RMSNorm（）
│   └── Scale Buffers
│
├── layers 
│   ├── Gemma4DecoderLayer[0]
│   ├── Gemma4DecoderLayer[1]
│   ├── ...
│   └── Gemma4DecoderLayer[N-1]
│
├── norm： RMSNorm 
│
├── self_decoder ： make_layers Gemma4SelfDecoderLayers
│   └── 前 K 层
│
├── cross_decoder Gemma4CrossDecoderLayers 
│   └── 后 N-K 层
│
├── Fast Prefill Buffers： CUDA Graph 对执行过程中内存地址的稳定性有要求。
│
└── make_empty_intermediate_tensors： Pipeline Parallel 数据传递

Gemma4ForCausalLM
│
├── model: Gemma4Model
│   ├── embed_tokens
│   ├── layers
│   │   ├── Gemma4DecoderLayer
│   │   │   ├── self_attn
│   │   │   ├── moe / mlp
│   │   │   └── norms
│   │   └── ...
│   └── norm
│
├── lm_head: ParallelLMHead: 将 Transformer 最终输出的 Hidden States 转换成词表维度的 Logits
---- 重点： ParallelLMHead 如何与 Tensor Parallel 配合，而不是只看普通 Linear 的矩阵乘法。
│
├── logits_processor: LogitsProcessor: 作用：处理 Language Model 最终产生的 Logits。
│
└── MoE metadata
    ├── moe_layers
    ├── num_moe_layers
    ├── num_logical_experts
    ├── num_physical_experts
    └── num_routed_experts

Gemma4ForConditionalGeneration.__init__
    │
    └── init_vllm_registered_model
          │
          ├── 模型注册表查找
          ├── 获取 Gemma4ForCausalLM
          ├── 实例化模型
          │
          └── Gemma4ForCausalLM.__init__
                │
                ├── Gemma4Model
                ├── Embedding
                ├── Transformer Layers
                ├── Attention
                ├── MoE
                └── LM Head

Gemma4ForConditionalGeneration
│
├── vision_tower
│   └── Vision Transformer
│
├── embed_vision
│   └── Vision → Text Embedding
│
├── audio_tower
│   └── Audio Encoder
│
├── embed_audio
│   └── Audio → Text Embedding
│
└── language_model
    └── Gemma4ForCausalLM
        ├── embed_tokens
        ├── Transformer Layers
        │   ├── Attention
        │   ├── MLP / MoE
        │   └── PLE
        └── lm_head
```

## PLE
## **1. PLE：Per-Layer Embeddings**
### 增加参数的同时，增加模型的表达能力
**概念：** PLE 为每个 Decoder Layer 提供额外的层专属输入，与主干 Hidden States 融合，补充当前层的特征信息。

### **1.1 PLE 输入生成**

```
Token IDs
   |
   v
embed_tokens_per_layer
   |
   v
PLE Embeddings [Batch, Seq, Layers, 256]

Hidden States [Batch, Seq, 5376]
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
PLE Inputs [Batch, Seq, Layers, 256]
```

### **1.2 Decoder Layer 内的 PLE 融合**

每一层取出属于自己的 PLE Input，与主干 Hidden States 融合：

```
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

### **1.3 核心变量与维度**

| 变量 / 模块                     | 输入维度        | 输出维度        | 作用               |
| --------------------------- | ----------- | ----------- | ---------------- |
| `per_layer_inputs`          | —           | `[N, 256]`  | 当前层 PLE 输入       |
| `hidden_states`             | `[N, 5376]` | `[N, 5376]` | Transformer 主干输入 |
| `per_layer_input_gate`      | 5376        | 256         | 生成 PLE Gate      |
| `GELU`                      | 256         | 256         | Gate 激活          |
| Element-wise Mul            | 256 × 256   | 256         | Gate 与 PLE 相乘    |
| `per_layer_projection`      | 256         | 5376        | 投影回主干维度          |
| `post_per_layer_input_norm` | 5376        | 5376        | RMSNorm          |
| Residual Add                | 5376 + 5376 | 5376        | 融合回主干            |

其中 `N = Batch × Seq`，表格中的维度省略了 Batch 和 Seq 维度。

**核心公式：**

\\[ H' = H + \operatorname{RMSNorm} \left(W_o(\operatorname{GELU}(W_g H)\odot P)\right) \\]

- \\(H\\)：主干 Hidden States，维度 5376。
- \\(P\\)：当前层 PLE Input，维度 256。
- \\(W_g\\)：Gate 投影，5376 → 256。
- \\(W_o\\)：PLE 输出投影，256 → 5376。
- \\(H'\\)：融合后的 Hidden States，维度 5376。

**注意：** 这里描述的是 PLE 已启用时的计算过程。当前 Gemma4 配置 `hidden_size_per_layer_input=0`，因此这条 PLE 融合支路实际关闭。

## YCOC
 
## **2. Self Decoder 与 Cross Decoder**
Cross Decoder / YOCO：减少 KV Cache 的重复存储
**概念：** 两者的主要区别是 KV Cache 的生成方式。

| 类型            | Q    | K/V   | KV Cache |
| ------------- | ---- | ----- | -------- |
| Self Decoder  | 自己计算 | 自己计算  | 自己生成     |
| Cross Decoder | 自己计算 | 复用前面层 | 共享 KV    |

```
Self Decoder
Layer 0 → Layer 1 → ... → Layer N
  生成 KV      生成 KV

Cross Decoder
Layer N+1 → Layer N+2 → ...
  自己计算 Q，复用前面层的 KV
```

Cross Decoder 不是传统 Encoder-Decoder 的 Cross Attention，而是 YOCO 结构中的跨层 KV 复用。

**代码如何划分？**

```
first_kv_shared_layer_idx = num_hidden_layers - num_kv_shared_layersself_decoder = layers[:first_kv_shared_layer_idx]cross_decoder = layers[first_kv_shared_layer_idx:]
```

例如：60 层模型，共享 KV 的层数为 20：

- Self Decoder：Layer 0～39
- Cross Decoder：Layer 40～59

## **3. 当前 Gemma4 配置**

| 配置                            | 当前值 | 结果                |
| ----------------------------- | --- | ----------------- |
| `num_hidden_layers`           | 60  | 60 层              |
| `num_kv_shared_layers`        | 0   | 全部属于 Self Decoder |
| `hidden_size_per_layer_input` | 0   | PLE 关闭            |

因此，当前模型实际情况是：

- **PLE：** 不启用。
- **Self Decoder：** 60 层。
- **Cross Decoder：** 0 层。
- **KV 跨层共享：** 不启用。
```

## 模型预注册
- build_async_engine_client_from_engine_args
- engine_args.create_engine_config
- model_config = self.create_model_config()
- ModelConfig()
- get_model_arch_config
- supports_multimodal_inputs
- _create_processing_info
- _get_model_cls
- model = _LazyRegisteredModel(module_name='vllm.model_executor.models.gemma4_mm',
class_name='Gemma4ForConditionalGeneration')
- _ModelRegistry.models 包含了class_name 到 module_name的映射
```
一、模型注册阶段
vllm/model_executor/models/
    |
    +-- gemma4_mm.py
    |       |
    |       +-- Gemma4ForConditionalGeneration
    |
    v
_ModelRegistry
    |
    +-- architecture -> _LazyRegisteredModel
    |
    v
模型架构注册完成


二、模型解析阶段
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


三、模型实例化阶段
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


四、模型执行阶段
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
Logits / Sampling
    |
    v
生成 Token
```
