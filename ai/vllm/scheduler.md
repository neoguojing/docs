- EngineCore.add_request
- - self.get_supported_tasks()
- - self.scheduler.get_kv_connector()： kvcache的分布式获取
  - self.scheduler.get_ec_connector()：多摩太encoder数据的分布式获取
  - self.scheduler.add_request(request) ：
  - - 将新请求加入self.requests 以及self.waiting或者skipped_waiting（依据状态判定）
    - 请求已经存在：则更新请求的状态：比如将状态从WAITING_FOR_STREAMING_REQ->WAITING；或者处理结束状态
```
add_request(request)
    |
    | request_id 已存在
    v
StreamingUpdate.from_request(request)
    |
    v
判断 existing.status
    |
    +-- != WAITING_FOR_STREAMING_REQ
    |       |
    |       +-- streaming_queue 存在
    |       +-- 将 update 放入 streaming_queue
    |
    +-- == WAITING_FOR_STREAMING_REQ
            |
            +-- update != None
            |       |
            |       v
            |   _update_request_as_session()
            |       |
            |       v
            |   更新原 Request 的上下文：包括已经生成的tokenid等等
            |   status = WAITING
            |
            +-- update == None
                    |
                    v
                FINISHED_ABORTED

finish_requests(request_ids, finished_status)
                 |
                 v
       检查 finished_status
                 |
                 v
       解析 request_ids
       ├── str       -> tuple
       ├── Iterable  -> set
       └── None      -> self.requests.keys()
                 |
                 v
       第一阶段：遍历目标 Request
                 |
                 v
       self.requests.get(req_id)
                 |
          +------+------+
          |             |
       不存在/已结束    有效请求
          |             |
          v             v
        跳过       valid_requests
                        |
                        v
               判断 Request.status
                        |
              +---------+----------+
              |                    |
           RUNNING              其他状态
              |                    |
              v                    v
       running_requests      waiting_requests
       _to_remove            _to_remove
                                   |
                       WAITING_FOR_STREAMING_REQ?
                                   |
                              是：计数减一
                                   |
                                   v
       第二阶段：批量移除队列中的 Request
                        |
              +---------+----------+
              |                    |
       running_requests      waiting_requests
              |                    |
       remove_all()          waiting.remove_requests()
                             skipped_waiting.remove_requests()
                        |
                        v
       第三阶段：遍历 valid_requests
                        |
                        v
       判断是否 WAITING_FOR_REMOTE_KVS
                        |
                 +------+------+
                 |             |
                是             否
                 |             |
                 v             v
          判断 KV 接收是否完成   delay_free_blocks=False
          清理接收状态集合
                 |
                 v
          设置 delay_free_blocks
                        |
                        v
          request.status = finished_status
                        |
                        v
          _free_request(request, delay_free_blocks)
                        |
                        v
              返回 valid_requests
```
- EngineCore._maybe_publish_request_counts
- - self.scheduler.get_request_counts() ： return len(self.running), len(self.waiting) + len(self.skipped_waiting)
  - self.scheduler.get_kv_cache_usage()： return self.kv_cache_manager.usage
- EngineCore._process_engine_step
- - EngineCore.step
  - - self.scheduler.has_requests()
    - self.scheduler.schedule：根据当前请求状态、Token 预算、KV Cache 空间以及各种调度约束，决定本轮哪些 Request 可以执行、每个 Request 处理多少 Token、需要分配哪些 KV Block，最终构造 SchedulerOutput 交给 EngineCore / Worker 执行
    - - self.kv_cache_manager.new_step_starts()： 通知KVCacheCoordinator新的一轮请求开始；一般情况下是空函数
    - - running调度循环: 遍历running队列且token_budget>0，每一轮处理一个请求
      - 当前请求已经达到最大输出token上限，continue：request.num_computed_tokens + 1 - (request.num_output_placeholders-1) >= request.num_prompt_tokens + request.max_tokens
      - num_new_tokens 为0,则该请求无需调度
      - 分配和抢占循环 while true
      - - self.ec_connector.ensure_cache_available
        - self.kv_cache_manager.allocate_slots： 返回KVCacheBlocks对象，分配成功则跳出循环
        - 分配失败，从runing队列中依据优先级或者FIFO，获取被抢占的请求：1.FIFO，从running队列删除；2.优先级：要回复已经分配的资源和数据结构
        - self.connector.has_pending_block_frees()
        - self._preempt_request： 仅runing的请求可以被抢占
        - - self.kv_cache_manager.pop_blocks_for_free
          - self.deferred_frees: deque[tuple[int, list[KVCacheBlock]]] = deque()： 需要释放的blocks放入这个队列
          - self.encoder_cache_manager.free(request)
          - request.status = RequestStatus.PREEMPTED
          - self.waiting.prepend_request(request)： 加入等待队列
    - 记录调度的请求，blocks和buget递减等等
    - - waiting 调度循环token_budget>0 和等待队列不未空：调度暂停或者请求抢占（资源不足）则不进行等待队列调度
      - 总请求数校验： if num_running >= self.max_num_running_reqs: 中止等待调度
      -  self._select_waiting_queue_for_scheduling()：选择skipped_waiting或者waiting队列
```
_select_waiting_queue_for_scheduling()
                  |
          policy == FCFS ?
             /        \
           Yes         No
            |           |
    skipped_waiting    两个队列
       非空？           都非空？
       /   \           /    \
     Yes   No        Yes     No
      |     |         |       |
  返回skip  返回     比较两个  返回非空
           waiting   队头请求   队列
                      |
               waiting_req <
               skipped_req ?
                  /     \
                Yes      No
                 |        |
             返回waiting  返回skipped
```
      - 提取一个请求，1.尝试解除其阻塞状态，依然阻塞则跳过；2.request.num_stale_output_tokens > 0有尚未交付的token则暂时跳过； 维护一个step_skipped_waiting临时跳过等待队列
      -  若请求没有被计算的token：self._get_local_prefix_cache_hit，获取命中的前缀token
      - 计算该请求需要调度的token数：num_new_tokens = request.num_tokens - num_computed_tokens
      -  self.kv_cache_manager.get_computed_blocks
      -  self.kv_cache_manager.allocate_slots： 为需要调度的token分配blocks
      - 请求出队，并加入running队列，加入scheduled_new_reqs，scheduled_resumed_reqs，调整预算
      - self.skipped_waiting.prepend_requests(step_skipped_waiting)：跳过的请求放入队列
      - self.kv_cache_manager.get_num_common_prefix_blocks(any_request_id)：获取最长共用prefix
      -  self.connector.update_state_after_alloc
    - - 构建[NewRequestData]
    - - _make_cached_request_data：构建CachedRequestData
      - self.kv_cache_manager.take_boundary_state_offloads():用于Mamba
      - kv_cache_block_copies, cow_retained_blocks = (
            self.kv_cache_manager.take_kv_cache_block_copies()
        )： 获取需要copy的block，因为写时复制需要保留的blocks
      - self._free_cow_retained_blocks(cow_retained_blocks, self.sched_step_seq + 1)： 直接释放或者请求放入defer_block_free
      - SchedulerOutput 构建
      - self._update_after_schedule：更新scheduel 和 request的状态
    - self.model_executor.execute_model:model_output = future.result()
    - self.scheduler.get_grammar_bitmask： 对需要结构话输出的请求，生成结构化输出掩码举证，用于过滤非法字符
    - self.scheduler.update_from_output：
    - - 负责接收 ModelRunner 的执行结果，更新 Scheduler 内部请求状态，并将本轮执行结果整理成 EngineCoreOutputs 返回给上层
    - - processed_step_seq+=1

