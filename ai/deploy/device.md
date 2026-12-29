# 本地大模型部署硬件与性能对比

## 1. 评估目标与硬件选型

本文对比 Ryzen AI Max+ 395、Ryzen AI Max+ PRO 495、NVIDIA DGX Spark（GB10）和 RTX 5090，重点评估其在本地大模型推理中的：

- 模型部署容量与上下文支持能力。
- Decode 吞吐量和长上下文性能。
- vLLM、SGLang、llama.cpp 等推理框架支持情况。
- ROCm 与 CUDA 软件生态成熟度。
- 多 Agent 并发部署和生产环境稳定性。

需要区分三个维度：

1. **硬件能力**：内存容量、带宽、计算能力。
2. **软件兼容性**：推理框架、Attention Kernel、量化格式和模型架构支持。
3. **实际性能**：特定模型、量化方式、上下文和并发条件下的测试结果。

硬件支持某种计算架构，并不意味着所有模型都能直接在对应推理框架中运行。

## 2. 核心硬件参数对比

| 参数 | Ryzen AI Max+ 395 | Ryzen AI Max+ PRO 495 | DGX Spark / GB10 | RTX 5090 |
|---|---:|---:|---:|---:|
| CPU | Zen 5 16C/32T | Zen 5 16C/32T | ARM 20 核 | — |
| GPU | Radeon 8060S | Radeon 8065S | Blackwell | Blackwell |
| GPU 计算单元 | 40 CU | 40 CU | — | 170 SM |
| 内存容量 | 128GB | 192GB | 128GB | 32GB |
| 内存类型 | LPDDR5x-8000 | LPDDR5x-8533 | LPDDR5x | GDDR7 |
| 内存位宽 | 256-bit | 256-bit | 256-bit | 512-bit |
| 内存带宽 | 256 GB/s | 273 GB/s | 273 GB/s | 1792 GB/s |
| FP16 算力 | 约 60 TFLOPS | 约 61 TFLOPS | — | 约 209.5 TFLOPS |
| 功耗 | 55W 默认 | 55W 默认 | — | 575W TGP |
| 推理生态 | ROCm / Vulkan | ROCm / Vulkan | CUDA | CUDA |

### 2.1 硬件特点

**Ryzen AI Max+ 395**

- 128GB 统一内存，适合部署中大型量化模型。
- 低功耗，适合个人工作站和本地 Agent 服务。
- 内存带宽明显低于高端独立 GPU。
- gfx1151 / Strix Halo 软件适配仍需要关注 ROCm 和推理框架版本。

**Ryzen AI Max+ PRO 495**

- 192GB 统一内存，核心优势是更大的模型容量。
- 内存带宽约 273 GB/s，较 395 有一定提升。
- 与 395 具有相近的 GPU 架构基础，可以复用部分 gfx1151 软件适配成果。
- 更适合大模型、高精度量化和长上下文部署，但不能直接认为其推理速度显著领先 395。

**DGX Spark / GB10**

- Blackwell 架构，采用统一内存设计。
- CUDA 软件生态成熟，vLLM 等框架具有更好的生态基础。
- 128GB 内存可以部署部分 100B 级量化模型。
- 适合 CUDA 推理开发和本地 AI 工作站。

**RTX 5090**

- 1792 GB/s 显存带宽，具有明显的 Decode 性能优势。
- CUDA 生态成熟，适合高性能推理。
- 32GB 显存容量限制了大型模型部署。
- 更适合中小型模型、高并发推理和高性能开发。

## 3. 新一代模型内存规划

以下为模型部署容量估算，单位 GB，包含参数权重、KV Cache 和其他运行开销。

