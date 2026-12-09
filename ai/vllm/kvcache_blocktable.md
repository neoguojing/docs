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
