# SAG2 source attribution

The C ranker and its SQLite headers are copied from Zleap Team's MIT-licensed
SAG-Benchmark at revision `bb7f82751ba1576219f9d9ebd021128603d130c3`.
The SQLite BM25 code and headers contain their original public domain notices.
[Upstream native source](https://github.com/Zleap-AI/SAG-Benchmark/tree/bb7f82751ba1576219f9d9ebd021128603d130c3/sag2/scripts/native)

The Python lexical module extracts term quoting and adapts the reference
retrieval SQL and multi-term interleaving to the application's scoped passage
index, existing column weights and evidence selectors. The local builder
adapts the reference extension loader to the application's runtime tools
directory, adds a build probe, and exposes Python fallback reasons.
[Upstream retrieval source](https://github.com/Zleap-AI/SAG-Benchmark/blob/bb7f82751ba1576219f9d9ebd021128603d130c3/sag2/scripts/sag2.py) ·
[Upstream builder](https://github.com/Zleap-AI/SAG-Benchmark/blob/bb7f82751ba1576219f9d9ebd021128603d130c3/sag2/scripts/sag2_rank.py)
