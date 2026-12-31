- Vulkan : 跨GPU API平台驱动
- RADV : Vulkan 驱动
- ROCm 是 AMD 的 GPU 通用计算软件平台
- HIP： 是 AMD 提供的 GPU 编程接口和 Runtime 它的设计目标之一是让 CUDA 程序能够比较容易地迁移到 AMD GPU

# llama.cpp ROCm 安装与运行文档

**目标硬件：** AMD Ryzen AI Max+ PRO 395（Radeon 8060S）  
**GPU 架构：** gfx1151  
**操作系统：** Ubuntu 24.04 / 26.04  
**Python：** 3.14  
**ROCm：** 10.0  
**推理框架：** llama.cpp  
**GPU Backend：** ROCm / HIP

## 1. 环境要求

| 项目 | 配置 |
|---|---|
| CPU/GPU | AMD Ryzen AI Max+ PRO 395 |
| GPU | Radeon 8060S |
| GPU Architecture | gfx1151 |
| OS | Ubuntu 24.04 / 26.04 |
| Python | 3.14 |
| ROCm | 10.0 |
| llama.cpp | ROCm 10.0 预编译版本 |

## 2. 安装系统依赖

```bash
sudo apt update

sudo apt install -y \
    libgomp1 \
    libcurl4
```

将当前用户加入 GPU 设备访问组：

```bash
sudo usermod -aG video,render $USER
```

重新登录使权限生效。

## 3. 安装 ROCm

参考 AMD ROCm 官方安装指南：

https://rocm.docs.amd.com/projects/install-on-linux/en/latest/

安装时选择：

| 配置项 | 选择 |
|---|---|
| Device family | AMD Ryzen |
| GPU | Ryzen AI Max+ PRO 395 |
| Architecture | gfx1151 |
| Use case | Compute |
| Operating system | Ubuntu |
| Installation method | pip |
| ROCm version | 10.0 |

### 3.1 创建 Python 3.14 虚拟环境

确保系统已安装 Python 3.14：

```bash
python3.14 --version
```

创建虚拟环境：

```bash
python3.14 -m venv ~/venvs/llama-rocm

source ~/venvs/llama-rocm/bin/activate

python -m pip install --upgrade pip
```

### 3.2 安装 ROCm Python Runtime

```bash
pip install "rocm[libraries,device-gfx1151]"
```

组件说明：

- `libraries`：ROCm 运行时及数学计算库。
- `device-gfx1151`：对应 GPU 架构的设备支持。
- `devel`：提供开发工具和编译文件，运行预编译 llama.cpp 不需要。

## 4. 配置 ROCm 动态库

llama.cpp 需要通过 `LD_LIBRARY_PATH` 找到 ROCm 数学计算库。

Python 3.14 对应路径：

```bash
SP=~/venvs/llama-rocm/lib/python3.14/site-packages

export LD_LIBRARY_PATH="$SP/_rocm_sdk_core/lib:$SP/_rocm_sdk_libraries/lib:$LD_LIBRARY_PATH"
```

注意：仅仅激活 Python 虚拟环境是不够的，还需要配置 `LD_LIBRARY_PATH`。

### 4.1 配置永久生效

```bash
cat >> ~/.bashrc <<'EOF'

# llama.cpp ROCm environment
SP=$HOME/venvs/llama-rocm/lib/python3.14/site-packages
export LD_LIBRARY_PATH="$SP/_rocm_sdk_core/lib:$SP/_rocm_sdk_libraries/lib:$LD_LIBRARY_PATH"
EOF

source ~/.bashrc
```

## 5. 安装 llama.cpp

AMD 不直接发布专用的 llama.cpp 二进制包，使用 llama.cpp 官方发布的 ROCm 预编译版本。

官方发布地址：

https://github.com/ggml-org/llama.cpp/releases

选择包含以下标识的版本：

```text
llama-<build>-bin-ubuntu-rocm-10.0-x64.tar.gz
```

下载示例：

```bash
wget https://github.com/ggml-org/llama.cpp/releases/download/b10864/llama-b10864-bin-ubuntu-rocm-10.0-x64.tar.gz
```

解压：

```bash
tar -xf llama-b10864-bin-ubuntu-rocm-10.0-x64.tar.gz

cd llama-b10864
```

