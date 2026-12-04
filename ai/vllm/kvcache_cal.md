# **vLLM&#x20

先看结论：这份配置最重要的三个数字是：

- `num_blocks = 2454`：KV Cache 管理层可管理的物理 Block 数量。
- `block_stride = 262144`：一个 Attention Layer 中，一个物理 Block 占用的字节数，即 **256 KiB**。
- `layer_stride = 643301376`：一个 Attention Layer 的全部 KV Cache Block 占用的字节数，即 **614 MiB**。

这份配置有 60 个 Attention Layer，每层 2454 个物理 Block。不是 60 层一共只有 2454 个 Block，而是每层都有对应的 2454 个 Block 存储位置。

## **1. 先整理配置结构**

### **1.1 KVCacheConfig 总览**

| 字段                   | 值               | 含义                                |
| -------------------- | --------------- | --------------------------------- |
| `num_blocks`         | 2454            | 物理 Block 数量                       |
| `kv_cache_tensors`   | 6 个             | 分配的 KV Cache Tensor 描述            |
| 每个 Tensor 的 `size`   | 6,433,013,760 B | 约 6 GiB                           |
| 每个 Tensor 的 `layers` | 10 层            | 每个 Tensor 覆盖 10 个 Attention Layer |
| `layer_stride`       | 643,301,376 B   | 每层 KV Cache 占用                    |
| `block_stride`       | 262,144 B       | 每层每个 Block 占用                     |
| `offset`             | 0               | Tensor 内偏移                        |
| `kv_cache_layout`    | `LBNHC`         | KV Cache 的布局标识                    |

六个 Tensor 分别包含不同层：

```
Tensor 0: Layer 0,  6, 12, 18, ... 54
Tensor 1: Layer 1,  7, 13, 19, ... 55
Tensor 2: Layer 2,  8, 14, 20, ... 56
Tensor 3: Layer 3,  9, 15, 21, ... 57
Tensor 4: Layer 4, 10, 16, 22, ... 58
Tensor 5: Layer 5, 11, 17, 23, ... 59
```

合计：

```
6 个 Tensor × 10 层 = 60 个 Attention Layer
```

### **1.2 KV Cache Group 配置**

你给出的 `kv_cache_groups` 中包含两种 Spec：

| 类型                  | Block Size | KV Heads | Head Size | dtype | Sliding Window |
| ------------------- | ---------- | -------- | --------- | ----- | -------------- |
| `SlidingWindowSpec` | 16         | 16       | 256       | FP16  | 1024           |
| `FullAttentionSpec` | 32         | 4        | 512       | FP16  | 无              |

这两种 Attention 的 KV 形状不同，但它们每个 Block 的实际存储大小恰好相同，下面计算。

注意：你贴出的配置文本中有 7 个 Group Spec，最后两个 Group 的 `layer_names` 都是 Layer 5、11、17……59，但 Spec 一个是 Sliding Window，另一个是 Full Attention。这存在层名重复现象，与前面 6 个 Tensor 的层分组也需要进一步核对。下面的 60 层存储计算依据的是 `kv_cache_tensors` 中明确列出的层，不把重复的 Group Spec 当成额外的 10 层。

## **2. 为什么&#x20;**`block_stride = 262144`**？**

可以直接从 Attention Spec 计算。

一个 KV Block 同时保存 K 和 V：

\\[ BlockBytes = 2 \times BlockSize \times NumKVHeads \times HeadSize \times DtypeBytes \\]

这里 FP16 每个元素占 2 Bytes。

**SlidingWindowSpec**

```
Block Size = 16
KV Heads   = 16
Head Size  = 256
dtype      = FP16 (2 Bytes)

BlockBytes
= 2 × 16 × 16 × 256 × 2
= 262144 Bytes
= 256 KiB
```

**FullAttentionSpec**

```
Block Size = 32
KV Heads   = 4
Head Size  = 512
dtype      = FP16 (2 Bytes)

BlockBytes
= 2 × 32 × 4 × 512 × 2
= 262144 Bytes
= 256 KiB
```

关键发现

虽然两种 Attention 的 Block Size 不同，但由于 KV Heads 和 Head Size 不同，最终一个 Block 的存储大小相同，都是 256 KiB。

