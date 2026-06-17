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
We have implemented batch_exec feature on scan node, you need to start experimenting with making expression evaluation batch-aware, first in the aggregate node. You need  to teach Agg to consume child tuples in batches for AGG_PLAIN(can also use the same EEOPS as normal agg).

You need to give me the files you need to modify in this task.

Just list the files you need to modify and split them by ' ',don't add more infomation. For example:
"{Your text}/n src/backend/executor/file1.c src/bakend/executor/file2.c /n {Your text}"
</Task>