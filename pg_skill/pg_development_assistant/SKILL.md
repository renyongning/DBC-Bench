---
name: pg_development_assistant
name_for_command: pg_development_assistant
description: help to understand the architecture and details of PG executor level
---
# postgresql

使用此技能对pg内核代码的执行器模块任务进行开发

## 工作流
1. 明确用户提出的特性需求：包含：特性背景，开发任务描述，输出描述
2. 按照需要阅读下方各章节以及关联的参考文件。
3. 完成任务
## 执行器框架
PostgreSQL 执行器采用 Volcano 迭代器模型：每个节点实现 Init/Exec/End/ReScan 四个标准接口，通过
ExecProcNode 自上而下"拉取"元组，每个节点向下层节点请求元组并向上返回处理结果。元组统一以
TupleTableSlot 为载体传递。

执行器核心控制流：

  CreateQueryDesc
    └── ExecutorStart     →  CreateExecutorState (per-query 内存上下文)
                             └── ExecInitNode      (递归构建 PlanState 树)
                                  └── ExecInitExpr (编译 ExprState)
    └── ExecutorRun       →  ExecProcNode          (迭代拉取元组)
                             └── ExecEvalExpr       (per-tuple 上下文)
    └── ExecutorFinish    →  处理 ModifyTable 触发器/收尾
    └── ExecutorEnd       →  ExecEndNode + FreeExecutorState

- 计划树 (Plan) 只读，对应一个镜像的 状态树 (PlanState) 保存在 per-query 内存上下文。
- 表达式 不镜像编译，而是用扁平的 ExprEvalStep[] 数组（cacheline 友好），支持解释执行和 JIT 双路径。
- per-tuple 内存上下文 每行重置，避免内存泄漏。
## 执行器文件介绍
  文件分类：

  ┌────────────────────────┬────────┬──────────────────────────────┐
  │          类别          │ 文件数 │             说明             │
  ├────────────────────────┼────────┼──────────────────────────────┤
  │ 核心框架 (exec*.c/h)    │ 23     │ 顶层 API、节点派发、基础功能 │
  ├────────────────────────┼────────┼──────────────────────────────┤
  │ 表达式求值             │ 2      │ ExprState 编译与解释执行     │
  ├────────────────────────┼────────┼──────────────────────────────┤
  │ 扫描节点 (node*scan.c) │ 17     │ 各种数据源访问               │
  ├────────────────────────┼────────┼──────────────────────────────┤
  │ 连接/聚合/排序         │ 9      │ 关系运算核心                 │
  ├────────────────────────┼────────┼──────────────────────────────┤
  │ 其他算子节点           │ 18     │ 写表、行锁、并行收集等       │
  ├────────────────────────┼────────┼──────────────────────────────┤
  │ 辅助模块               │ 5      │ SQL 函数、SPI、统计等        │
  └────────────────────────┴────────┴──────────────────────────────┘