```
self.max_num_running_reqs = self.scheduler_config.max_num_seqs ： 单次调度中最大处理的请求数，默认128
self.max_num_scheduled_tokens = (  ：单次最大调度token数量：默认2048
            self.scheduler_config.max_num_scheduled_tokens
            if self.scheduler_config.max_num_scheduled_tokens is not None
            else self.scheduler_config.max_num_batched_tokens
        )
Request.num_output_placeholders : 记录异步调度中已预留、但尚未确认的输出 Token 数量
Request.num_output_tokens_in_flight : 请求被抢占时仍在途、尚未返回的输出 Token 数量；返回后需要接收，但不能修改已重置的计数器
Request.num_prompt_tokens :输入 prompt 的总 token 数
Request.num_computed_tokens :	已完成计算的 token 数量
Request.num_tokens_with_spec = len(self._all_token_ids# Prompt + 已生成的真实输出 Token) + len(self.spec_token_ids# Speculative Decoding 产生的候选 Token) ： 包含未被计算的token数量

self.deferred_frees: deque[tuple[int, list[KVCacheBlock]]] = deque()：
fence_seq	释放屏障序号，表示至少需要完成到哪个 Step
blocks	等待释放的 KV Cache Block 列表



| 参数                       | 类型                           | 含义                                                         |
| ------------------------ | ---------------------------- | ---------------------------------------------------------- |
| `scheduled_new_reqs`     | `list[Request]`              | 本轮新加入调度的请求（Waiting → Running）                              |
| `scheduled_resumed_reqs` | `list[Request]`              | 本轮恢复调度的请求（被 Preempt 的请求重新参与调度）                             |
| `scheduled_running_reqs` | `list[Request]`              | 本轮继续参与调度的 Running 请求                                       |
| `preempted_reqs`         | `list[Request]`              | 本轮被抢占（Preempt）的请求，通常因 KV Cache 资源不足等原因                     |
| `req_to_new_blocks`      | `dict[str, KVCacheBlocks]`   | Request ID 到本轮新分配 KV Cache Blocks 的映射                      |
| `num_scheduled_tokens`   | `dict[str, int]`             | Request ID 到本轮调度 Token 数量的映射                               |
| `token_budget`           | `int`  2048                  | 本轮剩余可调度 Token 预算，初始化为 `max_num_scheduled_tokens`，调度过程中逐步扣减 |
| `spec`                   | `SpeculativeConfig \\| None` | 推测解码配置对象，没有启用推测解码时为 `None`                                 |
| `draft_slots`            | `int`                        | 推测解码每个请求最多需要预留的新 Draft Token Slot 数量；未启用推测解码时为 0           |
| `input_budget`           | `int`  2048                  | 本轮 Batch 的 Token 总处理预算，初始化为 `max_num_batched_tokens`       |

num_new_tokens = (
      request.num_tokens_with_spec
      + request.num_output_placeholders
      - request.num_computed_tokens
  )
num_new_tokens 需要小于 token_budget 和 input_budget；两个budget会递减，即会在每轮调度中被消耗
num_new_tokens 需要小于 self.max_model_len - request.num_computed_tokens （剩余上下文长度）
max_model_len（上下文窗口长度）是针对每个 Request 单独限制的

self.sched_step_seq = 0 ： 已调度的非空 Step 序号
self.processed_step_seq = 0 已完成处理的非空 Step 序号

以下体现了continue batching的思想
| 场景             | 已有 Token num_tokens_with_spec | 已计算 Token num_computed_tokens | 差值  |
| -------------- | -------- | --------- | --- |
| 刚接收请求（Prefill） | 100      | 0         | 100 |
| Prefill 计算一部分  | 100      | 64        | 36  |
| Prefill 全部完成   | 100      | 100       | 0   |
| Decode 生成 T101 | 101      | 100       | 1   |
| T101 计算完成      | 101      | 101       | 0   |
| Decode 生成 T102 | 102      | 101       | 1   |

每个 Token 在经过每一层 Transformer 时，都需要通过该层的 Wk、Wv 投影矩阵，计算出自己的 K、V 向量，然后写入 KV Cache。

用户输入：
T1 T2 T3 T4 T5
        |
        v
     Prefill
        |
        v
T1 T2 T3 T4 T5
全部计算完成
        |
        v
   Decode 预测
        |
        v
T1 T2 T3 T4 T5 T6
                  ^
                  |
             T6 已生成
             尚未计算
        |
        v
   下一轮 Decode
        |
        v
模型计算 T6，生成 KV Cache
        |
        v
T1 T2 T3 T4 T5 T6 T7
                     ^
                     |
                 T7 已生成
                 尚未计算


Scheduler.schedule()
        |
        v
生成 SchedulerOutput
        |
        v
EngineCore 获取 Grammar Bitmask
        |
        v
Scheduler.get_grammar_bitmask()
        |
        +-- 筛选结构化输出请求
        |
        +-- StructuredOutputManager
        |       |
        |       v
        |   grammar_bitmask()
        |       |
        |       v
        |   生成 Token 约束矩阵
        |
        v
GrammarOutput
        |
        v
ModelExecutor.sample_tokens()
        |
        v
应用 Grammar 约束
        |
        v
采样合法 Token
```
```
update_from_output(
    scheduler_output,
    model_runner_output
)
        |
        v
[1. 前置处理]
        |
        +--> 提取 ModelRunnerOutput 数据
        |
        +--> 释放延迟释放的 KV Blocks
        |
        +--> 收集 Perf Stats
        |
        v
[2. KV Connector 结果处理]
        |
        +--> 处理 failed_recving
        |
        +--> 处理 invalid_block_ids
        |
        +--> 收集失败请求 ID
        |
        v
[3. Routed Experts 数据处理]
        |
        +--> store_batch() 保存专家路由数据
        |
        +--> 构建 request routing offset
        |
        v
[4. 遍历本轮调度请求]
        |
        |  for req_id, num_tokens_scheduled
        |      in num_scheduled_tokens.items()
        |
        +--> 更新 num_in_flight_tokens
        |
        +--> 判断请求是否失效
        |       |
        |       +--> KV 加载失败：跳过
        |       +--> Request 不存在/已结束：跳过
        |       +--> stale output 需要丢弃：跳过
        |
        +--> 获取本请求生成的 Token
        |
        +--> Speculative Decoding 处理
        |       |
        |       +--> 计算 Draft Tokens
        |       +--> 计算 Accepted Tokens
        |       +--> 计算 Rejected Tokens
        |       +--> 回滚被拒绝的 Token 计数
        |       +--> 更新 Spec Decode Stats
        |
        +--> 释放 Encoder Inputs
        |
        +--> 更新请求输出
        |       |
        |       +--> _update_request_with_output()
        |       +--> 更新 Token / Stop 状态
        |       +--> Pooling 输出处理
        |       +--> Encoder-only 完成判断
        |
        +--> Grammar Token 校验
        |       |
        |       +--> 校验失败：FINISHED_ERROR
        |
        +--> Routed Experts 数据提取
        |
        +--> 判断是否需要输出
        |       |
        |       +--> 提取 Prefill Stats
        |
        +--> 请求停止处理
        |       |
        |       +--> 获取 finish_reason
        |       +--> _handle_stopped_request()
        |       +--> 请求真正结束：_free_request()
        |       +--> 记录 stopped requests
        |
        +--> 提取 Logprobs
        |
        +--> 提取 Sampling Mask
        |
        +--> 更新 NaN Logits 统计
        |
        +--> 构建 EngineCoreOutput
        |       |
        |       +--> 按 client_index 分组
        |
        v
[5. 请求队列清理]
        |
        +--> running 队列移除 stopped requests
        |
        +--> waiting / skipped_waiting 移除
        |
        v
[6. 错误请求处理]
        |
        +--> Grammar Compile Error
        +--> KV Load Failure
        +--> EC Connector 不可用请求
        |
        +--> finish_requests(FINISHED_ERROR)
        |
        v
[7. Connector 状态更新]
        |
        +--> _update_from_kv_xfer_finished()
        |
        +--> ec_connector.update_connector_output()
        |
        +--> 收集 KV Connector Stats
        |
        v
[8. KV Cache Events 收集与发布]
        |
        +--> kv_cache_manager.take_events()
        +--> connector.take_events()
        +--> KVEventBatch()
        +--> kv_event_publisher.publish()
        |
        v
[9. 组装最终返回结果]
        |
        +--> EngineCoreOutputs 按 client_index 分组
        |
        +--> 补充 finished_requests
        |
        +--> make_stats()
        |       |
        |       +--> Spec Decoding Stats
        |       +--> KV Connector Stats
        |       +--> CUDA Graph Stats
        |       +--> Perf Stats
        |
        +--> 将 Scheduler Stats 附加到一个 Client
        |
        v
[10. return]
        |
        v
dict[int, EngineCoreOutputs]
```
- Scheduler
- - self.requests: dict[str, Request] = {}：
  - - Request 包含RequestStatus状态，用来判断当前请求的状态
    - streaming_queue：
  - self.running: list[Request] = []
  - self.waiting = create_request_queue(self.policy)： 基于策略决定是FIFO队列还是优先级队列；优先级队列：(priority, arrival_time，request_id)
  - self.skipped_waiting = create_request_queue(self.policy)：底层实现：dequeue和heapq；该队列用于等待其他资源而不能被调度的请求

- 请求状态
`RequestStatus` 继承自 `enum.IntEnum`，因此各状态具有可比较的整数值顺序；注释明确指出 **`PREEMPTED` 之后的状态均视为终态（finished）**。按生命周期阶段整理如下：

| 枚举名 | 所属阶段 | 含义与触发场景 |
| --- | --- | --- |
| `WAITING` | 等待调度 | 已进入队列，等待调度器分配资源（KV block、计算槽位等）开始执行。 |
| `WAITING_FOR_STRUCTURED_OUTPUT_GRAMMAR` | 等待前置依赖 | 带有结构化输出约束（如 JSON schema / 正则 / 语法）的请求，等待语法/FSM 状态机准备就绪。 |
| `WAITING_FOR_REMOTE_KVS` | 等待前置依赖 | 在 P/D 分离等分布式 KV 传输场景下，等待远端 KV cache 拉取完成。 |
| `WAITING_FOR_STREAMING_REQ` | 等待前置依赖 | 流式输入/交互场景下，等待后续流式请求数据到达。即支持同一个请求的分段输入,当前输入一个请求，后面再输入一个请求进行流式处理 实时音频等双向交互场景 |
| `RUNNING` | 执行中 | 已被调度器选中，正在参与 prefill 或 decode 前向计算。 |
| `PREEMPTED` | 抢占挂起 | 显存/KV block 资源紧张时被调度器抢占移出运行队列，后续可重新排队恢复执行（**非终态**）。 |
| `FINISHED_STOPPED` | 终态（正常结束） | 命中停止条件（如 EOS token、自定义 stop token 或 stop 字符串）而正常结束。 |
| `FINISHED_LENGTH_CAPPED` | 终态（达到上限） | 生成长度达到 `max_tokens` 或模型上下文长度上限而结束。 |
| `FINISHED_ABORTED` | 终态（异常/主动中止） | 请求被客户端断开、主动取消或因中止逻辑提前终止。 |
| `FINISHED_IGNORED` | 终态（被拒绝/忽略） | 因输入超长、参数非法或准入策略限制等未被执行/被跳过而结束。 |
| `FINISHED_ERROR` | 终态（异常/主动中止） | 执行或推理过程中发生错误（如异常、数值损坏等）而终止。 |
| `FINISHED_REPETITION` | 终态（触发退出策略） | 检测到重复生成达到设定限制/惩罚退出条件而结束。 |

# vLLM Scheduler 深度解析：请求生命周期与批处理调度

> 本章围绕 vLLM V1 Engine Core 中的 `Scheduler`
> 展开。以请求生命周期为主线，分析调度器的职责边界、核心类与状态、`schedule()`
> 调度算法、Token 进度模型，以及 Continuous Batching、Chunked Prefill
> 如何通过每轮调度实现。KV Cache 仅介绍与调度决策直接相关的部分。
>
> 内容以本次提供的源码阅读笔记为基础。代码字段和方法名以笔记所对应的
> vLLM 版本为准；不同版本可能存在实现差异。

------------------------------------------------------------------------

## 1. Scheduler 的定位：连接请求与模型执行的控制平面

`Scheduler` 是 vLLM V1 Engine Core
中负责制定执行计划的核心组件。它决定当前模型执行 Step 中：

-   哪些 Request 可以参与执行；
-   每个 Request 本轮需要处理多少 Token；
-   当前请求需要哪些 KV Cache Block；
-   KV Cache 不足时是否需要抢占已有请求；
-   多模态 Encoder 输入、远程 KV、结构化输出等依赖是否满足；
-   模型执行结束后，如何更新 Request 状态并回收资源。

Scheduler **负责制定执行计划，不负责执行模型计算**。模型计算由 Model
Runner / Worker 执行，Scheduler 消费执行结果并进入下一轮调度。

### 1.1 Scheduler 在 Engine Core 中的位置

``` text
                         Engine Core
                              |
                              v
                         Scheduler
                 +------------+-------------+
                 |            |             |
                 v            v             v
              请求管理      Token 调度     KV Cache 管理
                 |            |             |
                 +------------+-------------+
                              |
                              | SchedulerOutput
                              v
                         Model Runner
                 +------------+-------------+
                 |            |             |
                 v            v             v
              输入准备      Model Forward   Sampling
                 |            |             |
                 +------------+-------------+
                              |
                              | ModelRunnerOutput
                              v
                         Scheduler
                              |
                              v
                      更新 Request 状态
                              |
                              v
                       EngineCoreOutputs
```

二者形成一个迭代执行闭环：

1.  Scheduler 根据当前请求和资源状态生成 `SchedulerOutput`。
2.  Model Runner 根据调度结果准备输入、执行模型前向和采样。
3.  Model Runner 返回 `ModelRunnerOutput`。
4.  Scheduler 通过 `update_from_output()` 消费结果，更新
    Token、状态和资源。
5.  Engine Core 继续下一轮 Step，直到没有待处理请求或调度被暂停。

### 1.2 Scheduler 的职责边界

  ----------------------------------------------------------------------------------
  职责                                主要内容
  ----------------------------------- ----------------------------------------------
  请求调度                            管理 Running、Waiting、Skipped Waiting 请求

  Token 调度                          计算每个请求本轮需要处理的 Token 数

  KV Cache 协调                       通过 `KVCacheManager` 申请资源；资源不足时可能触发抢占

  请求抢占                            KV 资源不足时选择 Running 请求进行 Preemption

  多模态调度                          管理 Encoder 输入预算和 Encoder Cache

  分布式 KV                           通过 KV Connector 协调远程 KV 加载、保存和传输

  批处理优化                          通过每轮重新组 Batch 实现 Continuous Batching；通过 Token
                                      Budget 限制单轮 Prefill 规模

  状态管理                            消费模型执行结果，更新请求进度并判断是否结束
  ----------------------------------------------------------------------------------

需要区分：Scheduler 负责调度决策和状态协调；KV Cache 的具体 Block 管理由
`KVCacheManager` 承担；模型计算则由执行侧完成。

