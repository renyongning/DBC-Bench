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

You need to give me the files you need to modify in this task.

Just list the files you need to modify and split them by ' ',don't add more infomation. For example:
"{Your text}/n src/backend/executor/file1.c src/bakend/executor/file2.c /n {Your text}"
</Task>