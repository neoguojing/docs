- /home/neo/workspace/vllm/vllm/v1/executor/uniproc_executor.py
- /home/neo/workspace/vllm/vllm/v1/worker/gpu/model_runner.py
- /home/neo/workspace/vllm/vllm/model_executor/model_loader/__init__.py
- /home/neo/workspace/vllm/vllm/v1/worker/gpu/sample/sampler.py
- /home/neo/workspace/vllm/vllm/model_executor/model_loader/default_loader.py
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

```