------------------------------------------------------------------------

## 2. EngineCore 调用入口与请求管理

理解 Scheduler 不应只从 `schedule()` 开始。请求进入 Engine
Core、被加入队列、被调度、执行和结束，是一条完整链路。

### 2.1 EngineCore.add_request()

Engine Core 接收请求后，会获取当前支持的任务类型，并取得 Scheduler 中的
KV Connector、Encoder Cache Connector 等组件，再调用：

``` python
self.scheduler.add_request(request)
```

对于新请求，Scheduler 将其登记到 `self.requests`，并根据请求状态加入
`waiting` 或 `skipped_waiting` 等队列。

对于已存在的 Request ID，则可能进入 Streaming Update
路径，而不是创建一个全新的 Request。

#### 已存在 Request 的 Streaming Update

``` text
add_request(request)
    |
    | request_id 已存在
    v
StreamingUpdate.from_request(request)
    |
    v
判断 existing.status
    |
    +-- != WAITING_FOR_STREAMING_REQ
    |       |
    |       +-- streaming_queue 存在
    |       +-- 将 update 放入 streaming_queue
    |
    +-- == WAITING_FOR_STREAMING_REQ
            |
            +-- update != None
            |       |
            |       v
            |   _update_request_as_session()
            |       |
            |       v
            |   更新原 Request 上下文
            |   （包括已有/新到达的 Token 信息）
            |       |
            |       v
            |   status = WAITING
            |
            +-- update == None
                    |
                    v
                FINISHED_ABORTED
```

这里体现了一个重要区别：同一个 Request
可以在流式交互过程中接收后续输入，Scheduler
需要更新已有会话上下文，而不一定重新创建请求。

`WAITING_FOR_STREAMING_REQ`
表示请求暂时等待后续流式输入。笔记中将实时音频等双向交互场景作为典型理解场景。

### 2.2 finish_requests()：批量结束请求

`finish_requests(request_ids, finished_status)`
用于批量结束指定请求，也可以处理全部请求。

请求 ID 参数的解析方式：

  输入         处理方式
  ------------ -----------------------------
  `str`        转为单元素 tuple
  `Iterable`   转为 set
  `None`       使用 `self.requests.keys()`

整体分为三个阶段。

``` text
finish_requests(request_ids, finished_status)
                 |
                 v
          检查 finished_status
                 |
                 v
          解析 request_ids
                 |
                 v
       [阶段一：筛选有效请求]
                 |
                 v
       self.requests.get(req_id)
                 |
          +------+------+
          |             |
       不存在/已结束    有效请求
          |             |
          v             v
         跳过       valid_requests
                        |
                        v
                判断 Request.status
                        |
              +---------+----------+
              |                    |
           RUNNING              其他状态
              |                    |
              v                    v
        running_requests      waiting_requests
        _to_remove            _to_remove
                                   |
                        WAITING_FOR_STREAMING_REQ?
                                   |
                              是：相关计数减一
                                   |
                                   v
       [阶段二：批量移除请求队列]
                        |
              +---------+----------+
              |                    |
        running_requests      waiting_requests
              |                    |
        remove_all()          waiting.remove_requests()
                              skipped_waiting.remove_requests()
                        |
                        v
       [阶段三：更新状态并释放资源]
                        |
                        v
                遍历 valid_requests
                        |
                        v
              判断是否 WAITING_FOR_REMOTE_KVS
                        |
                 +------+------+
                 |             |
                是             否
                 |             |
                 v             v
          检查 KV 接收状态     delay_free_blocks=False
          并清理相关集合
                 |
                 v
          确定 delay_free_blocks
                        |
                        v
          request.status = finished_status
                        |
                        v
          _free_request(request, delay_free_blocks)
                        |
                        v
              返回 valid_requests
```

这个过程不是简单地给 Request
设置一个结束状态。它还要从对应队列中移除请求、处理远程 KV
接收状态，并根据资源是否仍可能被异步任务使用，决定是否延迟释放 Block。

### 2.3 EngineCore 的请求数量与 KV 使用量

Engine Core 可以通过 Scheduler 获取运行和等待请求数量：

``` python
self.scheduler.get_request_counts()
```

笔记中对应的统计逻辑为：

``` python
return (
    len(self.running),
    len(self.waiting) + len(self.skipped_waiting),
)
```

KV Cache 使用量则通过：

``` python
self.scheduler.get_kv_cache_usage()
```

获取，其值来自：

``` python
self.kv_cache_manager.usage
```

这两类指标分别反映请求队列状态和 KV Cache 资源使用情况。

------------------------------------------------------------------------

## 3. Scheduler 的核心类与协作关系

Scheduler
并不是一个独立完成所有工作的类，而是通过多个协作组件完成请求管理、缓存管理和执行结果传递。

### 3.1 核心类关系

``` text
                   SchedulerInterface
                          ^
                          |
                       Scheduler
                          |
       +------------------+-------------------+
       |                  |                   |
       v                  v                   v
    Request          RequestQueue       KVCacheManager
       |                  |                   |
       |              Waiting Queue       KVCacheBlocks
       |              Skipped Queue           |
       |                                      v
       |                                  KVCacheBlock
       |
       +------------------+
                          |
                          v
                    SchedulerOutput
                          |
                          v
                     Model Runner
                          |
                          v
                  ModelRunnerOutput
                          |
                          v
                   EngineCoreOutputs


       Scheduler
          |
          +---------------------------+
          |                           |
          v                           v
  EncoderCacheManager             KVConnector
          |                           |
          v                           v
     Encoder Cache              Remote KV Transfer


       Scheduler
          |
          v
  StructuredOutputManager
          |
          v
    Grammar / Bitmask
```

### 3.2 主要类职责

  ------------------------------------------------------------------------------------
  类                          职责                    说明
  --------------------------- ----------------------- --------------------------------
  `SchedulerInterface`        抽象接口                定义 Scheduler 对外操作

  `Scheduler`                 调度实现                统一管理请求、Token 和资源调度

  `Request`                   请求状态                保存 Prompt、Output、Token
                                                      进度及状态

  `RequestQueue`              请求队列                管理 Waiting 请求及调度顺序

  `KVCacheManager`            KV 管理                 管理 KV Block 分配、释放和
                                                      Prefix Cache

  `KVCacheBlocks`             Block 集合              表示分配给请求或参与操作的一组
                                                      KV Block

  `KVCacheBlock`              单个 Block              KV Cache 的 Block 管理对象

  `EncoderCacheManager`       Encoder Cache 管理      管理多模态 Encoder 缓存

  `SchedulerOutput`           调度结果                Scheduler 传给 Model Runner
                                                      的执行计划

  `ModelRunnerOutput`         模型执行结果            Model Runner 返回给 Scheduler
                                                      的执行结果

  `KVConnectorBase_V1`        KV 传输接口             协调远程 KV 加载、保存和传输

  `ECConnectorBase`           Encoder Cache 传输      协调远程 Encoder Cache 传输

  `StructuredOutputManager`   结构化输出管理          管理 Grammar 等约束输出能力
  ------------------------------------------------------------------------------------

注意：

-   `Scheduler` 继承 `SchedulerInterface`。
-   `KVCacheManager`、`RequestQueue`、`EncoderCacheManager` 是 Scheduler
    的协作组件，不是其子类。
-   `SchedulerOutput` 和 `ModelRunnerOutput` 的数据流方向相反：前者由
    Scheduler 产生，后者由 Model Runner 产生。

------------------------------------------------------------------------

## 4. Scheduler 初始化与关键调度约束

### 4.1 初始化入口

``` python
class Scheduler(SchedulerInterface):
    def __init__(
        self,
        vllm_config: VllmConfig,
        kv_cache_config: KVCacheConfig,
        structured_output_manager: StructuredOutputManager,
        block_size: int,
        hash_block_size: int | None = None,
        mm_registry: MultiModalRegistry = MULTIMODAL_REGISTRY,
        include_finished_set: bool = False,
        log_stats: bool = False,
    ) -> None:
        ...
```

初始化主要完成以下工作：

1.  保存模型、调度、缓存、并行等配置。
2.  初始化请求队列和请求状态容器。
3.  初始化 `KVCacheManager`。
4.  初始化 `EncoderCacheManager` 和相关 Connector。
5.  初始化 Speculative Decoding、Mamba、监控和 KV Events 等辅助能力。

``` text
                  Scheduler.__init__()
                           |
          +----------------+----------------+
          |                |                |
          v                v                v
       配置初始化        请求管理初始化      资源管理初始化
          |                |                |
      VllmConfig       requests           KVCacheManager
      SchedulerConfig  waiting            EncoderCacheManager
      CacheConfig      skipped_waiting    KVConnector
      ParallelConfig   running            ECConnector
          |                |                |
          +----------------+----------------+
                           |
                           v
                      高级能力初始化
                           |
          +----------------+----------------+
          |                |                |
          v                v                v
       Spec Decode       Mamba           Metrics
       EAGLE / MTP       Cache           KV Events
```

### 4.2 重要配置

  配置                     作用
  ------------------------ -----------------------------------
  `scheduler_config`       调度策略、最大请求数和 Token 预算
  `cache_config`           Prefix Cache、KV Cache 相关配置
  `parallel_config`        DP、PP、DCP 等并行配置
  `speculative_config`     Speculative Decoding 配置
  `kv_transfer_config`     KV 传输配置
  `ec_transfer_config`     Encoder Cache 传输配置
  `observability_config`   Metrics、性能监控配置

### 4.3 三个核心调度约束

``` python
self.max_num_running_reqs = self.scheduler_config.max_num_seqs

self.max_num_scheduled_tokens = (
    self.scheduler_config.max_num_scheduled_tokens
    if self.scheduler_config.max_num_scheduled_tokens is not None
    else self.scheduler_config.max_num_batched_tokens
)

self.max_model_len = vllm_config.model_config.max_model_len
```

  变量                         含义
  ---------------------------- --------------------------------------
  `max_num_running_reqs`       同时处于运行调度集合中的最大请求数量
  `max_num_scheduled_tokens`   单个调度 Step 的 Token 调度预算上限
  `max_model_len`              单个 Request 的最大序列长度约束

需要区分请求数量和 Token 数量：一个限制当前参与运行的 Request
数，另一个限制本轮可以调度的 Token 总量。`max_model_len` 则是每个
Request 自身的上下文长度限制。

------------------------------------------------------------------------

## 5. Scheduler 的核心数据结构

### 5.1 请求容器

``` python
self.requests: dict[str, Request] = {}
self.waiting = create_request_queue(self.policy)
self.skipped_waiting = create_request_queue(self.policy)
self.running: list[Request] = []
```

部分实现还维护：

``` python
self.finished_req_ids
self.reset_preempted_req_ids
```

这些集合用于向执行侧传递请求完成、抢占后状态重置等信息。

``` text
                       requests
                    dict[req_id, Request]
                           |
             +-------------+-------------+
             |             |             |
             v             v             v
          waiting     skipped_waiting   running
             |             |             |
          等待调度      暂时不能调度     已进入运行队列
             |             |             |
             +-------------+-------------+
                           |
                           v
                        schedule()
```

  ----------------------------------------------------------------------------------------
  容器                        类型                    作用
  --------------------------- ----------------------- ------------------------------------
  `requests`                  `dict`                  Scheduler 管理的 Request 索引

  `waiting`                   `RequestQueue`          等待调度的请求

  `skipped_waiting`           `RequestQueue`          因异步依赖或调度约束暂时跳过的请求

  `running`                   `list`                  已进入运行队列的请求

  `finished_req_ids`          `set`                   通知执行侧清理已完成请求的状态

  `reset_preempted_req_ids`   `set`                   通知执行侧处理被抢占请求的状态重置
  ----------------------------------------------------------------------------------------

