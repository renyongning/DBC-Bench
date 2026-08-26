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

 Here are the files you need to modify, key declarations you need to implement and solutions of the task.
 <solution>
<Requirement>
You need to generate the code according the repository and task information
</Requirement>