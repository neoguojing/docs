# 本地大模型部署硬件与性能对比

## 1. 核心硬件参数对比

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

## 2. 新一代模型显存规划表

单位：GB。以下为模型部署容量估算，包含参数权重、KV Cache 和其他运行开销。

| 模型 | 上下文 | 量化类型 | 参数显存 | KV Cache | 其他显存 | 总显存 |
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

## 3. 公开实测性能汇总

### 3.1 Qwen4-35B-A3B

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

### 3.2 GPT-OSS-120B MXFP4

公开测试结果：

| 平台 | 推理框架 | Decode |
|---|---|---:|
| Ryzen AI Max+ 395 | llama.cpp Vulkan | 55.3 tok/s |
| Ryzen AI Max+ 395 | llama.cpp ROCm | 约 50.9 tok/s |
| DGX Spark / GB10 | llama.cpp CUDA | 约 55–59 tok/s |
| DGX Spark / GB10 | vLLM 0.26.1rc1 | 约 60.7 tok/s |
| DGX Spark / GB10 | Ollama | 约 42.1 tok/s |

### 3.3 其他模型实测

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

### 3.4 综合实测结论

- 395 与 495 在 Qwen4-35B-A3B 测试中的普通 Decode 性能接近。
- 395 运行 GPT-OSS-120B MXFP4 可以达到约 55 tok/s。
- DGX Spark 的 GPT-OSS-120B 在 vLLM 测试中约 60.7 tok/s。
- AMD 平台的 ROCm 与 Vulkan 性能差异需要结合具体模型评估。
- MTP、DFlash2 等推测解码结果不能与普通 Decode 直接比较。

## 4. 最终选型结论

| 平台 | 主要优势 | 主要限制 | 推荐用途 |
|---|---|---|---|
| Ryzen AI Max+ 395 | 128GB 统一内存、低功耗 | 内存带宽有限、软件适配 | 大模型本地部署 |
| Ryzen AI Max+ PRO 495 | 192GB 统一内存 | 仍受内存带宽限制 | 更大模型、更高精度、长上下文 |
| DGX Spark | CUDA 生态、统一内存 | 内存容量 128GB | vLLM、CUDA 推理 |
| RTX 5090 | 高显存带宽、高计算性能 | 32GB 显存容量 | 中小模型、高性能推理 |

**最终建议：**

- 预算和容量优先：Ryzen AI Max+ 395。
- 追求更大模型容量和上下文：Ryzen AI Max+ PRO 495。
- 需要 CUDA / vLLM 生态：DGX Spark。
- 追求单卡推理速度：RTX 5090。

对于本地 Agent 系统，优先关注模型实际能力、长上下文性能、并发吞吐量和工具调用稳定性，而不只是单请求 Decode TPS。

## 5. 参考资料

1. AMD Qwen4 Day-0 测试：  
   https://www.amd.com/en/developer/resources/technical-articles/2026/day-0-qwen4-35b-a3b-on-amd-ryzen-ai-max.html

2. AMD Ryzen AI Max+ PRO 495：  
   https://www.amd.com/en/products/processors/laptop/ryzen-pro/ai-max-pro-400-series/amd-ryzen-ai-max-plus-pro-495.html

3. Local LLM Benchmark：  
   https://github.com/matnum/local-llm-benchmarks

4. llama.cpp DGX Spark Benchmark：  
   https://github.com/ggml-org/llama.cpp/blob/master/benches/dgx-spark/dgx-spark.md

5. SparkTech 模型与硬件测试报告：  
   https://autotest.sparktech.it/docs/sparktest-models-hardware-study-en.pdf

