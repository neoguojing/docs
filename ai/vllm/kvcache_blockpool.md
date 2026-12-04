# **vLLM BlockPool 类架构与核心函数执行流程**

`BlockPool` 是 vLLM KV Cache 的**物理 Block 池管理器**，负责统一管理 KVCacheBlock 的分配、释放、引用计数、Prefix Caching、缓存淘汰以及 KV Cache Events。

它本身不负责 KV Tensor 的实际显存分配，而是管理物理 Block 的生命周期及其缓存元数据。

## **1. 类整体架构图**

```
                         BlockPool
                             |
          +------------------+-------------------+
          |                  |                   |
       blocks           free_block_queue    Prefix Cache
          |                  |                   |
          |                  |                   |
     KVCacheBlock      FreeKVCacheBlockQueue   cached_block_hash_to_block
          |                  |                   |
          |                  |              Hash -> Block
          |                  |                   |
          |                  |              cached_block_hashes_by_block
          |                  |                   |
          |                  |              Block -> Hash Set
          |                  |
          |             双向链表
          |             管理空闲块
          |
          +--------------------------------------+
          |
     每个 Block 主要维护
          |
          +-- block_id
          +-- ref_cnt
          +-- block_hash
          +-- block_hash_num_tokens
          +-- prev / next
          +-- is_null
          +-- pool
          |
          |
     其他辅助管理组件
          |
          +-- null_block
          |     特殊占位 Block，不参与正常释放
          |
          +-- _reuse_watchers
          |     Block 被重新分配时触发回调
          |
          +-- kv_event_queue
          |     BlockStored / BlockRemoved / AllBlocksCleared
          |
          +-- metrics_collector
                统计 Block 分配、访问、淘汰等指标
```

## **2. 核心数据结构关系**

### **2.1 Block 与 FreeQueue**

```
BlockPool.blocks
       |
       | 持有所有物理 Block
       |
       +-- Block[0]  (null_block)
       +-- Block[1]
       +-- Block[2]
       +-- Block[3]
       +-- Block[4]
       +-- ...

FreeKVCacheBlockQueue
       |
       | 通过 Block 的双向链表指针组织
       |
       HEAD
        |
        v
      Block[3] <-> Block[1] <-> Block[4]
                                      |
                                      v
                                     TAIL
```

注意：

- `blocks` 是全部物理 Block 的列表。
- `free_block_queue` 只管理当前 `ref_cnt == 0` 的空闲 Block。
- 已缓存但没有被引用的 Block 仍然处于 FreeQueue 中，可以作为淘汰候选。
- `null_block` 从 FreeQueue 中取出，单独保留。

### **2.2 Prefix Cache 两张映射表**

```
                Prefix Cache
                      |
          +-----------+-----------+
          |                       |
          v                       v
cached_block_hash_to_block   cached_block_hashes_by_block
          |                       |
          |                       |
       Hash -> Block           Block -> Hash Set
          |                       |
          v                       v
       Hash-A                  Block-1
          |                     /   \
          v                    /     \
       Block-1              Hash-A   Hash-B

       Hash-B
          |
          v
       Block-1
```

两张表解决不同的问题：

| 数据结构                           | 作用                        |
| ------------------------------ | ------------------------- |
| `cached_block_hash_to_block`   | 根据 Prefix Hash 查找物理 Block |
| `cached_block_hashes_by_block` | 根据物理 Block 找到它关联的全部 Hash  |

为什么需要第二张表？

因为一个 Block 可能同时对应多个 Prefix Hash，例如 Partial Block Cache。Block 被淘汰或重置时，需要删除所有指向它的 Hash。

## **3. 核心函数分类**

```
BlockPool
   |
   +-- ① 初始化
   |     +-- __init__
   |
   +-- ② Prefix Cache 查询与注册
   |     +-- get_cached_block
   |     +-- cache_full_blocks
   |     +-- cache_partial_block
   |     +-- emit_cached_block_events
   |
   +-- ③ Hash 元数据管理
   |     +-- _insert_block_hash
   |     +-- _remove_cached_block_hashes
   |     +-- move_block_hashes
   |     +-- _get_partial_block_hash
   |     +-- _get_partial_block_parent_hash_and_start
   |
   +-- ④ Block 分配与引用管理
   |     +-- get_new_blocks
   |     +-- touch
   |     +-- is_block_writable
   |     +-- free_blocks
   |     +-- unpin_blocks
   |     +-- _notify_reuse
   |
   +-- ⑤ Cache 淘汰
   |     +-- _maybe_evict_cached_block
   |     +-- evict_blocks
   |     +-- reset_prefix_cache
   |
   +-- ⑥ 统计与事件
         +-- get_num_free_blocks
         +-- get_usage
         +-- take_events
         +-- _emit_block_removed_events
         +-- _build_block_stored_event
```