一：核心框架文件：
execMain.c — 执行器顶层 API

  执行器与外部（tcop/Portal）的唯一交互界面。
  - ExecutorStart/Run/Finish/End/Rewind — 四大入口 + 倒带，均支持 hook
  - InitPlan — 计划初始化核心（打开 range table、设置快照）
  - ExecutePlan — 驱动 planstate 树取元组发往 DestReceiver
  - InitResultRelInfo / CheckValidResultRel — 结果关系（写表目标）初始化
  - ExecCheckPermissions — 范围表权限检查

  execProcnode.c — 节点派发层

  "虚函数表"实现，把 Init/Proc/End/ReScan 按 NodeTag 派发到具体节点。
  - ExecInitNode — 按 tag 递归初始化 PlanState 树
  - ExecProcNodeFirst / ExecProcNodeInstr — 首次调用包装 + Instrument 计时包装
  - ExecProcNodeBatch — 批量取元组接口（提高 throughput）
  - ExecEndNode — 递归清理
  - ExecShutdownNode — 并行场景关闭 worker 通信
  - ExecSetTupleBound — 向下层传递"最多需要 N 元组"提示（LIMIT 下推）

  execUtils.c — 执行器基础设施

  所有节点共享的工具函数。
  - CreateExecutorState / FreeExecutorState — EState 生命周期
  - CreateExprContext / ReScanExprContext — ExprContext（per-tuple 工作内存）
  - ExecAssignExprContext / ExecAssignProjectionInfo — 节点配置
  - ExecOpenScanRelation / ExecGetRangeTableRelation — 打开表 + 加锁
  - ExecInitRangeTable — 初始化范围表
  - RegisterExprContextCallback — 注册清理回调
  - GetAttributeByName — C 函数运行时取列

  execTuples.c — TupleTableSlot 管理

  元组传输的核心抽象，支持 4 种 slot 操作集。
  - TTSOpsVirtual / HeapTuple / MinimalTuple / BufferHeapTuple — 四种 ops
  - MakeTupleTableSlot / MakeSingleTupleTableSlot — 创建 slot
  - ExecStoreHeapTuple / ExecStoreBufferHeapTuple / ExecStoreMinimalTuple — 存入元组
  - ExecInitResultTypeTL / ExecInitScanTupleSlot — 节点结果/扫描类型设置
  - ExecTypeFromTL / ExecCleanTypeFromTL — 从 targetlist 构造 TupleDesc

  execScan.c — 通用扫描框架

  模板方法模式，所有扫描节点共用。
  - ExecScan(node, accessMtd, recheckMtd) — 取元组→qual 过滤→投影的标准循环
  - ExecAssignScanProjectionInfo — 投影优化（tlist 匹配时跳过投影）
  - ExecScanReScan — 通用 ReScan

  execIndexing.c — 索引维护与约束强制
  execGrouping.c — 分组哈希基础
  Agg/Group/SetOp/HashJoin 共享的哈希工具。
  execJunk.c — Junk 属性过滤
  execCurrent.c — WHERE CURRENT OF
  execAsync.c — 异步执行派发
  execParallel.c — 并行查询基础设施
  execPartition.c — 分区表执行支持

  execReplication.c — 逻辑复制 apply 辅助

  execSRF.c — 集合返回函数支持
二：核心模块
- executor.h 用于保存执行器顶层接口以及辅助函数的头文件
1:在src/backend/executor/exec*.c中定义的各中非静态函数需要通过extern语句在executor.h中声明，否则可能导致编译过程中某些函数未定义
2:执行器的顶层接口:ExecProcNode,ExecEvalExpr的定义位置
- tuptable.h 执行层元组定义
声明并定义了执行层的元组(TupleTableSlot)以及操作元组所需的函数。它们将heap access method中获取的heaptuple转化为种类更加多且更加灵活的TupleTableSlot提供给执行层使用，参考此文件可以对执行层元组做出扩展。
- access method</br>
src/backend/access/heap/heapam.c;src/backend/access/heap/heapam_handler.c;src/backend/access/table/tableam.c;src/include/access/heapam.h;src/include/access/tableam.h
 heapam.c与heapam.h定义了postgresql默认的物理元组获取函数,在heap_handler.c的heapam_methods中注册
 tableam.c,tableam.h,tableam_handler.c则用于注册接口函数，这些接口被上层的执行器节点调用并被heapam.c中的函数实例化。
- 执行器算子文件</br>
 src/backend/executor/node*.c和src/include/executor/node*.h。这些文件实现了具体算子(seqscan,join,agg),并提供了算子的接口函数（ExecInit*,ExecEnd*,Exec*）以及用于实现算子的辅助函数。scan算子由于种类多，因此算子接口函数单独放入src/backend/executor/execScan.c中。
- src/include/nodes/execnodes.h</br>
该文件定义了executor state nodes与ExecProcNodeMtd。exector state nodes用于描述算子状态并记录执行结果，ExecProcNodeMtd 是PlanState中的一个属性，被ExecProcNode调用并从执行算子中返回下一个元组，用于连接是执行器算子接口与执行器接口。
- src/backend/executor/execProcnode.c
执行器接口定义：ExecInitNode()，ExecProcNode*()，ExecEndNode()
注：ExecProcNode()函数在src/include/executor/executor.h中

