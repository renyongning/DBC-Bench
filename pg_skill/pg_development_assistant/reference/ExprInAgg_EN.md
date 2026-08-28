## The Path of AGG Operator Calling Expression Computation Module
- Expression computation during AGG is completed in ExecInitAgg via the function ExecBuildAggTrans
ExecInitAgg->
  ExecBuildAggTrans(src/backend/executor/execExpr.c)->
    ExecBuildAggTransCall(src/backend/executor/execExpr.c) adds the opcode for processing agg expressions into ExprEvalStep as appropriate

The opcodes used for processing agg expressions are
- EEOP_AGG_PLAIN_PERGROUP_NULLCHECK
- EEOP_AGG_PLAIN_TRANS_INIT_STRICT_BYVAL
- EEOP_AGG_PLAIN_TRANS_STRICT_BYVAL
- EEOP_AGG_PLAIN_TRANS_BYVAL
- EEOP_AGG_PLAIN_TRANS_INIT_STRICT_BYREF
- EEOP_AGG_PLAIN_TRANS_STRICT_BYREF
- EEOP_AGG_PLAIN_TRANS_BYREF
- EEOP_AGG_ORDERED_TRANS_DATUM
- EEOP_AGG_ORDERED_TRANS_TUPLE

These opcodes will direct the program to ExecAgg*Trans* functions, such as ExecAggPlainTransByRef, etc., for agg result computation when advance_aggregates calls evalfun.
