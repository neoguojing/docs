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
- - - - - BaseModelLoader.load_weights
- - - - - BaseModelLoader.process_weights_after_loading
- - - - - return model.eval()
- - - - self.model_state = init_model_state ModelState
- - - - 设置Sampler： 对模型数处的logits，进行采样，转换为token；不属于transfoer，属于生成控制层
- - - - get_offloader().post_init()
- - current_platform.update_block_size_for_backend(self.vllm_config) ： 根新blocksize
- /home/neo/workspace/vllm/vllm/model_executor/model_loader/utils.py
- initialize_model


```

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