`requests` 不等价于
`waiting + skipped_waiting + running`。请求完成后，可能仍有异步 KV
传输等清理工作，因此请求索引和调度队列的生命周期不一定完全同步。

### 5.2 为什么需要 skipped_waiting？

进入 Waiting 队列并不意味着请求当前一定可以执行。例如：

-   远程 KV 尚未加载完成；
-   Encoder Cache 尚不可用；
-   异步 KV 传输尚未完成；
-   请求存在其他暂时不能满足的调度约束。

如果一个请求暂时不能调度就阻塞整个队列，会降低其他请求的执行机会。因此
Scheduler 可以暂时跳过该请求，将其放入
`skipped_waiting`，继续检查其他请求。

`skipped_waiting` 不是错误队列，而是调度过程中的临时等待集合。

### 5.3 RequestQueue 与调度策略

``` python
self.policy = SchedulingPolicy(self.scheduler_config.policy)
self.waiting = create_request_queue(self.policy)
self.skipped_waiting = create_request_queue(self.policy)
```

  策略         含义                      特点
  ------------ ------------------------- --------------------
  `FCFS`       First Come First Served   先到先服务
  `PRIORITY`   优先级调度                根据请求优先级排序

优先级队列的排序信息涉及
`(priority, arrival_time, request_id)`。两个等待队列之间如何选择，则由
`_select_waiting_queue_for_scheduling()` 决定。

``` text
_select_waiting_queue_for_scheduling()
                  |
             policy == FCFS ?
                /       \
              Yes        No
               |          |
       skipped_waiting   两个队列
          非空？         都非空？
          /  \           /  \
        Yes  No         Yes  No
         |    |          |    |
       返回  返回       比较队首  返回非空
       skip waiting     请求顺序  队列
                          |
                    waiting_req <
                    skipped_req ?
                       /     \
                     Yes      No
                      |        |
                   waiting  skipped
```

FCFS 情况下，笔记记录的逻辑是优先检查 `skipped_waiting`，若其为空则检查
`waiting`。优先级策略下，如果两个队列都非空，则比较两个队首请求的排序关系。

------------------------------------------------------------------------

## 6. Request 生命周期与状态模型

Scheduler 的调度行为围绕 `Request.status`
展开。理解状态，才能理解请求何时能被调度、何时需要跳过、何时能够恢复，以及何时真正结束。

### 6.1 RequestStatus

`RequestStatus` 继承自
`enum.IntEnum`。笔记所对应的实现通过枚举顺序区分未完成状态与结束状态，注释指出
`PREEMPTED` 之后的状态均视为 finished。需要注意：`PREEMPTED`
表示被抢占、等待恢复，并不意味着请求生命周期结束。

  ------------------------------------------------------------------------------------------------------------
  枚举名                                    所属阶段                含义与触发场景
  ----------------------------------------- ----------------------- ------------------------------------------
  `WAITING`                                 等待调度                已进入队列，等待分配 KV Block 等资源

  `WAITING_FOR_STRUCTURED_OUTPUT_GRAMMAR`   等待前置依赖            等待 Grammar / FSM 状态机准备就绪

  `WAITING_FOR_REMOTE_KVS`                  等待前置依赖            等待远端 KV Cache 拉取完成

  `WAITING_FOR_STREAMING_REQ`               等待前置依赖            流式输入场景下等待后续请求数据

  `RUNNING`                                 执行中                  已被调度，参与 Prefill 或 Decode 前向计算

  `PREEMPTED`                               抢占挂起                资源不足时被移出运行队列，后续可重新排队

  `FINISHED_STOPPED`                        正常结束                命中 EOS、Stop Token 或 Stop
                                                                    字符串等停止条件

  `FINISHED_LENGTH_CAPPED`                  正常结束                达到 `max_tokens` 或模型上下文长度上限

  `FINISHED_ABORTED`                        中止结束                客户端断开、主动取消或被中止

  `FINISHED_IGNORED`                        忽略结束                输入超长、参数非法或准入策略限制等

  `FINISHED_ERROR`                          错误结束                推理过程中发生错误

  `FINISHED_REPETITION`                     策略结束                触发重复生成退出策略
  ------------------------------------------------------------------------------------------------------------

核心理解：

-   `WAITING`：具备进入调度检查的资格，但不保证本轮一定能够执行。
-   `WAITING_FOR_*`：存在前置依赖，依赖未满足时不能直接执行。
-   `RUNNING`：已进入运行集合，后续每轮仍需重新计算本轮 Token
    和资源需求。
-   `PREEMPTED`：临时让出资源，后续可以重新调度。
-   `FINISHED_*`：请求结束，需要执行相应的清理和资源回收。

### 6.2 请求生命周期主线

``` text
                   add_request()
                        |
                        v
                  创建 / 更新 Request
                        |
                        v
                     waiting
                        |
                        v
                    schedule()
                        |
             检查依赖与调度约束
                        |
                        v
                 分配 KV Cache
                        |
              +---------+---------+
              |                   |
              v                   v
           成功分配             分配失败
              |                   |
              |                   v
              |               Preemption
              |                   |
              |                   v
              |             重新进入 Waiting
              |
              v
         SchedulerOutput
              |
              v
          Model Runner
              |
              v
        ModelRunnerOutput
              |
              v
      update_from_output()
              |
              v
        更新 Request 状态
              |
         +----+----+
         |         |
         v         v
      未完成     已完成
         |         |
         v         v
      running  _free_request()
                   |
                   v
              释放或延迟释放资源
```

### 6.3 RequestStatus 状态流转图

下面把状态变化按“进入调度前、参与执行、暂时挂起、结束”组织。图中只表示笔记所涉及的主要路径；`skipped_waiting` 是队列，不是 `RequestStatus`。

``` text
                         add_request()
                              |
                              v
                    检查请求前置条件
                              |
             +----------------+----------------+
             |                |                |
             v                v                v
          WAITING       WAITING_FOR_*     WAITING_FOR_*
                        STRUCTURED_       REMOTE_KVS /
                        OUTPUT_GRAMMAR    STREAMING_REQ
             |                |                |
             |          Grammar 就绪       依赖满足 /
             |                |             收到后续输入
             |                |                |
             +----------------+----------------+
                              |
                              v
                           WAITING
                              |
                    schedule() 选中请求
                              |
                              v
                           RUNNING
                              |
              +---------------+----------------+
              |               |                |
              v               v                v
        本轮执行后仍未完成  资源不足被抢占      满足结束条件
              |               |                |
              |               v                v
              |           PREEMPTED         FINISHED_*
              |               |                |
              |         放回等待队列             v
              |               |            _free_request()
              |               |
              +---------------+
                后续 Step 继续调度
```

补充说明：

- `WAITING_FOR_STRUCTURED_OUTPUT_GRAMMAR`、`WAITING_FOR_REMOTE_KVS`、`WAITING_FOR_STREAMING_REQ` 表示请求因前置条件未满足而等待；条件满足后才重新具备正常调度条件。
- `RUNNING` 并不表示请求每个 Step 都一定获得执行预算；它表示请求已在运行集合中，后续仍需通过 `schedule()` 的预算和资源检查。
- `PREEMPTED` 是可恢复的挂起状态。请求会重新进入等待调度路径，后续成功调度时恢复执行。
- `FINISHED_*` 是终态，结束处理会清理请求及其相关资源。

### 6.4 状态与队列不是一回事

请求状态描述请求所处的生命周期阶段；`running`、`waiting`、`skipped_waiting` 描述 Scheduler 当前把请求放在哪个调度容器中。两者有关联，但不能一一等同。

``` text
requests[request_id]  --保存 Request 对象索引
       |
       +---- running          已进入运行集合
       |
       +---- waiting          等待被检查和调度
       |
       +---- skipped_waiting  本轮暂时无法调度，稍后再检查
       |
       +---- 不在调度队列      例如已结束、正在处理清理或其他过渡阶段
```

特别是：

- `skipped_waiting` 不对应某个独立的 `RequestStatus`。请求可能因为远程依赖、异步输出或其他临时约束而被暂时跳过。
- `PREEMPTED` 是 Request 状态；被抢占请求会重新放入等待队列，等待后续重新调度。
- 请求完成后会从运行/等待队列移除，并进入结束清理流程。

------------------------------------------------------------------------

## 7. Token 进度模型：Scheduler 如何统一处理 Prefill 和 Decode

这是理解 `schedule()` 最重要的部分之一。

### 7.1 Scheduler 没有独立的 Prefill / Decode 调度阶段

源码注释指出：

``` python
# There's no "decoding phase" nor "prefill phase" in the scheduler.
```

Scheduler 不采用"先执行 Prefill 阶段，再执行 Decode
阶段"的简单分段模型，而是统一根据 Request 当前拥有的 Token
和已经完成计算的 Token，计算本轮还有多少 Token 需要处理。

核心变量：

  ----------------------------------------------------------------------------
  变量                                    含义
  --------------------------------------- ------------------------------------
  `request.num_prompt_tokens`             输入 Prompt 的总 Token 数

  `request.num_computed_tokens`           已完成计算的 Token 数

  `request.num_tokens_with_spec`          Prompt、已生成的真实输出 Token，以及
                                          Speculative Decoding 候选 Token
                                          的相关总数

  `request.num_output_placeholders`       异步调度中已预留、但尚未确认的输出
                                          Token 数

  `request.num_output_tokens_in_flight`   请求被抢占时仍在途、尚未返回的输出
                                          Token 数
  ----------------------------------------------------------------------------

其中，`num_computed_tokens` 与"当前请求已经拥有多少
Token"不是同一个概念。

-   `num_tokens_with_spec` 描述当前 Token 序列规模，包含尚待计算的部分。
-   `num_computed_tokens` 描述 Scheduler 记录的已完成计算进度。
-   两者的差值体现仍需要处理的 Token 数量基础。

### 7.2 Running 请求的 Token 计算

笔记中 Running 调度路径的公式为：

``` python
num_new_tokens = (
    request.num_tokens_with_spec
    + request.num_output_placeholders
    - request.num_computed_tokens
)
```

也就是：

``` text
本轮待处理 Token 数
    =
当前 Token 数（含 Spec 候选）
    + 尚未确认的输出占位数
    - 已完成计算的 Token 数
```

随后还需要受到 `token_budget`、`input_budget`、`max_model_len` 等限制。

需要注意：`num_output_placeholders`
是异步调度相关的预留计数，不能把它简单理解成已经生成并确认的真实 Token。

### 7.3 Prefill 与 Decode 的统一理解

假设 Prompt 有 100 个 Token：

  场景                      `num_tokens_with_spec`   `num_computed_tokens`   差值
  ----------------------- ------------------------ ----------------------- ------
  刚接收请求（Prefill）                        100                       0    100
  Prefill 计算一部分                           100                      64     36
  Prefill 全部完成                             100                     100      0
  Decode 生成 T101                             101                     100      1
  T101 计算完成                                101                     101      0
  Decode 生成 T102                             102                     101      1

这体现了 Continuous Batching 背后的统一进度模型：Scheduler
不必仅凭请求所处的 Prefill / Decode 阶段决定执行量，而是根据当前待处理
Token 差值进行调度。