因此它们都可以对应配置中的：

```
block_stride = 262144
```

## **3. 为什么&#x20;**`layer_stride = 643301376`**？**

每个 Layer 有 2454 个 Block，每个 Block 占 262144 Bytes。

所以：

\\[ LayerStride = num\\\_blocks \times block\\\_stride \\]

代入：

```
2454 × 262144
= 643301376 Bytes
= 613.5 MiB
```

也就是：

```
一个 Attention Layer 的 KV Cache：

+---------+---------+---------+       +---------+
| Block 0 | Block 1 | Block 2 | ...   | Block2453|
+---------+---------+---------+       +---------+
    256KiB    256KiB    256KiB           256KiB

总大小 = 613.5 MiB
```

## **4. 为什么一个 Tensor 的 size 是 6433013760？**

每个 Tensor 包含 10 个 Layer。

```
layer_stride = 643301376 Bytes

Tensor size
= 10 × layer_stride
= 6433013760 Bytes
≈ 5.99 GiB
```

六个 Tensor：

```
Tensor 0: 10 Layers  ≈ 5.99 GiB
Tensor 1: 10 Layers  ≈ 5.99 GiB
Tensor 2: 10 Layers  ≈ 5.99 GiB
Tensor 3: 10 Layers  ≈ 5.99 GiB
Tensor 4: 10 Layers  ≈ 5.99 GiB
Tensor 5: 10 Layers  ≈ 5.99 GiB
--------------------------------
Total:    60 Layers  ≈ 35.95 GiB
```

所以这份配置描述的 KV Cache Tensor 总大小约为 **35.95 GiB**。

## **5. 为什么是 2454 个物理 Block？**

这是最值得理解的地方。

`num_blocks` 表示每个 Layer 的 KV Cache 都有 2454 个 Block 槽位。

它不是通过 Block Size 16 或 32 直接算出来的，而是由 GPU 可用于 KV Cache 的显存预算决定。

基本计算逻辑是：

\\[ num\\\_blocks = \left\lfloor \frac{KVCache可用显存} {每增加一个Block所需的总显存} \right\rfloor \\]

在这份配置中：

一个 Block ID 对应所有 60 个 Layer 中相同编号的 Block 槽位。

因此，增加一个全局 Block ID，需要的显存为：

```
每层 Block 大小 = 256 KiB

60 层 × 256 KiB
= 15 MiB
```

总显存：

```
2454 × 15 MiB
= 35.947 GiB
```

这与上面从六个 Tensor 的 `size` 累加得到的结果一致。

**但需要注意：仅凭这份最终配置，无法反推出为什么显存预算最终取到了 2454。** 还需要看前面的 GPU 显存测算、可用 KV Cache 内存以及 `num_blocks` 计算代码。这里能确认的是 2454 对应的存储容量。

## **6. 逻辑 Block 和物理 Block 如何分布？**

这是把前面的概念与当前配置结合起来的重点。

### **6.1 物理 Block 的分布**

GPU KV Cache 可以直观理解为：

```
                   GPU KV Cache

Layer 0:  [P0][P1][P2][P3] ... [P2453]
Layer 1:  [P0][P1][P2][P3] ... [P2453]
Layer 2:  [P0][P1][P2][P3] ... [P2453]
  ...
Layer 59: [P0][P1][P2][P3] ... [P2453]

           每个 Layer 有 2454 个物理 Block
           每个 Block 在该 Layer 中占 256 KiB
```

这里的 `P7` 表示某个 Layer 的第 7 个物理 Block 槽位。

需要注意：

- Block ID 7 并不是整个模型只保存一份 256 KiB 数据。
- 每个 Attention Layer 都有自己的 KV Cache。
- 同一个物理 Block ID 对应各 Layer KV Cache 中相同编号的存储位置。

因此，跨 60 层看，一个全局 Block 编号对应的存储总量是 15 MiB。

### **6.2 不同 Group 的逻辑 Block**

你的配置中有两种 Block Size：

```
SlidingWindowSpec:
    block_size = 16

FullAttentionSpec:
    block_size = 32
```

假设一个 Request 有 1024 个 Token：

**Sliding Window Group**

```
1024 / 16 = 64 个逻辑 Block

Request A:
L0 L1 L2 L3 ... L63
```

