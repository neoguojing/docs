# BlockTables 是 vLLM V1 GPU 执行阶段的 KV Cache Block 映射管理器。

- 它负责将 Scheduler 分配的逻辑 KV Block 信息，组织成 GPU 可以直接访问的数据结构，并为 Attention Kernel 提供：
- 1. Block Table：记录每个 Request 的 KV Block 物理位置。
- 2. Num Blocks：记录每个 Request 当前拥有多少个 Block。
- 3. Slot Mapping：记录每个 Token 应该写入 KV Cache 的物理位置。
- 4. GPU 指针和 Stride：向 GPU Kernel 提供 Block Table 的地址及内存布局信息。
 

## **BlockTables：数据结构与存储结构**

### **1. 统一示例**

以下使用一个统一场景贯穿所有数据结构，假设 `block_sizes` 和 `kernel_block_sizes` 相同，不考虑 Context Parallel。

```
block_sizes = [16]kernel_block_sizes = [16]max_num_reqs = 3max_num_batched_tokens = 8max_num_blocks_per_group = [4]cp_size = 1cp_rank = 0cp_interleave = 1
```

场景：

- 1 个 KV Cache Group。
- 最多 3 个 Request。
- 每个 Block 包含 16 个 Token。
- 每个 Request 最多 4 个 Block。
- 当前有 3 个 Request，分别使用 3、2、1 个 Block。

Scheduler 分配的物理 Block：

```
Request 0: [5, 2, 9]       3 Blocks
Request 1: [7, 1]          2 Blocks
Request 2: [4]             1 Block
```

### **2. 整体数据结构关系图**

```
                         BlockTables
                              |
             +----------------+----------------+
             |                |                |
             v                v                v
       block_sizes     kernel_block_sizes  max_num_reqs
          [16]                [16]              3
             |                |
             +-------+--------+
                     |
                     v
            blocks_per_kv_block
                    [1]
                     |
                     v
          max_num_blocks_per_group
                    [4]
                     |
                     v
               block_tables
              Shape = [3, 4]
                     |
          +----------+----------+
          |          |          |
          v          v          v
       Request 0  Request 1  Request 2
       [5,2,9]    [7,1]      [4]
          |          |          |
          +----------+----------+
                     |
                     v
                 num_blocks
                Shape = [1,3]
                  [3,2,1]


     block_tables                  num_blocks
          |                            |
          v                            |
   input_block_tables                  |
          |                            |
          v                            |
 input_block_table_ptrs                |
          |                            |
          +-------------+--------------+
                        |
                        v
                 Model Forward
                        |
                        v
                 Attention Kernel
                        ^
                        |
                  slot_mappings
                  Shape = [1,8]
```

### **3. 核心 Tensor 存储结构**

**① block_tables：Request 到物理 Block 的映射**

```
block_tables[0].gpu
```

```
block_tables
Shape = [num_kv_cache_groups, max_num_reqs, max_num_blocks]
       = [1, 3, 4]

                 max_num_blocks = 4
              +----------------------+
Request 0     |  5  |  2  |  9  |  0 |
              +----------------------+
Request 1     |  7  |  1  |  0  |  0 |
              +----------------------+
Request 2     |  4  |  0  |  0  |  0 |
              +----------------------+
                ^
                |
          max_num_reqs = 3
```

每个元素表示一个物理 KV Block ID。

例如：

```
block_tables[0][0][0] = 5
block_tables[0][0][1] = 2
block_tables[0][0][2] = 9
```

表示 Request 0 的逻辑 Block 依次映射到物理 Block 5、2、9。

**② num_blocks：每个 Request 的有效 Block 数量**

```
num_blocks
```

```
Shape = [num_kv_cache_groups, max_num_reqs]
       = [1, 3]

             Request 0  Request 1  Request 2
Group 0         3          2          1
```

与 `block_tables` 对应：