## **4. 初始化流程：**`__init__`

```
                  __init__
                     |
                     v
             创建全部 KVCacheBlock
                     |
                     v
             blocks = [Block...]
                     |
                     v
          创建 FreeKVCacheBlockQueue
                     |
                     v
            所有 Block 加入空闲队列
                     |
                     v
          创建 Prefix Cache Hash Map
                     |
                     +-- cached_block_hash_to_block
                     |
                     +-- cached_block_hashes_by_block
                     |
                     v
             从 FreeQueue 取出一个
                     |
                     v
                 null_block
                     |
                     v
                is_null = True
                     |
                     v
              初始化事件和指标
                     |
                     +-- kv_event_queue
                     +-- metrics_collector
                     +-- _reuse_watchers
                     |
                     v
                  初始化完成
```

这里有一个重要细节：

`null_block` 通过 `popleft()` 从空闲队列取出，因此不参与正常的 Block 分配和释放。

## **5. Prefix Cache 核心流程**

### **5.1 查询缓存：**`get_cached_block`

```
get_cached_block(block_hash, group_ids)
                     |
                     v
               遍历 group_ids
                     |
                     v
       make_block_hash_with_group_id()
                     |
                     v
          cached_block_hash_to_block
                     |
               查询 Hash
                     |
              +------+------+
              |             |
            未命中         命中
              |             |
              v             v
          return None    保存 Block
                            |
                            v
                      查询下一个 Group
                            |
                            v
                       全部命中？
                       /      \
                     否        是
                     |         |
                     v         v
                 None       Block List
```

这里采用的是多 KV Cache Group 联合查询逻辑。

只要任意一个 Group 未命中，整个查询就返回 `None`。

### **5.2 完整 Block 缓存：**`cache_full_blocks`

这是 Prefix Cache 注册的主要入口。

```
cache_full_blocks()
        |
        v
num_cached_blocks >= num_full_blocks ?
        |
       是 -----------------> return
        |
       否
        |
        v
截取需要新增缓存的 Blocks
        |
        v
resolve_block_hashes()
        |
        v
遍历 new_full_blocks
        |
        +---------------------------+
        |                           |
        v                           v
     null Block?               block_mask=False?
        |                           |
        +------------+--------------+
                     |
                  跳过 Block
                     |
                     v
             获取 Block Hash
                     |
                     v
          make_block_hash_with_group_id
                     |
                     v
             Block 是否已有 Hash?
                     |
                +----+----+
                |         |
               是         否
                |         |
                v         v
       删除旧 Hash 元数据   直接注册
                |         |
                v         |
         发送 BlockRemoved |
                |         |
                +----+----+
                     |
                     v
             _insert_block_hash
                     |
                     v
             全部 Block 处理完成
                     |
                     v
          enable_kv_cache_events?
                     |
                     v
             构造 BlockStored
                     |
                     v
              追加事件队列
```

关键点：

- 只缓存完整 Block。
- `num_cached_blocks` 之前的 Block 已经注册过，不重复处理。
- `block_mask` 用于跳过不参与 Prefix Cache 的 Block。
- Partial Block 升级为 Full Block 时，可能需要先删除旧 Hash，再注册新 Hash。

### **5.3 Partial Block 缓存：**`cache_partial_block`

这个函数比较特殊：

**它不会分配新的 KVCacheBlock，而是给已有 Block 增加一个更细粒度的 Prefix Hash 入口。**

