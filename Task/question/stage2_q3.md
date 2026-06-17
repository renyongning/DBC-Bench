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
add ExecProcNodeBatch() and integrate SeqScan with batch API
Introduce a batch-capable executor interface alongside the existing
slot-at-a-time path:

 * ExecProcNodeBatch() is added to return a TupleBatch instead of a
   TupleTableSlot. PlanState gains ExecProcNodeBatch as a function
   pointer.

Integrate SeqScan with this interface:

 * Add ExecSeqScanBatch* routines that drive heap via the batch table
   AM API and return a TupleBatch.
 * At init, set ps.ExecProcNodeBatch to these routines when
   ScanCanUseBatching() allows.
 * Retain ExecSeqScanBatchSlot* variants for slot-at-a-time consumers.

This builds on 0002, which introduced TupleBatch and made SeqScan
consume the AM’s batch API internally but still surface slots. With this
patch, SeqScan can surface batches directly to batch-aware upper nodes.

All files you need to modify are as follows:
<Files_need_to_modify>
src/backend/executor/execProcnode.c
src/backend/executor/nodeSeqscan.c
src/include/executor/execScan.h
src/include/executor/executor.h
src/include/nodes/execnodes.h
</Files_need_to_modify>

Please design the functions and structs you need to add or change,and summary them in json format as shown in <output>(just for reference).
</Task>
<output>
<json>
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
    ]
}
</json>
</output>