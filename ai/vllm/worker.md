# **vLLM GPU Worker 源码分析**

源码位置：`vllm/v1/worker/gpu_worker.py`

本文将前面整理的内容合并为一份 GitHub Markdown 文档，统一使用**纯文本架构图和流程图**，不使用 Mermaid，方便直接保存为 `.md` 文件。

## **1. 核心定位**

`Worker` 是 vLLM V1 执行层的 GPU 工作进程，负责 GPU 设备管理、分布式环境初始化、模型加载、显存管理、KV Cache 初始化以及模型执行。

核心职责：

| 职责           | 主要方法                           | 作用                      |
| ------------ | ------------------------------ | ----------------------- |
| 设备初始化        | `init_device()`                | 初始化 CUDA、选择 GPU、建立分布式环境 |
| 模型加载         | `load_model()`                 | 创建 ModelRunner 并加载模型    |
| 显存分析         | `determine_available_memory()` | 计算 KV Cache 可使用的显存      |
| KV Cache 初始化 | `initialize_from_config()`     | 根据配置初始化 KV Cache        |
| 模型预热         | `compile_or_warm_up_model()`   | 编译模型、预热算子和 CUDA Graph   |
| 模型执行         | `execute_model()`              | 调用 ModelRunner 执行推理     |
| Token 采样     | `sample_tokens()`              | 执行 Token 采样             |
| 资源管理         | `sleep()` / `wake_up()`        | 管理 GPU 资源和模型状态          |
| 权重传输         | Weight Transfer 相关接口           | 支持权重传输和更新               |

**核心职责划分：**

- `Scheduler`：决定哪些请求参与本轮计算，以及每个请求计算多少 Token。
- `Worker`：管理 GPU 执行环境，接收调度结果并组织执行。
- `GPUModelRunner`：负责模型 Forward、KV Cache 使用和 Sampling。

## **2. 核心类架构**

### **2.1 类关系图**

```
                         WorkerBase
                             |
                             | 继承
                             v
                           Worker
                             |
            +----------------+----------------+
            |                |                |
            v                v                v
       GPUModelRunner  WeightTransferEngine  其他资源管理组件
            |
            |
            +-----------------------------+
            |              |              |
            v              v              v
       Model Forward    KV Cache       Sampling
            |
            |
            v
   AsyncIntermediateTensors
            |
            v
   Pipeline Parallel 中间结果传递
```

### **2.2 核心类职责**

| 类                          | 核心职责                          |
| -------------------------- | ----------------------------- |
| `WorkerBase`               | 定义 Worker 的基础接口               |
| `Worker`                   | 管理 GPU 设备、分布式环境、模型生命周期和执行入口   |
| `GPUModelRunner`           | 执行模型加载、Forward、KV Cache 访问和采样 |
| `AsyncIntermediateTensors` | Pipeline Parallel 场景下传递中间计算结果 |
| `WeightTransferEngine`     | 处理模型权重传输相关工作                  |

### **2.3 Worker 与 GPUModelRunner 的关系**

```
                  Scheduler
                      |
                      | SchedulerOutput
                      v
                    Worker
                      |
                      | execute_model()
                      v
                GPUModelRunner
                      |
          +-----------+-----------+
          |           |           |
          v           v           v
       Forward     KV Cache    Sampling
          |
          v
      Model Output
          |
          v
        Worker
          |
          v
       EngineCore
```

Worker 并不直接实现模型的核心计算逻辑，而是将实际模型执行工作交给 `GPUModelRunner`。

## **3. Worker 初始化流程**

### **3.1 整体初始化流程**

```
创建 Worker
    |
    v
init_device()
    |
    +-- 检查 CUDA 环境
    |
    +-- 根据 local_rank 选择 GPU
    |
    +-- 设置当前 CUDA Device
    |
    +-- 初始化分布式通信环境
    |
    v
load_model()
    |
    +-- 创建 GPUModelRunner
    |
    +-- 加载模型结构
    |
    +-- 加载模型权重
    |
    v
determine_available_memory()
    |
    +-- 统计模型运行时显存
    |
    +-- 计算 KV Cache 可用显存
    |
    v
initialize_from_config()
    |
    +-- 接收 KV Cache 配置
    |
    +-- 初始化 KV Cache
    |
    v
compile_or_warm_up_model()
    |
    +-- 模型编译
    |
    +-- Dummy Run
    |
    +-- Kernel Warmup
    |
    +-- CUDA Graph 预热
    |
    v
Worker 初始化完成
    |
    v
等待 Scheduler 调度
```

### **3.2&#x20;**`init_device()`**：设备和分布式初始化**

主要职责：

1. 检查 CUDA 环境。
2. 根据 `local_rank` 选择当前 GPU。
3. 设置当前 CUDA Device。
4. 设置运行所需的计算环境。
5. 初始化分布式通信环境。

