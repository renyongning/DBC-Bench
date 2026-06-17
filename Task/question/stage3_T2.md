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
We have implemented seq_scan_batch feature and introduced EEOP_SCAN_FETCHSOME_BATCH and EEOP_BUILD_SCAN_BATCH_VECTOR in expression evaluation for batch feature.

Now,  you need to Add ExecQualBatch() and EEOPs for batched quals.
Below are the simple solution to implement this feature.
- ExprState gains batch_private to hold BatchQualRuntime (mask, words),which are used by the parent node to
populate output slots in TupleBatch.
-Add EEOP_QUAL_BATCH_INITMASK and EEOP_QUAL_BATCH_TERM, and wire them after EEOP_SCAN_FETCHSOME_BATCH and EEOP_BUILD_SCAN_BATCH_VECTOR.
- Introduce ExecInitQualBatch()/ExecQualBatch() to evaluate scan quals over a TupleBatch. The batched qual
interpreter produces a boolean mask aligned with the batch, marking which rows satisfy the qual.The scan node later uses this mask to copy only passing rows into its output slots. If batching is not possible, fall back to the existing per-tuple engine.
</Task>
<Ralated_Files>
src/backend/executor/execExpr.c
src/backend/executor/execExprInterp.c
src/backend/executor/nodeSeqscan.c
src/backend/jit/llvm/llvmjit_expr.c
src/backend/jit/llvm/llvmjit_types.c
src/include/executor/execExpr.h
src/include/executor/execScan.h
src/include/executor/executor.h
src/include/nodes/execnodes.h  
</Related_Files>
The key functions in this feature are as follows,you need implement them(maybe you need to add some new  func)
<key_func>
{
    {
        "type":"function",
        "name":"ExecGetBatchQualRuntime",
        "location":"src/include/executor/execExpr.h"
    },
    {
        "type":"function"
        "name"ExecQualBatch",
        "location":"src/backend/executor/execExprInterp.c"
    }
    {
        "type":"function",
        "name":"ExecQualBatchTerm",
        "location":"src/backend/executor/execExprInterp.c"
    },
    {
        "type":"function",
        "name":"ExecQualBatchInitMask",
        "location":"src/backend/executor/execExprInterp.c"
    },
    {
        "type":"function",
        "name":"ExecInitQualBatch",
        "location":"src/backend/executor/execExpr.c"
    }
}
