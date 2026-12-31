# Ryzen AI Max+ PRO 395：llama.cpp + ROCm 测试 Qwen4

## 1. 测试环境

| 项目 | 配置 |
|---|---|
| CPU | AMD Ryzen AI Max+ PRO 395 |
| GPU | Radeon 8060S |
| GPU 架构 | gfx1151 |
| GPU 后端 | ROCm / HIP |
| ROCm | 10.0 |
| 推理框架 | llama.cpp |
| 测试模型 | Qwen4-35B-A3B |
| 模型格式 | GGUF |
| 量化 | Q4_K_M |
| 操作系统 | Ubuntu 24.04 |
| 模型目录 | `/win/models/qwen4` |

测试目标：

1. 验证 llama.cpp 是否能够在 gfx1151 上使用 HIP。
2. 验证 Qwen4-35B-A3B 是否能够正常加载。
3. 验证 Prefill 和 Decode 是否正常。
4. 比较 Docker 与本地源码编译。
5. 记录 PP、TG、内存占用和稳定性。

---

## 2. 准备工作

### 2.1 检查 GPU

```bash
rocminfo | grep gfx
```

预期能够看到：

```text
gfx1151
```

检查设备节点：

```bash
ls -l /dev/kfd
ls -l /dev/dri/
```

检查用户权限：

```bash
groups
```

确保包含：

```text
video
render
```

如果没有：

```bash
sudo usermod -aG video,render $USER
```

执行后重新登录。

### 2.2 安装系统依赖

```bash
sudo apt update

sudo apt install -y \
    build-essential \
    cmake \
    ninja-build \
    git \
    curl \
    wget \
    libgomp1 \
    libcurl4 \
    pkg-config \
    python3 \
    python3-venv
```

### 2.3 检查 ROCm 工具链

```bash
which hipconfig
which hipcc

hipconfig --version
hipconfig -R
hipconfig -l
```

注意：运行 llama.cpp 只需要 ROCm 运行时；本地源码编译还需要 HIP 编译器、开发头文件和相关开发库。

---

## 3. 下载 Qwen4 GGUF 模型

官方仓库：

https://huggingface.co/ggml-org/Qwen4-35B-A3B-GGUF

使用国内 Hugging Face 镜像：

### 3.1 安装下载工具

建议使用独立 Python 环境：

```bash
python3 -m venv ~/venvs/hf

source ~/venvs/hf/bin/activate

pip install -U huggingface_hub
```

### 3.2 设置国内镜像

```bash
export HF_ENDPOINT=https://hf-mirror.com
```

### 3.3 下载 Q4_K_M

```bash
MODEL_DIR=/win/models/qwen4

mkdir -p "$MODEL_DIR"

hf download ggml-org/Qwen4-35B-A3B-GGUF \
    --include "Qwen4-35B-A3B-Q4_K_M-*.gguf" \
    --local-dir "$MODEL_DIR"
```

如果 Xet 下载出现兼容问题，可以尝试：

```bash
export HF_HUB_DISABLE_XET=1
```

### 3.4 检查模型文件

```bash
ls -lh /win/models/qwen4/

du -sh /win/models/qwen4/
```

Q4_K_M 是三个分片：

```text
Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf
Qwen4-35B-A3B-Q4_K_M-00002-of-00003.gguf
Qwen4-35B-A3B-Q4_K_M-00003-of-00003.gguf
```

三个文件必须放在同一目录。

后续启动时，`-m` 指向第一个分片即可。

---

# 4. 方案一：Docker ROCm 测试

优先采用该方案，减少本地编译环境带来的干扰。

官方 Docker 镜像：

```text
ghcr.io/ggml-org/llama.cpp:server-rocm
ghcr.io/ggml-org/llama.cpp:full-rocm
ghcr.io/ggml-org/llama.cpp:light-rocm
```

镜像用途：

| 镜像 | 用途 |
|---|---|
| server-rocm | llama-server 服务端 |
| full-rocm | CLI、Server、Benchmark 等完整工具 |
| light-rocm | 精简 CLI |

建议先使用 `server-rocm`。

## 4.1 拉取镜像

