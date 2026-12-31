# AMD ROCm 10.0.0 安装指南

## 1. 环境说明

本文介绍在 AMD Ryzen AI Max+ PRO 395 平台上安装 ROCm 10.0.0。

### 1.1 硬件与软件环境

| 项目 | 配置 |
|---|---|
| CPU/APU | AMD Ryzen AI Max+ PRO 395 |
| GPU | Radeon 8060S |
| GPU Architecture | gfx1151 |
| GPU 类型 | Integrated GPU |
| 操作系统 | Ubuntu 24.04 |
| ROCm 版本 | 10.0.0 |
| 安装方式 | APT 软件包管理 |

### 1.2 安装方式

采用 AMD 官方 APT Repository 安装方式。

优点：

- 通过 apt 管理 ROCm 软件包。
- 支持系统级安装和版本管理。
- 支持 apt upgrade 和 autoremove。
- 方便后续安装 PyTorch、HIP、ROCm 开发工具。

---

## 2. 安装前准备

### 2.1 更新系统

```bash
sudo apt update
sudo apt upgrade -y
```

### 2.2 安装 OEM Kernel

Ryzen APU（gfx1150、gfx1151、gfx1152、gfx1153 和 gfx1103）在 Ubuntu 24.04 上需要 OEM Kernel 6.14。

执行：

```bash
sudo apt update
sudo apt install -y linux-oem-24.04d
```

安装完成后重启：

```bash
sudo reboot
```

### 2.3 检查 Kernel 版本

重启后执行：

```bash
uname -r
```

确认当前运行的是 OEM Kernel 6.14 系列。

### 2.4 安装额外依赖

安装 ROCm 部分工具需要的系统库：

```bash
sudo apt install -y libatomic1 libquadmath0
```

---

## 3. 配置 GPU 访问权限

ROCm 通过 Linux 的 `render` 和 `video` 用户组管理 GPU 访问权限。

将当前用户添加到对应用户组：

```bash
sudo usermod -a -G render,video $LOGNAME
```

检查用户组：

```bash
groups
```

预期包含：

```text
render video
```

注意：用户组变更后需要重新登录或重启系统才能完全生效。

```bash
sudo reboot
```

---

## 4. 安装 ROCm 10.0.0

### 4.1 检查旧版本

如果之前安装过 ROCm 7.2.4 或更早版本，需要先卸载旧版本，再安装 ROCm 10.0.0。

### 4.2 注册 AMD ROCm 软件源

创建 APT Keyrings 目录：

```bash
sudo mkdir --parents --mode=0755 /etc/apt/keyrings
```

下载 AMD ROCm 官方 GPG Key：

```bash
wget https://stable.repo.amd.com/rocm/gpg/packages.gpg -O - | \
    gpg --dearmor | \
    sudo tee /etc/apt/keyrings/amdrocm.gpg > /dev/null
```

创建 ROCm 软件源配置：

```bash
sudo tee /etc/apt/sources.list.d/amdrocm-stable.sources << EOF
X-Repo-Id: amdrocm-stable
Types: deb
URIs: https://stable.repo.amd.com/rocm/core/packages/ubuntu2404/
Suites: stable
Components: main
Architectures: amd64
Signed-By: /etc/apt/keyrings/amdrocm.gpg
Enabled: yes
EOF
```

更新软件源：

```bash
sudo apt update
```

### 4.3 安装 ROCm 10.0.0

针对 Ryzen AI Max+ PRO 395（gfx1151），安装对应的 ROCm Meta Package：

```bash
sudo apt install -y amdrocm10.0-gfx1151
```

该软件包包含：

- ROCm Runtime
- ROCm Libraries
- GPU System Control
- GPU Monitoring Tools
- ROCm 基础运行环境

---

## 5. ROCm Meta Packages

AMD 提供不同的 Meta Package，可以根据实际使用场景选择。