### 7.4 为什么生成 Token 还需要下一轮计算？

以输入 `T1 T2 T3 T4 T5` 为例：

``` text
用户输入：
T1 T2 T3 T4 T5
        |
        v
     Prefill
        |
        v
T1 T2 T3 T4 T5
全部计算完成
        |
        v
   Decode 预测
        |
        v
T1 T2 T3 T4 T5 T6
                  ^
                  |
             T6 已生成
             尚未计算
        |
        v
   下一轮 Decode
        |
        v
模型计算 T6，生成 KV Cache
        |
        v
T1 T2 T3 T4 T5 T6 T7
                     ^
                     |
                 T7 已生成
                 尚未计算
```

每个 Token 在经过 Transformer 各层时，需要通过相应的 Key、Value 投影计算
K、V 向量，并写入 KV Cache。因此，"Token 已生成"和"该 Token
已完成模型计算并拥有对应 KV Cache"是不同的进度概念。

这也解释了为什么 Decode 阶段经常会出现：

``` text
已有 Token 数 = 已计算 Token 数 + 1
```

新生成的 Token 通常会成为下一轮需要处理的输入。

### 7.5 Token Budget 与模型长度约束

Running 请求的待处理 Token 数还要受到以下限制：

``` python
num_new_tokens = min(
    num_new_tokens,
    token_budget,
    input_budget - draft_slots,
)
```

同时需要受模型最大长度限制。笔记中的表达为：

``` python
num_new_tokens = min(
    num_new_tokens,
    self.max_model_len
    - request.num_computed_tokens
    - self.num_sampled_tokens_per_step,
)
```

需要区分：

-   `token_budget`：本轮调度还可以分配多少 Token。
-   `input_budget`：当前 Batch 输入 Token 的预算。
-   `draft_slots`：Speculative Decoding 需要预留的 Draft Token Slot。
-   `max_model_len`：单个 Request 的上下文长度上限。

`max_model_len` 是针对每个 Request 的约束，不是整个 Batch 的 Token
总预算。

------------------------------------------------------------------------

## 8. schedule()：核心调度算法

`Scheduler.schedule()` 是整个 Scheduler 最重要的方法。它在当前 Step
的资源约束下，为 Running 和 Waiting 请求分配 Token、KV Block
和其他必要资源，最终构造 `SchedulerOutput`。

### 8.1 调度过程总览

``` text
                     schedule()
                         |
                         v
               初始化 Step 和预算
                         |
                         v
              KVCacheManager.new_step_starts()
                         |
                         v
              +----------------------+
              | 调度 Running Requests |
              +----------------------+
                         |
                         v
               计算每个请求的 Token 数
                         |
                         v
             检查 Encoder / Mamba 等约束
                         |
                         v
              KVCacheManager.allocate_slots()
                         |
                    +----+----+
                    |         |
                    v         v
                 成功分配   分配失败
                    |         |
                    |         v
                    |      请求抢占
                    |         |
                    |         v
                    |      重新尝试
                    +----+----+
                         |
                         v
              +----------------------+
              | 调度 Waiting Requests|
              +----------------------+
                         |
                         v
              检查状态、依赖和调度约束
                         |
                         v
               Prefix Cache / Remote KV
                         |
                         v
                  KV Block 分配
                         |
                         v
             构建 NewRequestData /
                CachedRequestData
                         |
                         v
                构建 SchedulerOutput
                         |
                         v
             Connector Metadata 构建
                         |
                         v
                _update_after_schedule()
                         |
                         v
                 return SchedulerOutput
```

### 8.2 初始化预算与结果容器

调度开始时，会初始化本轮结果容器和预算。

``` python
scheduled_new_reqs = []
scheduled_resumed_reqs = []
scheduled_running_reqs = []
preempted_reqs = []

req_to_new_blocks = {}
num_scheduled_tokens = {}

token_budget = self.max_num_scheduled_tokens
```

另外还会根据 Speculative Decoding 配置处理
`spec`、`draft_slots`，并初始化 `input_budget` 等预算。

  ----------------------------------------------------------------------------------------
  变量                       类型                          含义
  -------------------------- ----------------------------- -------------------------------
  `scheduled_new_reqs`       `list[Request]`               本轮新加入调度的请求（Waiting →
                                                           Running）

  `scheduled_resumed_reqs`   `list[Request]`               本轮恢复调度的请求（如
                                                           Preempted 后恢复）

  `scheduled_running_reqs`   `list[Request]`               本轮继续参与调度的 Running 请求

  `preempted_reqs`           `list[Request]`               本轮被抢占的请求

  `req_to_new_blocks`        `dict[str, KVCacheBlocks]`    Request ID 到本轮新分配 KV
                                                           Blocks 的映射

  `num_scheduled_tokens`     `dict[str, int]`              Request ID 到本轮调度 Token
                                                           数的映射

  `token_budget`             `int`                         本轮剩余可调度 Token 预算

  `spec`                     `SpeculativeConfig \| None`   推测解码配置

  `draft_slots`              `int`                         推测解码预留的 Draft Token Slot
                                                           数

  `input_budget`             `int`                         当前 Batch 的输入 Token 预算
  ----------------------------------------------------------------------------------------

笔记中的典型默认值示例为：`max_num_running_reqs` 对应的配置默认值
128，Token 预算示例为
2048。实际值由运行配置决定，不应将示例值视为所有部署的固定值。

### 8.3 第一阶段：优先调度 Running Requests

源码注释：

``` python
# First, schedule the RUNNING requests.
```

核心循环：

``` python
req_index = 0
while req_index < len(self.running) and token_budget > 0:
    request = self.running[req_index]
```

对每个 Running Request，主要执行以下检查：

1.  是否已经达到最大输出 Token 上限。
2.  是否还有待处理 Token。
3.  是否满足 Decode 调度间隔等约束。
4.  Encoder Cache 是否可用。
5.  计算本轮需要处理的 Token 数。
6.  根据 Token Budget、Input Budget 和模型最大长度限制 Token 数。
7.  检查 Mamba 等特殊约束。
8.  调用 `KVCacheManager.allocate_slots()` 分配 KV Block。
9.  记录本轮调度结果，并扣减预算。

笔记记录的最大输出 Token 检查表达式为：

``` python
request.num_computed_tokens + 1 - (
    request.num_output_placeholders - 1
) >= request.num_prompt_tokens + request.max_tokens
```

如果已经达到上限，则跳过该请求本轮调度。

如果 `num_new_tokens == 0`，说明当前没有需要调度的
Token，也无需继续为该请求分配本轮计算资源。

### 8.4 KV Block 分配与重试

Running 请求通过 `KVCacheManager.allocate_slots()` 申请本轮所需 Block：

``` python
new_blocks = self.kv_cache_manager.allocate_slots(
    request,
    num_new_tokens,
    num_lookahead_tokens=self.num_lookahead_tokens,
)
```

职责边界：

  组件             职责
  ---------------- --------------------------------------------------
  Scheduler        决定请求需要多少 KV 空间、何时分配、是否需要抢占
  KVCacheManager   实际管理 KV Block 的分配、释放及缓存状态

分配成功：

``` text
Request
   |
   v
allocate_slots()
   |
   v
获得 KVCacheBlocks
   |
   v
记录 req_to_new_blocks
   |
   v
加入本轮调度结果
```

分配失败：

``` text
allocate_slots()
      |
      v
返回 None
      |
      v
检查是否能够通过抢占释放资源
      |
      v
_preempt_request()
      |
      v
释放/延迟释放可回收的 KV Block
      |
      v
重新尝试分配
```

### 8.5 Preemption：KV Cache 不足时的请求抢占

当 KV Cache 不足以满足当前分配请求时，Scheduler 可以抢占已有 Running
Request。

核心方法：

``` python
_preempt_request()
```

笔记所记录的抢占对象选择逻辑：

``` python
if self.policy == SchedulingPolicy.PRIORITY:
    preempted_req = max(
        self.running,
        key=lambda r: (r.priority, r.arrival_time),
    )
else:
    preempted_req = self.running[-1]
```

即：

-   `PRIORITY`：根据请求优先级和到达时间选择抢占对象。
-   `FCFS`：选择 Running 列表末尾的请求。

抢占过程涉及：

1.  从 Running 集合中移除被抢占请求。
2.  通过 KV Cache 管理组件取出或释放该请求的 Block。
3.  如果存在尚未安全释放的 Block，则进入延迟释放机制。
4.  释放该请求相关的 Encoder Cache。
5.  将请求状态设置为 `RequestStatus.PREEMPTED`。
6.  将请求重新放入 Waiting 队列，等待后续恢复调度。

``` text
              Running Request
                    |
                    v
              需要抢占
                    |
                    v
              _preempt_request()
                    |
           +--------+--------+
           |                 |
           v                 v
       处理 KV Block      清理执行侧状态
           |                 |
           +--------+--------+
                    |
                    v
          request.status = PREEMPTED
                    |
                    v
          waiting.prepend_request(request)
                    |
                    v
             后续重新调度
```

**Preemption 不等于请求终止。**
被抢占请求仍然可以重新进入调度流程。由于其原有 KV
资源可能已被释放，恢复后可能需要重新计算之前的 Prompt Token。

### 8.6 为什么发生抢占后，本轮不再调度 Waiting 请求？

笔记记录的 Waiting 调度入口带有以下条件：

``` python
if not preempted_reqs and self._pause_state == PauseState.UNPAUSED:
    ...
```

也就是说，本轮 Running 调度过程中只要发生了请求抢占，就不会继续进入
Waiting 请求调度循环。

从控制流程上看，这是一个明确的调度门槛：本轮已经发生资源不足和请求换出，Scheduler
暂不继续引入新的 Waiting 请求。这样可以避免同一个 Step 中一边处理
Running 资源不足、一边继续接纳新的等待请求，使本轮资源调整进一步复杂化。

这里要区分源码事实和设计解释：

-   **源码事实**：`preempted_reqs` 非空时，Waiting 调度分支不会执行。
-   **设计层面的理解**：这是一种保守的调度策略，避免发生抢占后继续扩大本轮资源竞争；具体设计动机应以对应版本源码注释或提交记录为准。

### 8.7 第二阶段：调度 Waiting Requests

源码注释：

``` python
# Next, schedule the WAITING requests.
```

Waiting 调度入口除了 Token Budget，还需要满足：

-   当前没有发生抢占；
-   调度没有处于 `PAUSED_ALL` 等禁止状态；
-   当前 Running 请求数量没有达到上限。

例如：

``` python
if num_running >= self.max_num_running_reqs:
    break
```

之后通过：

``` python
_select_waiting_queue_for_scheduling()
```

在 `waiting` 和 `skipped_waiting` 之间选择下一条待检查请求。

对提取出的 Request，主要处理：

1.  尝试解除请求阻塞状态；仍然阻塞则跳过。
2.  如果
    `request.num_stale_output_tokens > 0`，说明仍有需要处理的过期/未交付输出，暂时跳过。
3.  使用临时队列 `step_skipped_waiting` 记录本轮跳过的请求。
4.  如果请求尚无已计算 Token，则尝试查询本地 Prefix Cache。
5.  计算待处理 Token 数。
6.  获取已计算的 KV Blocks。
7.  尝试分配新的 KV Blocks。
8.  成功后将请求从 Waiting 移出并加入 Running。
9.  将请求分类记录到 `scheduled_new_reqs` 或 `scheduled_resumed_reqs`。
10. 扣减 Token 预算和其他预算。

