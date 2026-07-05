---
name: pg_development_assistant
name_for_command: pg_development_assistant
description: help to understand the architecture and details of PG executor level
---
# postgresql

使用此技能对pg内核代码的执行器模块任务进行开发

## 工作流
1. 明确用户提出的特性需求：包含：特性背景，开发任务描述，输出描述
2. 仅阅读下方各章节关联的参考文件。
3. 找到开发特性涉及的文件并按照描述返回给用户
## 执行器文件介绍
下面的内容将分层次介绍执行器涉及的各类文件的作用</br>
- /home/user/postgres/src/include/executor/executor.h</br>
用于保存执行器顶层接口以及辅助函数的头文件
1:在src/backend/executor/exec*.c中定义的各中非静态函数需要通过extern语句在executor.h中声明，否则可能导致编译过程中某些函数未定义
2:执行器的顶层接口:ExecProcNode,ExecEvalExpr的定义位置
- 执行层元组定义</br>
src/include/executor/tuptable.h和src/backend/executor/execTuples.c声明并定义了执行层的元组(TupleTableSlot)以及操作元组所需的函数。它们将heap access method中获取的heaptuple转化为种类更加多且更加灵活的TupleTableSlot提供给执行层使用，参考此文件可以对执行层元组做出扩展。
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

参考文档
- [执行层元组](./reference/TupleTableSlot.md)