## 执行器算子
### seqscan算子
所有扫描节点统一通过 ExecScan() 框架驱动，仅注册 Next 和 Recheck 回调。状态基类均为 ScanState。
1: ExecInitNode->
    ExecInitSeqScan(src/backend/executor/nodeSeqscan.c)->
2:  ExecutePlan->
    ExecSeqScan(src/backend/executor/nodeSeqscan.c)->
      ExecScan(src/backend/executor/execScan.c)->
        ExecScanFetch(src/backend/executor/execScan.c)->
          SeqNext(src/backend/executor/nodeSeqscan.c)
          SeqRecheck(src/backend/executor/nodeSeqscan.c)
3:  ExecEndNode->
      ExecEndSeqScan(src/backend/executor/nodeSeqscan.c)->
### agg算子
- AGG_PLAIN — 无 GROUP BY
- AGG_SORTED — 输入已排序逐组处理
- AGG_HASHED — 哈希表分组
- AGG_MIXED — 排序 + 哈希混合
1: ExecInitNode->
     ExecInitAgg(src/backend/executor/nodeAgg.c)->
2: ExectePlan->
     ExecAgg(src/backend/executor/nodeAgg.c)->
       agg_fill_hash_table(AGG_HASHED)
       agg_retrieve_hash_table(AGG_MIX)
       agg_retrieve_direct(AGG_PLAIN,AGG_SORT)->
         advance_aggregates(src/backend/executor/nodeAgg.c)->
           ExecEvalExprSwitchContext(src/include/executor/executor.h)->
             ExprState.evalfunc
### 表达式执行
以下内容是不考虑Jit特性下的表达式执行框架。
pg表达式算子的核心是在全局结构ExprState中保存的ExprEvalStep *（数组）。ExprEvalStep结构体定义了opcode(用于确定执行哪一段代码)以及根据节点种类确定的一段结构体空间（用于存储于表达式计算相关的数据）。多个ExprEvalStep组合即可完成对于表达式的计算
1: ExecInitExpr(src/backend/executor/execExpr.c)->
     ExecCreateExprSetupSteps(src/backend/executor/execExpr.c)->在ExprEvalStep数组中插入元组处理op(EEOP_*_FETCHSOME)
        expr_setup_walker(src/backend/executor/execExpr.c)确定插入何种op
        ExecPushExprSetupSteps(src/backend/executor/execExpr.c)插入op
     ExecInitExprRec(src/backend/executor/execExpr.c)->根据表达式填充ExprEvalStep数组并初始化解释器
        ExecInit{Exprname} 填充ExprEvalStep数组
        ExecReadyExpr->
          ExecReadyInterpretedExpr(src/backend/executor/execExprInterp.c)初始化解释器并设置ExprState中的evalfunc
2: ExecEvalExpr(src/include/executor/executor.h)->
     ExprState.evalfunc->
       ExecInterpExpr(src/backend/executor/execExprInterp.c) 通过ExprEvalStep 中的opcode调用函数并迭代ExprEvalStep数组
注：在agg算子中被调用的表达式的执行路径与常规表达式不同，请查看参考文档[agg中的表达式算子执行]获取详细信息。
参考文档
- [agg中的表达式算子执行](./reference/ExprInAgg.md)
## postgresql内核符号命名规范
- snake case 规范</br>
一般用于辅助函数,如“static inline void
slot_getsomeattrs(TupleTableSlot *slot, int attnum)”
- Camel Case
一般用于接口函数或结构体定义
- 跟随本文件或本模块类似函数的命名方法
postgresql不同模块的符号具有不同的命名规范，相关模块新增的函数需要和模块其他函数保持一致。

参考文档
- [执行层元组](./reference/TupleTableSlot.md)