| 模型 | 上下文 | 量化类型 | 参数显存 | KV Cache | 其他开销 | 总需求 |
|---|---:|---|---:|---:|---:|---:|
| Qwen3.8-27B | 64K | INT8 | 26.4 | 4 | 8 | **38.4** |
| Qwen3.8-27B | 64K | INT4 | 13.6 | 4 | 8 | **25.6** |
| Qwen3.8-27B | 128K | INT8 | 26.4 | 8 | 8 | **42.4** |
| Qwen3.8-27B | 128K | INT4 | 13.6 | 8 | 8 | **29.6** |
| Qwen4-35B-A3B | 64K | INT8 | 54.8 | 1.25 | 8 | **64.05** |
| Qwen4-35B-A3B | 64K | INT4 | 28.2 | 1.25 | 8 | **37.45** |
| Qwen4-35B-A3B | 128K | INT8 | 54.8 | 2.5 | 8 | **65.3** |
| Qwen4-35B-A3B | 128K | INT4 | 28.2 | 2.5 | 8 | **38.7** |
| Gemma 4 31B | 64K | INT8 | 30.3 | 5.8 | 8 | **44.1** |
| Gemma 4 31B | 64K | INT4 | 15.6 | 5.8 | 8 | **29.4** |
| Gemma 4 31B | 128K | INT8 | 30.3 | 10.8 | 8 | **49.1** |
| Gemma 4 31B | 128K | INT4 | 15.6 | 10.8 | 8 | **34.4** |

### 3.1 容量规划说明

- 395 的 128GB 统一内存可以容纳上述大部分模型配置，但需要为操作系统、CPU、运行时和 GPU 分配预留空间。
- 495 的 192GB 统一内存可以提供更大的模型部署空间，尤其适合大型 MoE 和更长上下文。
- DGX Spark 的 128GB 统一内存同样具有较大的模型容量，但实际可用容量取决于系统和推理框架的内存分配。
- RTX 5090 的 32GB 显存不适合直接部署大部分 INT8 配置，部分 INT4 配置也需要严格控制 KV Cache 和运行开销。

**注意：** 表中数据属于容量估算，并非统一测试环境下的实际显存占用。尤其是 MoE 模型，参数总量、激活参数量和实际加载权重之间存在区别。KV Cache 还受到 KV Heads、Head Dimension、层数、数据类型、并发数及上下文长度影响。不能仅根据参数量判断实际部署需求。

## 4. 公开推理性能测试

### 4.1 Qwen4-35B-A3B

AMD 官方测试，2026-12-09。

| 平台 | 推理框架 | 上下文 | TTFT | Decode |
|---|---|---:|---:|---:|
| 395 | HIP EP | 16K | 7.13s | 62.3 tok/s |
| 495 | HIP EP | 16K | 6.29s | 62.6 tok/s |
| 395 | HIP EP | 32K | 14.54s | 63.8 tok/s |
| 395 | HIP EP + MTP | 32K | — | 95.9 tok/s |
| 395 | HIP EP + DFlash2 | 32K | — | 109.5 tok/s |
| 395 | llama.cpp ROCm | 32K | 39.34s | 37.15 tok/s |
| 395 | llama.cpp Vulkan | 32K | 38.34s | 42.22 tok/s |

观察：

- 395 与 495 的普通 Decode 性能非常接近。
- HIP EP 在该测试中的性能明显高于 llama.cpp ROCm / Vulkan。
- MTP 和 DFlash2 通过推测解码提高吞吐量，不能与普通 Decode 直接比较。
- TTFT 与 Decode 衡量的是不同阶段，不能仅根据 Decode TPS 判断整体交互体验。

### 4.2 GPT-OSS-120B MXFP4

公开测试结果：

| 平台 | 推理框架 | Decode |
|---|---|---:|
| Ryzen AI Max+ 395 | llama.cpp Vulkan | 55.3 tok/s |
| Ryzen AI Max+ 395 | llama.cpp ROCm | 约 50.9 tok/s |
| DGX Spark / GB10 | llama.cpp CUDA | 约 55–59 tok/s |
| DGX Spark / GB10 | vLLM 0.26.1rc1 | 约 60.7 tok/s |
| DGX Spark / GB10 | Ollama | 约 42.1 tok/s |

观察：

- 395 在 GPT-OSS-120B MXFP4 测试中表现出较好的大模型推理能力。
- DGX Spark 的 vLLM 测试结果约为 60.7 tok/s。
- 不同框架和量化后端之间存在明显性能差异。

### 4.3 其他模型实测

Ryzen AI Max+ 395，公开 llama.cpp 测试汇总：