| 软件包 | 类型 | 用途 |
|---|---|---|
| `amdrocm10.0-gfx1151` | ROCm Base | 基础运行环境 |
| `amdrocm-core-dev10.0-gfx1151` | Developer Essentials | ROCm 开发环境 |
| `amdrocm-developer-tools10.0` | ROCm Profiler | 性能分析工具 |
| `amdrocm-opencl10.0` | ROCm OpenCL | OpenCL 运行环境 |
| `amdrocm-core-sdk10.0-gfx1151` | Full Suite | 完整 ROCm SDK |

### 5.1 不同使用场景

| 使用场景 | 推荐软件包 |
|---|---|
| 运行 llama.cpp | ROCm Base |
| 运行 HIP 应用 | ROCm Base |
| 编译 HIP 程序 | Developer Essentials |
| 开发 ROCm 应用 | Full Suite |
| 性能分析 | Developer Tools |
| OpenCL 应用 | OpenCL |

如果只用于本地大模型推理，建议先安装：

```bash
sudo apt install -y amdrocm10.0-gfx1151
```

后续根据开发需求补充 SDK。

---

## 6. 安装验证

安装完成后，需要验证 GPU 驱动、ROCm Runtime 和 GPU 设备是否正常。

### 6.1 验证 GPU 识别

执行：

```bash
rocminfo
```

重点检查：

- 是否能够识别 AMD GPU。
- GPU Agent 是否正常显示。
- GPU Architecture 是否为 gfx1151。
- HSA Runtime 是否正常初始化。

可以过滤关键字段：

```bash
rocminfo | grep -E 'Name:|Marketing Name:|gfx'
```

### 6.2 验证 AMD SMI

执行：

```bash
amd-smi version
```

查看 GPU 状态：

```bash
amd-smi
```

### 6.3 验证设备节点

执行：

```bash
ls -l /dev/kfd
ls -l /dev/dri/
```

重点关注：

| 设备节点 | 作用 |
|---|---|
| `/dev/kfd` | AMD GPU 计算接口 |
| `/dev/dri/renderD*` | DRM GPU 渲染节点 |

### 6.4 验证用户权限

```bash
id
```

确认当前用户包含：

```text
render
video
```

---

## 7. 卸载 ROCm

如果需要卸载 ROCm 10.0.0：

### 7.1 卸载 ROCm 软件包

```bash
sudo apt autoremove amdrocm10.0-gfx1151
```

如果额外安装了 Developer Essentials、Full Suite 等软件包，也需要根据实际安装情况卸载。

### 7.2 删除 ROCm 软件源

```bash
sudo rm -f /etc/apt/sources.list.d/amdrocm-stable.sources
```

### 7.3 清理 APT 缓存

```bash
sudo rm -rf /var/cache/apt/*
sudo apt clean
sudo apt update
```

注意：不要随意删除其他应用仍在使用的 ROCm 共享库或系统依赖。

---

## 8. 安装完成后的下一步

ROCm 安装完成后，可以继续部署本地大模型推理环境。

建议按照以下顺序进行：

```text
Ubuntu 24.04
    |
    v
OEM Kernel 6.14
    |
    v
AMD GPU Driver
    |
    v
ROCm 10.0.0
    |
    +---- rocminfo
    |
    +---- amd-smi
    |
    v
HIP Runtime
    |
    +---- llama.cpp
    |
    +---- PyTorch ROCm
    |
    +---- vLLM ROCm
    |
    v
大模型推理性能测试
```

### 8.1 后续测试方向

| 测试项目 | 测试目标 |
|---|---|
| ROCm | 验证 GPU Runtime |
| HIP | 验证 HIP 编译与执行 |
| llama.cpp | 测试 GGUF 模型推理 |
| PyTorch | 验证 CUDA 兼容接口及 ROCm 后端 |
| vLLM | 验证模型加载和推理 |
| Ollama | 验证本地模型部署 |

---

## 9. 官方参考文档

- [AMD ROCm 10.0.0 Installation Guide](https://rocm.docs.amd.com/projects/install-on-linux/en/latest/)
- [ROCm Compatibility Matrix](https://rocm.docs.amd.com/projects/install-on-linux/en/latest/reference/system-requirements.html)
- [ROCm Release Notes](https://rocm.docs.amd.com/en/latest/about/release-notes.html)
- [TheRock Supported GPUs](https://github.com/ROCm/TheRock)