```
block_tables[0][0] = [5, 2, 9, 0]
num_blocks[0][0]   = 3

block_tables[0][1] = [7, 1, 0, 0]
num_blocks[0][1]   = 2

block_tables[0][2] = [4, 0, 0, 0]
num_blocks[0][2]   = 1
```

`num_blocks` 告诉 Kernel 哪些 Block Table 项有效，避免读取未使用的空间。

**③ input_block_tables：Forward 使用的 Block Table**

```
input_block_tables = [    torch.zeros_like(b.gpu)    for b in block_tables]
```

```
block_tables[0].gpu
          |
          | 同步更新
          v
input_block_tables[0]

Shape = [3, 4]

Request 0    [5, 2, 9, 0]
Request 1    [7, 1, 0, 0]
Request 2    [4, 0, 0, 0]
```

它是模型 Forward 使用的 Block Table 数据。

**④ slot_mappings：Token 到 KV Slot 的映射**

```
slot_mappings
```

```
Shape = [num_kv_cache_groups, max_num_batched_tokens]
       = [1, 8]

Group 0:
         Token 0  Token 1  ... Token 7
             |       |           |
             v       v           v
         Physical KV Slot ID
```

假设当前 Batch 有 8 个待处理 Token，`slot_mappings[0]` 保存这 8 个 Token 对应的 KV Cache 写入位置。

以 Request 0 为例：

```
block_sizes[0] = 16

Request 0:
Logical Block 0 -> Physical Block 5
Logical Block 1 -> Physical Block 2
Logical Block 2 -> Physical Block 9
```

假设 Token Position = 18：

```
Logical Block Index = 18 // 16 = 1
Block Offset        = 18 % 16  = 2

block_tables[0][0][1] = 2

Physical Slot = 2 * 16 + 2 = 34
```

映射关系：

```
Request 0
    |
    v
Token Position 18
    |
    v
block_sizes[0] = 16
    |
    v
Logical Block Index = 1
    |
    v
block_tables[0][0][1] = 2
    |
    v
Physical Block ID = 2
    |
    v
Block Offset = 2
    |
    v
Physical KV Slot = 34
    |
    v
slot_mappings[0][对应Token索引] = 34
```

这里的计算用于说明基本寻址原理，实际 Slot Mapping 还需要结合 Token 在 Batch 中的索引、请求位置及具体实现。

### **4. GPU Kernel 访问元数据**

这些字段不保存新的 Block 映射关系，而是描述如何访问前面的 Tensor。

```
                    block_tables[0].gpu
                           |
              +------------+------------+
              |                         |
              v                         v
       block_table_ptrs           block_table_strides
       [GPU内存地址]                 [每行步长]
              |                         |
              +------------+------------+
                           |
                           v
                    GPU Kernel
                           ^
                           |
              +------------+------------+
              |                         |
              v                         v
       block_sizes_tensor      kernel_block_sizes_tensor
             [16]                       [16]
```

| 参数                          | 类型     | 作用                             | 本例       |
| --------------------------- | ------ | ------------------------------ | -------- |
| `block_table_ptrs`          | Tensor | `block_tables[i].gpu` 的 GPU 地址 | `[ptr0]` |
| `block_table_strides`       | Tensor | 每个 Group 的 Block Table 行步长     | `[4]`    |
| `block_sizes_tensor`        | Tensor | GPU 侧逻辑 Block Size             | `[16]`   |
| `kernel_block_sizes_tensor` | Tensor | GPU 侧 Kernel Block Size        | `[16]`   |
| `slot_mapping_enabled`      | Tensor | 每个 Group 是否启用 Slot Mapping     | `[True]` |
| `input_block_table_ptrs`    | Tensor | `input_block_tables` 的 GPU 地址  | `[ptr0]` |

其中：

```
block_table_strides[0] = block_tables[0].gpu.stride(0)
```

本例 Tensor 形状为 `[3, 4]`，因此行步长为 4 个元素。