本轮暂时跳过的请求最终通过：

``` python
self.skipped_waiting.prepend_requests(step_skipped_waiting)
```

重新放回 `skipped_waiting`。

### 8.8 Waiting 请求的 Token 计算与 Prefix Cache

笔记中 Waiting 路径记录的计算形式为：

``` python
num_new_tokens = request.num_tokens - num_computed_tokens
```

并结合以下操作：

``` python
self._get_local_prefix_cache_hit(...)
self.kv_cache_manager.get_computed_blocks(...)
self.kv_cache_manager.allocate_slots(...)
```

这里需要与 Running 路径的公式区分：Running 路径明确涉及
`num_tokens_with_spec` 和 `num_output_placeholders`；Waiting
路径笔记记录的是基于当前请求 Token 数与已计算 Token
数的差值。不同请求状态和执行路径下，计算表达式的上下文并不完全相同，不应将某一条路径的简化表达式直接替换另一条路径的源码公式。

### 8.9 构建调度结果

Waiting 和 Running 请求完成选择后，Scheduler 还需要整理：

-   本轮请求与 Block 的映射；
-   本轮公共 Prefix Block 数量；
-   KV Connector 分配后的状态；
-   新请求和已有请求的执行侧数据；
-   Mamba Boundary State Offload；
-   KV Block Copy / Copy-on-Write 保留 Block。

相关操作包括：

``` python
self.kv_cache_manager.get_num_common_prefix_blocks(...)
self.connector.update_state_after_alloc(...)
```

以及：

``` python
self.kv_cache_manager.take_boundary_state_offloads()
```

用于 Mamba 相关状态处理。

对于 KV Block Copy：

``` python
kv_cache_block_copies, cow_retained_blocks = (
    self.kv_cache_manager.take_kv_cache_block_copies()
)
```

获取待执行的 Block Copy 信息，以及 Copy-on-Write 需要暂时保留的
Block。保留 Block 后续通过：

``` python
self._free_cow_retained_blocks(
    cow_retained_blocks,
    self.sched_step_seq + 1,
)
```

根据 Step 安全条件立即释放或进入延迟释放队列。

------------------------------------------------------------------------

## 9. SchedulerOutput：从调度决策到执行计划

Scheduler 最终将本轮调度结果组织为 `SchedulerOutput`。它是 Scheduler 到
Model Runner 的执行计划，而不是模型执行结果。

### 9.1 主要字段

笔记中的构造字段包括：

``` python
scheduler_output = SchedulerOutput(
    scheduled_new_reqs=new_reqs_data,
    scheduled_cached_reqs=cached_reqs_data,
    num_scheduled_tokens=num_scheduled_tokens,
    total_num_scheduled_tokens=total_num_scheduled_tokens,
    scheduled_spec_decode_tokens=scheduled_spec_decode_tokens,
    scheduled_encoder_inputs=scheduled_encoder_inputs,
    scheduled_encoder_input_stats=scheduled_encoder_input_stats,
    num_common_prefix_blocks=num_common_prefix_blocks,
    preempted_req_ids=self.reset_preempted_req_ids,
    finished_req_ids=self.finished_req_ids,
    free_encoder_mm_hashes=self.encoder_cache_manager.get_freed_mm_hashes(),
    new_block_ids_to_zero=self._get_new_block_ids_to_zero(),
    kv_cache_block_copies=pending_kv_cache_block_copies,
    ...
)
```

  字段                             作用
  -------------------------------- ------------------------------------
  `scheduled_new_reqs`             本轮新调度或重新恢复的请求信息
  `scheduled_cached_reqs`          本轮继续执行的已有请求信息
  `num_scheduled_tokens`           每个请求本轮调度的 Token 数
  `total_num_scheduled_tokens`     本轮总调度 Token 数
  `scheduled_spec_decode_tokens`   Speculative Decoding 相关 Token
  `scheduled_encoder_inputs`       本轮调度的 Encoder 输入
  `num_common_prefix_blocks`       公共 Prefix Cache Block 信息
  `preempted_req_ids`              被抢占请求 ID / 执行侧重置相关信息
  `finished_req_ids`               已完成请求 ID
  `new_block_ids_to_zero`          需要清零的 KV Block ID
  `kv_connector_metadata`          KV Connector 元数据
  `ec_connector_metadata`          Encoder Cache Connector 元数据

最终执行：

``` python
self._update_after_schedule(scheduler_output)
return scheduler_output
```

### 9.2 NewRequestData 与 CachedRequestData

SchedulerOutput 需要区分新请求和已有请求：

``` text
                 SchedulerOutput
                       |
              +--------+--------+
              |                 |
              v                 v
        NewRequestData    CachedRequestData
              |                 |
              v                 v
        新请求初始化       已有请求增量更新
        或请求恢复         Token / Block 等变化
              |                 |
              +--------+--------+
                       |
                       v
                   Model Runner
```

Model Runner 维护自己的执行侧请求状态：

-   新请求需要建立执行状态。
-   已有请求通常只需要更新 Token、Block 等变化。

这种增量更新方式避免每个 Step 都重新初始化整个 Batch。

------------------------------------------------------------------------

## 10. EngineCore 执行闭环与 Grammar 约束

### 10.1 EngineCore 的 Step 主线

笔记记录的 EngineCore 执行顺序可以概括为：

``` text
EngineCore._process_engine_step
          |
          v
      EngineCore.step
          |
          v
  scheduler.has_requests()
          |
          v
  scheduler.schedule()
          |
          v
    SchedulerOutput
          |
          v
model_executor.execute_model()
          |
          v
    ModelRunnerOutput
          |
          v
scheduler.get_grammar_bitmask()
          |
          v
scheduler.update_from_output()
          |
          v
    EngineCoreOutputs
```

`has_requests()` 用于判断 Scheduler 是否仍有待处理请求。`schedule()`
制定本轮执行计划；`execute_model()` 执行模型；`update_from_output()`
将结果同步回调度状态。

### 10.2 Grammar Bitmask 的生成与使用

对于需要结构化输出的请求，Scheduler 可以生成 Grammar
Bitmask，交由执行侧采样过程使用。

``` text
Scheduler.schedule()
        |
        v
生成 SchedulerOutput
        |
        v
EngineCore 获取 Grammar Bitmask
        |
        v
Scheduler.get_grammar_bitmask()
        |
        +-- 筛选结构化输出请求
        |
        +-- StructuredOutputManager
        |       |
        |       v
        |   grammar_bitmask()
        |       |
        |       v
        |   生成 Token 约束矩阵
        |
        v
GrammarOutput
        |
        v
ModelExecutor.sample_tokens()
        |
        v
应用 Grammar 约束
        |
        v
采样符合约束的 Token
```

Grammar Bitmask 的作用是约束采样候选
Token，而不是简单地在生成完成后检查字符串。它通过采样阶段的约束降低生成不符合语法结构的
Token 的可能性。

需要注意：结构化输出约束的实际效果还取决于 Grammar
编译、状态推进、采样实现和错误处理等环节，不能仅凭 Bitmask
的存在就推断任何情况下都绝对不会出现非法输出。

------------------------------------------------------------------------

## 11. update_from_output()：模型执行结果回流

`update_from_output()` 是 Scheduler 的另一个核心方法。它负责接收 Model
Runner 的执行结果，更新 Scheduler 内部 Request 状态，并将本轮结果整理成
`EngineCoreOutputs` 返回上层。

### 11.1 核心职责

1.  接收 `ModelRunnerOutput`。
2.  获取本轮请求的生成 Token。
3.  更新 Request 的 Token 状态和计算进度。
4.  处理 Speculative Decoding 结果。
5.  处理 KV Connector / Encoder Connector 结果。
6.  判断请求是否完成。
7.  释放请求占用的资源，必要时延迟释放。
8.  生成 `EngineCoreOutputs`。

### 11.2 完整处理流程

``` text
update_from_output(scheduler_output, model_runner_output)
        |
        v
[1. 前置处理]
        |
        +--> 提取 ModelRunnerOutput 数据
        +--> 释放满足条件的延迟 KV Blocks
        +--> 收集 Perf Stats
        |
        v
[2. KV Connector 结果处理]
        |
        +--> 处理 failed_recving
        +--> 处理 invalid_block_ids
        +--> 收集失败请求 ID
        |
        v
[3. Routed Experts 数据处理]
        |
        +--> store_batch() 保存专家路由数据
        +--> 构建 request routing offset
        |
        v
[4. 遍历本轮调度请求]
        |
        +--> 更新 num_in_flight_tokens
        |
        +--> 判断请求是否失效
        |       +--> KV 加载失败：跳过
        |       +--> Request 不存在/已结束：跳过
        |       +--> stale output 需要丢弃：跳过
        |
        +--> 获取本请求生成的 Token
        |
        +--> Speculative Decoding 处理
        |       +--> 计算 Draft Tokens
        |       +--> 计算 Accepted Tokens
        |       +--> 计算 Rejected Tokens
        |       +--> 回滚被拒绝的 Token 计数
        |       +--> 更新 Spec Decode Stats
        |
        +--> 释放 Encoder Inputs
        |
        +--> 更新请求输出
        |       +--> _update_request_with_output()
        |       +--> 更新 Token / Stop 状态
        |       +--> Pooling 输出处理
        |       +--> Encoder-only 完成判断
        |
        +--> Grammar Token 校验
        |       +--> 校验失败：FINISHED_ERROR
        |
        +--> Routed Experts 数据提取
        |
        +--> 判断是否需要输出
        |       +--> 提取 Prefill Stats
        |
        +--> 请求停止处理
        |       +--> 获取 finish_reason
        |       +--> _handle_stopped_request()
        |       +--> 请求真正结束：_free_request()
        |       +--> 记录 stopped requests
        |
        +--> 提取 Logprobs / Sampling Mask
        +--> 更新 NaN Logits 统计
        +--> 构建 EngineCoreOutput
        |
        v
[5. 请求队列清理]
        |
        +--> running 队列移除 stopped requests
        +--> waiting / skipped_waiting 移除
        |
        v
[6. 错误请求处理]
        |
        +--> Grammar Compile Error
        +--> KV Load Failure
        +--> EC Connector 不可用请求
        +--> finish_requests(FINISHED_ERROR)
        |
        v
[7. Connector 状态更新]
        |
        +--> _update_from_kv_xfer_finished()
        +--> ec_connector.update_connector_output()
        +--> 收集 KV Connector Stats
        |
        v
[8. KV Cache Events 收集与发布]
        |
        +--> kv_cache_manager.take_events()
        +--> connector.take_events()
        +--> KVEventBatch()
        +--> kv_event_publisher.publish()
        |
        v
[9. 组装最终返回结果]
        |
        +--> EngineCoreOutputs 按 client_index 分组
        +--> 补充 finished_requests
        +--> make_stats()
        |       +--> Spec Decoding Stats
        |       +--> KV Connector Stats
        |       +--> CUDA Graph Stats
        |       +--> Perf Stats
        |
        +--> 将 Scheduler Stats 附加到一个 Client
        |
        v
[10. return]
        |
        v
dict[int, EngineCoreOutputs]
```

### 11.3 Request 更新与结束判断

对每个本轮调度请求，Scheduler 会根据模型输出更新 Token
和相关状态。请求是否结束，涉及 `check_stop()` 等逻辑。