**Full Attention Group**

```
1024 / 32 = 32 个逻辑 Block

Request A:
L0 L1 L2 L3 ... L31
```

所以，同一个 Request 在不同 KV Cache Group 中，逻辑 Block 数量可能不同。

### **6.3 逻辑 Block 到物理 Block 的映射**

假设某个 Group 为 Request A 分配了以下物理 Block ID（仅作示意）：

```
Sliding Window Group (Block Size = 16)

Logical Block       Physical Block
    L0       ------>      P7
    L1       ------>      P3
    L2       ------>      P9
    L3       ------>      P2

Block Table = [7, 3, 9, 2, ...]
```

Full Attention Group 则有自己的逻辑分块和映射：

```
Full Attention Group (Block Size = 32)

Logical Block       Physical Block
    L0       ------>      P5
    L1       ------>      P8
    L2       ------>      P1

Block Table = [5, 8, 1, ...]
```

这里的物理 Block ID 只是示意，实际分配结果由 BlockPool 和 KV Cache 管理器决定。

### **6.4 整体关系图**

**Request A：1024 Tokens**

Sliding Window Group · Block Size 16

64 个逻辑 Block

**L0**

P7

**L1**

P3

**L2**

P9

**L3**

P2

**L4**

P12

**L5**

P4

**L6**

P8

**L7**

P1

…

Full Attention Group · Block Size 32

32 个逻辑 Block

**L0**

P5

**L1**

P8

**L2**

P1

**L3**

P11

**L4**

P6

**L5**

P13

**L6**

P4

**L7**

P10

…

**物理存储空间**

每个 Layer 有 2454 个物理 Block 槽位，Block ID 用于定位对应槽位。

P0

P1

P2

P3

P4

P5

P6

P7

P8

P9

P10

P11

… P2453

图中的两组物理 ID 只是为了说明各自的映射关系，不代表实际运行时的分配结果，也不代表每个 Group 一定独占一套物理 Block。

## **7. 这些数字最终应该怎么记？**

| 数字                 | 值         | 代表什么                     |
| ------------------ | --------- | ------------------------ |
| `num_blocks`       | 2454      | 每层可用的物理 Block 数量         |
| `block_stride`     | 256 KiB   | 单层、单个物理 Block 的存储大小      |
| `layer_stride`     | 613.5 MiB | 单个 Layer 的 KV Cache 大小   |
| Tensor `size`      | 5.99 GiB  | 10 个 Layer 的 KV Cache 大小 |
| Tensor 数量          | 6         | 六组 Tensor 存储             |
| Layer 数量           | 60        | Attention Layer 总数       |
| 总 KV Cache         | 35.95 GiB | 六个 Tensor 的总大小           |
| Sliding Block Size | 16        | Sliding Window 的逻辑分块粒度   |
| Full Block Size    | 32        | Full Attention 的逻辑分块粒度   |

**最后用三句话建立直觉：**

1. `2454` 决定每个 Layer 有多少个物理 Block 槽位，决定可容纳多少 KV Cache。
2. `block_stride` 决定一个物理 Block 在单个 Layer 中占多少显存。
3. `block_size=16/32` 决定 Request 的 Token 序列如何划分逻辑 Block，不直接决定物理 Block 总数。

下一步最值得追踪的是 `num_blocks` 的计算函数：把显存预算与这里的 `15 MiB / global block` 对上，就能完整解释 2454 是如何产生的。

是的。**在你这份配置中，一个 Layer 的一个物理 Block（**`block_stride = 256 KiB`**），恰好可以存储 16 或 32 个 Token 的 K/V 数据。**

但要注意：16 和 32 对应不同的 Attention Spec，不是同一个 Block 同时存储两种数量的 Token。

### **1. 两种 Attention 的计算**

一个 Token 的 K/V 存储大小：

\\[ 2 \times NumKVHeads \times HeadSize \times 2Bytes \\]

| 类型             | KV Heads | Head Size | 单 Token K+V |
| -------------- | -------- | --------- | ----------- |
| Sliding Window | 16       | 256       | 16 KiB      |
| Full Attention | 4        | 512       | 16 KiB      |

所以：

**Sliding Window**

