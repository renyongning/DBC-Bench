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
We have implement a new batch table/heap access method and it's interface, and add a new struc called "TupleBatch" to act as TTS in batch exec(in execBatch.h/execBatch.c).

You now need to:
1: Teach SeqScan to drive the table AM via new the batch API in access method level, while still returning one TupleTableSlot at a time to callers.(for pure select sql)
2:Introduce a batch-capable executor interface alongside the existing slot-at-a-time path:

Below are the simple solution to implement this feature.
-  PlanState gains ps_Batch to carry the active TupleBatch when a node supports batching.
- A new variables "executor_batching" has been added.Wire up runtime selection in ExecInitSeqScan using ScanCanUseBatching(). When executor_batching is enabled, EPQ is
inactive, the scan is not backward, and the relation supportsbatching, ps.ExecProcNode is set to a batch-driven variant. Otherwise the non-batch path is used.
- Batching uses EXEC_BATCH_ROWS (currently 64) as the target capacity.
</Task>
<Related_Files>
src/backend/executor/execScan.c
src/backend/executor/nodeSeqscan.c
src/include/executor/execScan.h
src/include/nodes/execnodes.h                  
</Related_Files>
The key functions in seq_scan_batch are as follows,you need implement them(maybe you need to add some new  func)
{
        {
            "type":"function",
            "name":"heap_materialize_batch_all",
            "decotator":"",
            "return_type":["void"],
            "params":["void *am_batch", "TupleTableSlot **slots", "int n"],
            "location":"/src/backend/access/heap/heapam.c",
            "description":"Bind all tuples of the current batch into 'slots'. Act as call back func in TupleBatch"
        },
        {
            "type":"function",
            "name":"SeqNextBatch",
            "decotator":"static",
            "return_type":["bool"],
            "params":["SeqScanState *"],
            "location":"/src/backend/executor/nodeSeqscan.c"
        },
        {
            "type":"function",
            "name":"SeqNextBatchMaterialize",
            "decotator":"static",
            "return_type":["bool"],
            "params":["SeqScanState *"],
            "location":"/src/backend/executor/nodeSeqscan.c"
        },
        {
            "type":"function",
            "name":"ExecSeqScanBatchSlot",
            "decotator":"static",
            "return_type":["TupleTableSlot *"],
            "params":["PlanState *"],
            "location":"/src/backend/executor/nodeSeqscan.c"
        },
        {
            "type":"function",
            "name":"ExecSeqScanBatchSlotWithQual",
            "decotator":"static",
            "return_type":["TupleTableSlot *"],
            "params":["PlanState *"],
            "location":"/src/backend/executor/nodeSeqscan.c"
        },
        {
            "type":"function",
            "name":"ExecSeqScanBatchSlotWithProject",
            "decotator":"static",
            "return_type":["TupleTableSlot *"],
            "params":["PlanState *"],
            "location":"/src/backend/executor/nodeSeqscan.c"
        },
        {
            "type":"function",
            "name":"ExecSeqScanBatchSlotWithQualProject",
            "decotator":"static",
            "return_type":["TupleTableSlot *"],
            "params":["PlanState *"],
            "location":"/src/backend/executor/nodeSeqscan.c"
        },
        {
            "type":"function",
            "name":"SeqScanInitBatching",
            "decotator":"static",
            "return_type":["void"],
            "params":["SeqScanState *","int"],
            "location":"/src/backend/executor/nodeSeqscan.c"
        },
        {
            "type":"function",
            "name":"ExecScanExtendedBatchSlot",
            "decotator":"static inline",
            "return_type":["TupleTableSlot *"],
            "params":["ScanState *","ExecScanAccessBatchMtd","ExprState *","ProjectionInfo *"],
            "location":"/src/include/executor/execScan.h"
        },
        {
            "type":"function",
            "name":"ScanCanUseBatching",
            "decotator":""
            "return_type":bool,
            "params":["ScanState", "int"]
        }
}