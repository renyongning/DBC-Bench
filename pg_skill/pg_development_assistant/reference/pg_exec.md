---                
  PostgreSQL 执行层 (executor) 文件结构与功能
  一、整体架构概览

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

  文件分类：

  ┌────────────────────────┬────────┬──────────────────────────────┐
  │          类别          │ 文件数 │             说明             │
  ├────────────────────────┼────────┼──────────────────────────────┤
  │ 核心框架 (exec*.c)     │ 15     │ 顶层 API、节点派发、基础设施 │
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

  ---
  二、核心框架文件 (exec*.c)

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

  位于 ModifyTable 与 index AM 之间，写路径关键中介。
  - ExecInsertIndexTuples — 向所有索引插入 + 强制 UNIQUE/EXCLUSION
  - ExecCheckIndexConstraints — ON CONFLICT 检查 arbiter 索引
  - check_exclusion_constraint — 排除约束检测
  - 支持 speculative insertion（OCC 乐观并发）

  execGrouping.c — 分组哈希基础

  Agg/Group/SetOp/HashJoin 共享的哈希工具。
  - execTuplesMatchPrepare — 构造元组相等比较表达式
  - execTuplesHashPrepare — 查找相等/哈希函数
  - BuildTupleHashTable — 创建 TupleHashTable（基于 simplehash 模板）
  - LookupTupleHashEntry / FindTupleHashEntry — 查/插哈希表

  execJunk.c — Junk 属性过滤

  - ExecInitJunkFilter — 构造 JunkFilter
  - ExecFindJunkAttribute — 查找 junk 列（如 ctid）
  - ExecFilterJunk — 生成不含 junk 的"干净"元组

  execCurrent.c — WHERE CURRENT OF

  - execCurrentOf — 根据游标状态确定当前行 TID
  - search_plan_tree — 在 planstate 树中查找扫描指定表的节点

  execAmi.c — Access Method Interface

  节点能力查询与状态重置。
  - ExecReScan — 通用 ReScan 派发（处理 chgParam 传播）
  - ExecMarkPos / ExecRestrPos — Mark/Restore 位置（嵌套循环优化）
  - ExecSupportsBackwardScan — 是否支持反向扫描（游标 SCROLL 判定）
  - ExecMaterializesOutput — 是否物化输出（costsize 用）

  execAsync.c — 异步执行派发

  为 Append 中混合的同步/异步子节点提供统一接口。
  - ExecAsyncRequest / ConfigureWait / Notify / Response — 异步回调四件套
  - ExecAsyncRequestDone / Pending — 请求完成/挂起标记
  - 当前主要服务 postgres_fdw 的异步 ForeignScan

  execParallel.c — 并行查询基础设施

  - ExecInitParallelPlan — leader 端序列化计划到 DSM
  - ExecParallelReinitialize — 相关扫描的多次执行
  - ExecParallelRetrieveInstrumentation — 收集 worker 统计
  - ExecParallelCleanup — 清理 DSM/worker
  - ParallelQueryMain — worker 进程入口
  - 数据结构：FixedParallelExecutorState、SharedExecutorInstrumentation

  execPartition.c — 分区表执行支持

  写入侧 + 读取侧双向支持。
  - ExecSetupPartitionTupleRouting — 初始化元组路由
  - ExecFindPartition — 路由元组到叶子分区
  - ExecInitPartitionInfo — 为新分区初始化 ResultRelInfo
  - ExecFindMatchingSubPlans — 运行时分区裁剪

  execReplication.c — 逻辑复制 apply 辅助

  订阅端绕过 SQL 路径直接应用变更。
  - RelationFindReplTupleByIndex / Seq — 通过复制标识查元组
  - FindConflictTuple — 冲突检测
  - ExecSimpleRelationInsert / Update / Delete — 应用逻辑复制变更

  execSRF.c — 集合返回函数支持

  - ExecInitTableFunctionResult — FROM 子句中的表函数初始化
  - ExecMakeTableFunctionResult — 物化到 Tuplestore（FunctionScan 用）
  - ExecInitFunctionResultSet / ExecMakeFunctionResultSet — 迭代式（ProjectSet 用）

  ---
  三、表达式求值

  execExpr.c — ExprState 编译器

  把 Expr 树编译成扁平 ExprEvalStep[] 数组，执行技术无关。
  - ExecInitExpr — 编译入口，返回 ExprState
  - ExecInitQual / ExecInitCheck — 编译 WHERE/CHECK（短路/NULL 语义）
  - ExecBuildProjectionInfo — 编译投影 targetlist
  - ExecInitExprRec — 核心递归，按 NodeTag 分派生成 opcode
  - ExprEvalPushStep — 追加步骤（按需 2x 扩容）
  - ExecReadyExpr — 收尾：优先 JIT (jit_compile_expr)，回退到解释器

  设计要点：
  - 每个 Expr 节点映射到 0~N 个 ExprEvalOp
  - 表达式开头自动插入 EEOP_*_FETCHSOME 确保 slot deconstructed
  - 跳转指令（QUAL/JUMP_IF_NULL）编译时占位，最后回填

  execExprInterp.c — 表达式解释器

  提供 ExprEvalStep 数组的解释执行引擎。
  - ExecReadyInterpretedExpr — 准备解释器，检测 fast-path
  - ExecInterpExpr — 核心解释器函数，含 ~100 个 opcode 实现
  - ExecInitInterpreter — 一次性初始化 dispatch_table
  - ExecJust* 系列 — 17+ 个 fast-path（单 Var/单 Const 等）
  - 各种 ExecEval* helper — 复杂 opcode 实现（JIT 共享）

  两种分派策略（编译时宏选择）：
  1. Switch threading — 标准 switch-case，分支预测较差
  2. Direct threading (gcc/clang computed goto) — 把 opcode 替换为标签地址，分散分派位置，性能更好

  fast-path 优化：极简表达式（2~3 步）跳过完整解释器启动开销。

  ---
  四、扫描节点 (17 个)

  所有扫描节点统一通过 ExecScan() 框架驱动，仅注册 Next 和 Recheck 回调。状态基类均为 ScanState。

  4.1 堆表扫描

  ┌────────────────────┬──────────────┬─────────────────────────┬────────────────────────────────────┐
  │        文件        │     算子     │          功能           │              关键概念              │
  ├────────────────────┼──────────────┼─────────────────────────┼────────────────────────────────────┤
  │ nodeSeqscan.c      │ SeqScan      │ 顺序全表扫描            │ BATCH_SCAN_SIZE=64                 │
  │                    │              │                         │ 批处理；并行顺序扫描 (DSM 共享)    │
  ├────────────────────┼──────────────┼─────────────────────────┼────────────────────────────────────┤
  │ nodeSamplescan.c   │ SampleScan   │ TABLESAMPLE             │ TSM 插件接口；每次 rescan 重置种子 │
  │                    │              │ BERNOULLI/SYSTEM        │                                    │
  ├────────────────────┼──────────────┼─────────────────────────┼────────────────────────────────────┤
  │ nodeTidscan.c      │ TidScan      │ WHERE ctid IN (...)     │ TidExpr 结构；去重排序 TID 列表    │
  ├────────────────────┼──────────────┼─────────────────────────┼────────────────────────────────────┤
  │ nodeTidrangescan.c │ TidRangeScan │ WHERE ctid >= ... AND   │ TidOpExpr 上下界；PG 14+           │
  │                    │              │ ctid < ...              │                                    │
  └────────────────────┴──────────────┴─────────────────────────┴────────────────────────────────────┘

  4.2 索引扫描

  ┌───────────────────────┬─────────────────┬─────────────────────┬──────────────────────────────────┐
  │         文件          │      算子       │        功能         │             关键概念             │
  ├───────────────────────┼─────────────────┼─────────────────────┼──────────────────────────────────┤
  │ nodeIndexscan.c       │ IndexScan       │ 按索引定位          │ Runtime Keys；ORDER BY 距离      │
  │                       │                 │                     │ (KNN)；IndexNextWithReorder      │
  ├───────────────────────┼─────────────────┼─────────────────────┼──────────────────────────────────┤
  │ nodeIndexonlyscan.c   │ IndexOnlyScan   │ 仅索引扫描避免回表  │ visibility map                   │
  │                       │                 │                     │ 检查；xs_want_itup               │
  ├───────────────────────┼─────────────────┼─────────────────────┼──────────────────────────────────┤
  │                       │                 │ 位图扫描底层 (TID   │ 不走 ExecProcNode，由            │
  │ nodeBitmapIndexscan.c │ BitmapIndexScan │ 收集)               │ MultiExecBitmapIndexScan         │
  │                       │                 │                     │ 驱动；TIDBitmap                  │
  ├───────────────────────┼─────────────────┼─────────────────────┼──────────────────────────────────┤
  │ nodeBitmapHeapscan.c  │ BitmapHeapScan  │ 位图扫描上层 (按    │ ParallelBitmapHeapState leader   │
  │                       │                 │ TID 访问堆)         │ 选举；必须 MVCC 快照             │
  └───────────────────────┴─────────────────┴─────────────────────┴──────────────────────────────────┘

  4.3 特殊数据源扫描

  ┌────────────────────────┬──────────────────┬───────────────────┬─────────────────────────────────┐
  │          文件          │       算子       │       功能        │            关键概念             │
  ├────────────────────────┼──────────────────┼───────────────────┼─────────────────────────────────┤
  │ nodeValuesscan.c       │ ValuesScan       │ VALUES (...) 列表 │ exprlists +                     │
  │                        │                  │                   │ rowcontext；值可为表达式        │
  ├────────────────────────┼──────────────────┼───────────────────┼─────────────────────────────────┤
  │ nodeFunctionscan.c     │ FunctionScan     │ FROM generate_ser │ FunctionScanPerFuncState；tuple │
  │                        │                  │ ies(...)          │ store 物化；WITH ORDINALITY     │
  ├────────────────────────┼──────────────────┼───────────────────┼─────────────────────────────────┤
  │ nodeTableFuncscan.c    │ TableFuncScan    │ XMLTABLE /        │ tfuncFetchRows 一次性物化       │
  │                        │                  │ JSON_TABLE        │                                 │
  ├────────────────────────┼──────────────────┼───────────────────┼─────────────────────────────────┤
  │ nodeCtescan.c          │ CteScan          │ WITH x AS (...)   │ 共享 tuplestore；多读指针；首次 │
  │                        │                  │ 引用              │ 访问驱动 CTE 执行               │
  ├────────────────────────┼──────────────────┼───────────────────┼─────────────────────────────────┤
  │ nodeNamedtuplestoresca │ NamedTuplestoreS │ 注册到            │                                 │
  │ n.c                    │ can              │ QueryEnvironment  │ 不支持反向扫描                  │
  │                        │                  │ 的命名 tuplestore │                                 │
  ├────────────────────────┼──────────────────┼───────────────────┼─────────────────────────────────┤
  │ nodeWorktablescan.c    │ WorkTableScan    │ WITH RECURSIVE    │ 通过 Param 绑定查找             │
  │                        │                  │ 工作表            │ RecursiveUnionState             │
  ├────────────────────────┼──────────────────┼───────────────────┼─────────────────────────────────┤
  │ nodeSubqueryscan.c     │ SubqueryScan     │ FROM 子查询       │ 透传子计划输出                  │
  │                        │                  │ (SELECT...)       │                                 │
  ├────────────────────────┼──────────────────┼───────────────────┼─────────────────────────────────┤
  │ nodeForeignscan.c      │ ForeignScan      │ FDW 外部表        │ FdwRoutine 回调；EPQ            │
  │                        │                  │                   │ 重检查；direct modify           │
  ├────────────────────────┼──────────────────┼───────────────────┼─────────────────────────────────┤
  │                        │                  │                   │ CustomScanState                 │
  │ nodeCustom.c           │ CustomScan       │ 扩展插件扫描      │ 基类；插件自定义 slotOps 与     │
  │                        │                  │                   │ tlist                           │
  └────────────────────────┴──────────────────┴───────────────────┴─────────────────────────────────┘

  ---
  五、连接节点 (3 个)

  nodeNestloop.c — Nested Loop Join

  对每个外部元组扫描内部子计划配对。NestParam 通过 PARAM_EXEC 传相关变量给内侧；single_match 用于 SEMI
  join。状态：nl_NeedNewOuter / nl_MatchedOuter。

  nodeMergejoin.c — Merge Join

  两端输入已排序时同步扫描匹配。11 状态机（INITIALIZE_OUTER/INNER → JOINTUPLES → SKIP_TEST →
  NEXTOUTER/INNER → SKIPOUTER/INNER_ADVANCE → ENDOUTER/INNER）。MergeJoinClause 通过 btree opfamily
  获取比较器；Mark/Restore 处理重复键。

  nodeHashjoin.c — Hash Join (执行)

  Hybrid hash join 执行端。状态机：BUILD_HASHTABLE → NEED_NEW_OUTER → SCAN_BUCKET → FILL_*. 多批次
  spill：超 work_mem 按 hash 分批写盘。并行 HashJoin 用 Barrier IPC 协调（PHJ_BUILD_* / GROW_BATCHES_* /
  GROW_BUCKETS_*）。Skew Bucket 优化高频键。

  nodeHash.c — Hash 表构建

  通过 MultiExecHash 一次性执行（非常规 ExecProcNode）。
  - Batch/Spill 机制：ExecHashIncreaseNumBatches 内存超限时翻批写盘
  - Skew Hash：基于 MCV 统计预建高频桶
  - Bucket 动态扩展：ExecHashIncreaseNumBuckets
  - 并行哈希构建：共享内存 dsa_pointer + Barrier

  ---
  六、聚合 / 排序 / 窗口 (5 个)

  nodeAgg.c — Aggregation (聚合)

  最复杂的节点之一，支持多种策略：
  - AGG_PLAIN — 无 GROUP BY
  - AGG_SORTED — 输入已排序逐组处理
  - AGG_HASHED — 哈希表分组
  - AGG_MIXED — 排序 + 哈希混合

  特殊能力：
  - GROUPING SETS：分解为多个 phase，phase 0 哈希，phase 1..n 各排序顺序，中间用 tuplesort 衔接
  - 多阶段聚合 (aggsplit)：partial → combine → final，支持并行聚合（serialize/deserialize）
  - HashAgg Spill：超 hash_mem 进入 spill mode，按 hash 分区写 LogicalTape，HyperLogLog 估基数

  nodeGroup.c — Group (简单分组)

  带 GROUP BY 但无聚合函数的轻量节点。要求输入已排序，相邻比较判组边界。使用
  execTuplesMatchPrepare；HAVING 通过 ps.qual 过滤。

  nodeWindowAgg.c — Window Aggregation

  窗口函数聚合，输入需按 PARTITION BY + ORDER BY 排序。
  - Tuplestore 缓冲整个分区，多读指针支持窗口函数随机访问
  - 窗口帧 (Frame) 处理：支持 ROWS/RANGE/GROUPS 三种模式；4 种 EXCLUDE 规则
  - 反向转移函数 (advance_windowaggregate_base)：从聚合状态移除滑出帧头的行，不可用时整组重启
  - 帧不变时缓存复用；无 ORDER BY 时 peers 共享值

  nodeSort.c — Sort

  读取全部输入用 tuplesort 排序。
  - 单列 pass-by-value 用 tuplesort_begin_datum 优化
  - 支持 top-N bounded sort (tuplesort_set_bound)
  - randomAccess 支持 MARK/RESTORE/BACKWARD

  nodeIncrementalSort.c — Incremental Sort

  输入已按排序键前缀有序时，分组对剩余列排序。
  - 双模式混合：Full Sort（小组场景优化）+ Prefix Sort
  - 状态机：LOADFULLSORT → READFULLSORT → READPREFIXSORT
  - switchToPresortedPrefixMode() 启发式切换
  - 每个 batch 记录 Instrumentation 供 EXPLAIN ANALYZE

  ---
  七、其他算子节点 (18 个)

  7.1 合并与位图运算

  ┌───────────────────┬─────────────┬─────────────────────────────────────────────────────────────────┐
  │       文件        │    算子     │                              功能                               │
  ├───────────────────┼─────────────┼─────────────────────────────────────────────────────────────────┤
  │ nodeAppend.c      │ Append      │ 顺序/并行合并多子计划 (UNION ALL/分区继承)。ParallelAppendState │
  │                   │             │  控制子计划分配；支持异步                                       │
  ├───────────────────┼─────────────┼─────────────────────────────────────────────────────────────────┤
  │ nodeMergeAppend.c │ MergeAppend │ 用二项堆有序归并已排序子计划                                    │
  ├───────────────────┼─────────────┼─────────────────────────────────────────────────────────────────┤
  │ nodeBitmapAnd.c   │ BitmapAnd   │ 对 TIDBitmap 做交集 (仅 MultiExecBitmapAnd)                     │
  ├───────────────────┼─────────────┼─────────────────────────────────────────────────────────────────┤
  │ nodeBitmapOr.c    │ BitmapOr    │ 对 TIDBitmap 做并集 (仅 MultiExecBitmapOr)                      │
  └───────────────────┴─────────────┴─────────────────────────────────────────────────────────────────┘

  7.2 投影与缓存

  ┌──────────────────┬─────────────────┬─────────────────────────────────────────────────────────┐
  │       文件       │      算子       │                          功能                           │
  ├──────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ nodeResult.c     │ Result          │ 无扫描的结果节点；One-Time Filter（常量谓词短路）       │
  ├──────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ nodeMaterial.c   │ Materialize     │ 物化到 tuplestore，支持反向/mark/restore/多次 rescan    │
  ├──────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ nodeMemoize.c    │ Memoize (PG14+) │ 参数化嵌套循环结果缓存；哈希+LRU；内存超限驱逐或 BYPASS │
  ├──────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ nodeProjectSet.c │ ProjectSet      │ targetlist 顶层含 SRF 的投影                            │
  └──────────────────┴─────────────────┴─────────────────────────────────────────────────────────┘

  7.3 行处理

  ┌──────────────────────┬────────────────┬───────────────────────────────────────────────────────────┐
  │         文件         │      算子      │                           功能                            │
  ├──────────────────────┼────────────────┼───────────────────────────────────────────────────────────┤
  │ nodeLimit.c          │ LIMIT/OFFSET   │ 状态机驱动；OFFSET/COUNT                                  │
  │                      │                │ 可为表达式；compute_tuples_needed 下推停止提示            │
  ├──────────────────────┼────────────────┼───────────────────────────────────────────────────────────┤
  │ nodeUnique.c         │ Unique         │ 排序去重（Group 精简版，无投影无 qual）                   │
  ├──────────────────────┼────────────────┼───────────────────────────────────────────────────────────┤
  │ nodeSetOp.c          │ SetOp          │ INTERSECT/EXCEPT；SORTED（归并计数）与                    │
  │                      │                │ HASHED（哈希计数）双模式                                  │
  ├──────────────────────┼────────────────┼───────────────────────────────────────────────────────────┤
  │ nodeRecursiveunion.c │ RecursiveUnion │ WITH RECURSIVE 迭代；UNION 用哈希表去重；working_table +  │
  │                      │                │ intermediate_table 双 tuplestore                          │
  ├──────────────────────┼────────────────┼───────────────────────────────────────────────────────────┤
  │ nodeLockRows.c       │ LockRows       │ SELECT FOR UPDATE/SHARE 行锁；并发修改时触发 EvalPlanQual │
  └──────────────────────┴────────────────┴───────────────────────────────────────────────────────────┘

  7.4 子查询与并行

  ┌───────────────────┬─────────────┬─────────────────────────────────────────────────────────────────┐
  │       文件        │    算子     │                              功能                               │
  ├───────────────────┼─────────────┼─────────────────────────────────────────────────────────────────┤
  │ nodeSubplan.c     │ SubPlan     │ 表达式中的子查询；initplan (一次性) vs regular                  │
  │                   │             │ (按需)；useHashTable 加速 IN/ANY                                │
  ├───────────────────┼─────────────┼─────────────────────────────────────────────────────────────────┤
  │ nodeGather.c      │ Gather      │ 启动并行 workers，leader+workers 输出合并（无序）；支持         │
  │                   │             │ single_copy 模式                                                │
  ├───────────────────┼─────────────┼─────────────────────────────────────────────────────────────────┤
  │ nodeGatherMerge.c │ GatherMerge │ 同 Gather 但保证有序（二项堆归并）；reader 批量预取             │
  │                   │             │ (MAX_TUPLE_STORE=10)                                            │
  └───────────────────┴─────────────┴─────────────────────────────────────────────────────────────────┘

  7.5 写表 (核心)

  nodeModifyTable.c — DML 写表节点

  执行层最大最复杂的文件（~5000 行），处理 INSERT/UPDATE/DELETE/MERGE。
  - ExecModifyTable — 主循环，分派到具体操作
  - ExecInsert — INSERT（分区路由、约束、INSTEAD OF 触发器）
  - ExecDelete — DELETE（锁冲突 + EvalPlanQual）
  - ExecUpdate — UPDATE（跨分区更新 = DELETE+INSERT）
  - ExecMerge — MERGE 的 WHEN MATCHED/NOT MATCHED 动作分派
  - ExecInitModifyTable — 初始化结果关系、触发器、RETURNING 投影
  - ModifyTableContext — 单次操作上下文（EPQ + 并发信息）

  ---
  八、辅助模块 (5 个)

  functions.c — SQL 函数执行支撑

  将 SQL 函数体每条语句编译为计划依次执行。
  - fmgr_sql — fmgr 入口
  - init_sql_fcache — 解析 pg_proc、构建 CachedPlanSource
  - sql_fn_post_column_ref — SQL 函数体列引用钩子
  - 数据结构：SQLFunctionHashEntry（会话级缓存）、SQLFunctionCache（每次调用）、execution_state（START/RU
  N/DONE 状态机）

  instrument.c — 执行统计 (EXPLAIN ANALYZE)

  - InstrAlloc — 为节点分配 Instrumentation 数组
  - InstrStartNode / InstrStopNode — 进入/离开节点记录快照差
  - InstrEndLoop — 多次 rescan 后汇总
  - InstrAccumParallelQuery — 合并 worker 统计到 leader
  - 全局计数器：pgBufferUsage / pgWalUsage

  spi.c — Server Programming Interface

  为 PL/pgSQL、C 触发器等提供统一 SQL 执行 API。
  - SPI_connect / SPI_connect_ext / SPI_finish — 进入/退出调用栈
  - SPI_execute — 即时执行
  - SPI_prepare / SPI_execute_plan — 预备 + 执行
  - SPI_cursor_open — 基于 prep plan 打开游标 (Portal)
  - 内部维护 _SPI_connection 栈支持嵌套

  tqueue.c — 并行 worker 元组队列

  基于 shm_mq 的元组传输通道（Gather/GatherMerge 使用）。
  - CreateTupleQueueDestReceiver — 写入端（DestReceiver 接口）
  - CreateTupleQueueReader / TupleQueueReaderNext — 读取端
  - 内部把 MinimalTuple 序列化通过 shm_mq_send 传输

  tstoreReceiver.c — Tuplestore DestReceiver

  把执行器输出收集到 Tuplestorestate。
  - CreateTuplestoreDestReceiver — 工厂
  - 三种 receiveSlot 回调：
    - _notoast — 默认
    - _detoast — WITH HOLD 游标展开外联值
    - _tupmap — 列类型转换
  - 被游标、SQL 函数结果、触发器等场景使用
  十一、关键数据结构快速索引

  ┌───────────────────────┬─────────────────┬─────────────────────────────────────────────────────────┐
  │       数据结构        │    定义位置     │                          用途                           │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ EState                │ execnodes.h     │ 整个查询的全局状态根（per-query 内存上下文、range       │
  │                       │                 │ table、结果关系等）                                     │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ ExprContext           │ execnodes.h     │ 表达式评估工作内存（per-tuple 上下文 + inner/outer/scan │
  │                       │                 │  slot）                                                 │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ PlanState             │ execnodes.h     │ 所有 PlanState 节点的基类                               │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ TupleTableSlot        │ tuptable.h      │ 元组传输的统一载体（4 种 ops）                          │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ ExprState             │ execnodes.h     │ 表达式运行时状态（steps[] + evalfunc + 结果存储）       │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ ExprEvalStep          │ execExpr.h      │ 单条表达式指令（cacheline 友好）                        │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ QueryDesc             │ execdesc.h      │ 完整查询描述（plan + snapshot + dest）                  │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ DestReceiver          │ dest.h          │ 元组输出接收器接口                                      │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ ResultRelInfo         │ execnodes.h     │ 写表目标信息（索引、触发器、约束）                      │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ JunkFilter            │ execnodes.h     │ junk 属性过滤                                           │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ PartitionTupleRouting │ execPartition.h │ 分区元组路由状态                                        │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ TupleHashTable        │ execnodes.h     │ 分组哈希表（simplehash 模板）                           │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ TIDBitmap             │ tidbitmap.h     │ 位图扫描的 TID 集合                                     │
  └───────────────────────┴─────────────────┴─────────────────────────────────────────────────────────┘