注意：预编译包包含 llama.cpp 执行程序及 GGML 后端库，不包含 ROCm Runtime，需要单独安装。

## 6. 验证 GPU

执行：

```bash
./llama-cli --list-devices
```

预期能够看到 AMD GPU 设备，例如：

```text
Available devices:
  ROCm0: AMD Radeon Graphics (...)
```

如果没有显示 GPU：

1. 检查 ROCm 是否安装成功。
2. 检查 `LD_LIBRARY_PATH`。
3. 检查用户是否属于 `video` 和 `render` 组。

## 7. GPU 设备选择

查看设备：

```bash
./llama-cli --list-devices
```

指定 GPU：

```bash
export HIP_VISIBLE_DEVICES=0
```

多个 GPU：

```bash
export HIP_VISIBLE_DEVICES=0,1
```

也可以通过 `--device` 指定：

```bash
./llama-cli \
    -m <model>.gguf \
    -ngl 999 \
    --device ROCm0
```

## 8. 运行 Qwen4 35B 模型

使用 GGUF 格式的 Qwen4 35B 模型进行测试。

模型文件示例：

```text
Qwen4-35B-Instruct-Q4_K_M.gguf
```

注意：该文件名为运行示例，实际使用前需要确认对应模型已有兼容的 GGUF 转换版本。

### 8.1 CLI 启动

```bash
./llama-cli \
    -m /models/Qwen4-35B-Instruct-Q4_K_M.gguf \
    -ngl 999 \
    -c 32768 \
    -fa 1
```

参数说明：

| 参数 | 说明 |
|---|---|
| `-m` | GGUF 模型路径 |
| `-ngl 999` | 尽可能将模型层卸载到 GPU |
| `-c 32768` | 上下文长度 32K |
| `-fa 1` | 启用 Flash Attention |

### 8.2 启动 OpenAI 兼容 API 服务

```bash
./llama-server \
    -m /models/Qwen4-35B-Instruct-Q4_K_M.gguf \
    -ngl 999 \
    -c 32768 \
    -fa 1 \
    --host 0.0.0.0 \
    --port 8080
```

API 地址：

```text
http://127.0.0.1:8080/v1
```

测试：

```bash
curl http://127.0.0.1:8080/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "qwen4-35b",
    "messages": [
      {
        "role": "user",
        "content": "介绍一下 ROCm 和 HIP 的区别"
      }
    ],
    "temperature": 0.7
  }'
```

## 9. 性能测试

使用 `llama-bench` 测试 GPU 推理性能。

```bash
./llama-bench \
    -m /models/Qwen4-35B-Instruct-Q4_K_M.gguf \
    -p 16,32,64,128,256,512,1024 \
    -n 64,128 \
    -ngl 999
```

启用 Flash Attention：

```bash
./llama-bench \
    -m /models/Qwen4-35B-Instruct-Q4_K_M.gguf \
    -p 512 \
    -n 64 \
    -ngl 999 \
    -fa 1
```

重点关注：

| 指标 | 含义 |
|---|---|
| PP (Prompt Processing) | Prompt 处理速度 |
| TG (Token Generation) | Token 生成速度 |
| Backend | 实际运行后端 |
| ngl | GPU 卸载层数 |

确认输出中的 Backend 为 `ROCm`，而不是 `CPU`。

## 10. 安装流程汇总

```text
Ubuntu 24.04 / 26.04
        |
        v
安装系统依赖
        |
        v
配置 video / render 权限
        |
        v
安装 Python 3.14
        |
        v
创建 Python 虚拟环境
        |
        v
安装 ROCm 10.0
        |
        v
安装 rocm[libraries,device-gfx1151]
        |
        v
配置 LD_LIBRARY_PATH
        |
        v
下载 llama.cpp ROCm 预编译包
        |
        v
llama-cli --list-devices
        |
        v
下载 Qwen4 35B GGUF
        |
        v
llama-cli / llama-server
        |
        v
llama-bench 性能测试
```

## 11. 官方参考资料

- llama.cpp GitHub：https://github.com/ggml-org/llama.cpp
- llama.cpp Releases：https://github.com/ggml-org/llama.cpp/releases
- AMD ROCm 安装文档：https://rocm.docs.amd.com/projects/install-on-linux/en/latest/
- AMD ROCm 文档：https://rocm.docs.amd.com/
