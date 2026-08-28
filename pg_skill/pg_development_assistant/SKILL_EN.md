---
name: pg_development_assistant
name_for_command: pg_development_assistant
description: help to understand the architecture and details of PG executor level
---
# postgresql

Use this skill to develop tasks related to the executor module of the PostgreSQL core code.

## Workflow
1. Clarify the feature requirements proposed by the user: including feature background, development task description, and output description.
2. Read the sections below and related reference files as needed.
3. Complete the task.
## Executor Framework
PostgreSQL executor adopts the Volcano iterator model: each node implements four standard interfaces — Init/Exec/End/ReScan — and "pulls" tuples top-down via ExecProcNode. Each node requests tuples from lower-level nodes and returns processing results upward. Tuples are uniformly passed using TupleTableSlot as the carrier.

Core control flow of the executor:

  CreateQueryDesc
    └── ExecutorStart     →  CreateExecutorState (per-query memory context)
                             └── ExecInitNode      (recursively build PlanState tree)
                                  └── ExecInitExpr (compile ExprState)
    └── ExecutorRun       →  ExecProcNode          (iteratively pull tuples)
                             └── ExecEvalExpr       (per-tuple context)
    └── ExecutorFinish    →  handle ModifyTable triggers / wrap-up
    └── ExecutorEnd       →  ExecEndNode + FreeExecutorState

- The plan tree (Plan) is read-only; a mirrored state tree (PlanState) is stored in the per-query memory context.
- Expressions are not mirrored/compiled; instead, a flat ExprEvalStep[] array (cacheline-friendly) is used, supporting both interpreted execution and JIT paths.
- The per-tuple memory context is reset for every row to avoid memory leaks.
## Executor File Overview
  File categories:

  ┌────────────────────────┬────────┬──────────────────────────────┐
  │       Category         │ #Files │         Description          │
  ├────────────────────────┼────────┼──────────────────────────────┤
  │ Core framework (exec*.c/h) │ 23 │ Top-level API, node dispatch, base functions │
  ├────────────────────────┼────────┼──────────────────────────────┤
  │ Expression evaluation     │ 2    │ ExprState compilation and interpreted execution │
  ├────────────────────────┼────────┼──────────────────────────────┤
  │ Scan nodes (node*scan.c)  │ 17   │ Various data source access │
  ├────────────────────────┼────────┼──────────────────────────────┤
  │ Join/Aggregate/Sort       │ 9    │ Relational operation core │
  ├────────────────────────┼────────┼──────────────────────────────┤
  │ Other operator nodes      │ 18   │ Table writes, row locks, parallel gather, etc. │
  ├────────────────────────┼────────┼──────────────────────────────┤
  │ Auxiliary modules         │ 5    │ SQL functions, SPI, statistics, etc. │
  └────────────────────────┴────────┴──────────────────────────────┘
I. Core framework files:
execMain.c — Top-level executor API

  The only interaction interface between the executor and the outside (tcop/Portal).
  - ExecutorStart/Run/Finish/End/Rewind — four main entry points + rewind, all support hooks
  - InitPlan — core of plan initialization (open range table, set snapshot)
  - ExecutePlan — drive the planstate tree to fetch tuples and send them to DestReceiver
  - InitResultRelInfo / CheckValidResultRel — result relation (write target) initialization
  - ExecCheckPermissions — range table permission check

  execProcnode.c — Node dispatch layer

  "Virtual function table" implementation, dispatching Init/Proc/End/ReScan to specific nodes by NodeTag.
  - ExecInitNode — recursively initialize the PlanState tree by tag
  - ExecProcNodeFirst / ExecProcNodeInstr — first-call wrapper + Instrument timing wrapper
  - ExecProcNodeBatch — batch tuple fetching interface (improves throughput)
  - ExecEndNode — recursive cleanup
  - ExecShutdownNode — close worker communication in parallel scenarios
  - ExecSetTupleBound — pass down a hint of "at most N tuples needed" (LIMIT pushdown)

  execUtils.c — Executor infrastructure

  Utility functions shared by all nodes.
  - CreateExecutorState / FreeExecutorState — EState lifecycle
  - CreateExprContext / ReScanExprContext — ExprContext (per-tuple working memory)
  - ExecAssignExprContext / ExecAssignProjectionInfo — node configuration
  - ExecOpenScanRelation / ExecGetRangeTableRelation — open table + lock
  - ExecInitRangeTable — initialize range table
  - RegisterExprContextCallback — register cleanup callbacks
  - GetAttributeByName — runtime column access for C functions

  execTuples.c — TupleTableSlot management

  Core abstraction for tuple transport, supporting 4 kinds of slot operation sets.
  - TTSOpsVirtual / HeapTuple / MinimalTuple / BufferHeapTuple — four ops
  - MakeTupleTableSlot / MakeSingleTupleTableSlot — create slot
  - ExecStoreHeapTuple / ExecStoreBufferHeapTuple / ExecStoreMinimalTuple — store tuples
  - ExecInitResultTypeTL / ExecInitScanTupleSlot — node result/scan type setup
  - ExecTypeFromTL / ExecCleanTypeFromTL — construct TupleDesc from targetlist

  execScan.c — Generic scan framework

  Template method pattern, shared by all scan nodes.
  - ExecScan(node, accessMtd, recheckMtd) — standard loop of fetch tuple → qual filter → projection
  - ExecAssignScanProjectionInfo — projection optimization (skip projection when tlist matches)
  - ExecScanReScan — generic ReScan

  execIndexing.c — Index maintenance and constraint enforcement
  execGrouping.c — Grouping hash basics
  Hash utilities shared by Agg/Group/SetOp/HashJoin.
  execJunk.c — Junk attribute filtering
  execCurrent.c — WHERE CURRENT OF
  execAsync.c — Async execution dispatch
  execParallel.c — Parallel query infrastructure
  execPartition.c — Partitioned table execution support

  execReplication.c — Logical replication apply helpers

  execSRF.c — Set-returning function support