### **5. 其他辅助成员**

| 参数                         | 类型                | 作用                           | 本例              |
| -------------------------- | ----------------- | ---------------------------- | --------------- |
| `blocks_per_kv_block`      | list[int]         | 逻辑 Block 对应的 Kernel Block 数量 | `[1]`           |
| `fused_writer`             | FusedStagedWriter | 多 KV Group 时融合执行写入           | `None`（单 Group） |
| `max_num_reqs`             | int               | Block Table 最大 Request 数     | `3`             |
| `max_num_batched_tokens`   | int               | Slot Mapping 最大 Token 数      | `8`             |
| `max_num_blocks_per_group` | list[int]         | 每组最大逻辑 Block 数               | `[4]`           |
| `device`                   | torch.device      | Tensor 所在设备                  | `cuda:0`        |
| `cp_size`                  | int               | Context Parallel 并行规模        | `1`             |
| `cp_rank`                  | int               | 当前 CP Rank                   | `0`             |
| `cp_interleave`            | int               | CP 数据交错粒度                    | `1`             |

### **6. 最终总结：各成员之间的关系**

| 参数名称                        | 核心职责                 | 解决的问题                           |
| --------------------------- | -------------------- | ------------------------------- |
| `block_sizes`               | 逻辑 Block 粒度          | 逻辑 Token 如何划分 Block             |
| `kernel_block_sizes`        | Kernel Block 粒度      | Kernel 如何划分访问粒度                 |
| `blocks_per_kv_block`       | 粒度转换                 | 两种 Block 粒度如何对应                 |
| `block_tables`              | 保存物理 Block ID        | 如何定位 KV Cache                   |
| `num_blocks`                | 保存有效 Block 数         | 哪些映射项有效                         |
| `input_block_tables`        | Forward 输入数据         | 模型如何读取 Block 映射                 |
| `slot_mappings`             | 保存 Token 写入位置        | KV Cache 写入哪里                   |
| `block_table_ptrs`          | 保存 GPU 地址            | Kernel 如何找到 Block Table         |
| `block_table_strides`       | 保存行步长                | Kernel 如何定位 Request             |
| `block_sizes_tensor`        | 保存逻辑 Block Size      | Kernel 如何计算逻辑索引                 |
| `kernel_block_sizes_tensor` | 保存 Kernel Block Size | Kernel 如何计算物理索引                 |
| `slot_mapping_enabled`      | 保存启用标记               | 哪些 Group 需要 Slot Mapping        |
| `input_block_table_ptrs`    | Forward Tensor 地址    | Kernel 如何访问 Forward Block Table |
| `fused_writer`              | 融合写入                 | 多 Group 如何减少写入开销                |

**核心记忆：**

```
block_sizes / kernel_block_sizes
              |
              v
       block_tables
       保存物理 Block ID
              |
              +------ num_blocks
              |       描述有效长度
              |
              v
       input_block_tables
       提供 Forward 映射
              |
              v
       Attention Kernel
              ^
              |
       slot_mappings
       提供 Token 写入位置
```

`BlockTables` 本质上是 **KV Cache 地址映射表及其 GPU 访问元数据的管理类**。

## **gather_block_tables 输入输出示例**

假设：

- 全局有 3 个 Request：A、B、C。
- 当前 Batch 调度顺序：B、A。
- `num_reqs = 2`，Padding 后 `num_reqs_padded = 4`。
- 只有 1 个 KV Cache Group。
- 每个 Request 最多容纳 4 个 Block。

### **1. 输入数据**

**全局 Block Tables（源数据）**

```
src_block_table_ptrs
        |
        v
┌─────────────────────────────┐
│       KV Group 0            │
├──────────┬──────────────────┤
│ Request  │ Block IDs        │
├──────────┼──────────────────┤
│ A (0)    │ 10  11  12   0   │
│ B (1)    │ 20  21   0   0   │
│ C (2)    │ 30  31  32  33   │
└──────────┴──────────────────┘

num_blocks = [3, 2, 4]
block_table_strides = [4]
```

