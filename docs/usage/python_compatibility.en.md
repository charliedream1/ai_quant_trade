# Python Compatibility and Reproducible Environments

The workspace supports standard 64-bit CPython 3.12 through 3.14. Use a current patch release in the selected minor series. The Python floor allows patched versions of Pillow, FileLock, and Soup Sieve.

## Interpreter matrix

The repository defines a CI matrix for Windows and Linux on Python 3.12, 3.13, and 3.14. The checks cover package consistency, platform behavior, CPU models, strategy accounting, and the Langfuse SDK. Local test results are recorded in the weekly changelog.

## Dependency profiles

Web, CPU models, language models, and observability use the project lock. Qlib and image verification use separate hash-locked profiles. Install the role's required dependencies in its dedicated environment. The Web can call a separately installed worker in the same supported Python range.

## Store installations and temporary files on a separate drive

Environment paths can be configured explicitly while retaining strict package/version checks. The defaults remain the project environments; environment-location variables identify the expected installation for preflight. Worker launchers retain their own configured containment and interpreter rules. For a complete E-drive setup, run from an E-drive checkout/worktree so project-contained worker environments and temporary data also remain on E.

| Setting | Effect |
| --- | --- |
| `ALL_IN_ONE_WEB_ENVIRONMENT` | Expected isolated Web/model environment location |
| `ALL_IN_ONE_QLIB_ENVIRONMENT` | Expected isolated Qlib environment location |
| `ALL_IN_ONE_IMAGE_ENVIRONMENT` | Expected isolated image-worker environment location |
| `UV_CACHE_DIR` | Dependency cache directory |
| `UV_PYTHON_INSTALL_DIR` | Managed interpreter installation directory |
| `UV_PYTHON_BIN_DIR` | Interpreter entry directory; set explicitly to prevent unrelated user-bin entries |
| `TEMP`, `TMP` on Windows; `TMPDIR` on Linux | Build/download/test temporary directory |
| `PYTHONPYCACHEPREFIX` | Compiled Python cache directory |

For E-drive validation, the acceptance uses a temporary Git worktree on E with dependencies and caches inside it. This preserves source/data containment checks. Formal source edits remain in the primary workspace. Existing environments and earlier temporary artifacts are preserved; no cleanup is implied by moving later work to the selected drive.

Use the committed universal hash locks for installation. If a download mirror is needed, verify every wheel against the original registry and committed lock hashes before installation. A filename/version match is insufficient. The local matrix scripts retain failed attempts and never install a wheel whose hash is absent from the lock.

The startup preflight checks interpreter version, configured role path, package isolation, declared dependency versions and package origins. A diagnostic warning mode is not a successful compatibility result. Installed package consistency is also checked independently.

## Monitoring and testing

See [Langfuse monitoring](langfuse_monitoring.md) for optional configuration and the difference between SDK export verification and a live dashboard check. First-time SDK import and environment initialization are distinguished from steady-state generation latency. Existing total model deadlines remain enforced; monitoring does not extend them.

Temporary services are stopped after tests. Credentials, environment directories, raw exports, private reports and caches stay out of Git and both documentation publications. The public README badge follows the final accepted range.

SQLite quota storage contention is retried within the original deadline even when quota waiting is disabled. A busy database is not evidence that the RPM allowance is exhausted. Quota exhaustion and concurrency caps retain their previous behavior.
