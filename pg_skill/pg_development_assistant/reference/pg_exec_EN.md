---
  PostgreSQL Execution Layer (executor) File Structure and Functions
  I. Overall Architecture Overview

  PostgreSQL's executor adopts the Volcano iterator model: each node implements four standard interfaces: Init/Exec/End/ReScan, and pulls tuples top-down via
  ExecProcNode. Each node requests tuples from lower nodes and returns processed results upward. Tuples are uniformly passed using
  TupleTableSlot as the carrier.

  Executor core control flow:

  CreateQueryDesc
    └── ExecutorStart     →  CreateExecutorState (per-query memory context)
                             └── ExecInitNode      (recursively build PlanState tree)
                                  └── ExecInitExpr (compile ExprState)
    └── ExecutorRun       →  ExecProcNode          (iteratively pull tuples)
                             └── ExecEvalExpr       (per-tuple context)
    └── ExecutorFinish    →  handle ModifyTable triggers/wrap-up
    └── ExecutorEnd       →  ExecEndNode + FreeExecutorState

  - The plan tree (Plan) is read-only, with a mirrored state tree (PlanState) kept in the per-query memory context.
  - Expressions are not compiled with mirroring; instead, a flat ExprEvalStep[] array is used (cacheline-friendly), supporting both interpreted execution and JIT paths.
  - The per-tuple memory context is reset every row to avoid memory leaks.

  File categories:

  ┌────────────────────────┬────────┬──────────────────────────────┐
  │          Category      │ #Files │          Description          │
  ├────────────────────────┼────────┼──────────────────────────────┤
  │ Core framework (exec*.c) │ 15   │ Top-level API, node dispatch, infrastructure │
  ├────────────────────────┼────────┼──────────────────────────────┤
  │ Expression evaluation  │ 2      │ ExprState compilation and interpreted execution │
  ├────────────────────────┼────────┼──────────────────────────────┤
  │ Scan nodes (node*scan.c) │ 17   │ Various data source access   │
  ├────────────────────────┼────────┼──────────────────────────────┤
  │ Join/Aggregate/Sort   │ 9      │ Relational operation core    │
  ├────────────────────────┼────────┼──────────────────────────────┤
  │ Other operator nodes  │ 18     │ Table writes, row locks, parallel collection, etc. │
  ├────────────────────────┼────────┼──────────────────────────────┤
  │ Auxiliary modules     │ 5      │ SQL functions, SPI, statistics, etc. │
  └────────────────────────┴────────┴──────────────────────────────┘

  ---
  II. Core Framework Files (exec*.c)

  execMain.c — Executor Top-level API

  The only interaction interface between the executor and the outside (tcop/Portal).
  - ExecutorStart/Run/Finish/End/Rewind — four major entries + rewind, all support hooks
  - InitPlan — plan initialization core (open range table, set snapshot)
  - ExecutePlan — drive planstate tree to fetch tuples and send to DestReceiver
  - InitResultRelInfo / CheckValidResultRel — result relation (write target) initialization
  - ExecCheckPermissions — range table permission check

  execProcnode.c — Node Dispatch Layer

  "Virtual function table" implementation, dispatching Init/Proc/End/ReScan to specific nodes by NodeTag.
  - ExecInitNode — recursively initialize PlanState tree by tag
  - ExecProcNodeFirst / ExecProcNodeInstr — first call wrapper + Instrument timing wrapper
  - ExecProcNodeBatch — batch tuple fetching interface (improve throughput)
  - ExecEndNode — recursive cleanup
  - ExecShutdownNode — close worker communication in parallel scenarios
  - ExecSetTupleBound — pass "at most N tuples needed" hint to lower layers (LIMIT pushdown)

  execUtils.c — Executor Infrastructure

  Shared utility functions for all nodes.
  - CreateExecutorState / FreeExecutorState — EState lifecycle
  - CreateExprContext / ReScanExprContext — ExprContext (per-tuple working memory)
  - ExecAssignExprContext / ExecAssignProjectionInfo — node configuration
  - ExecOpenScanRelation / ExecGetRangeTableRelation — open tables + lock
  - ExecInitRangeTable — initialize range table
  - RegisterExprContextCallback — register cleanup callbacks
  - GetAttributeByName — fetch columns at C function runtime

  execTuples.c — TupleTableSlot Management

  Core abstraction for tuple transfer, supporting 4 slot operation sets.
  - TTSOpsVirtual / HeapTuple / MinimalTuple / BufferHeapTuple — four ops
  - MakeTupleTableSlot / MakeSingleTupleTableSlot — create slots
  - ExecStoreHeapTuple / ExecStoreBufferHeapTuple / ExecStoreMinimalTuple — store tuples
  - ExecInitResultTypeTL / ExecInitScanTupleSlot — node result/scan type setup
  - ExecTypeFromTL / ExecCleanTypeFromTL — construct TupleDesc from targetlist

  execScan.c — Generic Scan Framework

  Template method pattern, shared by all scan nodes.
  - ExecScan(node, accessMtd, recheckMtd) — fetch tuple → qual filter → projection standard loop
  - ExecAssignScanProjectionInfo — projection optimization (skip projection when tlist matches)
  - ExecScanReScan — generic ReScan

  execIndexing.c — Index Maintenance and Constraint Enforcement

  Located between ModifyTable and index AM, key intermediary on the write path.
  - ExecInsertIndexTuples — insert into all indexes + enforce UNIQUE/EXCLUSION
  - ExecCheckIndexConstraints — ON CONFLICT arbiter index check
  - check_exclusion_constraint — exclusion constraint check
  - Supports speculative insertion (OCC optimistic concurrency)

  execGrouping.c — Grouping Hash Infrastructure

  Hash utilities shared by Agg/Group/SetOp/HashJoin.
  - execTuplesMatchPrepare — construct tuple equality comparison expression
  - execTuplesHashPrepare — look up equality/hash functions
  - BuildTupleHashTable — create TupleHashTable (based on simplehash template)
  - LookupTupleHashEntry / FindTupleHashEntry — lookup/insert hash table

  execJunk.c — Junk Attribute Filtering

  - ExecInitJunkFilter — construct JunkFilter
  - ExecFindJunkAttribute — find junk columns (e.g., ctid)
  - ExecFilterJunk — generate "clean" tuples without junk

  execCurrent.c — WHERE CURRENT OF

  - execCurrentOf — determine current row TID based on cursor state
  - search_plan_tree — find nodes scanning the specified table in planstate tree

  execAmi.c — Access Method Interface

  Node capability query and state reset.
  - ExecReScan — generic ReScan dispatch (handles chgParam propagation)
  - ExecMarkPos / ExecRestrPos — Mark/Restore position (nested loop optimization)
  - ExecSupportsBackwardScan — whether backward scan is supported (cursor SCROLL determination)
  - ExecMaterializesOutput — whether output is materialized (for costsize)

  execAsync.c — Asynchronous Execution Dispatch

  Provides a unified interface for mixed sync/async children in Append.
  - ExecAsyncRequest / ConfigureWait / Notify / Response — asynchronous callback quartet
  - ExecAsyncRequestDone / Pending — request complete/pending markers
  - Currently mainly serves postgres_fdw's async ForeignScan

  execParallel.c — Parallel Query Infrastructure

  - ExecInitParallelPlan — leader side serializes plan to DSM
  - ExecParallelReinitialize — re-execute related scans
  - ExecParallelRetrieveInstrumentation — collect worker stats
  - ExecParallelCleanup — cleanup DSM/worker
  - ParallelQueryMain — worker process entry
  - Data structures: FixedParallelExecutorState, SharedExecutorInstrumentation

  execPartition.c — Partitioned Table Execution Support

  Both write-side and read-side support.
  - ExecSetupPartitionTupleRouting — initialize tuple routing
  - ExecFindPartition — route tuples to leaf partitions
  - ExecInitPartitionInfo — initialize ResultRelInfo for new partitions
  - ExecFindMatchingSubPlans — runtime partition pruning

  execReplication.c — Logical Replication Apply Helper

  Subscription side bypasses SQL path to apply changes directly.
  - RelationFindReplTupleByIndex / Seq — find tuple by replication identity
  - FindConflictTuple — conflict detection
  - ExecSimpleRelationInsert / Update / Delete — apply logical replication changes

  execSRF.c — Set Returning Function Support

  - ExecInitTableFunctionResult — table function in FROM clause initialization
  - ExecMakeTableFunctionResult — materialize to Tuplestore (FunctionScan use)
  - ExecInitFunctionResultSet / ExecMakeFunctionResultSet — iterative (ProjectSet use)

  ---
  III. Expression Evaluation

  execExpr.c — ExprState Compiler

  Compiles Expr trees into flat ExprEvalStep[] arrays, execution-technology independent.
  - ExecInitExpr — compilation entry, returns ExprState
  - ExecInitQual / ExecInitCheck — compile WHERE/CHECK (short-circuit/NULL semantics)
  - ExecBuildProjectionInfo — compile projection targetlist
  - ExecInitExprRec — core recursion, dispatches by NodeTag to generate opcodes
  - ExprEvalPushStep — append step (2x capacity expansion as needed)
  - ExecReadyExpr — finalization: prefer JIT (jit_compile_expr), fall back to interpreter

  Design highlights:
  - Each Expr node maps to 0~N ExprEvalOps
  - EEOP_*_FETCHSOME automatically inserted at expression start to ensure slot deconstructed
  - Jump instructions (QUAL/JUMP_IF_NULL) use placeholders at compile time, backfilled at the end

  execExprInterp.c — Expression Interpreter

  Provides interpreted execution engine for ExprEvalStep arrays.
  - ExecReadyInterpretedExpr — prepare interpreter, detect fast-path
  - ExecInterpExpr — core interpreter function, contains ~100 opcode implementations
  - ExecInitInterpreter — one-time dispatch_table initialization
  - ExecJust* series — 17+ fast-paths (single Var/single Const, etc.)
  - Various ExecEval* helpers — complex opcode implementations (shared with JIT)

  Two dispatch strategies (compile-time macro selection):
  1. Switch threading — standard switch-case, poorer branch prediction
  2. Direct threading (gcc/clang computed goto) — replaces opcodes with label addresses, disperses dispatch locations, better performance

  fast-path optimization: minimal expressions (2~3 steps) skip full interpreter startup overhead.

  ---
  IV. Scan Nodes (17 total)

  All scan nodes are driven through the ExecScan() framework, registering only Next and Recheck callbacks. The state base class is ScanState.

  4.1 Heap Table Scans

  ┌────────────────────┬──────────────┬─────────────────────────┬────────────────────────────────────┐
  │        File        │    Operator  │       Function          │         Key Concepts               │
  ├────────────────────┼──────────────┼─────────────────────────┼────────────────────────────────────┤
  │ nodeSeqscan.c      │ SeqScan      │ Sequential full table scan │ BATCH_SCAN_SIZE=64;            │
  │                    │              │                         │ batch processing; parallel seq scan (DSM shared) │
  ├────────────────────┼──────────────┼─────────────────────────┼────────────────────────────────────┤
  │ nodeSamplescan.c   │ SampleScan   │ TABLESAMPLE             │ TSM plugin interface; reset seed │
  │                    │              │ BERNOULLI/SYSTEM        │ on each rescan                    │
  ├────────────────────┼──────────────┼─────────────────────────┼────────────────────────────────────┤
  │ nodeTidscan.c      │ TidScan      │ WHERE ctid IN (...)     │ TidExpr structure; dedup & sort TID list │
  ├────────────────────┼──────────────┼─────────────────────────┼────────────────────────────────────┤
  │ nodeTidrangescan.c │ TidRangeScan │ WHERE ctid >= ... AND   │ TidOpExpr bounds; PG 14+          │
  │                    │              │ ctid < ...              │                                    │
  └────────────────────┴──────────────┴─────────────────────────┴────────────────────────────────────┘

  4.2 Index Scans

  ┌───────────────────────┬─────────────────┬─────────────────────┬──────────────────────────────────┐
  │         File          │    Operator     │      Function       │         Key Concepts             │
  ├───────────────────────┼─────────────────┼─────────────────────┼──────────────────────────────────┤
  │ nodeIndexscan.c       │ IndexScan       │ Locate by index     │ Runtime Keys; ORDER BY distance  │
  │                       │                 │                     │ (KNN); IndexNextWithReorder      │
  ├───────────────────────┼─────────────────┼─────────────────────┼──────────────────────────────────┤
  │ nodeIndexonlyscan.c   │ IndexOnlyScan   │ Index-only scan     │ visibility map                  │
  │                       │                 │ avoids heap lookup  │ check; xs_want_itup             │
  ├───────────────────────┼─────────────────┼─────────────────────┼──────────────────────────────────┤
  │                       │                 │ Bitmap scan bottom  │ Not via ExecProcNode, driven by  │
  │ nodeBitmapIndexscan.c │ BitmapIndexScan │ layer (TID          │ MultiExecBitmapIndexScan;        │
  │                       │                 │ collection)         │ TIDBitmap                        │
  ├───────────────────────┼─────────────────┼─────────────────────┼──────────────────────────────────┤
  │ nodeBitmapHeapscan.c  │ BitmapHeapScan  │ Bitmap scan top     │ ParallelBitmapHeapState leader   │
  │                       │                 │ layer (access heap  │ election; requires MVCC snapshot │
  │                       │                 │ by TID)             │                                  │
  └───────────────────────┴─────────────────┴─────────────────────┴──────────────────────────────────┘

  4.3 Special Data Source Scans

  ┌────────────────────────┬──────────────────┬───────────────────┬─────────────────────────────────┐
  │          File          │    Operator      │    Function       │         Key Concepts            │
  ├────────────────────────┼──────────────────┼───────────────────┼─────────────────────────────────┤
  │ nodeValuesscan.c       │ ValuesScan       │ VALUES (...) list │ exprlists +                     │
  │                        │                  │                   │ rowcontext; values can be exprs │
  ├────────────────────────┼──────────────────┼───────────────────┼─────────────────────────────────┤
  │ nodeFunctionscan.c     │ FunctionScan     │ FROM generate_ser │ FunctionScanPerFuncState; tuple │
  │                        │                  │ ies(...)          │ store materialize; WITH ORDINALITY │
  ├────────────────────────┼──────────────────┼───────────────────┼─────────────────────────────────┤
  │ nodeTableFuncscan.c    │ TableFuncScan    │ XMLTABLE /        │ tfuncFetchRows one-time materialize │
  │                        │                  │ JSON_TABLE        │                                 │
  ├────────────────────────┼──────────────────┼───────────────────┼─────────────────────────────────┤
  │ nodeCtescan.c          │ CteScan          │ WITH x AS (...)   │ shared tuplestore; multi-read pointers; │
  │                        │                  │ reference         │ first access drives CTE execution │
  ├────────────────────────┼──────────────────┼───────────────────┼─────────────────────────────────┤
  │ nodeNamedtuplestoresca │ NamedTuplestoreS │ Registered to     │                                 │
  │ n.c                    │ can              │ QueryEnvironment  │ does not support backward scan  │
  │                        │                  │ named tuplestore  │                                 │
  ├────────────────────────┼──────────────────┼───────────────────┼─────────────────────────────────┤
  │ nodeWorktablescan.c    │ WorkTableScan    │ WITH RECURSIVE    │ bound via Param lookup           │
  │                        │                  │ working table     │ RecursiveUnionState             │
  ├────────────────────────┼──────────────────┼───────────────────┼─────────────────────────────────┤
  │ nodeSubqueryscan.c     │ SubqueryScan     │ FROM subquery     │ passthrough subplan output      │
  │                        │                  │ (SELECT...)       │                                 │
  ├────────────────────────┼──────────────────┼───────────────────┼─────────────────────────────────┤
  │ nodeForeignscan.c      │ ForeignScan      │ FDW foreign table │ FdwRoutine callbacks; EPQ        │
  │                        │                  │                   │ recheck; direct modify          │
  ├────────────────────────┼──────────────────┼───────────────────┼─────────────────────────────────┤
  │                        │                  │                   │ CustomScanState                 │
  │ nodeCustom.c           │ CustomScan       │ Extension plugin  │ base class; plugin custom slotOps│
  │                        │                  │ scan              │ and tlist                       │
  └────────────────────────┴──────────────────┴───────────────────┴─────────────────────────────────┘

  ---
  V. Join Nodes (3 total)

  nodeNestloop.c — Nested Loop Join

  Scans inner subplan for each outer tuple to find pairs. NestParam passes correlation variables to inner side via PARAM_EXEC; single_match used for SEMI join. State: nl_NeedNewOuter / nl_MatchedOuter.

  nodeMergejoin.c — Merge Join

  Synchronously scans both sorted inputs to match. 11-state machine (INITIALIZE_OUTER/INNER → JOINTUPLES → SKIP_TEST →
  NEXTOUTER/INNER → SKIPOUTER/INNER_ADVANCE → ENDOUTER/INNER). MergeJoinClause obtains comparators via btree opfamily; Mark/Restore handles duplicate keys.

  nodeHashjoin.c — Hash Join (execution)

  Hybrid hash join execution side. State machine: BUILD_HASHTABLE → NEED_NEW_OUTER → SCAN_BUCKET → FILL_*. Multi-batch
  spill: when exceeding work_mem, partition by hash and write to disk. Parallel HashJoin coordinates via Barrier IPC (PHJ_BUILD_* / GROW_BATCHES_* /
  GROW_BUCKETS_*). Skew Bucket optimizes high-frequency keys.

  nodeHash.c — Hash Table Build

  Executed in one shot via MultiExecHash (not regular ExecProcNode).
  - Batch/Spill mechanism: ExecHashIncreaseNumBatches writes to disk in batches when memory exceeded
  - Skew Hash: pre-build high-frequency buckets based on MCV stats
  - Bucket dynamic expansion: ExecHashIncreaseNumBuckets
  - Parallel hash build: shared memory dsa_pointer + Barrier

  ---
  VI. Aggregate / Sort / Window (5 total)

  nodeAgg.c — Aggregation (Aggregate)

  One of the most complex nodes, supporting multiple strategies:
  - AGG_PLAIN — no GROUP BY
  - AGG_SORTED — input already sorted, process group by group
  - AGG_HASHED — hash table grouping
  - AGG_MIXED — sort + hash mixed

  Special capabilities:
  - GROUPING SETS: decomposed into multiple phases, phase 0 hash, phase 1..n each sort order, connected via tuplesort in between
  - Multi-phase aggregation (aggsplit): partial → combine → final, supports parallel aggregation (serialize/deserialize)
  - HashAgg Spill: when exceeding hash_mem enters spill mode, partitions by hash to write LogicalTape, HyperLogLog estimates cardinality

  nodeGroup.c — Group (simple grouping)

  Lightweight node with GROUP BY but no aggregate functions. Requires sorted input, compares adjacent tuples to determine group boundaries. Uses
  execTuplesMatchPrepare; HAVING filtered via ps.qual.

  nodeWindowAgg.c — Window Aggregation

  Window function aggregation, input must be sorted by PARTITION BY + ORDER BY.
  - Tuplestore buffers entire partition, multi-read pointers support random access for window functions
  - Window Frame handling: supports ROWS/RANGE/GROUPS three modes; 4 EXCLUDE rules
  - Inverse transfer function (advance_windowaggregate_base): removes rows sliding out of frame head from aggregate state; full group restart when unavailable
  - Cache reuse when frame unchanged; peers share values when no ORDER BY

  nodeSort.c — Sort

  Reads all input and sorts using tuplesort.
  - Single column pass-by-value uses tuplesort_begin_datum optimization
  - Supports top-N bounded sort (tuplesort_set_bound)
  - randomAccess supports MARK/RESTORE/BACKWARD

  nodeIncrementalSort.c — Incremental Sort

  When input is already ordered by sort key prefix, groups and sorts remaining columns.
  - Dual-mode hybrid: Full Sort (small group scenario optimization) + Prefix Sort
  - State machine: LOADFULLSORT → READFULLSORT → READPREFIXSORT
  - switchToPresortedPrefixMode() heuristic switching
  - Each batch records Instrumentation for EXPLAIN ANALYZE

  ---
  VII. Other Operator Nodes (18 total)

  7.1 Merge and Bitmap Operations

  ┌───────────────────┬─────────────┬─────────────────────────────────────────────────────────────────┐
  │       File        │  Operator   │                          Function                               │
  ├───────────────────┼─────────────┼─────────────────────────────────────────────────────────────────┤
  │ nodeAppend.c      │ Append      │ Sequential/parallel merge of multiple subplans (UNION ALL/partition inheritance). │
  │                   │             │ ParallelAppendState controls subplan distribution; supports async │
  ├───────────────────┼─────────────┼─────────────────────────────────────────────────────────────────┤
  │ nodeMergeAppend.c │ MergeAppend │ Ordered merge of sorted subplans using binomial heap            │
  ├───────────────────┼─────────────┼─────────────────────────────────────────────────────────────────┤
  │ nodeBitmapAND.c   │ BitmapAnd   │ Intersect TIDBitmaps (only MultiExecBitmapAnd)                 │
  ├───────────────────┼─────────────┼─────────────────────────────────────────────────────────────────┤
  │ nodeBitmapOr.c    │ BitmapOr    │ Union TIDBitmaps (only MultiExecBitmapOr)                      │
  └───────────────────┴─────────────┴─────────────────────────────────────────────────────────────────┘

  7.2 Projection and Caching

  ┌──────────────────┬─────────────────┬─────────────────────────────────────────────────────────┐
  │       File       │    Operator     │                          Function                       │
  ├──────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ nodeResult.c     │ Result          │ Result node without scan; One-Time Filter (constant predicate short-circuit) │
  ├──────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ nodeMaterial.c   │ Materialize     │ Materialize to tuplestore, supports backward/mark/restore/multiple rescan │
  ├──────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ nodeMemoize.c    │ Memoize (PG14+) │ Parameterized nested loop result cache; hash+LRU; evict or BYPASS when memory exceeded │
  ├──────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ nodeProjectSet.c │ ProjectSet      │ Projection with top-level SRF in targetlist              │
  └──────────────────┴─────────────────┴─────────────────────────────────────────────────────────┘

  7.3 Row Processing

  ┌──────────────────────┬────────────────┬───────────────────────────────────────────────────────────┐
  │         File         │   Operator     │                          Function                         │
  ├──────────────────────┼────────────────┼───────────────────────────────────────────────────────────┤
  │ nodeLimit.c          │ LIMIT/OFFSET   │ State machine driven; OFFSET/COUNT                      │
  │                      │                │ can be expressions; compute_tuples_needed pushdown stop hint │
  ├──────────────────────┼────────────────┼───────────────────────────────────────────────────────────┤
  │ nodeUnique.c         │ Unique         │ Sort deduplication (Group simplified version, no projection no qual) │
  ├──────────────────────┼────────────────┼───────────────────────────────────────────────────────────┤
  │ nodeSetOp.c          │ SetOp          │ INTERSECT/EXCEPT; SORTED (merge count) and              │
  │                      │                │ HASHED (hash count) dual modes                           │
  ├──────────────────────┼────────────────┼───────────────────────────────────────────────────────────┤
  │ nodeRecursiveunion.c │ RecursiveUnion │ WITH RECURSIVE iteration; UNION uses hash table dedup; working_table + │
  │                      │                │ intermediate_table dual tuplestore                       │
  ├──────────────────────┼────────────────┼───────────────────────────────────────────────────────────┤
  │ nodeLockRows.c       │ LockRows       │ SELECT FOR UPDATE/SHARE row locks; triggers EvalPlanQual on concurrent modification │
  └──────────────────────┴────────────────┴───────────────────────────────────────────────────────────┘

  7.4 Subquery and Parallel

  ┌───────────────────┬─────────────┬─────────────────────────────────────────────────────────────────┐
  │       File        │  Operator   │                          Function                               │
  ├───────────────────┼─────────────┼─────────────────────────────────────────────────────────────────┤
  │ nodeSubplan.c     │ SubPlan     │ Subquery in expression; initplan (one-time) vs regular          │
  │                   │             │ (on-demand); useHashTable accelerates IN/ANY                   │
  ├───────────────────┼─────────────┼─────────────────────────────────────────────────────────────────┤
  │ nodeGather.c      │ Gather      │ Start parallel workers, merge leader+workers output (unordered); supports │
  │                   │             │ single_copy mode                                                │
  ├───────────────────┼─────────────┼─────────────────────────────────────────────────────────────────┤
  │ nodeGatherMerge.c │ GatherMerge │ Same as Gather but guarantees order (binomial heap merge); reader batch prefetch │
  │                   │             │ (MAX_TUPLE_STORE=10)                                            │
  └───────────────────┴─────────────┴─────────────────────────────────────────────────────────────────┘

  7.5 Table Writing (Core)

  nodeModifyTable.c — DML Table Write Node

  The largest and most complex file in the execution layer (~5000 lines), handling INSERT/UPDATE/DELETE/MERGE.
  - ExecModifyTable — main loop, dispatches to specific operations
  - ExecInsert — INSERT (partition routing, constraints, INSTEAD OF triggers)
  - ExecDelete — DELETE (lock conflicts + EvalPlanQual)
  - ExecUpdate — UPDATE (cross-partition update = DELETE+INSERT)
  - ExecMerge — MERGE's WHEN MATCHED/NOT MATCHED action dispatch
  - ExecInitModifyTable — initialize result relations, triggers, RETURNING projection
  - ModifyTableContext — single operation context (EPQ + concurrency info)

  ---
  VIII. Auxiliary Modules (5 total)

  functions.c — SQL Function Execution Support

  Compiles each statement of SQL function body into plans and executes them in sequence.
  - fmgr_sql — fmgr entry
  - init_sql_fcache — parse pg_proc, build CachedPlanSource
  - sql_fn_post_column_ref — SQL function body column reference hook
  - Data structures: SQLFunctionHashEntry (session-level cache), SQLFunctionCache (per call), execution_state (START/RU
  N/DONE state machine)

  instrument.c — Execution Statistics (EXPLAIN ANALYZE)

  - InstrAlloc — allocate Instrumentation array for nodes
  - InstrStartNode / InstrStopNode — enter/leave node record snapshot diff
  - InstrEndLoop — aggregate after multiple rescan
  - InstrAccumParallelQuery — merge worker stats to leader
  - Global counters: pgBufferUsage / pgWalUsage

  spi.c — Server Programming Interface

  Provides unified SQL execution API for PL/pgSQL, C triggers, etc.
  - SPI_connect / SPI_connect_ext / SPI_finish — enter/exit call stack
  - SPI_execute — immediate execution
  - SPI_prepare / SPI_execute_plan — prepare + execute
  - SPI_cursor_open — open cursor based on prep plan (Portal)
  - Internally maintains _SPI_connection stack supporting nesting

  tqueue.c — Parallel Worker Tuple Queue

  Tuple transfer channel based on shm_mq (used by Gather/GatherMerge).
  - CreateTupleQueueDestReceiver — write end (DestReceiver interface)
  - CreateTupleQueueReader / TupleQueueReaderNext — read end
  - Internally serializes MinimalTuple via shm_mq_send for transfer

  tstoreReceiver.c — Tuplestore DestReceiver

  Collects executor output to Tuplestorestate.
  - CreateTuplestoreDestReceiver — factory
  - Three receiveSlot callbacks:
    - _notoast — default
    - _detoast — WITH HOLD cursor expands out-of-line values
    - _tupmap — column type conversion
  - Used by cursors, SQL function results, triggers, etc.
  XI. Key Data Structure Quick Index

  ┌───────────────────────┬─────────────────┬─────────────────────────────────────────────────────────┐
  │    Data Structure      │ Definition Location │                          Purpose                      │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ EState                │ execnodes.h     │ Global state root for entire query (per-query memory      │
  │                       │                 │ context, range table, result relations, etc.)            │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ ExprContext           │ execnodes.h     │ Expression evaluation working memory (per-tuple context + │
  │                       │                 │ inner/outer/scan slot)                                   │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ PlanState             │ execnodes.h     │ Base class for all PlanState nodes                        │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ TupleTableSlot        │ tuptable.h      │ Unified carrier for tuple transfer (4 ops)               │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ ExprState             │ execnodes.h     │ Expression runtime state (steps[] + evalfunc + result storage) │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ ExprEvalStep          │ execExpr.h      │ Single expression instruction (cacheline friendly)        │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ QueryDesc             │ execdesc.h      │ Complete query description (plan + snapshot + dest)        │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ DestReceiver          │ dest.h          │ Tuple output receiver interface                           │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ ResultRelInfo        │ execnodes.h     │ Write target information (indexes, triggers, constraints) │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ JunkFilter            │ execnodes.h     │ Junk attribute filtering                                  │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ PartitionTupleRouting │ execPartition.h │ Partition tuple routing state                            │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ TupleHashTable        │ execnodes.h     │ Grouping hash table (simplehash template)                │
  ├───────────────────────┼─────────────────┼─────────────────────────────────────────────────────────┤
  │ TIDBitmap             │ tidbitmap.h     │ TID set for bitmap scans                                  │
  └───────────────────────┴─────────────────┴─────────────────────────────────────────────────────────┘
