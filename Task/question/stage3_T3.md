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
We have introduced batch exec in seq scan.

Now, you need to teach Agg to consume child tuples in batches for AGG_PLAIN.
Below are the simple solution to implement this feature.
-  A new agg_retrieve_direct_batch() pulls TupleBatch from the child via ExecProcNodeBatch(), materializes as needed, and advances per-agg transition state over the batch. 

- Add AggCanUsePlainBatch() and select retrieve_plain at init: batch path when no grouping sets, strategy is AGG_PLAIN, and the child exposes ExecProcNodeBatch(); otherwise keep the row path.
</Task>
<Related_files>
src/backend/executor/nodeAgg.c
src/include/nodes/execnodes.h    
</Related_Files>
The key functions in this feature are as follows,you need implement them(maybe you need to add some new  func)
<key_func>
{                                           
    {
        "type":"function",                                                                                    
        "name":"advance_aggregates_batch",                                                                     
        "location": "/src/backend/executor/nodeAgg.c"
    },
    {
        "type": "function",
        "name": "agg_retrieve_direct_batch",
        "location": "/src/backend/executor/nodeAgg.c"
    },
    {
        "type": "function",
        "name": "AggCanUsePlainBatch",
        "location": "/src/backend/executor/nodeAgg.c"
    },
    {
        "type": "tunction",
        "name": "AggRetrievePlainFn",
        "location": "/src/include/nodes/execnodes.h"
    }
}
</key_func>