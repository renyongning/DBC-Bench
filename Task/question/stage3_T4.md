<Background>
You are a postgresql database developer. Now you want to implement a new feature. Below is the overall description of this feature.

The main motivation is to enable expression evaluation in batch form, which can
substantially reduce per-tuple overhead (mainly from function calls)
and open the door to further optimizations such as SIMD usage in
aggregate transition functions. We could even change algorithms of
some plan nodes to operate on batches when, for example, a child node
can return batches.
</Background>
<Task>
We have introduced batch exec in seq scan and agg, but agg also use old path to evaluate expression

Now, you need to introduce some batch EEOPs that run plain aggregate transitions by looping over rows of a TupleBatch
Below are the simple solution to implement this feature.
-  Introduce new EEOP cases to fetch attributes into TupleBatch
vectors:
EEOP_{INNER,OUTER,SCAN}_FETCHSOME_BATCH,
EEOP_BUILD_{INNER,OUTER,SCAN}_BATCH_VECTOR
- Add ExecBuild{Inner,Outer,Scan}BatchVector() helpers to populate column vectors (values, nulls, nrows ,hasnull) from a TupleBatch.Extend ExprContext with inner_batch, outer_batch, and scan_batch fields so expression programs can access active batches directly.
- Add slot_getsomeattrs_batch() to prefetch attributes across all slots in a TupleBatch, similar to slot_getsomeattrs() for one slot.
- define a new sapce struct in ExprEvalStep for batch process
- Introduce EEOP_AGG_PLAIN_TRANS_BATCH_ROWLOOP that runs plain aggregate transitions by
looping over rows of a TupleBatch. This keeps transition logic in
the interpreter while amortizing per-row costs.
- Gate with AggTransCanUseBatch(): plain, non-hashed, single-set
aggregates with no DISTINCT/ORDER/FILTER, and simple Var args.
- Extend ExecBuildAggTrans() to prepare batch fetch/build steps and
to return whether a batch path is used.
</Task>
<Related_files>
src/backend/executor/execExprInterp.c
src/backend/executor/execTuples.c
src/backend/jit/llvm/llvmjit_expr.c
src/backend/jit/llvm/llvmjit_types.c
src/include/executor/execExpr.h
src/include/executor/tuptable.h
src/include/nodes/execnodes.h
src/backend/executor/execExpr.c
src/backend/executor/nodeAgg.c
src/include/executor/execBatch.h
src/include/executor/executor.h
src/include/executor/nodeAgg.h
</Related_Files>
The key functions in this feature are as follows,you need implement them(maybe you need to add some new  func)
<key_func>
{                                           
    {
        "type":"function",                                                                                    
        "name":"ExecBuildInnerBatchVector",
        "location": "src/backend/executor/execExprInterp.c"
    },
    {
        "type": "function",
        "name": "ExecBuildOuterBatchVector",
        "location": "src/backend/executor/execExprInterp.c"
    },
    {
        "type": "function",
        "name": "ExecBuildScanBatchVector",
        "location": "src/backend/executor/execExprInterp.c"
    },
    {
        "type": "function",
        "name": "ExecInterpExpr",
        "location": "src/backend/executor/execExprInterp.c"
    },
    {
        "type":"function",
        "name":"slot_getsomeattrs_batch",
        "location":"src/backend/executor/execTuples.c"
    },
    {
        "type":"function",
        "name":"ExecBuildAggTransCall",
        "location":"src/backend/executor/execExpr.c"
    },
    {
        "type":"function",
        "name":"AggTransCanUseBatch",
        "location":"src/backend/executor/execExpr.c"
    },
    {
        "type":"function",
        "name":"ExecBuildAggTrans",
        "location":"src/backend/executor/execExpr.c"
    },
    {
        "type":"function",
        "name":"ExecAggPlainTransBatch",
        "location":"src/backend/executor/execExprInterp.c"
    },
    {
        "type":"function",
        "name":"advance_aggregates_batch",
        "location":"src/backend/executor/nodeAgg.c"
    }
}
</key_func>