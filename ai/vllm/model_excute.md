- /home/neo/workspace/vllm/vllm/v1/worker/gpu/model_states/default.py
- EngineCoreProc.run_busy_loop
- - EngineCoreProc._process_engine_step
- - EngineCore.step_with_batch_queue
- - - scheduler_output = self.scheduler.schedule(self._should_throttle_prefills())
- - - exec_future = UniProcExecutor.execute_model(scheduler_output, non_block=True)
- - - - UniProcExecutor.collective_rpc
- - - - - WorkerWrapperBase.execute_model
- - - - - - self._apply_mm_cache
- - - - - - Worker(WorkerBase).execute_model
          - GPUModelRunner.execute_model
            - finish_requests(scheduler_output)
            - free_states(scheduler_output)
            - add_requests(scheduler_output)
            - update_requests(scheduler_output)
            - block_tables.apply_staged_writes()
            - prepare_inputs(scheduler_output)
            - prepare_attn(input_batch)
            - - self.block_tables.gather_block_tables
              - self.block_tables.compute_slot_mappings
            - model_state.preprocess_state(input_batch)
            - build_slot_mappings_by_layer(...)
            - DefaultModelState.prepare_attn(...) 
            - model_state.prepare_inputs(...)
            - set_forward_context(...)
            - kv_connector.pre_forward(...)
            - self.model(**model_inputs)/self.cudagraph_manager.run_fullgraph
            - - CudaGraphManager.run_fullgraph
              - - self.graphs[desc].replay()
            - kv_connector.finish_forward()
            - 保存 ExecuteModelState


## TODO
- StagedWriteTensor
- BlockTables


## GPUModelRunner
- self.req_states = RequestState
-  self.model_state.
-  self.block_tables.append_block_ids
```
Worker.execute_model(scheduler_output)
        |
        v
① 等待上一步 PP Send 完成
   _pp_send_work.wait()
        |
        v
② 判断是否执行 Forward
   total_num_scheduled_tokens > 0
        |
        +-------------------------------+
        |                               |
        v                               v
③ PP + SP 开启                    ④ 普通执行
   enable_sp                         跳过 SP 准备
        |
        v
   计算 Batch Execution 描述
   _determine_batch_execution_and_padding()
        |
        v
   确定 residual 是否需要 All-Gather
        |
        v
⑤ 当前 Rank 不是 PP 首节点？
        |
        v
   irecv_tensor_dict()
   接收上一个 PP Rank 的中间张量
        |
        v
   AsyncIntermediateTensors
        |
        v
⑥ ModelRunner 执行
   model_runner.execute_model()
        |
        +-------------------------------+
        |                               |
        v                               v
   返回最终输出                    返回 IntermediateTensors
   ModelRunnerOutput                    |
   AsyncModelRunnerOutput               v
   或 None                         ⑦ 判断 PP Rank
        |                               |
        v                               v
      return                       非最后一个 PP Rank
                                        |
                                        v
                                ⑧ 异步发送中间张量
                                isend_tensor_dict()
                                        |
                                        v
                                保存 Device Handles
                                _pp_send_work
                                        |
                                        v
                                      return
```

```
GPUModelRunner.execute_model：
                  SchedulerOutput
                        |
                        v
              Request State Management
                        |
                        v
              Batch Dispatch / DP Sync
                        |
                        v
                  prepare_inputs
                        |
                        v
                +---------------+
                |   InputBatch  |
                +---------------+
                        |
              +---------+---------+
              |                   |
              v                   v
        prepare_attn        preprocess_state
              |                   |
              v                   v
       Block Tables          Mamba State
       Slot Mappings
              |
              v
       Attention Metadata
              |
              v
        Build Model Inputs
              |
              v
        PP Intermediate Tensors
              |
              v
         Forward Context
              |
              v
        +------------------+
        |  Model Execution |
        +------------------+
         |        |       |
         v        v       v
       Eager   Piecewise  Full Graph
         |        |       |
         +--------+-------+
                  |
                  v
            Model Forward
                  |
                  v
          KV Connector Finish
                  |
                  v
           Process Model Output
                  |
          +-------+-------+
          |               |
          v               v
       Last Rank      Non-last Rank
          |               |
          v               v
      Hidden States  IntermediateTensors
          |               |
          v               v
      Postprocess     PP Send
```
