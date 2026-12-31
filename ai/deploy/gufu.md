# Gufo 在 AMD Ryzen AI Max+ PRO 395 上部署指南

## 1. 环境信息

| 项目 | 配置 |
|---|---|
| CPU | AMD Ryzen AI Max+ PRO 395 |
| GPU | Radeon 8060S |
| GPU 架构 | gfx1151 |
| NPU | XDNA 2 |
| 系统内存 | 128GB |
| 操作系统 | Ubuntu Linux |
| Kernel | 6.18.4+ |
| linux-firmware | 20260110+ |
| ROCm | 10.1 |
| 容器 | Docker |
| Gufo | 0.46.0 |
| 模型 | Qwen4-35B-A3B-Q4 |
| 模型格式 | GGUF |

部署目标：

- 使用 Gufo Runtime Docker 镜像。
- 使用 AMD GPU 进行模型推理。
- 使用 GTT 映射系统内存。
- 提供 OpenAI 兼容 API。
- 后续可选启用 XDNA NPU。

---

# 2. Host 主机准备

## 2.1 BIOS 配置

进入 BIOS，设置：

| 参数 | 配置 |
|---|---|
| UMA Frame Buffer | 512 MiB |
| GPU Dedicated Memory | 最小值 |

GPU 使用系统内存通过 GTT 动态映射，不需要在 BIOS 中预留大量显存。

## 2.2 检查 Kernel

```bash
uname -r
```

要求：

```text
Linux Kernel >= 6.18.4
```

## 2.3 检查 Firmware

```bash
sudo dmesg | grep -i firmware
```

要求：

```text
linux-firmware >= 20260110
```

官方参考：

https://github.com/gufo-org/toolboxes/blob/main/docs/host-configuration.md

## 2.4 配置 GPU 设备权限

```bash
sudo usermod -aG video,render "$USER"
```

重新登录或者重启。

检查设备：

```bash
ls -l /dev/kfd
ls -l /dev/dri/renderD*
ls -l /dev/accel/accel0
```

设备说明：

| 设备 | 作用 |
|---|---|
| /dev/kfd | AMD GPU 计算接口 |
| /dev/dri/renderD* | GPU Render 设备 |
| /dev/accel/accel0 | XDNA NPU 设备 |

如果暂时不测试 NPU，后续 Docker 启动时可以不映射 `/dev/accel/accel0`。

## 2.5 配置 GTT

GTT 是 GPU 可以映射使用的系统内存。

建议将系统内存减去 4GiB 后分配给 GTT。

查看当前系统内存：

```bash
awk '/^MemTotal:/ {print $2 " kB"}' /proc/meminfo
```

自动计算参数：

```bash
gtt=$(( $(awk '/^MemTotal:/ {print $2}' /proc/meminfo) / 1024 - 4096 ))

echo "amdgpu.gttsize=$gtt ttm.pages_limit=$(( gtt * 256 ))"
```

复制输出的参数。

例如：

```text
amdgpu.gttsize=121539 ttm.pages_limit=31113984
```

注意：以上是 MemTotal 为 125635 MiB 时的示例值，实际以当前机器输出为准。

## 2.6 配置 GRUB

```bash
sudo nano /etc/default/grub
```

找到：

```bash
GRUB_CMDLINE_LINUX_DEFAULT="quiet splash"
```

追加 GTT 参数，例如：

```bash
GRUB_CMDLINE_LINUX_DEFAULT="quiet splash amdgpu.gttsize=121539 ttm.pages_limit=31113984"
```

保存后更新：

```bash
sudo update-grub
```

重启：

```bash
sudo reboot
```

## 2.7 验证 GTT

```bash
cat /proc/cmdline

cat /sys/class/drm/card*/device/mem_info_vram_total

cat /sys/class/drm/card*/device/mem_info_gtt_total
```

预期：

```text
VRAM = 536870912 Bytes
GTT = MemTotal - 4GiB
```

## 2.8 配置 Locked Memory

允许进程锁定 Host Memory。

```bash
sudo mkdir -p /etc/security/limits.d

sudo tee /etc/security/limits.d/99-gufo.conf <<'EOF'
* soft memlock unlimited
* hard memlock unlimited
EOF
```

重新登录后检查：

```bash
ulimit -l
```

预期：

```text
unlimited
```

Docker 容器也需要配置：

```bash
--ulimit memlock=-1:-1
```

## 2.9 NPU 电源配置（可选）

如果后续使用 NPU：

```bash
echo on | sudo tee /sys/class/accel/accel0/device/power/control
```

检查：

```bash
cat /sys/class/accel/accel0/device/power/control
```

预期：

```text
on
```

该设置重启后失效。

注意：部分 Strix Halo 主机在 GPU 和 NPU 同时高负载时可能发生系统挂起。初期建议仅测试 GPU。

---

# 3. 安装 Docker

