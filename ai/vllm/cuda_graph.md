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
- /home/neo/workspace/vllm/vllm/v1/worker/gpu_worker.py
- - Worker.compile_or_warm_up_model
  - Worker.determine_available_memory：
  - - /home/neo/workspace/vllm/vllm/v1/worker/gpu/model_runner.py
  - - GPUModelRunner.profile_run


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
