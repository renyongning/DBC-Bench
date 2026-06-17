---
name: pg_architecture_design
name_for_command: pg_architecture_design
description: 帮助理解postgresql内核执行层框架，设计特性解决方案时使用
---
# YashanDB

使用此技能对postgresql执行器内核特性进行架构设计

## 工作流
1. 明确用户提出的任务：包含：特性背景，开发任务描述，输出描述
2. 仅阅读下方各章节关联的参考文件。
3. 分析实现特性需要新增与修改的结构体和函数并按照任务描述中的格式返回给用户
## 执行器框架
1: ExecutorStart->
     ExecInitNode->
       ExecInit*(具体算子的init接口)
       ExecSetExecProcNode
2: ExecutorRun->
     ExecutePlan->
       ExecProcNode
3: ExccutorEnd->
     ExecEndPlan->
       ExecEnd*(具体算子的end接口)
## 执行器算子
### seqscan算子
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