常见结束条件包括：

-   生成 Token 数达到 `max_tokens`；
-   生成 EOS Token；
-   命中 Stop 条件；
-   请求被取消或终止；
-   发生需要终止请求的错误。

``` text
              ModelRunnerOutput
                     |
                     v
              update_from_output()
                     |
                     v
              遍历本轮调度请求
                     |
                     v
               更新 Request 状态
                     |
                     v
                 check_stop()
                     |
              +------+------+
              |             |
              v             v
          请求未完成       请求完成
              |             |
              v             v
          保留运行状态    _free_request()
                            |
                            v
                       释放相关资源
                            |
                            v
                     EngineCoreOutputs
```

------------------------------------------------------------------------

## 12. KV Cache 在 Scheduler 中的职责边界

本章不展开 KV Cache 的 Block 组织、Prefix Cache 命中细节、Copy-on-Write、延迟释放队列等实现；这些内容适合单独成章。这里仅保留理解调度算法所必需的部分。

### 12.1 Scheduler 与 KVCacheManager 的分工

``` text
                 Scheduler
                     |
          决定本轮处理多少 Token
          决定何时申请 KV 资源
          分配失败时决定是否抢占
                     |
                     v
              KVCacheManager
                     |
             实际分配 / 释放资源
```

Scheduler 负责调度决策，`KVCacheManager` 负责具体的 KV Block 资源管理。`schedule()` 中最关键的交互是：根据 `num_new_tokens` 调用 `allocate_slots()`；分配失败时可能触发 `_preempt_request()`，让出已有请求占用的资源后再尝试。

### 12.2 本章需要掌握的 KV 相关知识

| 调度场景 | Scheduler 关注点 |
|---|---|
| Running 请求继续执行 | 本轮新增计算 Token 是否需要额外 KV 空间 |
| Waiting 请求首次进入执行 | 为待处理 Prompt Token 申请资源 |
| Prefix Cache 命中 | 已有计算结果可能减少本轮需要计算的 Token |
| 资源不足 | `allocate_slots()` 失败可能触发请求抢占 |
| 请求结束 | 调用资源清理流程；具体释放时机由 KV 管理组件协调 |

更细的 KV Cache 数据结构、Block 生命周期、Prefix Cache、远程 KV 传输及延迟释放机制，留待 KV Cache 专章讨论。

------------------------------------------------------------------------

## 13. EncoderCacheManager 与 KVConnector

Scheduler 管理的资源不只有 Attention KV Cache，还包括多模态 Encoder
Cache，以及跨实例传输的远程 KV。

### 13.1 Encoder Cache 与 KV Cache 的区别

  --------------------------------------------------------------------------------
  缓存                    保存内容                主要作用
  ----------------------- ----------------------- --------------------------------
  KV Cache                Attention 的 Key /      避免重复计算已有 Token 的
                          Value                   Attention K/V

  Encoder Cache           多模态 Encoder 输出     避免重复执行图像、音频等输入的
                                                  Encoder 计算
  --------------------------------------------------------------------------------

调度过程：

``` text
                Request
                   |
                   v
             检查 Encoder 输入
                   |
                   v
        _try_schedule_encoder_inputs()
                   |
           +-------+-------+
           |               |
           v               v
       可以调度         暂时不能调度
           |               |
           v               v
      分配 Encoder       跳过请求
         Cache
           |
           v
       记录调度信息
           |
           v
       SchedulerOutput
           |
           v
        Model Runner
```

相关组件包括：

-   `EncoderCacheManager`
-   `EncoderDecoderCacheManager`
-   `MultiModalBudget`
-   `ECConnector`

### 13.2 KVConnector：远程 KV 传输

KV Connector 用于协调不同实例之间的 KV Cache 传输，典型场景包括：

-   Prefill / Decode 分离部署；
-   KV Cache Offloading；
-   远程 KV Cache 加载；
-   分布式 KV Cache 共享。

Scheduler 和 Worker 各有对应的 Connector。笔记中的源码注释明确指出：

``` python
# Create KVConnector for the Scheduler.
# Note that each Worker will have a corresponding KVConnector
# with Role=WORKER.
```

架构：

``` text
                    Scheduler
                       |
                       v
                  KVConnector
                 Role=SCHEDULER
                       |
                       v
                    Metadata
                       |
                       v
                   Model Runner
                       |
                       v
                     Worker
                       |
                       v
                  KVConnector
                  Role=WORKER
                       |
                       v
                Remote KV Storage
```

Scheduler 侧主要负责调度协调和元数据构建；Worker 侧配合实际 KV
数据加载、保存和传输。

### 13.3 重要方法

  方法                             作用
  -------------------------------- ---------------------------------------
  `get_num_new_matched_tokens()`   查询远程可复用的 KV Token 数
  `update_state_after_alloc()`     KV 分配后的状态更新
  `build_connector_meta()`         构建传输元数据
  `request_finished()`             通知请求完成
  `has_pending_push_work()`        检查是否存在待处理的 KV Push
  `has_pending_block_frees()`      检查是否存在尚未完成的 Block 释放工作

具体的数据读写由 Connector 与 Worker 侧实现协同完成。Scheduler
主要决定请求是否等待远程 KV、何时可以继续调度，以及如何构造相关元数据。

### 13.4 远程 KV 与 skipped_waiting 的关系

远程 KV 尚未就绪时，请求可能进入 `WAITING_FOR_REMOTE_KVS`
等状态。Scheduler 需要在后续调度中检查依赖是否完成：

-   尚未完成：请求暂时不能执行，跳过并保留在等待集合中。
-   已完成：更新请求状态，重新参与调度。
-   接收失败：进入相应错误处理和请求结束流程。

这也是 `skipped_waiting`
存在的重要原因之一：一个请求的远程依赖不应无条件阻塞其他可运行请求。

------------------------------------------------------------------------

## 14. 高级调度机制

Scheduler
还集成了多种调度优化机制。它们并非每次调度都会同时生效，是否启用取决于模型类型、配置和部署模式。

  -----------------------------------------------------------------------
  机制                    解决的问题              核心作用
  ----------------------- ----------------------- -----------------------
  Continuous Batching     请求动态进入和退出      每轮重新调度请求

  Chunked Prefill         长 Prompt               将 Prefill 拆分为多个
                          占用过多计算资源        Chunk

  Prefix Caching          重复 Prompt 计算        复用已有 KV Cache

  Speculative Decoding    Decode 速度             调度 Draft Token

  EAGLE / MTP             推测解码优化            配合 Draft Token 调度

  DP Prefill Balancing    DP Rank 之间 Prefill    调整 Prefill 调度时机
                          不均衡                  

  Mamba Cache Alignment   Mamba 状态缓存边界      对齐 Prefill 分块边界

  LoRA Scheduling         Batch 中 LoRA 数量约束  限制同一 Batch 的 LoRA
                                                  种类

  Structured Output       结构化生成约束          配合 Grammar 和 Bitmask
  -----------------------------------------------------------------------

### 14.1 Chunked Prefill：通过 Token Budget 将长 Prompt 分多轮处理

Chunked Prefill 的关键不是 Scheduler 维护一个独立的“分块队列”，而是**单轮调度时限制一个请求最多处理多少 Token**。长 Prompt 的剩余部分保留在请求的 Token 进度中，后续 Step 再继续调度。

Running 路径的核心计算为：

``` python
num_new_tokens = (
    request.num_tokens_with_spec
    + request.num_output_placeholders
    - request.num_computed_tokens
)
```

对于已经进入 `running` 的请求，随后受本轮预算约束，笔记中记录的关键限制为：

``` python
num_new_tokens = min(
    num_new_tokens,
    token_budget,
    input_budget - draft_slots,
)
```

同时还要受 `max_model_len` 等请求级长度限制。这里几个量的作用是：

| 变量 | 作用 |
|---|---|
| `num_tokens_with_spec` | 请求当前已有的真实 Token 与 Speculative Token 数 |
| `num_output_placeholders` | 异步执行中预留、尚未确认的输出 Token 数 |
| `num_computed_tokens` | 已完成计算的 Token 数 |
| `token_budget` | 当前调度 Step 尚可分配的 Token 预算 |
| `input_budget` | 当前 Batch 的输入 Token 预算 |

因此，单轮实际处理量不会简单等于整个 Prompt 的长度，而是“尚未计算的 Token 数”与“当前 Step 可用预算”等限制共同决定的结果。

#### 示例：长 Prompt 被拆成多个 Step

假设 Prompt 共 10 个 Token，示意性地假设每轮该请求最多分配 4 个 Token：

``` text
初始：num_tokens = 10，num_computed_tokens = 0

Step 1：调度 T1-T4
        本轮处理 4 个 Token
        执行后 computed = 4

Step 2：剩余 T5-T10
        调度 T5-T8
        执行后 computed = 8

Step 3：剩余 T9-T10
        调度 T9-T10
        执行后 computed = 10

Prompt Prefill 完成
```

新请求首次从 Waiting 队列进入调度时，笔记记录的计算方式是 `request.num_tokens - num_computed_tokens`，随后同样受当前 Token Budget、Input Budget 等限制。因此，长 Prompt 的第一块可以在 Waiting 调度路径中被截取；请求加入 Running 后，后续剩余部分由 Running 调度路径继续处理。

这里的“每轮 4 个”仅用于说明预算截断机制，不代表固定配置或固定 Chunk 大小。只有当请求剩余待处理 Token 数大于本轮可分配预算时，才会在多个 Step 中拆分；如果预算足以容纳整个 Prompt，也可能一次完成 Prefill。实际每轮处理量由当时的 Token Budget、Input Budget、模型长度限制及其他调度约束共同决定。

需要区分“调度算法具备分块处理能力”和“某个部署实际启用了哪种 Chunked Prefill 配置”。当前笔记足以说明预算截断与跨 Step 续算的实现路径，但没有完整列出配置开关及其默认值，因此本章不指定某个配置项作为启用条件。

#### 为什么下一轮能接着处理？

模型执行完成后，`update_from_output()` 将执行进度同步回 Request。只要请求尚未结束，它仍留在 `running` 集合中。下一次 `schedule()` 再次遍历 Running 请求，重新计算“当前 Token 总数 - 已计算 Token 数”，于是得到尚未完成的部分。

``` text
长 Prompt Request
       |
       v
 schedule() 计算剩余 Token
       |
       v
 min(剩余 Token, 本轮预算, 其他限制)
       |
       v
 SchedulerOutput -> Model Runner
       |
       v
 update_from_output() 更新计算进度
       |
       +---- 请求仍未完成 ----> 保留在 running
                                  |
                                  v
                           下一轮 schedule()
                                  |
                                  v
                           继续处理剩余 Token
```

这就是 Chunked Prefill 在调度循环中的实现基础：**预算限制单轮处理量，Request 的计算进度保存跨 Step 的完成位置，Running 循环负责后续续算。**

### 14.2 Continuous Batching：每轮重新构造执行 Batch

Continuous Batching 的核心是：请求不必组成一个固定 Batch 后等待其中所有请求都结束。Scheduler 每个 Step 都根据当前 `running`、`waiting`、`skipped_waiting` 和请求完成情况，重新决定本轮参与执行的请求及其 Token 数量。

在本章所依据的调度流程中，主要由以下机制共同实现：