```
16 Tokens × 16 KiB = 256 KiB
```

**Full Attention**

```
32 Tokens × 8 KiB = 256 KiB
```

修正一下上表：Full Attention 的单 Token K+V 是：

```
2 × 4 × 512 × 2 Bytes = 8192 Bytes = 8 KiB
```

### **2. 直观对比**

```
一个物理 Block：256 KiB

Sliding Window:
+------+------+ ... +------+
| T0   | T1   |     | T15  |
+------+------+ ... +------+
      16 Tokens

Full Attention:
+------+------+ ... +------+
| T0   | T1   |     | T31  |
+------+------+ ... +------+
      32 Tokens
```

### **3. 为什么 Block Size 不同？**

因为两种 Attention 的 KV Head 配置不同：

- Sliding Window：16 个 KV Heads，每个 Head 256 维。
- Full Attention：4 个 KV Heads，每个 Head 512 维。

Full Attention 每个 Token 的 K/V 数据量只有 Sliding Window 的一半，因此一个相同大小的物理 Block 可以存放两倍 Token。

**记住：**

`block_stride = 256 KiB` 描述的是物理存储容量；`block_size = 16/32` 描述的是这个物理 Block 对应多少个 Token。两者通过 KV Head 数量、Head Size 和数据类型联系起来。

下面整理成一份紧凑的 GitHub Markdown 文档，重点串联 **Attention 层分组、KV Cache Block 分配、Block ID 到 KV Tensor 的寻址，以及 Decode 时 KV 数据的写入过程**。

# vLLM：KVCacheBlock 跨层分配与底层 Tensor 寻址

## 1. 核心概念

理解 vLLM KV Cache，需要区分三个维度：

| 概念              | 所属维度     | 含义                        |
| --------------- | -------- | ------------------------- |
| Attention Layer | 模型层维度    | Transformer 的第几层          |
| KV Cache Group  | 层集合维度    | 一组共享 KV Cache 管理方式的层      |
| KVCacheBlock    | Token 维度 | 一段 Token 对应的 KV Cache 存储块 |

**关键结论：**

- Block Size 决定一个 Block 能容纳多少 Token。
- Layer 决定 KV 数据属于哪一层。
- Group 决定哪些层共享一套 Block 管理和映射关系。
- Block ID 是物理 Block 的索引，不是 Layer ID。

## 2. Gemma 4：Attention 层与 Group

以 60 层、每 6 层一个周期的结构为例：

```
L0  L1  L2  L3  L4  L5
 F   S   S   S   S   S

L6  L7  L8  L9  L10 L11
 F   S   S   S   S   S

...

L54 L55 L56 L57 L58 L59
 F   S   S   S   S   S

F = Full Attention
S = Sliding Window Attention
```

按照层位置组织，可以得到如下示意：

```
Group 0: L0,  L6,  L12, ... L54  -> Full
Group 1: L1,  L7,  L13, ... L55  -> Sliding
Group 2: L2,  L8,  L14, ... L56  -> Sliding
Group 3: L3,  L9,  L15, ... L57  -> Sliding
Group 4: L4,  L10, L16, ... L58  -> Sliding
Group 5: L5,  L11, L17, ... L59  -> Sliding
```

每组 10 层。

注意：这是帮助理解层组织方式的示意，**不能仅凭层排列推断 vLLM 运行时一定生成 6 个 KV Cache Group**。实际分组应以初始化后 `kv_cache_config.kv_cache_groups` 中的 `layer_names` 为准。

## 3. 为什么一个 Block ID 可以被多层使用？

假设一个 Group 包含 10 个 Attention 层：

```
Group 0
  |
  +-- Layer 0
  +-- Layer 6
  +-- Layer 12
  +-- ...
  +-- Layer 54
```

这些层共享同一套 Block ID 映射。

例如请求分配到：

```
Block Table = [8, 25, 13]
```

表示：

| 逻辑 Block | 物理 Block ID |
| -------- | ----------- |
| 0        | 8           |
| 1        | 25          |
| 2        | 13          |

同一组中的 10 个 Layer 都使用这套 Block ID：