按照 Docker 官方 Ubuntu 安装文档安装 Docker Engine：

https://docs.docker.com/engine/install/ubuntu/

验证：

```bash
docker --version

docker info
```

确保 Docker Engine 正常运行。

---

# 4. 拉取 Gufo Runtime

使用 Gufo 官方 Runtime 镜像。

```bash
docker pull ghcr.io/gufo-org/toolboxes/gufo-runtime:0.46.0
```

查看镜像：

```bash
docker images | grep gufo
```

也可以使用 latest：

```bash
docker pull ghcr.io/gufo-org/toolboxes/gufo-runtime:latest
```

建议正式测试固定使用 0.46.0，避免镜像更新影响测试结果。

---

# 5. 创建模型目录

Gufo 默认数据目录：

```text
/home/gufo/.local/share/gufo
```

Host 创建持久化目录：

```bash
mkdir -p ~/.local/share/gufo/models

sudo chown -R 1000:1000 ~/.local/share/gufo
```

目录结构：

```text
~/.local/share/gufo/
└── models/
```

该目录保存模型和扩展模块。

模型下载后不会因为删除 Docker 容器而丢失。

---

# 6. 配置 Docker GPU 权限

Docker 不使用 Podman 的 `--group-add keep-groups`。

需要将 Host 设备对应的数字 GID 传递给容器。

执行：

```bash
GPU_GID=$(stat -c '%g' /dev/kfd)

RENDER_GID=$(stat -c '%g' /dev/dri/renderD128)

echo "GPU_GID=$GPU_GID"
echo "RENDER_GID=$RENDER_GID"
```

如果 Render 节点不是 renderD128，修改为实际节点。

检查：

```bash
stat -c '%n %g' /dev/kfd /dev/dri/renderD128
```

---

# 7. Gufo Diagnose

在下载模型之前，先检查容器能否访问 GPU。

```bash
docker run --rm -it \
  --device /dev/kfd \
  --device /dev/dri \
  --group-add "$GPU_GID" \
  --group-add "$RENDER_GID" \
  --ulimit memlock=-1:-1 \
  ghcr.io/gufo-org/toolboxes/gufo-runtime:0.46.0 \
  gufo diagnose
```

重点检查：

| 检查项目 | 预期 |
|---|---|
| GPU | 正常识别 |
| ROCm | 正常 |
| GTT | 接近 MemTotal - 4GiB |
| VRAM | 512 MiB |
| Memory Pinning | 正常 |
| MEMLOCK | 正常 |

如果出现：

```text
cannot pin host memory
```

检查：

```bash
ulimit -l

sysctl kernel.io_uring_disabled
```

预期：

```text
unlimited
```

以及：

```text
kernel.io_uring_disabled = 0
```

如果 Host 正常，但容器不能锁定内存，检查 Docker 默认 seccomp profile 是否阻止：

```text
io_uring_setup
io_uring_register
```

必要时使用允许这两个系统调用的自定义 seccomp profile。

故障排查：

https://gufo.blog/docs/0.46.0/troubleshooting

---

# 8. 部署 Qwen4-35B-A3B-Q4

## 8.1 启动模型

执行：

```bash
docker run --rm -it \
  --name gufo-qwen4 \
  --device /dev/kfd \
  --device /dev/dri \
  --group-add "$GPU_GID" \
  --group-add "$RENDER_GID" \
  --ulimit memlock=-1:-1 \
  -p 8080:8080 \
  -v ~/.local/share/gufo:/home/gufo/.local/share/gufo \
  ghcr.io/gufo-org/toolboxes/gufo-runtime:0.46.0 \
  gufo serve --host 0.0.0.0 --port 8080 llm \
    --model qwen4-35b-a3b-q4
```

首次启动自动下载：

1. Qwen4-35B-A3B Q4 模型。
2. Image Projector。
3. DFlash2 Drafter。

Q4 模型所需磁盘空间约 38GB。

等待模型下载和初始化完成。

## 8.2 Q8 模型

如果要测试 Q8：

```bash
--model qwen4-35b-a3b-q8
```

Q8 模型需要约 65GB 磁盘空间，生成速度约为 Q4 的一半。

## 8.3 Speculative Decoding

默认使用 DFlash2。

测试 MTP：

```bash
gufo serve llm \
  --model qwen4-35b-a3b-q4 \
  --speculative mtp
```

测试 AR：

```bash
gufo serve llm \
  --model qwen4-35b-a3b-q4 \
  --speculative off
```

三种模式：

| 模式 | 说明 |
|---|---|
| DFlash2 | 外部 Drafter |
| MTP | 模型自身多 Token 预测 |
| AR | 普通自回归生成 |

注意：上面两条命令适合直接安装运行 Gufo 的场景。如果在 Docker 中测试，需要把对应参数追加到 Docker 命令末尾，保持相同的设备、卷和端口配置。

