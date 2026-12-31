# AMD Ryzen AI Max+ 395 部署 vLLM（ROCm）
- vllm/vllm-openai-rocm:v0.36.0
## 1. 环境说明

vLLM 是一个面向大语言模型的高性能推理和服务框架，支持通过 ROCm 在 AMD GPU/APU 上运行。

本文使用 AMD 官方提供的 ROCm vLLM Docker 镜像，在 AMD Ryzen AI Max+ 395 平台上部署 vLLM。

### 1.1 硬件环境

| 项目 | 配置 |
|---|---|
| CPU/APU | AMD Ryzen AI Max+ 395 |
| GPU 架构 | RDNA 3.5 |
| GFX 架构标识 | gfx1151 |
| GPU 类型 | 集成 GPU |
| 统一内存 | 依实际设备配置 |
| GPU 计算平台 | ROCm |

### 1.2 软件版本

| 组件 | 版本 |
|---|---|
| ROCm | 10.0.0 |
| Ubuntu | 24.04 |
| Python | 3.14 |
| PyTorch | 2.12.0 |
| vLLM | 0.27.0 |
| 部署方式 | Docker |

### 1.3 官方 Docker 镜像

```bash
rocm/vllm:rocm10.0.0_ubuntu24.04_py3.14_pytorch_2.12.0_vllm_0.27.0
```

---

## 2. AMD APU 支持列表

AMD ROCm vLLM 文档列出了以下 Ryzen APU/GPU 架构。

| 产品系列 | GFX 架构 |
|---|---|
| Ryzen AI Max+ 395 / 392 / 388 | gfx1151 |
| Ryzen AI Max PRO 490 / 485 / 390 / 385 / 380 | gfx1151 |
| Ryzen AI Max 390 / 385 | gfx1151 |
| Ryzen AI Max+ PRO 495 / 395 | gfx1151 |
| Ryzen AI 9 PRO 465 | gfx1150 |
| Ryzen AI 9 HX PRO 475 / 470 / 375 / 370 | gfx1150 |
| Ryzen AI 9 HX 475 / 470 / 375 / 370 | gfx1150 |
| Ryzen AI 9 465 / 365 | gfx1150 |
| Ryzen AI 7 PRO 450 / 350 | gfx1152 |
| Ryzen AI 7 450 / 350 / 345 | gfx1152 |
| Ryzen AI 5 PRO 440 / 340 | gfx1152 |
| Ryzen AI 5 340 / 330 | gfx1152 |
| Ryzen 9 270 / 180 | gfx1103 |
| Ryzen 7 系列 | gfx1103 |
| Ryzen 5 系列 | gfx1103 |
| Ryzen 3 系列 | gfx1103 |

**注意：** 具体支持范围以 AMD ROCm 官方兼容性矩阵和对应 vLLM 镜像说明为准。硬件出现在 ROCm 支持列表中，不代表所有 vLLM 算子和模型都已经完整支持。

---

## 3. 部署前准备

### 3.1 安装 Docker

宿主机需要安装 Docker Engine。

官方文档：

https://docs.docker.com/engine/install/

检查 Docker：

```bash
docker --version
```

检查 Docker 服务：

```bash
sudo systemctl status docker
```

### 3.2 检查 AMD GPU 设备

检查 KFD 设备：

```bash
ls -l /dev/kfd
```

检查 DRM 设备：

```bash
ls -l /dev/dri/
```

查看 GPU 信息：

```bash
ls -l /dev/dri/by-path/
```

确保当前用户具有访问 GPU 设备的权限，通常需要加入 `video` 和 `render` 用户组。

```bash
sudo usermod -aG video,render $USER
```

执行后重新登录。

---

## 4. 拉取 vLLM Docker 镜像

使用 AMD 官方 ROCm vLLM 镜像。

```bash
docker pull rocm/vllm:rocm10.0.0_ubuntu24.04_py3.14_pytorch_2.12.0_vllm_0.27.0
```

检查镜像：

```bash
docker images | grep vllm
```

---

## 5. 启动 Docker 容器

### 5.1 创建模型目录

```bash
mkdir -p ~/models
```

### 5.2 启动容器

```bash
docker run -it --rm \
    --device /dev/kfd \
    --device /dev/dri \
    --network=host \
    --ipc=host \
    --group-add=video \
    --cap-add=SYS_PTRACE \
    --security-opt seccomp=unconfined \
    -v ~/models:/app/models \
    -e HF_HOME=/app/models \
    rocm/vllm:rocm10.0.0_ubuntu24.04_py3.14_pytorch_2.12.0_vllm_0.27.0 \
    bash
```