II. Core modules
- executor.h: header file holding top-level executor interfaces and helper functions
1: Various non-static functions defined in src/backend/executor/exec*.c must be declared in executor.h via extern statements; otherwise some functions may be undefined during compilation.
2: Definition locations of the top-level executor interfaces: ExecProcNode, ExecEvalExpr
- tuptable.h: executor-layer tuple definitions
Declares and defines the executor-layer tuple (TupleTableSlot) and the functions needed to operate on tuples. They convert heaptuples obtained from the heap access method into a wider variety of more flexible TupleTableSlots for executor-layer use. Refer to this file to extend executor-layer tuples.
- access method</br>
src/backend/access/heap/heapam.c; src/backend/access/heap/heapam_handler.c; src/backend/access/table/tableam.c; src/include/access/heapam.h; src/include/access/tableam.h
 heapam.c and heapam.h define PostgreSQL's default physical tuple fetch functions, registered in heapam_methods in heap_handler.c.
 tableam.c, tableam.h, and tableam_handler.c are used to register interface functions; these interfaces are called by upper-layer executor nodes and implemented by functions in heapam.c.
- Executor operator files</br>
 src/backend/executor/node*.c and src/include/executor/node*.h. These files implement specific operators (seqscan, join, agg) and provide operator interface functions (ExecInit*, ExecEnd*, Exec*) as well as helper functions for implementing operators. Since there are many kinds of scan operators, their interface functions are placed separately in src/backend/executor/execScan.c.
- src/include/nodes/execnodes.h</br>
This file defines executor state nodes and ExecProcNodeMtd. Executor state nodes describe operator state and record execution results. ExecProcNodeMtd is an attribute in PlanState, called by ExecProcNode and returning the next tuple from the executing operator; it connects the executor operator interface with the executor interface.
- src/backend/executor/execProcnode.c
Executor interface definitions: ExecInitNode(), ExecProcNode*(), ExecEndNode()
Note: the ExecProcNode() function is located in src/include/executor/executor.h

## Executor Operators
### seqscan operator
All scan nodes are uniformly driven through the ExecScan() framework, registering only Next and Recheck callbacks. The state base class is ScanState.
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
### agg operator
- AGG_PLAIN — no GROUP BY
- AGG_SORTED — input is sorted, processed group by group
- AGG_HASHED — hash table grouping
- AGG_MIXED — mix of sorted + hash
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
### Expression execution
The following describes the expression execution framework without considering JIT features.
The core of PG expression operators is the ExprEvalStep * (array) stored in the global structure ExprState. The ExprEvalStep structure defines an opcode (used to determine which code segment to execute) and a chunk of struct space determined by the node type (used to store data related to expression computation). A combination of multiple ExprEvalSteps can complete the computation of an expression.
1: ExecInitExpr(src/backend/executor/execExpr.c)->
     ExecCreateExprSetupSteps(src/backend/executor/execExpr.c)->inserts tuple-handling ops (EEOP_*_FETCHSOME) into the ExprEvalStep array
        expr_setup_walker(src/backend/executor/execExpr.c) determines which op to insert
        ExecPushExprSetupSteps(src/backend/executor/execExpr.c) inserts the op
     ExecInitExprRec(src/backend/executor/execExpr.c)->fills the ExprEvalStep array according to the expression and initializes the interpreter
        ExecInit{Exprname} fills the ExprEvalStep array
        ExecReadyExpr->
          ExecReadyInterpretedExpr(src/backend/executor/execExprInterp.c) initializes the interpreter and sets evalfunc in ExprState
2: ExecEvalExpr(src/include/executor/executor.h)->
     ExprState.evalfunc->
       ExecInterpExpr(src/backend/executor/execExprInterp.c) calls functions via the opcode in ExprEvalStep and iterates over the ExprEvalStep array
Note: The execution path of expressions invoked within the agg operator differs from that of regular expressions. Please refer to the reference document [Expression operator execution in agg] for details.
Reference documents
- [Expression operator execution in agg](./reference/ExprInAgg_EN.md)
## PostgreSQL core symbol naming conventions
- snake case convention</br>
Generally used for helper functions, e.g. "static inline void
slot_getsomeattrs(TupleTableSlot *slot, int attnum)"
- Camel Case
Generally used for interface functions or struct definitions
- Follow the naming style of similar functions in this file or module
Different modules in PostgreSQL have different symbol naming conventions; newly added functions in a module should be consistent with other functions in that module.

Reference documents
- [Executor-layer tuples](./reference/TupleTableSlot_EN.md)