```
                  Block ID
              8       25      13
           +-------+-------+-------+
Layer 0    |  KV   |  KV   |  KV   |
Layer 6    |  KV   |  KV   |  KV   |
Layer 12   |  KV   |  KV   |  KV   |
  ...      |       |       |       |
Layer 54   |  KV   |  KV   |  KV   |
           +-------+-------+-------+
```

因此：

- BlockPool 管理 3 个 `KVCacheBlock` 对象。
- 这个 Group 的每一层都有 3 个对应的 KV 存储区域。
- 10 层 × 3 个 Block = 30 个 Layer-Block 存储区域。
- 每个 Layer-Block 区域内部还包含 K 和 V 数据。

**不是每一层都单独向 BlockPool 申请 3 个 Block。**

不同 Group 则可能拥有不同的 Block Table 和分配需求。

## 4. 40 Token、Block Size = 16，需要多少 Block？

假设请求有 40 个 Token：

[\
N\_{\text{blocks}} = \lceil 40 / 16 \rceil = 3\
]

逻辑划分：

```
Token 0 ~ 15     -> Logical Block 0
Token 16 ~ 31    -> Logical Block 1
Token 32 ~ 39    -> Logical Block 2
```

BlockPool 分配物理 Block：

```
BlockPool.get_new_blocks(3)
              |
              v
       [8, 25, 13]
              |
              v
          Block Table
```

这里的 3 表示 Token Block 数量，不是 Attention Layer 数量。

### 4.1 多 Group 情况

如果有多个 KV Cache Group：

```
KVCacheBlocks
   |
   +-- Group 0 -> Block IDs
   |
   +-- Group 1 -> Block IDs
   |
   +-- Group 2 -> Block IDs
   |
   ...
```

每个 Group 根据自己的 KV Cache 规格和管理策略计算需要的 Block 数量。

特别是 Sliding Attention，历史 KV 可能受到窗口大小限制，因此不能简单认为每个 Group 都需要为 40 个 Token 分配 3 个 Block。

## 5. Block ID 如何定位到底层 KV Tensor？

这是两个阶段的寻址过程。

### 5.1 第一步：逻辑 Block 映射到物理 Block ID

假设：

```
Token 16
   |
   v
Logical Block = 1
   |
   v
Block Table[1] = 25
   |
   v
Physical block_id = 25
```

逻辑 Block 表示请求中的 Token 分块位置；物理 Block ID 表示 BlockPool 分配的实际槽位。

两者不一定相同，因为物理 Block 可能来自空闲队列中的任意位置。

### 5.2 第二步：物理 Block ID 定位 Tensor 内存

之前看到的 KVCacheTensor 配置：

```
KVCacheTensor(
    size=6433013760,
    layer_stride=643301376,
    block_stride=262144,
    offset=0,
)
```

根据该布局，地址偏移可以表示为：

\text{offset}\
+\
l \times \text{layer_stride}\
+\
b \times \text{block_stride}\
]

其中：

- `l`：当前 Tensor 内部的 Layer 索引。
- `b`：物理 Block ID。
- `layer_stride`：相邻 Layer 的内存间隔。
- `block_stride`：同一 Layer 中相邻 Block 的内存间隔。
- `offset`：Tensor 在底层 Buffer 中的起始偏移。

例如，查找 Layer 0 的 Block 25：

```
byte_offset
= 0 + 0 * 643301376 + 25 * 262144
= 6553600
```

查找 Layer 1 的 Block 25：

```
byte_offset
= 0 + 1 * 643301376 + 25 * 262144
= 649853056
```

因此：

**同一个 block_id，在不同 Layer 中对应不同的 KV 数据区域。**

这里的 `l` 是当前 Tensor 内部的层索引，不一定等于模型的全局 Layer ID。例如一个 Tensor 可能只包含模型中间隔排列的 10 个 Layer。

## 6. 一个 Block 内部存储什么？

以如下配置为例：

```
block_size   = 16
num_kv_heads = 16
head_size    = 256
dtype        = FP16
```

一个 Block 中 K 和 V 的总存储大小：

[\
2 \times 16 \times 16 \times 256 \times 2\
\= 262144 \text{ bytes}\
]

恰好对应前面示例中的：

```
block_stride = 262144
```

逻辑结构：