1. **Running 优先调度**：`schedule()` 首先遍历 `self.running`，为已有请求分配本轮 Token。
2. **Waiting 动态补入**：Running 调度后若仍有 `token_budget`，且没有发生抢占、调度未暂停、Running 数量未达到 `max_num_running_reqs`，再从 `waiting` / `skipped_waiting` 中选择请求。
3. **请求动态退出**：模型执行结果返回后，`update_from_output()` 更新请求状态；满足停止条件的请求进入结束处理并从调度队列移除。
4. **下一轮重新组 Batch**：下一次 `schedule()` 读取更新后的队列和请求状态，形成新的 `SchedulerOutput`。

``` text
                    Step N: schedule()
                           |
             +-------------+-------------+
             |                           |
             v                           v
       遍历 running                有剩余预算且允许时
       调度已有请求                 检查 waiting 队列
             |                           |
             +-------------+-------------+
                           |
                           v
                  SchedulerOutput
                           |
                           v
                    Model Runner
                           |
                           v
                 update_from_output()
                           |
             +-------------+-------------+
             |                           |
             v                           v
        未完成请求保留                已完成请求移除
          running                    结束清理
             |
             +-------------+
                           |
                           v
                    Step N+1: schedule()
                 基于最新队列重新组 Batch
```

#### 示例：新请求加入，已完成请求退出

``` text
Step 1: A Prefill，B Prefill
        Batch = [A, B]

Step 2: A Decode，B Decode；新请求 C 可在有预算时进入
        Batch = [A, B, C]

Step 3: B 达到停止条件并退出；新请求 D 可在有预算时进入
        Batch = [A, C, D]

Step 4: 再根据 A、C、D 的最新状态构造下一轮 Batch
```

上例表示动态批处理的调度效果，不表示每个 Step 必然同时接纳新请求。是否能调度 Waiting 请求，还受 `token_budget`、`max_num_running_reqs`、请求阻塞状态、KV 资源以及抢占分支等条件约束。例如本轮发生抢占时，源码中的 `if not preempted_reqs ...` 会阻止本轮继续调度 Waiting 请求。

#### Continuous Batching 与 Chunked Prefill 的配合

二者解决的问题不同，但共享同一套调度机制：

- Continuous Batching 解决“每轮哪些请求组成 Batch、请求何时进入或退出”。
- Chunked Prefill 解决“一个长 Prompt 在单轮最多处理多少 Token、剩余部分如何跨 Step 继续”。
- `token_budget` / `input_budget` 控制每轮总量；`num_computed_tokens` 记录每个请求已完成的进度；Running 与 Waiting 两阶段共同决定本轮 Batch 的组成。

因此，一个长 Prompt 可以分多个 Step Prefill，同时其他 Running 请求继续 Decode；新 Waiting 请求也可能在剩余预算允许时加入同一轮执行。是否能混合执行取决于当前调度条件，而不是一个独立的 Prefill/Decode 阶段切换。

### 14.3 Speculative Decoding

Scheduler 不负责执行 Draft Token 的模型计算，但需要管理对应的 Token
进度和调度资源。

``` text
              Draft Tokens
                   |
                   v
           Scheduler 调度预算
                   |
                   v
        scheduled_spec_decode_tokens
                   |
                   v
               Model Runner
                   |
                   v
            验证 Draft Tokens
                   |
                   v
           ModelRunnerOutput
                   |
                   v
          更新 Request Token 状态
```

执行结果处理时，需要区分 Draft、Accepted 和 Rejected
Token，并根据验证结果回滚被拒绝 Token 的计数。

### 14.4 Mamba Cache Alignment

Mamba 等模型的状态缓存与普通 Attention KV Cache
的组织方式不同。Scheduler 在 Prefill 分块和边界状态处理时，需要考虑
Mamba Cache 对齐。笔记中涉及：

``` python
self.kv_cache_manager.take_boundary_state_offloads()
```

该操作用于取得需要处理的 Boundary State Offload 信息。

### 14.5 LoRA Scheduling

Scheduler 还需要考虑 Batch 中 LoRA 的数量约束，避免同一 Batch 中 LoRA
种类超过配置限制。该机制属于调度准入约束的一部分。

------------------------------------------------------------------------

## 15. Pause / Resume：调度控制

Scheduler 支持暂停和恢复调度。

笔记中记录的状态：

``` python
class PauseState(Enum):
    UNPAUSED = 0
    PAUSED_NEW = 1
    PAUSED_ALL = 2
```

  状态           作用
  -------------- ------------------
  `UNPAUSED`     正常调度
  `PAUSED_NEW`   暂停新请求调度
  `PAUSED_ALL`   暂停所有请求调度

在 `schedule()` 中，笔记记录了类似以下判断：

``` python
if self._pause_state == PauseState.PAUSED_ALL:
    token_budget = 0
```

暂停机制用于控制调度行为，不等于直接终止已经提交的模型计算。需要结合
`schedule()` 中 Running 与 Waiting
两段调度逻辑理解不同暂停状态的具体影响。

------------------------------------------------------------------------

## 16. 重点源码阅读路线与断点调试

Scheduler
代码量较大，不建议只按文件顺序逐行阅读。更有效的方式是以一个简单请求为起点，沿着请求生命周期跟踪关键变量。

### 16.1 P0：必须掌握

  方法                                重点理解
  ----------------------------------- ----------------------------------
  `__init__()`                        Scheduler 如何初始化各种管理组件
  `schedule()`                        整体调度算法
  `update_from_output()`              如何消费模型执行结果
  `_preempt_request()`                请求抢占机制
  `_free_request()`                   请求完成后的资源释放
  `_update_after_schedule()`          调度完成后的状态更新
  `KVCacheManager.allocate_slots()`   KV Block 分配

### 16.2 P1：深入理解

  方法                                       重点理解
  ------------------------------------------ -------------------
  `_select_waiting_queue_for_scheduling()`   Waiting 队列选择
  `_get_local_prefix_cache_hit()`            本地 Prefix Cache
  `_try_schedule_encoder_inputs()`           多模态输入调度
  `_update_waiting_for_remote_kv()`          远程 KV 等待处理
  `_build_kv_connector_meta()`               KV 传输元数据
  `_drain_deferred_frees()`                  延迟释放机制

### 16.3 P2：高级功能

  方法或模块                重点理解
  ------------------------- -------------------
  `get_grammar_bitmask()`   Grammar 约束
  `make_stats()`            调度统计
  `reset_prefix_cache()`    Prefix Cache 重置
  Speculative Decoding      Draft Token 调度
  Mamba Cache Alignment     Mamba 缓存边界
  DP Prefill Balancing      DP 调度均衡

### 16.4 从一个简单请求开始

建议先使用：

``` text
Prompt = "Hello"
max_tokens = 5
```

沿着以下调用顺序断点：

``` text
1. add_request()
       |
       v
2. _enqueue_waiting_request()
       |
       v
3. schedule()
       |
       v
4. _select_waiting_queue_for_scheduling()
       |
       v
5. _get_local_prefix_cache_hit()
       |
       v
6. KVCacheManager.allocate_slots()
       |
       v
7. NewRequestData.from_request()
       |
       v
8. _update_after_schedule()
       |
       v
9. Model Runner 执行
       |
       v
10. update_from_output()
       |
       v
11. check_stop()
       |
       v
12. _free_request()
```

### 16.5 重点观察的变量

  变量                                观察目的
  ----------------------------------- -----------------------------
  `request.status`                    请求状态如何变化
  `request.num_computed_tokens`       已计算 Token 数如何变化
  `request.num_tokens_with_spec`      当前 Token 序列规模如何变化
  `request.num_output_placeholders`   异步输出预留数量如何变化
  `num_new_tokens`                    本轮给请求分配多少 Token
  `token_budget`                      当前 Step 剩余 Token 预算
  `input_budget`                      当前 Batch 剩余输入预算
  `new_blocks`                        本轮分配的 KV Block
  `self.running`                      Running 队列变化
  `self.waiting`                      Waiting 队列变化
  `self.skipped_waiting`              暂时跳过请求的变化
  `scheduler_output`                  调度结果如何组织
  `sched_step_seq`                    已调度 Step 的推进情况
  `processed_step_seq`                已处理 Step 的推进情况
  `deferred_frees`                    延迟释放队列何时入队、出队

### 16.6 进一步实验

  ----------------------------------------------------------------------------
  实验                                观察目标
  ----------------------------------- ----------------------------------------
  同时提交多个短请求                  Continuous Batching

  提交一个长 Prompt                   Chunked Prefill

  提交相同前缀的两个请求              Prefix Cache

  限制 KV Block 数量                  Preemption

  开启 Speculative Decoding           Draft Token 调度

  开启多模态模型                      Encoder Cache 调度

  制造远程 KV 等待场景                `WAITING_FOR_REMOTE_KVS` 与
                                      `skipped_waiting`

  观察多个 In-flight Step             `sched_step_seq`、`processed_step_seq`
                                      与延迟释放

  使用流式输入场景                    `WAITING_FOR_STREAMING_REQ` 与 Session
                                      Update
  ----------------------------------------------------------------------------

------------------------------------------------------------------------

## 17. 总结：理解 Scheduler 的两个核心闭环

理解 Scheduler，最重要的是把请求调度闭环和资源管理闭环联系起来。

### 17.1 调度闭环

``` text
Request
   |
   v
Scheduler.schedule()
   |
   +--> 选择 Running / Waiting 请求
   |
   +--> 计算本轮待处理 Token
   |
   +--> 分配 KV Block / 检查其他依赖
   |
   v
SchedulerOutput
   |
   v
Model Runner
   |
   v
ModelRunnerOutput
   |
   v
Scheduler.update_from_output()
   |
   +--> 更新 Token 进度
   |
   +--> 更新 Request 状态
   |
   +--> 判断请求是否结束
   |
   v
进入下一轮调度
```

### 17.2 调度资源协调

``` text
Request 本轮需要处理 Token
      |
      v
Scheduler 计算本轮 Token 数
      |
      v
KVCacheManager 申请所需资源
      |
      +---- 成功：形成 SchedulerOutput，交给 Model Runner
      |
      +---- 失败：可能触发 Preemption，让出已有请求资源
      |
      v
请求完成后进入清理；未完成请求在后续 Step 继续调度
```

KV Block 的具体组织、复用、Prefix Cache 和安全释放机制留待 KV Cache 专章。

### 17.3 最终需要掌握的五个问题

  核心问题                         对应模块
  -------------------------------- --------------------------------
  请求什么时候执行？               `RequestQueue`、`schedule()`
  每个请求本轮执行多少 Token？     Token Budget、`num_new_tokens`
  请求如何动态进入 / 退出 Batch？  Running / Waiting 两阶段、`update_from_output()`
  长 Prompt 如何跨 Step 处理？     `num_computed_tokens`、Token Budget
  KV 资源不足怎么办？             `_preempt_request()`（KV 细节另章）

从架构角度看，Scheduler 是连接请求生命周期、Token 调度、KV Cache
管理和模型执行的核心控制平面。

它的关键并不是简单地把请求放进 Batch，而是在每个执行 Step
中，持续协调三种进度：

1.  **请求进度**：Request 当前处于等待、运行、抢占还是结束状态。
2.  **计算进度**：当前 Token 序列中有多少 Token
    已完成计算，还有多少需要处理。
3.  **资源进度**：KV Block
    是否已经分配、是否仍被执行侧使用，以及何时能够安全复用。

只有将这三种进度放在一起理解，才能真正理解 vLLM Scheduler
的调度决策和资源管理机制。