重要概念：

| 概念           | 含义                      |
| ------------ | ----------------------- |
| `rank`       | 当前进程在分布式通信组中的全局编号       |
| `local_rank` | 当前节点内进程的编号，通常用于选择 GPU   |
| `world_size` | 分布式通信组中的总进程数            |
| TP           | Tensor Parallel，张量并行    |
| PP           | Pipeline Parallel，流水线并行 |
| DP           | Data Parallel，数据并行      |

注意：

- `rank` 表示全局进程编号。
- `local_rank` 表示节点内进程编号。
- `world_size` 表示通信组的进程总数。
- 三者不能简单等同。

````
## 1. local_rank 计算

**目的：为不同 DP 副本分配不同的本地 GPU 编号。**

公式：

`local_rank = 原始local_rank + DP_local_rank × TP × PP`

示例：DP=2、TP=2、PP=2，每个 DP 副本占用 4 张 GPU。

```text
DP 0: GPU 0, 1, 2, 3
DP 1: GPU 4, 5, 6, 7
````

| DP Local Rank | 原始 Rank | 最终 local_rank |
| ------------- | ------- | ------------- |
| 0             | 0\~3    | 0\~3          |
| 1             | 0\~3    | 4\~7          |

## **2. GPU Device ID 选择**

**目的：将逻辑 GPU 编号转换为当前进程可见的 CUDA 设备编号。**

三个概念：

- Physical GPU ID：物理显卡编号。
- Logical GPU ID：vLLM 分配的逻辑编号（`local_rank`）。
- Visible Device ID：CUDA 进程可见的设备编号。

示例：

```
CUDA_VISIBLE_DEVICES=6,2,4,7
```

| Visible Device ID | Physical GPU ID |
| ----------------- | --------------- |
| 0                 | 6               |
| 1                 | 2               |
| 2                 | 4               |
| 3                 | 7               |

假设 `local_rank=1`，最终绑定 `cuda:1`，实际使用物理 GPU 2。

## **3. 核心流程**

```
DP / TP / PP
     |
     v
计算 local_rank
     |
     v
逻辑 GPU ID
     |
     v
转换 Visible Device ID
     |
     v
torch.device("cuda:X")
     |
     v
绑定 GPU
```

**记忆：local_rank 决定分配哪个逻辑 GPU，Visible Device ID 决定实际使用哪个 CUDA 设备。**


### **3.3&#x20;**`load_model()`**：模型加载**

```
load_model()
    |
    v
创建 GPUModelRunner
    |
    v
加载模型结构
    |
    v
加载模型权重
    |
    v
模型加载完成
```

Worker 将模型加载工作委托给 `GPUModelRunner`。

### **3.4&#x20;**`determine_available_memory()`**：显存分析**

核心目标：

**确定 GPU 上剩余多少显存可以用于 KV Cache。**

简化理解：

```
GPU 显存预算
    |
    +-- 模型权重占用
    |
    +-- 模型运行时开销
    |
    +-- 其他运行时开销
    |
    v
剩余显存
    |
    v
KV Cache 可用显存
```

简化公式：

\\[ M\_{KV}=M\_{目标预算}-M\_{非KV开销} \\]

其中：

| 参数                          | 含义                  |
| --------------------------- | ------------------- |
| `gpu_memory_utilization`    | vLLM 允许使用的 GPU 显存比例 |
| `memory_profiling`          | 统计模型运行期间的显存使用情况     |
| `available_kv_cache_memory` | 可分配给 KV Cache 的显存   |

注意：实际显存计算以源码中的 profiling 结果和相关配置为准，不能简单地将非 KV 开销理解为固定的权重显存与激活显存之和。

## **4. KV Cache 初始化**

入口：`initialize_from_config()`

主要工作：

1. 接收 KV Cache 配置。
2. 根据模型结构和并行配置确定 KV Cache 布局。
3. 调用 ModelRunner 初始化 KV Cache。
4. 准备 Attention 推理所需的缓存空间。

### **4.1 KV Cache 的作用**

```
请求输入 Token
      |
      v
模型 Forward
      |
      +-- 计算 Key
      |
      +-- 计算 Value
      |
      v
写入 KV Cache
      |
      v
后续生成新 Token
      |
      +-- 读取历史 KV
      |
      +-- 只计算新增 Token 的 KV
      |
      v
