# REA V4 persistent source catalog

This adapter is used by the existing `rea_workspace` operation and preserves its MCP schema, tunnel, OAuth, and registered projects. It adds no MCP server or tool.

## Local setup

Create `%LOCALAPPDATA%\REA-Windows-Tunnel\source-catalog.json` from [`config/source-catalog.example.json`](../config/source-catalog.example.json), replacing the sample roots with the authorized local directories. Keep this file private and outside Git. The adapter rejects missing roots, symlink roots, and a KantaLibre checkout whose push remote is not `https://github.com/Jcmr5720/kantalibre.git` (with or without `.git`). It does not edit project registration in REA.

The persistent index is `%LOCALAPPDATA%\REA-Windows-Tunnel\source-catalog\<project-id>.index.json`; KantaLibre drafts are in the sibling `drafts` directory. Index files hold relative paths, metadata, hashes and lexical symbol names/lines, never source bytes. File identity is rechecked on incremental scans and full content hashing recurs at least hourly. If a scan is incomplete, prior entries are retained instead of recording false deletions.

## Profiles and MCP requests

| Project ID | Access | Operations |
|---|---|---|
| `mu-season6-reference` | Read-only | List, symbol search, bounded UTF-8 text reads; binary resources are hash-indexed only |
| `kantalibre` | Controlled | Research, external text drafts, allowlisted package build/test, isolated `rea/development` commit and non-force sync |

Use the existing MCP operation with `path: "@mu-season6-reference"` or `path: "@kantalibre"`; append a relative directory/file for narrowing. `search` queries indexed lexical symbols, not arbitrary semantic meaning. Results contain SHA-256 identities so callers can cite/reuse unchanged evidence. `read` rejects binary assets. `write`/`patch` store an external draft after an expected-SHA check; they never alter the KantaLibre working tree. Script `run` is unavailable for these sources. `git_commit` uses a temporary Git index and refuses a stale base or any extra changed path. `git_sync` verifies the exact head and pushes without force.

Build/test accepts only `web`, `ui`, `desktop`, or `bridge` and the task names declared in `scripts/source_catalog.cjs`. It verifies the selected `package.json` SHA-256 and rejects symlink traversal. Execution is dispatched to the existing persistent REA job manager with a bounded timeout; it does not install packages. A Playwright task must declare `--workers=1`.

## Exclusions and limits

The walker excludes VCS metadata, IDE state, dependencies, vendor/package caches, build output, generated trees, logs, temporary data, dotfiles and secret-like paths/extensions. Source and resource size, total bytes hashed per call, file count, stored index size, result count and UTF-8 read size are bounded in code. Binary Season 6 formats (including BMD/ATT and images/audio) are tracked by digest only; use a separately authorized format-specific inspector to examine them. Symbol matching is intentionally lexical and reports candidates, not compiler-resolved definitions.

The reference profile cannot write, create drafts, run scripts, build, test, or perform Git actions. KantaLibre writes are drafts outside the project and Git sync is limited to the pinned remote and `rea/development`; existing main checkout and untracked files are preserved.
