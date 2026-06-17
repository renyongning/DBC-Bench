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
add batch-driven variants returning slots
- Add Batch Support in nodeSeqscan.c. Teach SeqScan to drive the table AM via new the batch API added in
the previous commit.

- TupleBatch and supporting code have been added in execBatch.c/h to hold executor
side batching state. Add TupleBatch related callbacks(heap_materialize_batch_all) for heap AM, and add the callbacks interface in tableam.h/tableam.c

- Wire up runtime selection in ExecInitSeqScan using
ScanCanUseBatching(). When executor_batching is enabled, EPQ is
inactive, the scan is not backward, and the relation supports
batching, ps.ExecProcNode is set to a batch-driven variant. Otherwise
the non-batch path is used.

Notes / current limits:

- Batching uses EXEC_BATCH_ROWS (currently 64) as the target capacity.
- With the current heapam, batches are composed from a single page, so
  the batch may not always be full. Future work may let SeqScan and/or
  AMs top up batches across pages when safe to do so.

All files you need to modify are as follows:
<Files_need_to_modify>
src/backend/access/heap/heapam.c
src/backend/access/heap/heapam_handler.c
src/backend/access/table/tableam.c
src/backend/executor/Makefile
src/backend/executor/execBatch.c
src/backend/executor/execScan.c
src/backend/executor/meson.build
src/backend/executor/nodeSeqscan.c
src/backend/utils/init/globals.c
src/backend/utils/misc/guc_parameters.dat
src/include/access/heapam.h
src/include/access/tableam.h
src/include/executor/execBatch.h
src/include/executor/execScan.h
src/include/executor/executor.h
src/include/miscadmin.h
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