避免重复计算历史 Token 的 K/V
```

KV Cache 保存历史 Token 的 Key 和 Value，避免每生成一个新 Token 都重新计算历史 Token 的 K/V。

### **4.2 KV Cache 与 Block 管理**

vLLM 并不是简单地为每个请求分配一块连续显存，而是通过 Block 管理机制组织 KV Cache。

```
                   KV Cache
                       |
          +------------+------------+
          |            |            |
          v            v            v
       Layer 0      Layer 1      Layer N
          |            |            |
          v            v            v
      KV Blocks    KV Blocks    KV Blocks
          |            |            |
          +------------+------------+
                       |
                       v
              统一的 Block 管理
                       |
                       v
               Request Block Table
                       |
                       v
              逻辑 Block -> 物理 Block
```

具体的 Block 分配、映射、回收和前缀缓存机制由 KV Cache 管理模块负责，属于后续独立研究内容。

## **5. 模型编译与预热**

入口：`compile_or_warm_up_model()`

### **5.1 流程**

```
compile_or_warm_up_model()
    |
    v
模型编译
    |
    v
Dummy Run
    |
    v
Kernel Warmup
    |
    v
CUDA Graph 捕获/预热
    |
    v
清理临时资源
    |
    v
预热完成
```

### **5.2 关键概念**

| 概念            | 作用                            |
| ------------- | ----------------------------- |
| Compile       | 编译模型或相关计算图                    |
| Dummy Run     | 使用模拟输入执行模型                    |
| Kernel Warmup | 提前执行算子，完成初始化                  |
| CUDA Graph    | 捕获 GPU 操作序列，减少重复执行时的 CPU 调度开销 |
| GC            | 清理不再使用的临时对象                   |

### **5.3 为什么需要预热？**

首次运行可能涉及：

- Kernel 加载。
- 显存分配。
- 算子初始化。
- 模型编译。
- CUDA Graph 捕获。

预热能够提前完成这些准备工作，降低正式推理阶段的额外开销。

## **6. 推理执行流程**

核心入口：`execute_model()`

### **6.1 整体执行流程**

```
                     EngineCore
                         |
                         | SchedulerOutput
                         v
                       Worker
                         |
                         | execute_model()
                         v
                   GPUModelRunner
                         |
                         v
                    Model Forward
                         |
                         v
                       Logits
                         |
                         v
                      Sampling
                         |
                         v
                    Sampled Tokens
                         |
                         v
                   Model Output
                         |
                         v
                       Worker
                         |
                         v
                     EngineCore
```

### **6.2&#x20;**`execute_model()`**：模型执行**

主要职责：

1. 接收 Scheduler 产生的执行输入。
2. 将执行任务交给 GPUModelRunner。
3. 执行模型计算。
4. 处理模型执行结果。
5. 支持 Pipeline Parallel 等执行场景。

职责边界：

```
Scheduler
    |
    | 决定执行什么
    | 决定执行多少 Token
    v
Worker
    |
    | 组织 GPU 执行
    v
GPUModelRunner
    |
    | 执行 Forward
    | 使用 KV Cache
    | 执行 Sampling
    v
执行结果
```

### **6.3&#x20;**`sample_tokens()`**：Token 采样**

```
Model Forward
     |
     v
   Logits
     |
     v
 Sampling
     |
     +-- Temperature
     |
     +-- Top-K
     |
     +-- Top-P
     |
     +-- 其他采样约束
     |
     v
 Sampled Token
     |
     v
 返回执行结果
```

模型 Forward 得到 Logits 后，采样模块根据 SamplingParams 执行对应策略，生成下一个 Token。

### **6.4&#x20;**`AsyncIntermediateTensors`**：Pipeline 中间结果**

Pipeline Parallel 将模型切分为多个 Stage，每个 Stage 负责一部分模型计算。

```
             Pipeline Parallel
                     |
                     v
          +----------------------+
          |                      |
          v                      |
    Worker 0 / Stage 0           |
          |                      |
          v                      |
   Intermediate Tensors          |
          |                      |
          v                      |
    Worker 1 / Stage 1           |
          |                      |
          v                      |
   Intermediate Tensors          |
          |                      |
          v                      |
    Worker 2 / Stage 2           |
          |                      |
          v                      |
       最终模型输出               |
