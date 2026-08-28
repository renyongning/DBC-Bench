The executor uses TupleTableSlots assembled into Lists to pass tuple data between execution nodes.
There are currently four built-in types of TupleTableSlots, distinguished by their assigned member function TupleTableSlotOps.
TTSOpsBufferHeapTuple: physical tuples in buffer pages
TTSOpsHeapTuple: physical tuples constructed in palloc memory
TTSOpsMinimalTuple: "minimal" physical tuples constructed in palloc memory (physical tuples with transaction info removed)
TTSOpsVirtual: virtual tuples composed only of Values and NULL bitmap (only the latter two parts of a physical tuple)
Description of the four types:
The first and second are similar, both used for managing physical tuples; the difference is the resource manager.
For tuples fetched from the buffer, a pin must be held until the slot's reference to the tuple is removed before the pin can be released.
For tuples fetched from memory, they can only be pfree'd after the reference is removed.
The third type, minimal, is never stored in the buffer; it has no system columns.
The fourth type, virtual, is an optimization to reduce physical copying between nested plan nodes; it has no system columns.
The values/null bitmap arrays of TupleTableSlot serve a dual purpose:
For the virtual type, this is all the data.
For other types, the arrays store the data extracted from the tuple. (Note that among the values of a physical tuple, many are pass-by-reference values; the actual values are recorded in the physical tuple, and only the reference pointers are recorded here.)
All data extraction is lazy, avoiding repeated extraction from the physical tuple.
A TupleTableSlot can also be empty, indicated by the TTS_FLAG_EMPTY flag set in tts_flags, meaning it contains no valid data. For a newly created slot that has not yet been assigned a tuple descriptor, empty is the only valid state. In this state, TTS_SHOULDFREE should not be set in tts_flags, tts_tuple must be NULL, and tts_nvalid must be zero.
The tupleDescriptor is only referenced by the TupleTableSlot code, not copied. The caller of ExecSetSlotDescriptor() is responsible for providing a descriptor whose lifetime must be as long as the slot's.
TupleTableSlot base type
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
tts_values/tts_isnull are either allocated when the slot is created (when a descriptor is provided) or when a descriptor is assigned to the slot; their length equals the descriptor's natts.
When TTS_SHOULDFREE is set in tts_flags, the physical tuple is "owned" by the slot and should be released when the slot's reference to the tuple is removed.
The TTS_FLAG_SLOW flag is the saved state of slot_deform_heap_tuple and should not be modified by any other code.