**Batch 索引映射**

```
idx_mapping = [1, 0]

Batch 0 ─────> 全局 Request 1 (B)
Batch 1 ─────> 全局 Request 0 (A)

num_reqs        = 2
num_reqs_padded = 4
```

### **2. Kernel 数据收集过程**

```
                 idx_mapping
                 [1, 0]
                    |
          +---------+---------+
          |                   |
       Batch 0             Batch 1
       req_idx=1           req_idx=0
          |                   |
          v                   v
     源数据 B             源数据 A
     [20,21]             [10,11,12]
          |                   |
          v                   v
     复制 2 个 Block      复制 3 个 Block
          |                   |
          +---------+---------+
                    |
                    v
             输出 Block Table
```

### **3. 输出数据**

```
dst_block_table_ptrs
        |
        v
┌─────────────────────────────┐
│       KV Group 0            │
├──────────┬──────────────────┤
│ Batch    │ Block IDs        │
├──────────┼──────────────────┤
│ 0 (B)    │ 20  21   0   0   │
│ 1 (A)    │ 10  11  12   0   │
│ 2       │  0   0   0   0   │  <- Padding 清零
│ 3       │  0   0   0   0   │  <- Padding 清零
└──────────┴──────────────────┘
```

### **4. 输入输出对应关系**

| 输入字段                  | 示例                   | 用途                             |
| --------------------- | -------------------- | ------------------------------ |
| `idx_mapping`         | `[1, 0]`             | 确定 Batch Request 对应的全局 Request |
| `block_table_ptrs`    | A、B、C 的 Block Tables | 源数据地址                          |
| `num_blocks.gpu`      | `[3, 2, 4]`          | 确定每个 Request 实际使用的 Block 数     |
| `block_table_strides` | `[4]`                | 每个 Request 的 Block Table 行跨度   |
| `num_reqs`            | `2`                  | 实际 Request 数量                  |
| `num_reqs_padded`     | `4`                  | 输出 Request 行数                  |
| `out_ptrs`            | 输出 Block Table 地址    | 写入 Batch Block Tables          |

**最终结果：**

```
全局 Block Tables（Request 索引）
             |
             | idx_mapping = [1, 0]
             v
       gather_block_tables
             |
             | 按 num_blocks 复制有效 Block ID
             | Padding 行清零
             v
Batch Block Tables（Batch 索引）
             |
             v
Attention 根据 Block ID 定位 KV Cache
```

注意：这里的 Block ID 是 KV Cache 的逻辑 Block 映射编号，不是 KV Tensor 中直接的物理内存地址。


## **compute_slot_mappings()**

**作用：** 根据 Request 的 `Block Table` 和 Token 的 `positions`，计算每个 Token 在 KV Cache 中的写入位置（Slot ID）。

### **1. 输入输出示例**

假设：

- Request A：3 个 Token，positions `[5,6,7]`
- Request B：2 个 Token，positions `[8,9]`
- `block_sizes = kernel_block_sizes = 4`
- `CP_SIZE = 1`

```
输入：

idx_mapping     = [0, 1]
query_start_loc = [0, 3, 5]
positions       = [5, 6, 7, 8, 9]

Block Tables:
A -> [10, 11, 12]
B -> [20, 21, 22]

                |
                v
       compute_slot_mappings()
                |
                v
输出：

slot_mappings = [45, 46, 47, 88, 89]
```

### **2. 核心计算**

```
block_indices = positions // kernel_block_sizeblock_offsets = positions % kernel_block_sizeblock_numbers = block_table[req_idx][block_indices]slot_ids = block_numbers * kernel_block_size + block_offsets
```

计算公式：

\\[ SlotID = BlockID \times KernelBlockSize + BlockOffset \\]