```
Block 25
  |
  +-- K 数据
  |    +-- 16 Tokens
  |    +-- 16 KV Heads
  |    +-- 每个 Head 256 维
  |
  +-- V 数据
       +-- 16 Tokens
       +-- 16 KV Heads
       +-- 每个 Head 256 维
```

具体 K/V 在 Block 内部的排列和偏移，需要结合 Tensor strides 和 Attention Kernel 的索引代码确认。

## 7. Decode 新生成 1 个 Token，会产生多少 KV？

假设模型有 60 层，每层都需要计算 K、V。

```
新 Token
   |
   v
经过 60 层 Transformer
   |
   +--> Layer 0  -> K0 + V0
   +--> Layer 1  -> K1 + V1
   +--> Layer 2  -> K2 + V2
   ...
   +--> Layer 59 -> K59 + V59
```

因此：

[\
60 \times 2(K,V) = 120\
]

即每个新 Token 在 60 层分别产生 K、V 数据。

但要区分：

| 概念          | 含义                                 |
| ----------- | ---------------------------------- |
| KV 数据产生     | 每层产生 K、V                           |
| KV Cache 写入 | 写入对应 Layer 的 KV 存储区域               |
| Block 分配    | 当前 Token 所在的 Block 没有空位时才需要新 Block |

**产生 120 份 K/V 数据，不代表需要分配 120 个 KVCacheBlock。**

此外，Sliding Attention 的历史 KV 会受到窗口策略限制，不一定永久保留。

## 8. 从 BlockPool 到 KV Tensor 的完整链路

```
KV Cache 初始化
      |
      v
分析各 Attention Layer 的 KV Cache 规格
      |
      v
生成 KV Cache Groups
      |
      v
为各 Group 建立对应的 KV Cache 管理结构
      |
      v
请求进入 Scheduler
      |
      v
KVCacheManager.allocate_slots()
      |
      v
KVCacheCoordinator
      |
      v
各 Group 计算需要的 Block 数量
      |
      v
SingleTypeKVCacheManager
      |
      v
BlockPool.get_new_blocks()
      |
      v
得到物理 KVCacheBlock / block_id
      |
      v
Block Table
      |
      v
传递给 Attention Backend
      |
      v
Attention Kernel
      |
      +--> 根据 Block Table 获取物理 block_id
      |
      +--> 根据 Layer 和 block_id 定位 KV Tensor
      |
      +--> 读取或写入 K / V 数据
```

## 9. 核心结论

1. **Block 是 Token 维度的分块，不是 Layer 维度的分块。**
2. 同一个 KV Cache Group 内，多层可以共享一套 Block ID 映射。
3. BlockPool 分配的是 `KVCacheBlock`，并不逐层分配 Block。
4. 不同 KV Cache Group 可能拥有独立的 Block Table 和分配需求。
5. Block ID 先通过 Block Table 定位物理 Block，再结合 Layer、stride 定位 KV Tensor 中的实际数据区域。
6. 一个 Token 会在每个 Attention Layer 产生 K/V，但不意味着每层都要重新分配 Block。

**一句话记忆：Block ID 管理 Token 的物理分块位置，Layer 决定访问哪一层的 KV 数据，Group 决定哪些 Layer 共享同一套 Block 映射。**

## 10. 建议源码断点

| 源码位置                                             | 重点观察                       |
| ------------------------------------------------ | -------------------------- |
| `get_kv_cache_groups()`                          | 最终生成多少 Group、每组包含哪些 Layer  |
| `KVCacheManager.__init__()`                      | 创建了多少个 Group Manager       |
| `KVCacheManager.allocate_slots()`                | 请求需要多少 KV Cache            |
| `KVCacheCoordinator.allocate_new_blocks()`       | 各 Group 如何协调分配             |
| `SingleTypeKVCacheManager.allocate_new_blocks()` | 单个 Group 如何计算 Block 数量     |
| `BlockPool.get_new_blocks()`                     | 实际分配哪些物理 Block ID          |
| `KVCacheBlocks.get_block_ids()`                  | 如何按 Group 获取 Block ID      |
| `BlockTable`                                     | 逻辑 Block 到物理 Block ID 的映射  |
| Attention Backend / Kernel                       | 如何使用 Block ID 访问 KV Tensor |



补充请求生命周期与调度上下文澄清多 Group 的 Block 数量关系
