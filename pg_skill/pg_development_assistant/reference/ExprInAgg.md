## AGG算子调用表达式计算模块的路径
- AGG过程中进行的表达式计算在ExecInitAgg中通过函数ExecBuildAggTrans完成
ExecInitAgg->
  ExecBuildAggTrans(src/backend/executor/execExpr.c)->
    ExecBuildAggTransCall(src/backend/executor/execExpr.c)根据情况在ExprEvalStep中加入用于处理agg表达式的opcode

用于处理agg表达式的opcode为
- EEOP_AGG_PLAIN_PERGROUP_NULLCHECK
- EEOP_AGG_PLAIN_TRANS_INIT_STRICT_BYVAL
- EEOP_AGG_PLAIN_TRANS_STRICT_BYVAL
- EEOP_AGG_PLAIN_TRANS_BYVAL
- EEOP_AGG_PLAIN_TRANS_INIT_STRICT_BYREF
- EEOP_AGG_PLAIN_TRANS_STRICT_BYREF
- EEOP_AGG_PLAIN_TRANS_BYREF
- EEOP_AGG_ORDERED_TRANS_DATUM
- EEOP_AGG_ORDERED_TRANS_TUPLE

这些opcode将在advance_aggregates调用evalfun时将程序指向 ExecAgg*Trans*函数，如 ExecAggPlainTransByRef等进行agg结果的计算。