例如 Request A 的 position=5：

```
block_index  = 5 // 4 = 1
block_offset = 5 % 4  = 1

BlockTable[A][1] = 11

SlotID = 11 * 4 + 1 = 45
```

### **3. 执行流程**

```
idx_mapping + query_start_loc
              |
              v
       定位 Request
              |
              v
       读取 positions
              |
              v
      计算 Block Index
              |
              v
       查询 Block Table
              |
              v
       计算 Slot ID
              |
              v
       写入 slot_mappings
```

### **4. 关键参数**

| 参数                     | 作用                      |
| ---------------------- | ----------------------- |
| `idx_mapping`          | Batch 到全局 Request 的索引映射 |
| `query_start_loc`      | 每个 Request 的 Token 范围   |
| `positions`            | Token 在序列中的位置           |
| `block_table_ptrs`     | Request 对应的 KV Block 映射 |
| `block_sizes`          | KV Cache 逻辑 Block Size  |
| `kernel_block_sizes`   | Kernel 寻址使用的 Block Size |
| `slot_mapping_enabled` | 是否启用 Slot Mapping       |
| `num_tokens_padded`    | 输出 Slot Mapping 的长度     |

### **5. 特殊处理**

- **Context Parallelism**：根据 `cp_rank` 将 Token 分配到不同 Rank，非本地 Token 的 Slot 设置为 `-1`。
- **Padding**：将实际 Token 之后的 Slot 设置为 `-1`，避免 CUDA Graph 复用 Buffer 时残留旧 Slot ID。

### **6. 与 KV Cache 的关系**

```
Block Table
    |
    | 确定 Request 使用哪些 Block
    v
compute_slot_mappings()
    |
    | 确定每个 Token 写入哪个 Slot
    v
slot_mappings
    |
    v
K、V 写入 KV Cache
```

**记住：** `gather_block_tables()` 负责收集 Block 映射；`compute_slot_mappings()` 负责计算 Token 对应的 KV Cache 写入位置。二者都不负责实际分配或写入 KV Cache。

`slot_mappings[group_idx, token_idx]` 的值是 **Slot Index（槽位索引）**，既不是 Block ID，也不是 GPU 内存指针。

它是一个整数，用于定位 Token 在 KV Cache 中的写入位置。

### **1. Slot Index 如何计算？**

假设：

- `block_size = 16`
- Token 对应的逻辑 Block 在物理 Block Table 中映射为 `block_id = 5`
- Token 在 Block 内的偏移量为 `offset = 3`

那么：

\\[ slot\\\_index = block\\\_id \times block\\\_size + offset \\]

\\[ = 5 \times 16 + 3 = 83 \\]

因此：

```
slot_mappings[group_idx, token_idx] = 83
```

### **2. 三者的区别**

| 概念           | 示例      | 含义                 |
| ------------ | ------- | ------------------ |
| Block ID     | 5       | 物理 KV Block 编号     |
| Block Offset | 3       | Token 在 Block 内的位置 |
| Slot Index   | 83      | KV Cache 中的槽位索引    |
| GPU Pointer  | 0x7f... | 实际 GPU 内存地址        |

### **3. 内存定位关系**

```
Token
  |
  v
Block Table
  |
  | 查找物理 Block ID
  v
block_id = 5
  |
  +------ block_size = 16
  |
  +------ token_offset = 3
  |
  v
slot_index = 5 * 16 + 3
           = 83
  |
  v
KV Cache Tensor
  |
  v
根据 Slot Index 计算实际内存地址
  |
  v
GPU Memory Pointer
```

### **4. 关键理解**

`slot_mappings` 是 CPU/GPU 执行过程中使用的索引映射数据，并不直接保存 GPU 指针。

**一句话：Block ID 定位 Block，Offset 定位 Block 内位置，Slot Index 将两者合并，最终用于定位 KV Cache 的写入位置。**
