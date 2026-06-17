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
Add ExecQualBatch() and EEOPs for batched quals

- Introduce ExecInitQualBatch()/ExecQualBatch() to evaluate scan quals over a TupleBatch.

- The scan node later uses this mask to copy only passing rows into its output slots. If batching is not possible, fall back to the existing per-tuple engine.

- Add EEOP_QUAL_BATCH_INITMASK and EEOP_QUAL_BATCH_TERM, and wire them after EEOP_SCAN_FETCHSOME_BATCH and EEOP_BUILD_SCAN_BATCH_VECTOR.

- Batching is limited to quals that are a top-level AND of simple clauses: either NullTest(var) or strict binary OpExpr with var/const or var/var arguments. A walker(qual_batchable_walker) validates the tree, collects the referenced attnos, and builds a BatchVector; terms are compiled from the leaves and evaluated to update the mask.

- ExprState gains batch_private to hold BatchQualRuntime (mask, words) which are used by the parent node to populate output slots in TupleBatch.

All files you need to modify are as follows:
<Files_need_to_modify>
src/backend/executor/execExpr.c
src/backend/executor/execExprInterp.c
src/backend/executor/nodeSeqscan.c
src/backend/jit/llvm/llvmjit_expr.c
src/backend/jit/llvm/llvmjit_types.c
src/include/executor/execExpr.h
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