| 模型 | 量化 | 推理后端 | Decode |
|---|---|---|---:|
| Qwen3.5-122B | Q5_K_XL | ROCm | 20.1 tok/s |
| Qwen3.5-122B | Q5_K_XL | Vulkan | 22.3 tok/s |
| Qwen3.6-35B-A3B | Q4 | ROCm | 51.5 tok/s |
| Qwen3.6-35B-A3B | Q4 | Vulkan | 60.4 tok/s |
| Gemma 4 26B-A4B | Q4 | ROCm | 48.5 tok/s |
| Gemma 4 26B-A4B | Q4 | Vulkan | 54.7 tok/s |
| Gemma 4 31B | Q4 | ROCm | 10.6 tok/s |
| Gemma 4 31B | Q4 | Vulkan | 11.5 tok/s |

### 4.4 性能测试综合分析

1. **395 与 495：** 在 Qwen4-35B-A3B 的 HIP EP 测试中，两者 Decode 性能接近，495 的主要优势在内存容量。
2. **AMD ROCm 与 Vulkan：** 两者没有固定的性能优劣关系，结果取决于模型、Kernel 和推理框架。
3. **DGX Spark：** CUDA 生态和 vLLM 支持具有优势，在 GPT-OSS-120B 测试中取得约 60.7 tok/s。
4. **RTX 5090：** 显存带宽和计算能力更强，但显存容量限制大型模型的部署。
5. **推测解码：** MTP、DFlash2 等结果必须单独标注，不能与普通 Decode 混合比较。

以上结果来自不同测试环境，不应视为严格的横向基准。需要进一步统一模型版本、量化格式、上下文长度、输出 Token 数、并发数和测试框架，才能进行准确的性能排名。

## 5. vLLM / SGLang 软件生态与公开验证

### 5.1 395 / 495 相关项目