```bash
docker pull ghcr.io/ggml-org/llama.cpp:server-rocm
```

如果后续需要执行 `llama-bench`：

```bash
docker pull ghcr.io/ggml-org/llama.cpp:full-rocm
```

注意：使用的镜像必须包含 Qwen4 架构支持。不要默认认为任意历史版本都支持 Qwen4。

## 4.2 检查镜像

```bash
docker image inspect \
    ghcr.io/ggml-org/llama.cpp:server-rocm \
    --format '{{.Os}}/{{.Architecture}}'
```

预期：

```text
linux/amd64
```

检查宿主机设备：

```bash
ls -l /dev/kfd /dev/dri
```

## 4.3 启动 Qwen4 Server

```bash
docker run --rm \
    --name qwen4-rocm \
    --device=/dev/kfd \
    --device=/dev/dri \
    --group-add video \
    --group-add render \
    --ipc=host \
    -v /win/models/qwen4:/models \
    -p 8080:8080 \
    ghcr.io/ggml-org/llama.cpp:server-rocm \
    -m /models/Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf \
    -ngl 999 \
    -c 8192 \
    --host 0.0.0.0 \
    --port 8080
```

注意：

- `/win/models/qwen4` 是宿主机模型目录。
- `/models` 是容器内模型目录。
- `-ngl 999` 尝试将所有模型层卸载到 GPU。
- `-c 8192` 设置 Context 为 8192。
- 如果容器启动失败，先查看错误日志，不要直接认定是模型不支持。

## 4.4 查看服务状态

访问：

```text
http://127.0.0.1:8080/health
```

查看模型信息：

```bash
curl http://127.0.0.1:8080/v1/models
```

## 4.5 测试推理

```bash
curl http://127.0.0.1:8080/v1/chat/completions \
    -H "Content-Type: application/json" \
    -d '{
      "model": "qwen4",
      "messages": [
        {
          "role": "user",
          "content": "介绍一下你自己，并解释 MoE 模型的工作原理。"
        }
      ],
      "temperature": 0.6,
      "max_tokens": 512
    }'
```

观察：

1. 模型是否成功加载。
2. 是否发生 GPU page fault。
3. 是否能够正常生成中文。
4. 是否出现乱码、重复输出或异常终止。

---

# 5. 方案二：本地源码编译 HIP

Docker 验证后，再进行源码编译。

这样可以排除容器镜像版本和编译参数的影响，也方便后续调试 HIP 算子。

## 5.1 获取 llama.cpp 源码

```bash
cd /win

git clone https://github.com/ggml-org/llama.cpp.git

cd llama.cpp
```

查看当前版本：

```bash
git log -1 --oneline
git rev-parse HEAD
```

要求：

- 使用包含 Qwen4 支持的版本。
- 不要使用 b10864。
- 建议使用包含 Qwen4 支持的较新稳定提交。
- 为了复现实验，记录实际 commit SHA。

## 5.2 检查 HIP 编译环境

```bash
hipconfig -R
hipconfig -l

which hipconfig
which hipcc
```

如果使用 AMD Python ROCm SDK：

```bash
python -m pip install \
    "rocm[libraries,devel]==10.0.0"
```

注意：以上是 ROCm Python SDK 的安装方式，需要使用 AMD 对应的包索引和支持的 Python 版本。不要在已经配置好的系统 ROCm 环境中盲目重复安装。

确保以下开发组件可用：

- HIP runtime
- HIP compiler
- ROCm device libraries
- HIP CMake 配置
- rocBLAS 等依赖

## 5.3 配置 HIP 编译

针对 395，指定：

```text
gfx1151
```

执行：

```bash
cd /win/llama.cpp

HIPCXX="$(hipconfig -l)/clang" \
HIP_PATH="$(hipconfig -R)" \
cmake -S . -B build-hip \
    -DCMAKE_BUILD_TYPE=Release \
    -DGGML_HIP=ON \
    -DGPU_TARGETS=gfx1151
```

如果当前 ROCm SDK 的 CMake 配置要求显式指定 HIP 编译器，可以根据安装路径增加：

```bash
-DCMAKE_HIP_COMPILER="$(hipconfig -l)/clang"
```

