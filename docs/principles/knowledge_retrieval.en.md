# Knowledge File Retrieval

SAG2 builds a scoped local BM25 index and expands terms from selected evidence. zvec-grep uses a separate model-guided lexical flow.

The C and Python SAG2 rankers use the same index. Native failure falls back to Python. JEV, embedding and rerank are evidence selectors. References preserve original text and its authorized source. [SAG2 guide](../usage/sag_knowledge_qa.md)
