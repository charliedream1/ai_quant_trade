# Build and Publish the Documentation

The public MkDocs site and the in-application help site share the same Chinese and English source pairs. Use `name.md` for Chinese and `name.en.md` for English. Maintain both editions when behavior changes, and use matching explicit anchors for links shared across editions.

| Output | Configuration | Default directory |
| --- | --- | --- |
| Public Material site | `mkdocs.yml` | `site/` |
| Lightweight application help | `mkdocs.platform.yml` | `data/help_site/` |

Install `requirements-docs.txt` in a dedicated documentation environment for the public build. The app runtime provides the lightweight help dependencies. From the repository root, verify the publication scope and both locale builds.

```console
python scripts/docs/check_docs_publish_scope.py
python scripts/docs/check_docs_build.py
python -m mkdocs build --strict -f mkdocs.yml
python -m mkdocs build --strict -f mkdocs.platform.yml
```

Test each language on a deep page and keep links relative to the source document. Both sites exclude local agent memory, credentials, audit evidence and private runtime data. Use [the repository layout](../platform/migration.md) to locate maintained sources.