## 5.4 编译

```bash
cmake --build build-hip \
    --config Release \
    -j 16
```

如果编译成功，主要程序位于：

```text
build-hip/bin/
```

检查：

```bash
ls -lh build-hip/bin/
```

## 5.5 验证 GPU 识别

```bash
./build-hip/bin/llama-cli --version

./build-hip/bin/llama-cli --list-devices
```

预期看到类似：

```text
Available devices:

ROCm0: AMD Radeon 8060S Graphics
```

如果只识别 CPU，不能继续进行 GPU 性能测试，需要先排查 HIP 后端和设备访问问题。

## 5.6 本地运行 Qwen4

```bash
./build-hip/bin/llama-cli \
    -m /win/models/qwen4/Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf \
    -ngl 999 \
    -c 8192 \
    -p "介绍一下你自己，并解释 MoE 模型的工作原理。"
```

如果希望交互式测试：

```bash
./build-hip/bin/llama-cli \
    -m /win/models/qwen4/Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf \
    -ngl 999 \
    -c 8192 \
    -i
```

---

# 6. 性能测试

分别测试 Docker 和本地编译版本。

## 6.1 Docker Benchmark

使用完整镜像：

```bash
docker pull ghcr.io/ggml-org/llama.cpp:full-rocm
```

运行 Benchmark：

```bash
docker run --rm \
    --device=/dev/kfd \
    --device=/dev/dri \
    --group-add video \
    --group-add render \
    -v /win/models/qwen4:/models \
    ghcr.io/ggml-org/llama.cpp:full-rocm \
    llama-bench \
    -m /models/Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf \
    -ngl 999 \
    -p 512 \
    -n 128
```

如果该镜像入口点不是直接执行 `llama-bench`，先检查容器中的可执行文件和入口点，再调整命令。

## 6.2 本地 Benchmark

```bash
./build-hip/bin/llama-bench \
    -m /win/models/qwen4/Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf \
    -ngl 999 \
    -p 512 \
    -n 128
```

多组测试：

```bash
./build-hip/bin/llama-bench \
    -m /win/models/qwen4/Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf \
    -ngl 999 \
    -p 128,512,1024 \
    -n 64,128
```

## 6.3 监控 GPU

另开终端：

```bash
watch -n 1 rocm-smi
```

如果系统使用新版 AMD SMI：

```bash
amd-smi monitor
```

观察：

- GPU 使用率
- GPU 温度
- GPU 功耗
- GPU 内存/共享内存
- 推理期间的内存变化

---

# 7. gfx1151 特殊注意事项

## 7.1 不要默认开启 Unified Memory 环境变量

第一轮测试时，不要设置：

```bash
GGML_CUDA_ENABLE_UNIFIED_MEMORY=1
```

也不要把它设置为 `0` 后认为等价于完全没有设置。

原因：社区在 gfx1151 上报告过 Qwen4 等模型使用该变量时出现输出异常。

建议检查：

```bash
env | grep GGML_CUDA_ENABLE_UNIFIED_MEMORY
```

如果存在：

```bash
unset GGML_CUDA_ENABLE_UNIFIED_MEMORY
```

Docker 测试也不要主动传递该变量。

## 7.2 HIP 输出异常排查

如果出现：

- 输出乱码
- 输出重复
- GPU page fault
- Prefill 成功但 Decode 异常

可以尝试诊断：

```bash
HIP_LAUNCH_BLOCKING=1 \
./build-hip/bin/llama-cli \
    -m /win/models/qwen4/Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf \
    -ngl 999 \
    -c 4096 \
    -p "请用中文介绍一下自己。"
```

注意：

`HIP_LAUNCH_BLOCKING=1` 会改变 HIP 异步执行行为，可能影响性能。它只用于定位问题，不应该作为正式性能测试参数。

## 7.3 显存和统一内存

Q4_K_M 模型文件总大小约 32.9GB。

395 使用统一内存架构，模型权重、KV Cache、计算缓冲区和系统内存需要共同考虑。

不要仅凭模型文件大小判断是否能够运行。

建议先从：

```text
Context = 4096
GPU Layers = 999
Flash Attention = 默认
```

