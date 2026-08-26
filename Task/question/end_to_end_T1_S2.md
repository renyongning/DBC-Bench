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
We first need a way for seqscan nodes to produce tuples in batches and an executor API that allows upper nodes  to consume them. You should:
1:Add batch table AM API and heapam implementation-
2:Teach SeqScan to drive the table AM via new the batch API added in
the previous commit, while still returning one TupleTableSlot at a
time to callers.
3:Add new glabal variables params to make scan node aware batch feature.
4:Introduce a batch-capable executor interface alongside the existing slot-at-a-time path, and integrate
 SeqScan with batch API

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