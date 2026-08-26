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
We have teach Agg to consume child tuples(from batch seq scan) in batches,but it still use the same EEOPS as normal agg in expression evaluation stage. 

To further optimise the performance of batch agg, we need to introduce new EEOPS(ExprEvalOps and ExprEvalSteps) to populate column vectors from a TupleBatch in execexpr level.

1:EEOP_{INNER,OUTER,SCAN}_FETCHSOME_BATCH;EEOP_BUILD_{INNER,OUTER,SCAN}_BATCH_VECTOR
 Add helpers to create and populate column vectors from a TupleBatch.Add slot_getsomeattrs_batch() to prefetch attributes across all slots in a TupleBatch, similar to slot_getsomeattrs() for one slot.

2:EEOP_AGG_PLAIN_TRANS_BATCH_ROWLOOP
 Introduce a batch EEOP that runs plain aggregate transitions by looping over rows of a TupleBatch. This keeps transition logic in the interpreter while amortizing per-row costs.

3:EEOP_AGG_PLAIN_TRANS_BATCH_DIRECT
 The new EEOP runs a plain aggregate transition over a TupleBatch with a single fmgr call, avoiding per-row fmgr. A new get argument function(AggGetBulkArgs) is add for transfns to get batch, and Some integer transfns(int sum in 'int','int8','numeric' data type) are taught to read AggBulkArgs and calculate them in batch.
<Output>
You need to analysis the demand firstly, find the files you need to modify and give more design details

output format is a json:
{
    "file list":["file1","file2"...],
    "design detail":"detailed steps to implement the feature"
}
don't return more information except for this json
</Output>