---

# 9. API 测试

## 9.1 查看模型

```bash
curl http://127.0.0.1:8080/v1/models
```

## 9.2 Chat Completions

```bash
curl http://127.0.0.1:8080/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "qwen4-35b-a3b-q4",
    "messages": [
      {
        "role": "user",
        "content": "介绍一下 AMD Strix Halo 架构"
      }
    ],
    "temperature": 0.7,
    "max_tokens": 512
  }'
```

## 9.3 Python SDK

安装：

```bash
pip install openai
```

测试：

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://127.0.0.1:8080/v1",
    api_key="EMPTY",
)

response = client.chat.completions.create(
    model="qwen4-35b-a3b-q4",
    messages=[
        {
            "role": "user",
            "content": "Explain AMD Strix Halo architecture."
        }
    ],
    max_tokens=512,
)

print(response.choices[0].message.content)
```

---

# 10. Docker 后台运行

如果希望 Gufo 长期运行：

```bash
docker run -d \
  --name gufo-qwen4 \
  --restart unless-stopped \
  --device /dev/kfd \
  --device /dev/dri \
  --group-add "$GPU_GID" \
  --group-add "$RENDER_GID" \
  --ulimit memlock=-1:-1 \
  -p 8080:8080 \
  -v ~/.local/share/gufo:/home/gufo/.local/share/gufo \
  ghcr.io/gufo-org/toolboxes/gufo-runtime:0.46.0 \
  gufo serve --host 0.0.0.0 --port 8080 llm \
    --model qwen4-35b-a3b-q4
```

管理：

```bash
# 查看容器
docker ps

# 查看日志
docker logs -f gufo-qwen4

# 停止
docker stop gufo-qwen4

# 启动
docker start gufo-qwen4

# 删除
docker rm -f gufo-qwen4
```

---

# 11. 性能测试

建议依次测试：

| 测试项目 | 测试参数 |
|---|---|
| 模型量化 | Q4 / Q8 |
| Prefill | 512 / 2048 / 8192 Tokens |
| Decode | 128 / 512 / 1024 Tokens |
| 并发 | 1 / 2 / 4 / 8 |
| 推理模式 | AR / MTP / DFlash2 |
| 视觉输入 | 图片理解 |
| 稳定性 | 连续运行 1 小时以上 |

记录：

- Prefill Tokens/s
- Decode Tokens/s
- TTFT
- GPU GTT 占用
- Host RAM 占用
- 并发总吞吐量
- 模型加载时间
- 长时间运行稳定性

官方 Q4 性能参考：

| 用户数 | MTP Tokens/s | DFlash2 Tokens/s |
|---:|---:|---:|
| 1 | 125 | 135 |
| 2 | 157 | 171 |
| 4 | 189 | 207 |
| 8 | 220 | 242 |

以上为官方公布的 Strix Halo 测试数据，并非本机实测。

基准测试：

https://gufo.blog/benchmarks/qwen4-35b-a3b

---

# 12. 部署验收清单

- [ ] BIOS UMA 设置为 512 MiB
- [ ] Kernel >= 6.18.4
- [ ] linux-firmware >= 20260110
- [ ] `/dev/kfd` 存在
- [ ] `/dev/dri/renderD*` 存在
- [ ] `/dev/accel/accel0` 存在
- [ ] GTT 配置生效
- [ ] VRAM 为 512 MiB
- [ ] Host MEMLOCK unlimited
- [ ] Docker Engine 正常
- [ ] Gufo Runtime 镜像下载成功
- [ ] `gufo diagnose` 通过
- [ ] Qwen4 Q4 下载完成
- [ ] 模型启动成功
- [ ] `/v1/models` 正常
- [ ] `/v1/chat/completions` 正常
- [ ] 性能测试完成
- [ ] 连续运行稳定

---

# 13. 官方资料

1. Gufo Host Configuration  
   https://github.com/gufo-org/toolboxes/blob/main/docs/host-configuration.md

2. Gufo Container  
   https://github.com/gufo-org/toolboxes

3. Gufo Qwen4 Model  
   https://gufo.blog/docs/0.46.0/models/qwen4-35b-a3b

4. Gufo Troubleshooting  
   https://gufo.blog/docs/0.46.0/troubleshooting

5. Docker Installation  
   https://docs.docker.com/engine/install/ubuntu/

6. ROCm Installation  
   https://rocm.docs.amd.com/projects/install-on-linux/en/latest/

7. Gufo Qwen4 Benchmark  
   https://gufo.blog/benchmarks/qwen4-35b-a3b

---

## 部署建议

第一阶段：GPU-only + Qwen4 Q4。

第二阶段：对比 Q4 / Q8、AR / MTP / DFlash2。

第三阶段：测试图片输入。

第四阶段：单独验证 XDNA NPU。

第五阶段：评估 GPU + NPU 协同运行的稳定性。