```
cache_partial_block()
        |
        v
       是 null_block?
        |
       是 -------> return None
        |
       否
        |
        v
     参数合法性检查
        |
        v
_get_partial_block_hash()
        |
        v
计算对应 Prefix Hash
        |
        v
make_block_hash_with_group_id()
        |
        v
判断 Hash 是否已存在
        |
        v
replace_existing_hashes?
        |
    +---+---+
    |       |
   是       否
    |       |
    v       v
删除旧 Hash   检查旧 Hash 是否需要替换
    |       |
    +---+---+
        |
        v
  _insert_block_hash()
        |
        v
是否开启 KV Cache Events?
        |
        +---- 否 ----> 返回 Hash
        |
        是
        |
        v
计算 parent_hash / block_start
        |
        v
生成 extra_keys
        |
        v
生成 BlockStored
        |
        v
返回 Hash
```

相关辅助函数：

| 函数                                         | 作用                         |
| ------------------------------------------ | -------------------------- |
| `_get_partial_block_hash`                  | 获取指定 Token 前缀对应的 Hash      |
| `_get_partial_block_parent_hash_and_start` | 获取父 Hash 和当前部分 Block 的起始位置 |

### **5.4 Hash 注册和删除**

```
_insert_block_hash(hash, block)
              |
              v
       Hash 已属于该 Block?
              |
             是 ------> return
              |
             否
              |
              v
       Block 是否有主 Hash?
          /         \
         否          是
         |           |
         v           v
   set_block_hash   加入
                    cached_block_hashes_by_block
         |           |
         +-----+-----+
               |
               v
 cached_block_hash_to_block.insert()
```

删除过程：

```
_remove_cached_block_hashes(block)
               |
               v
      收集 block.block_hash
               |
               v
      收集额外 Hash Set
               |
               v
      遍历所有 Hash
               |
               v
 cached_block_hash_to_block.pop()
               |
               v
         block.reset_hash()
               |
               v
          返回删除的 Hash
```

这两个函数是 Prefix Cache Hash 生命周期管理的基础。

## **6. Block 分配与释放流程**

这是 BlockPool 最核心的物理 Block 生命周期管理逻辑。

### **6.1 分配：**`get_new_blocks`

```
get_new_blocks(num_blocks)
           |
           v
检查 num_blocks <= free_blocks ?
           |
       +---+---+
       |       |
      否       是
       |       |
       v       v
   ValueError  free_block_queue.popleft_n()
                   |
                   v
          是否存在 reuse_watchers?
                   |
                   v
             _notify_reuse()
                   |
                   v
          enable_caching?
             /       \
            是        否
            |         |
            v         v
     遍历每个 Block   遍历每个 Block
            |         |
            v         v
   _maybe_evict_cached_block
            |         |
            v         |
       ref_cnt == 0   |
            |         |
            v         v
       ref_cnt += 1
            |         |
            +----+----+
                 |
                 v
       metrics_collector
        .on_block_allocated
                 |
                 v
              return
```

需要特别注意：

`get_new_blocks()` **不负责查找 Prefix Cache 命中**。

它只从 FreeQueue 获取空闲 Block。

Prefix Cache 查询由 `get_cached_block()` 负责，两者是不同的操作。

### **6.2 命中缓存：**`touch`

```
touch(blocks)
      |
      v
   遍历 Block
      |
      v
   ref_cnt == 0 ?
      |
   +--+--+
   |     |
  是     否
   |     |
   v     |
从 FreeQueue|
   删除    |
   |     |
   +--+--+
      |
      v
  ref_cnt += 1
      |
      v
metrics_collector
 .on_block_accessed()
      |
      v
   下一个 Block
```

作用：

当另一个请求命中已经缓存的 Block 时，需要增加引用计数，防止该 Block 被其他请求重新分配。

### **6.3 释放：**`free_blocks`

```
free_blocks(ordered_blocks)
              |
              v
         遍历 Block
              |
              v
      Block 属于其他 Pool?
          /         \
         是          否
         |           |
         v           v
  按 Pool 分类    ref_cnt -= 1
         |           |
         |           v
         |       ref_cnt == 0?
         |           |
         |      +----+----+
         |      |         |
         |     否         是
         |      |         |
         |      v         v
         |     结束     判断是否有 Hash
         |                |
         |           +----+----+
         |           |         |
         |          否         是
         |           |         |
         |           v         v
         |       evict_first  evict_last
         |           |         |
         |           |         |
         +-----------+---------+
                     |
                     v
          prepend_n(evict_first)
                     |
                     v
          append_n(evict_last)
                     |
                     v
            遍历其他 Pool
                     |
                     v
             pool.free_blocks()
```

