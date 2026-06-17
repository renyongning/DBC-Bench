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
We have taught seqscan and agg to get and process batch tuple. We want to optimise filter process in scan.

Add ExecQualBatch() and EEOPs for batched quals. Introduce ExecInitQualBatch()/ExecQualBatch() to evaluate scan quals over a TupleBatch. Add EEOP_QUAL_BATCH_INITMASK and EEOP_QUAL_BATCH_TERM, and wire them
after EEOP_SCAN_FETCHSOME_BATCH and EEOP_BUILD_SCAN_BATCH_VECTOR.

You need to give me the files you need to modify in this task.

Just list the files you need to modify and split them by ' ',don't add more infomation. For example:
"{Your text}/n src/backend/executor/file1.c src/bakend/executor/file2.c /n {Your text}"
</Task>