开始，再逐步增加 Context。

---

# 8. Docker 和源码编译对比

| 测试项目 | Docker ROCm | 本地 HIP 编译 |
|---|---|---|
| 部署复杂度 | 低 | 较高 |
| 编译环境 | 镜像内提供 | 本机提供 |
| HIP 后端 | 预编译 | 本地编译 |
| Qwen4 架构 | 取决于镜像版本 | 取决于源码版本 |
| 方便调试源码 | 不方便 | 方便 |
| 适合性能测试 | 是 | 是 |
| 适合研究 HIP 算子 | 不方便 | 是 |

注意：Docker 和源码编译如果使用不同 commit、不同编译选项或不同 ROCm 版本，性能数据不能直接作为严格对照。

---

# 9. 测试记录表

每次测试记录以下信息：

| 项目 | 测试结果 |
|---|---|
| CPU | Ryzen AI Max+ PRO 395 |
| GPU | Radeon 8060S |
| GPU Arch | gfx1151 |
| ROCm | 10.0 |
| llama.cpp commit | 待填写 |
| 运行方式 | Docker / Source |
| Docker image tag | 待填写 |
| 模型 | Qwen4-35B-A3B |
| 量化 | Q4_K_M |
| Context | 4096 / 8192 |
| GPU Layers | 999 |
| Flash Attention | 待填写 |
| 模型加载 | 成功 / 失败 |
| GPU 识别 | 成功 / 失败 |
| Prefill | 待填写 tok/s |
| Decode | 待填写 tok/s |
| 内存占用 | 待填写 |
| 输出正确性 | 正常 / 异常 |
| 稳定性 | 待填写 |

---

# 10. 推荐测试顺序

```text
1. 检查 ROCm 10.0
       |
2. 确认 gfx1151
       |
3. 下载 Qwen4 Q4_K_M
       |
4. Docker server-rocm
       |
5. 验证模型加载和推理
       |
6. Docker full-rocm
       |
7. 执行 llama-bench
       |
8. 本地源码编译 HIP
       |
9. 验证 GPU 识别
       |
10. 本地 Qwen4 推理
       |
11. 执行 llama-bench
       |
12. 比较 Docker 和源码编译结果
```

第一阶段的通过标准：

- llama.cpp 能识别 gfx1151。
- Qwen4 GGUF 能够正常加载。
- 模型能够完成 Prefill。
- 模型能够连续 Decode。
- 中文输出正常。
- 没有 GPU page fault 或异常退出。

---

## 11. 官方参考资料

1. llama.cpp HIP 编译文档  
   https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md

2. llama.cpp Docker 文档  
   https://github.com/ggml-org/llama.cpp/blob/master/docs/docker.md

3. llama.cpp GitHub Releases  
   https://github.com/ggml-org/llama.cpp/releases

4. AMD ROCm llama.cpp 文档  
   https://rocm.docs.amd.com/projects/ai-ecosystem/en/latest/inference/llamacpp.html

5. AMD Ryzen AI Max+ 395 llama.cpp 编译示例  
   https://www.amd.com/en/developer/resources/technical-articles/2026/how-to-run-a-one-trillion-parameter-llm-locally-an-amd.html

6. gfx1151 HIP / Vulkan 对比测试  
   https://github.com/ggml-org/llama.cpp/issues/34688

7. Qwen4 GGUF 模型仓库  
   https://huggingface.co/ggml-org/Qwen4-35B-A3B-GGUF

8. Hugging Face 国内镜像  
   https://hf-mirror.com

---

## 12. 最终测试目标

本次测试不是单纯验证模型能否启动，而是验证：

**Ryzen AI Max+ PRO 395 + ROCm 10.0 + llama.cpp + Qwen4-35B-A3B**

需要得到三个结论：

1. **兼容性**：gfx1151 能否稳定运行 Qwen4。
2. **性能**：HIP 后端的 PP、TG 分别达到多少。
3. **稳定性**：长上下文和持续生成是否发生异常。

完成 ROCm 测试后，再使用 Vulkan / RADV 运行相同模型、相同量化、相同 Context，建立两个后端的性能对照。