### 5.3 Docker 参数说明

| 参数 | 作用 |
|---|---|
| `--device /dev/kfd` | 映射 ROCm KFD 计算设备 |
| `--device /dev/dri` | 映射 DRM GPU 设备 |
| `--network=host` | 使用宿主机网络 |
| `--ipc=host` | 共享宿主机 IPC 命名空间 |
| `--group-add=video` | 添加 video 用户组 |
| `--cap-add=SYS_PTRACE` | 允许进程调试和跟踪 |
| `--security-opt seccomp=unconfined` | 取消默认 seccomp 限制 |
| `-v ~/models:/app/models` | 挂载宿主机模型目录 |
| `-e HF_HOME=/app/models` | 设置 Hugging Face 缓存目录 |

---

## 6. 容器内环境验证

进入容器后，依次检查软件环境。

### 6.1 Python 版本

```bash
python --version
```

预期：

```text
Python 3.14.x
```

### 6.2 PyTorch 版本

```bash
python -c "import torch; print(torch.__version__)"
```

预期：

```text
2.12.0
```

### 6.3 检查 ROCm

```bash
python -c "import torch; print(torch.version.hip)"
```

检查 GPU 是否可用：

```bash
python -c "import torch; print(torch.cuda.is_available())"
```

注意：PyTorch ROCm 版本仍然使用 `torch.cuda` 作为 Python API 命名空间。

检查 GPU 设备：

```bash
python -c "import torch; print(torch.cuda.get_device_name(0))"
```

### 6.4 检查 vLLM

```bash
python -c "import vllm; print(vllm.__version__)"
```

预期：

```text
0.27.0
```

---

## 7. 启动 vLLM 推理服务

完成环境验证后，可以按照 vLLM 0.27 官方使用文档启动推理服务。

官方文档：

https://docs.vllm.ai/en/v0.27.0/usage/

示例：

```bash
vllm serve Qwen/Qwen3-8B \
    --host 0.0.0.0 \
    --port 8000 \
    --dtype auto \
    --trust-remote-code
```

说明：

- 模型名称仅为示例。
- 首次启动需要下载模型。
- 需要根据 395 的统一内存容量、模型量化类型和上下文长度调整参数。
- 具体模型能否运行，需要验证 ROCm 算子支持情况。

---

## 8. API 接口测试

vLLM 默认提供 OpenAI 兼容 API。

### 8.1 查看模型列表

```bash
curl http://127.0.0.1:8000/v1/models
```

### 8.2 Chat Completion 测试

```bash
curl http://127.0.0.1:8000/v1/chat/completions \
    -H "Content-Type: application/json" \
    -d '{
        "model": "Qwen/Qwen3-8B",
        "messages": [
            {
                "role": "user",
                "content": "你好，请介绍一下自己。"
            }
        ],
        "temperature": 0.7,
        "max_tokens": 256
    }'
```

---

## 9. 官方参考资料

| 文档 | 地址 |
|---|---|
| AMD ROCm vLLM 部署文档 | https://rocm.docs.amd.com/projects/install-on-linux/en/latest/install/3rd-party/vllm.html |
| vLLM 0.27 使用文档 | https://docs.vllm.ai/en/v0.27.0/usage/ |
| ROCm Docker 文档 | https://rocm.docs.amd.com/en/latest/install/docker-containers.html |
| ROCm GPU 兼容性列表 | https://rocm.docs.amd.com/en/latest/about/release-notes.html#ai-ecosystem-support |
| Docker Engine 安装 | https://docs.docker.com/engine/install/ |

---

## 10. 部署验证清单

| 验证项目 | 验证命令 | 预期结果 |
|---|---|---|
| Docker | `docker --version` | 正常输出版本 |
| KFD | `ls /dev/kfd` | 设备存在 |
| DRM | `ls /dev/dri` | GPU 设备存在 |
| Python | `python --version` | Python 3.14 |
| PyTorch | `import torch` | 2.12.0 |
| ROCm | `torch.version.hip` | 返回 HIP 版本 |
| GPU | `torch.cuda.is_available()` | True |
| vLLM | `vllm.__version__` | 0.27.0 |
| API | `curl localhost:8000/v1/models` | 返回模型列表 |

**部署目标：** 在 Ryzen AI Max+ 395（gfx1151）平台上，通过 ROCm 10.0 + PyTorch 2.12 + vLLM 0.27 构建本地大模型推理服务，并通过 OpenAI 兼容 API 对外提供服务。