这里有一个非常重要的策略：

| Block 类型        | 放入 FreeQueue 的位置 | 复用策略        |
| --------------- | ---------------- | ----------- |
| 没有 Hash 的 Block | 队列头部             | LIFO，优先复用   |
| 有 Hash 的 Block  | 队列尾部             | FIFO，优先保留缓存 |

因此：

- 普通 Block 尽量快速复用，提高 GPU 局部性。
- Prefix Cache Block 尽量延迟复用，保留缓存命中机会。
- 当真正需要分配时，再通过 `get_new_blocks()` 淘汰缓存。

### **6.4 Block 是否可以写入：**`is_block_writable`

```
is_block_writable(block)
            |
            v
      block.is_null?
            |
       是 ------> False
            |
            否
            |
            v
       ref_cnt == 1?
            |
       否 ------> False
            |
            是
            |
            v
       block_hash is None?
            |
       否 ------> False
            |
            是
            |
            v
          True
```

只有满足以下三个条件才能修改 Block：

1. 不是 null_block。
2. 只有一个引用者。
3. 当前没有 Prefix Cache Hash。

其目的就是避免修改共享缓存数据。

## **7. 特殊释放机制：**`unpin_blocks`

与 `free_blocks()` 不同，`unpin_blocks()` 允许释放引用后，Block 暂时仍然可以被读取。

```
unpin_blocks(blocks, on_reuse)
              |
              v
           遍历 Block
              |
              v
          ref_cnt -= 1
              |
              v
      注册 _reuse_watchers
              |
              v
        ref_cnt == 0?
              |
             是
              |
              v
      加入 released 列表
              |
              v
   free_block_queue.append_n()
              |
              v
             返回


后续 get_new_blocks()
              |
              v
       _notify_reuse()
              |
              v
       找到对应 watcher
              |
              v
         执行 on_reuse()
              |
              v
       删除 watcher
```

核心区别：

- `free_blocks()`：普通引用释放。
- `unpin_blocks()`：释放引用，但允许在 Block 被重新使用之前继续读取。
- `_notify_reuse()`：真正复用 Block 时，通知调用方停止读取。

## **8. Cache 淘汰流程**

### **8.1&#x20;**`_maybe_evict_cached_block`

```
_maybe_evict_cached_block(block)
                 |
                 v
      metrics_collector.on_block_evicted
                 |
                 v
      _remove_cached_block_hashes()
                 |
                 v
          是否存在 Hash?
              |
         +----+----+
         |         |
        否         是
         |         |
         v         v
      return     发送 BlockRemoved
      False         |
                    v
                 return True
```

注意：这个函数只清理 Prefix Cache 元数据，不负责减少引用计数，也不负责将 Block 放回 FreeQueue。

### **8.2&#x20;**`evict_blocks`

```
evict_blocks(block_ids)
          |
          v
      遍历 block_id
          |
          v
      获取 blocks[id]
          |
          v
   _maybe_evict_cached_block()
          |
          v
       删除缓存 Hash
          |
          v
         结束
```

即使 `ref_cnt > 0`，也可以淘汰其 Prefix Cache 元数据，但不会释放仍在使用的物理 Block。

### **8.3&#x20;**`reset_prefix_cache`

```
reset_prefix_cache()
          |
          v
计算正在使用的 Block 数量
          |
          v
是否只有 null_block 正在使用?
          |
       +--+--+
       |     |
      否     是
       |     |
       v     v
   return   重建 Hash Map
    False      |
               v
       清空 Block -> Hash Set
               |
               v
       通知所有 reuse_watchers
               |
               v
       遍历所有 Block
               |
               v
          reset_hash()
               |
               v
       metrics_collector.reset()
               |
               v
       发送 AllBlocksCleared
               |
               v
           return True
```

注意：重置前要求所有普通 Block 都已释放，否则拒绝重置。

## **9. KV Cache Events 事件流程**