```

`AsyncIntermediateTensors` 用于承载 Pipeline Stage 之间传递的中间张量。

注意：中间张量不是最终生成的 Token。

## **7. Worker 其他功能**

| 功能              | 相关接口            | 作用              |
| --------------- | --------------- | --------------- |
| GPU 休眠          | `sleep()`       | 释放或降低 GPU 资源占用  |
| GPU 唤醒          | `wake_up()`     | 恢复推理所需资源        |
| Checkpoint      | Checkpoint 相关接口 | 保存或恢复相关状态       |
| LoRA            | LoRA 相关接口       | 管理 LoRA Adapter |
| Profiling       | Profiling 相关接口  | 性能分析            |
| Weight Transfer | 权重传输接口          | 支持运行时权重更新       |
| Elastic EP      | Elastic EP 相关接口 | 支持弹性专家并行相关能力    |

这些功能属于 Worker 的扩展能力，具体行为需要结合对应方法实现及调用方分析。

## **8. Worker 完整生命周期**

```
                 Worker 创建
                     |
                     v
                init_device()
                     |
                     v
                分布式初始化
                     |
                     v
                 load_model()
                     |
                     v
             创建 GPUModelRunner
                     |
                     v
                 加载模型
                     |
                     v
        determine_available_memory()
                     |
                     v
               显存 Profiling
                     |
                     v
            计算 KV Cache 显存预算
                     |
                     v
           initialize_from_config()
                     |
                     v
               初始化 KV Cache
                     |
                     v
        compile_or_warm_up_model()
                     |
                     v
                模型预热
                     |
                     v
              Worker 初始化完成
                     |
                     v
              等待 Scheduler 调度
                     |
                     v
               execute_model()
                     |
                     v
             GPUModelRunner Forward
                     |
                     v
                  Sampling
                     |
                     v
                返回执行结果
                     |
                     +--------------------+
                     |                    |
                     |                    |
                     v                    |
                等待下一轮调度 <----------+
```

## **9. 关键函数索引**

| 函数                             | 主要作用             | 所属阶段 |
| ------------------------------ | ---------------- | ---- |
| `init_device()`                | 初始化 GPU 和分布式环境   | 初始化  |
| `load_model()`                 | 加载模型             | 初始化  |
| `determine_available_memory()` | 计算 KV Cache 可用显存 | 显存分析 |
| `initialize_from_config()`     | 初始化 KV Cache     | 初始化  |
| `compile_or_warm_up_model()`   | 编译、预热模型          | 初始化  |
| `execute_model()`              | 执行模型推理           | 推理   |
| `sample_tokens()`              | 生成采样 Token       | 推理   |
| `sleep()`                      | 释放或降低资源占用        | 资源管理 |
| `wake_up()`                    | 恢复运行所需资源         | 资源管理 |

## **10. 源码阅读重点**

建议按照以下顺序阅读：

| 优先级 | 研究方向                           | 需要理解的问题                         |
| --- | ------------------------------ | ------------------------------- |
| P0  | `init_device()`                | GPU、Rank、分布式通信如何初始化？            |
| P0  | `load_model()`                 | Worker 如何委托 ModelRunner 加载模型？   |
| P0  | `determine_available_memory()` | KV Cache 显存预算如何计算？              |
| P0  | `initialize_from_config()`     | KV Cache 如何分配和初始化？              |
| P0  | `execute_model()`              | SchedulerOutput 如何转化为 GPU 执行任务？ |
| P1  | `compile_or_warm_up_model()`   | CUDA Graph 如何捕获和预热？             |
| P1  | `sample_tokens()`              | Forward 和 Sampling 如何衔接？        |
| P1  | `sleep()` / `wake_up()`        | GPU 资源如何释放和恢复？                  |
| P2  | Weight Transfer                | 权重如何动态更新？                       |
| P2  | Elastic EP                     | 专家并行如何弹性调整？                     |

### **推荐后续源码阅读路线**

```
Worker
  |
  +-- init_device()
  |       |
  |       +-- CUDA 初始化
  |       +-- Distributed 初始化
  |
  +-- load_model()
  |       |
  |       +-- GPUModelRunner
  |               |
  |               +-- Model Loader
  |               +-- Model Weights
  |
  +-- determine_available_memory()
  |       |
  |       +-- Memory Profiling
  |       +-- KV Cache 显存预算
  |
  +-- initialize_from_config()
  |       |
  |       +-- KV Cache 初始化
  |
  +-- compile_or_warm_up_model()
  |       |
  |       +-- Compile
  |       +-- Warmup
  |       +-- CUDA Graph
  |
  +-- execute_model()
          |
          +-- GPUModelRunner
                  |
                  +-- Model Forward
                  +-- KV Cache
                  +-- Sampling
                  +-- Pipeline Parallel
```

## **11. 核心总结**

| 组件                       | 核心定位                     |
| ------------------------ | ------------------------ |
| Scheduler                | 决定请求调度和 Token 计算预算       |
| Worker                   | 管理 GPU 执行环境，组织执行任务       |
| GPUModelRunner           | 负责模型实际计算                 |
| KV Cache                 | 保存历史 Token 的 K/V，避免重复计算  |
| AsyncIntermediateTensors | Pipeline Parallel 中间张量传递 |

**一句话理解：**

`Scheduler` 决定执行什么，`Worker` 负责组织 GPU 执行，`GPUModelRunner` 负责真正执行模型计算。

这三个组件构成了 vLLM 从请求调度到 GPU 推理执行的核心链路。
