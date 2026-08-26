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

Here are the details of the task and the files you need to modify:
<files_and_details>
</Task>
<Output>
You need to design the architecture, give me the declaration of symbols you need to modify or add and a solution to implement the task.

output format is a json:
{
    "new_definition"://list of new definition
    [
        {
            "type":"function", //choose "function" or "struct"
            "name":"func1", //function or struct name
            "decotator":"static", //C Language decotator("ststic", "inline" or "")
            "return_type":"int", //return value
            "params":["HeapScanDesc","ScanDirection","int","ScanKey","HeapTupleData *","int"],//arguments
            "location":"/src/backend/access/files1" // location of the definition 
        },
        {
            "type":"struct",
            "name":"struct1",
            "decotator":"",
            "property":["int *","int","int"],
            "location":"/src/include/access/heapam.h"
        },
    ],
    "change_definition": //list of defition need to change
    [
        {
            "type":"function", //choose "function" or "struct"
            "name":"func2", //function or struct name
            "change":"change summary"//describe the change
        },
        {
            "type":"struct",
            "name":"struct2",
            "change":{"add":["property1"],"delete":["property2"]}//describe the property you need to add or delete.
        }
    ],
    "solution":"summary of the declarations and how to implement and use them"
}
don't return more information except for this json
</Output>