---
name: pg_demand_understand
name_for_command: pg_demand_understand
description: 帮助理解postgresql内核执行层文件作用，分析执行层开发任务时使用
---
# postgresql

使用此技能对pg内核代码的执行器模块任务进行分析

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

参考文档
- [执行层元组](./reference/TupleTableSlot.md)