```
                 BlockPool
                     |
          +----------+----------+
          |          |          |
          v          v          v
    cache_full   cache_partial  emit_cached
    _blocks      _block         _block_events
          |          |          |
          +----------+----------+
                     |
                     v
              BlockStored
                     |
                     |
       +-------------+-------------+
       |                           |
       v                           v
_remove_cached_block_hashes   reset_prefix_cache
       |                           |
       v                           v
  BlockRemoved              AllBlocksCleared
       |                           |
       +-------------+-------------+
                     |
                     v
               kv_event_queue
                     |
                     v
                take_events()
                     |
                     v
               返回所有事件
               并清空队列
```

主要事件：

| 事件                 | 含义                            |
| ------------------ | ----------------------------- |
| `BlockStored`      | Block 被注册到 Prefix Cache，或被复用  |
| `BlockRemoved`     | Block 的 Prefix Cache Hash 被移除 |
| `AllBlocksCleared` | 全部 Prefix Cache 被清空           |

## **10. 几个核心场景串联**

### **场景 A：新请求分配 KV Block**

```
Scheduler
    |
    v
BlockPool.get_new_blocks(N)
    |
    v
FreeQueue.popleft_n(N)
    |
    v
_maybe_evict_cached_block()
    |
    v
清理可能存在的旧 Prefix Hash
    |
    v
ref_cnt = 1
    |
    v
返回 KVCacheBlock
    |
    v
请求使用 Block 写入 KV Cache
```

### **场景 B：新请求命中 Prefix Cache**

```
Request
   |
   v
BlockPool.get_cached_block()
   |
   v
Hash Map 查询
   |
   v
返回缓存 Block
   |
   v
BlockPool.touch(blocks)
   |
   v
ref_cnt += 1
   |
   v
从 FreeQueue 移除（原本 ref_cnt=0 时）
   |
   v
请求共享已有 KV Cache
```

### **场景 C：请求结束释放 Block**

```
Request 完成
     |
     v
BlockPool.free_blocks()
     |
     v
ref_cnt -= 1
     |
     v
ref_cnt == 0?
     |
     v
判断是否有 Prefix Hash
     |
     +------------------+
     |                  |
     v                  v
   无 Hash             有 Hash
     |                  |
     v                  v
加入 FreeQueue 头部   加入 FreeQueue 尾部
     |                  |
     v                  v
优先复用             保留缓存，等待淘汰
```

### **场景 D：缓存 Block 被重新分配**

```
Scheduler
    |
    v
get_new_blocks()
    |
    v
FreeQueue 取出 Block
    |
    v
_maybe_evict_cached_block()
    |
    v
删除 Prefix Hash
    |
    v
Block 变为可写状态
    |
    v
ref_cnt = 1
    |
    v
新请求开始使用
```

## **11. 最重要的设计逻辑总结**

| 管理维度            | 核心字段 / 结构                      | 核心函数                                                 |
| --------------- | ------------------------------ | ---------------------------------------------------- |
| 物理 Block 管理     | `blocks`                       | `get_new_blocks`                                     |
| 空闲 Block 管理     | `free_block_queue`             | `free_blocks`                                        |
| 生命周期管理          | `ref_cnt`                      | `touch` / `free_blocks`                              |
| Prefix Cache 查询 | `cached_block_hash_to_block`   | `get_cached_block`                                   |
| Prefix Cache 注册 | `block_hash`                   | `cache_full_blocks` / `cache_partial_block`          |
| Hash 生命周期       | `cached_block_hashes_by_block` | `_insert_block_hash` / `_remove_cached_block_hashes` |
| Cache 淘汰        | FreeQueue 顺序                   | `_maybe_evict_cached_block`                          |
| 共享数据保护          | `ref_cnt` / `block_hash`       | `is_block_writable`                                  |
| 延迟复用            | `_reuse_watchers`              | `unpin_blocks` / `_notify_reuse`                     |
| 事件管理            | `kv_event_queue`               | `take_events`                                        |

**理解 BlockPool 最重要的是区分三个层次：**

1. **物理 Block 层**：`blocks` 保存所有 KVCacheBlock，管理物理 Block 的分配与释放。
2. **引用与空闲层**：`ref_cnt + free_block_queue` 决定 Block 是否正在使用、是否可以复用。
3. **Prefix Cache 层**：Hash Map 负责通过 Token 前缀查找已有 Block，FreeQueue 的顺序决定缓存何时被淘汰。

这三个层次相互配合，但职责不同。尤其要记住：**Block 被释放不等于缓存被删除；Block 被缓存也不意味着它正在被请求使用。**