| 平台 | 推理框架 | 模型 / 测试内容 | 文档链接 | 验证性质 |
|---|---|---|---|---|
| 395 | vLLM | Qwen3.5-35B-A3B、INT4、15 并发 | [AMD Hyperloom](https://www.amd.com/en/developer/resources/technical-articles/2026/) | AMD 官方实测 |
| 395 | vLLM | Qwen4、Gemma4、Qwen3.8、FP8/INT4 | [libstrix](https://github.com/asf0/libstrix) | 第三方优化 Fork 实测 |
| 395 | vLLM | gfx1151 RDNA Attention Kernel | [vLLM ROCm RDNA Attention](https://docs.vllm.ai/en/stable/api/vllm/v1/attention/backends/rocm_rdna_attn/) | 上游技术实现 |
| 395 | SGLang | Qwen3.5、AWQ、MXFP4、RadixAttention | [strix-halo-sglang](https://github.com/JeremiahM37/strix-halo-sglang) | 社区实测 |
| 395 | SGLang | gfx1151 专用 Docker、Triton Attention | [SGLang AMD GPU](https://github.com/sgl-project/sglang/blob/main/docs/docs/hardware-platforms/amd_gpu.mdx) | 官方平台文档 |
| 495 | vLLM | Qwen4、Qwen3.8、235B MoE、USB4 TP | [vLLM-AMD](https://github.com/charlie12345/vLLM-AMD) | 第三方 Fork 验证 |
| 495 | SGLang | gfx1151 专用镜像及运行路径 | [SGLang AMD GPU](https://github.com/sgl-project/sglang/blob/main/docs/docs/hardware-platforms/amd_gpu.mdx) | 架构级支持，缺少独立 495 生产实测 |
| 395 / 495 | ROCm | gfx1151 / Gorgon Halo / Strix Halo | [ROCm Release Notes](https://rocm.docs.amd.com/en/latest/about/release-notes.html) | AMD 官方硬件支持资料 |

### 5.2 证据等级

为了避免将架构兼容误认为模型已经完成适配，采用以下证据等级：

| 证据等级 | 定义 | 参考价值 |
|---|---|---|
| 官方实测 | 官方提供硬件、软件版本和实际运行结果 | 高 |
| 官方支持 | 官方框架文档列出硬件或平台支持 | 中高 |
| 第三方实测 | 有真实运行记录，但可能使用自定义 Kernel 或 Fork | 中 |
| 架构级支持 | 硬件架构兼容，但缺少对应整机和模型测试 | 有待验证 |

**重要：** vLLM 官方支持 ROCm，不代表所有 ROCm 支持的 GPU、模型架构、量化格式和多模态算子都已经适配。

同样，gfx1151 能够运行某个 Kernel，也不意味着所有模型都能直接使用该 Kernel。

## 6. 主流模型部署兼容性与风险评估

以下风险等级表示生产部署前的技术验证风险，而不是模型必然无法运行。

| 模型 | 模型架构 | 395 + vLLM | 495 + vLLM | 395 + SGLang | 495 + SGLang |
|---|---|---|---|---|---|
| Qwen4-35B-A3B | MoE / 多模态 | 低-中：第三方 Fork 有实测 | 中：需验证 495 对应版本 | 中-高：缺少明确的专用模型实测 | 高：缺少 495 实测 |
| Gemma4-26B-A4B | MoE / 多模态 | 低-中：libstrix 有实测 | 中：需独立验证 | 中：框架有 gfx1151 路径，但模型适配需验证 | 高：缺少 495 实测 |
| Gemma4-31B | Dense / 多模态 | 中：需要验证显存和模型实现 | 中：内存空间较充足 | 中-高：需要验证模型及 Attention | 高：缺少 495 实测 |
| Qwen3.8-27B | Dense | 低-中：libstrix 有 INT4 实测 | 中：需验证具体量化和 Kernel | 高：缺少明确的专用实测 | 高：缺少独立实测 |
| Qwen3.8-Flash-Next | 新型线性注意力 / MoE | 中：有 AWQ 实测 | 中：第三方 Fork 有适配资料 | 高：需要验证 Attention 实现 | 高：需要验证 |
| Qwen3.6-35B-A3B | MoE | 低-中：有 FP8 实测 | 中：需要验证具体机器 | 中：需要验证模型适配 | 高：需要验证 |
| Qwen3.5-35B-A3B | MoE | 低：有较多公开测试 | 中：需要独立验证 | 低-中：有社区实测 | 中-高：需要独立验证 |

### 6.1 关键兼容性说明

**Qwen4**

AMD HIP EP Day-0 支持，不等于 vLLM 和 SGLang 已完成全部验证。需要分别验证模型加载、Attention、量化和多模态路径。

**Gemma4**

AMD 官方 SGLang 示例主要针对 MI300X / MI325X / MI35X，不能直接当作 395 / 495 的 SGLang 实测。

**Qwen3.8**

AMD 官方 Day-0 资料主要是 llama.cpp / Vulkan 路径，不等于 ROCm vLLM 原生支持。

**395 与 495**

两者的软件适配可以在 gfx1151 架构层面复用部分成果，但第三方 Fork 在 395 上的测试不能直接替代 495 的独立测试。

## 7. 生产部署主要风险

| 风险类别 | 具体问题 | 395 风险 | 495 风险 | 影响 |
|---|---|---|---|---|
| 框架兼容 | 上游 vLLM/SGLang 与第三方 Fork 存在差异 | 中高 | 高 | 升级、维护困难 |
| ROCm 依赖 | ROCm、PyTorch、Triton 版本耦合 | 高 | 高 | 运行异常 |
| Attention | RDNA Kernel 不覆盖所有输入形状 | 中高 | 中高 | 性能回退 |
| 量化 | AWQ、GPTQ、FP8、MXFP4 后端不同 | 高 | 高 | 模型无法加载 |
| 多模态 | Vision、图像 Token、视频算子适配 | 中高 | 高 | 多模态功能不完整 |
| 长上下文 | KV Cache、GTT、内存带宽限制 | 中高 | 中 | 并发下降 |
| 多并发 | Continuous Batching、Prefix Cache | 中 | 中高 | P95 延迟上升 |
| 双机部署 | USB4 TP、RCCL/Gloo、跨节点同步 | 高 | 高 | 通信瓶颈 |
| 稳定性 | 长时间运行、OOM、Kernel 崩溃 | 中高 | 高 | 服务中断 |
| 软件升级 | Fork 补丁与上游版本冲突 | 高 | 高 | 回归测试成本 |

### 7.1 需要重点关注的技术问题

**ROCm 软件栈**

ROCm、PyTorch、Triton 和 vLLM 之间存在较强的版本依赖关系。生产环境应固定经过验证的版本组合，不建议直接追随最新版本升级。

**Attention Kernel**

gfx1151 专用 Attention Kernel 并不意味着覆盖所有模型结构和输入形状。需要关注：

- Prefill 与 Decode 是否都使用优化 Kernel。
- 不同 Head Dimension 是否支持。
- GQA、MLA、滑动窗口 Attention 是否支持。
- 长上下文是否发生 Kernel 回退。
- 是否存在不支持的算子导致性能下降。

**量化格式**

不同推理框架对 AWQ、GPTQ、FP8、MXFP4 等格式的支持并不一致。模型可以转换成某种量化格式，不代表目标后端一定有对应的高性能 Kernel。

**多模态**

多模态模型除了文本模型本身，还需要验证 Vision Encoder、图像预处理、视觉 Token、跨模态算子及相关 Kernel。

**内存与并发**

统一内存容量较大，但内存带宽有限。多个 Agent 并发调用模型时，Prefill、Decode 和 KV Cache 访问会产生资源竞争。

因此，单请求 Decode TPS 不能代表 Agent 系统的整体服务能力。

## 8. 生产部署与采购建议

### 8.1 平台定位

| 平台 | 主要优势 | 主要限制 | 推荐用途 |
|---|---|---|---|
| Ryzen AI Max+ 395 | 128GB 统一内存、低功耗、已有社区适配 | 内存带宽有限、软件适配需要维护 | 大模型本地部署、单机 Agent 服务 |
| Ryzen AI Max+ PRO 495 | 192GB 统一内存 | 仍受内存带宽和软件成熟度限制 | 更大模型、更高精度、长上下文 |
| DGX Spark | CUDA 生态、统一内存、vLLM 支持 | 内存容量 128GB | CUDA / vLLM 推理开发 |
| RTX 5090 | 高显存带宽、高计算性能 | 32GB 显存容量 | 中小模型、高性能推理 |

### 8.2 按模型规模选择

| 使用场景 | 推荐平台 | 部署建议 |
|---|---|---|
| Qwen4 / Gemma4 量化推理 | 395 | 单机先验证 |
| Qwen3.8 27B | 395 | 优先 INT4 |
| 35B MoE Agent 服务 | 395 | vLLM / SGLang 均可评估 |
| 70B 级模型 | 495 | 先评估量化与 KV Cache |
| 100B–200B MoE | 495 | 优先单机验证 |
| 200B+ 模型 | 双机 495 | 需要专项验证 USB4 TP |
| 多 Agent 高并发 | 495 | 重点测试 KV Cache 和 P95 延迟 |

以上是基于容量和软件适配情况的选型方向，不代表这些模型规模均已经在对应平台完成生产验证。

## 9 结论
### 395/495 平台因为软件生态原因，公开的软件最新llm的支持和验证数据有限，需要本地实测验证软件兼容以及性能。
### dgx spark 使用cuda生态，生产部署和运行有一定的保证，开源生态支持和选择比较丰富。
### RTX5090 等，显存受限，多卡部署带宽受限，支持的模型参数、上下文大小受限。

## 参考资料

### AMD 官方资料

1. [AMD Qwen4 Day-0 测试](https://www.amd.com/en/developer/resources/technical-articles/2026/day-0-qwen4-35b-a3b-on-amd-ryzen-ai-max.html)
2. [AMD Ryzen AI Max+ PRO 495 产品资料](https://www.amd.com/en/products/processors/laptop/ryzen-pro/ai-max-pro-400-series/amd-ryzen-ai-max-plus-pro-495.html)
3. [ROCm Release Notes](https://rocm.docs.amd.com/en/latest/about/release-notes.html)

### vLLM / SGLang

4. [vLLM ROCm RDNA Attention](https://docs.vllm.ai/en/stable/api/vllm/v1/attention/backends/rocm_rdna_attn/)
5. [SGLang AMD GPU](https://github.com/sgl-project/sglang/blob/main/docs/docs/hardware-platforms/amd_gpu.mdx)
6. [libstrix](https://github.com/asf0/libstrix)
7. [strix-halo-sglang](https://github.com/JeremiahM37/strix-halo-sglang)
8. [vLLM-AMD](https://github.com/charlie12345/vLLM-AMD)

### 性能测试

9. [Local LLM Benchmark](https://github.com/matnum/local-llm-benchmarks)
10. [llama.cpp DGX Spark Benchmark](https://github.com/ggml-org/llama.cpp/blob/master/benches/dgx-spark/dgx-spark.md)
11. [SparkTech 模型与硬件测试报告](https://autotest.sparktech.it/docs/sparktest-models-hardware-study-en.pdf)
