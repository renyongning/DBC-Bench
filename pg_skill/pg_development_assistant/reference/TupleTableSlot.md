执行器使用TupleTableSlots组装成List在各个执行节点间传递元组数据。
目前内置四种不同的TupleTableSlots，类型按照分配的成员函数TupleTableSlotOps来区分。    
TTSOpsBufferHeapTuple：在buffer页面中的物理元组
TTSOpsHeapTuple：在palloc内存中构造的物理元组
TTSOpsMinimalTuple：在palloc内存中构造的“最小”物理元组（物理元组去掉事务信息）
TTSOpsVirtual：只有Values和NULL bitmap组成的虚拟元组（只有物理元组的后两部分）
四种类型的说明：    
第一、二种类似都是用于管理物理元组，区别是resource manager不同。
对于在buffer中拿的元组，需要一直拿着pin，直到tts对tuple的引用删除后，才可以放pin。
对于在内存中拿的元组，也是引用删除后才可以pfree。
第三种minimal永远不会保存到buffer中；没有系统列。
第四种virtual是一种优化，用于减少嵌套plan节点之间的物理复制；没有系统列。
TupleTableSlot 的 values/null bitmap 数组具有双重作用：    
对于virtual类型，这就是全部数据了。
对于其他类型，数组保存了从tuple解出来的数据。（注意，物理元组的values的里面有很多传引用的值，真正的值记录在物理元组中，这里只是记录了引用指针）。
所有的数据提取都是惰性的，避免从物理元组中重复提取数据。
TupleTableSlot 也可以是empty，由 tts_flags 中设置的标志 TTS_FLAG_EMPTY 表示不包含有效数据。 对于尚未分配元组描述符的新创建的slot，empty是唯一有效的状态。 在这种状态下，不应在 tts_flags 中设置 TTS_SHOULDFREE，tts_tuple 必须为 NULL 并且 tts_nvalid 为零。
tupleDescriptor 只是由 TupleTableSlot 代码引用，而不是复制。 ExecSetSlotDescriptor() 的调用者负责提供一个描述符，该描述符的生命周期必须与slot一样长。
TupleTableSlot基类型
typedef struct TupleTableSlot
{
	NodeTag		type;
	uint16		tts_flags;                      /* Boolean states */
	AttrNumber	tts_nvalid;                     /* # of valid values in tts_values */
	const TupleTableSlotOps *const tts_ops;     /* implementation of slot */
	TupleDesc	tts_tupleDescriptor;            /* slot's tuple descriptor */
	Datum	   *tts_values;                     /* current per-attribute values */
	bool	   *tts_isnull;                     /* current per-attribute isnull flags */
	MemoryContext tts_mcxt;                     /* slot itself is in this context */
	ItemPointerData tts_tid;                    /* stored tuple's tid */
	Oid			tts_tableOid;                   /* table oid of tuple */
} TupleTableSlot;
tts_values/tts_isnull 要么在创建槽时（提供描述符时）分配，要么在将描述符分配给槽时分配； 它们的长度等于描述符的 natts。
当在 tts_flags 中设置 TTS_SHOULDFREE 时，物理元组由插槽“拥有”，并且应该在插槽对元组的引用被删除时释放。
TTS_FLAG_SLOW 标志是 slot_deform_heap_tuple 的保存状态，不应被任何其他代码修改。