# REA V4 persistent source catalog

This adapter is used by the existing `rea_workspace` operation and preserves its MCP schema, tunnel, OAuth, and registered projects. It adds no MCP server or tool. BrawlLibre is registered as `brawllibre`; its local root stays in private configuration.

## Local setup

Create `%LOCALAPPDATA%\REA-Windows-Tunnel\source-catalog.json` from [`config/source-catalog.example.json`](../config/source-catalog.example.json), replacing sample roots with authorized local directories. Keep this file private and outside Git. The adapter rejects missing roots, symlink roots, and source checkouts whose push remotes differ from their pinned identities. BrawlLibre is pinned to `https://github.com/Jcmr5720/brawl-libre.git` (with or without `.git`). Project registration in REA remains independent.

The persistent index is `%LOCALAPPDATA%\REA-Windows-Tunnel\source-catalog\<project-id>.index.json`; drafts are in the sibling `drafts` directory. Index files hold relative paths, metadata, hashes and lexical symbol names/lines, never source bytes. File identity is rechecked on incremental scans and full content hashing recurs at least hourly. If a scan is incomplete, prior entries are retained instead of recording false deletions.

## Profiles and MCP requests

| Project ID | Access | Operations |
|---|---|---|
| `mu-season6-reference` | Read-only | List, symbol search, bounded UTF-8 text reads; binary resources are hash-indexed only |
| `kantalibre` | Controlled | Research, external text drafts, allowlisted package build/test, isolated `rea/development` commit and non-force sync |
| `brawllibre` | Controlled | Research, external text drafts, code analysis, local Git operations on `main` and `integration/vercel`; build/test need explicit task allowlists |

Use the existing MCP operation with `path: "@mu-season6-reference"`, `"@kantalibre"` or `"@brawllibre"`; append a relative directory/file for narrowing. `search` queries indexed lexical symbols, not arbitrary semantic meaning. Results contain SHA-256 identities so callers can cite/reuse unchanged evidence. `read` rejects binary assets. `write`/`patch` store an external draft after an expected-SHA check; they never alter the selected project working tree. Script `run` is unavailable. `git_commit` uses a temporary Git index and refuses a stale base or any extra changed path. BrawlLibre commit creation requires the current branch and head as preconditions plus an explicit target branch. `git_status` reports both authorized branch heads. `git_sync` selects the current checkout branch, verifies its exact head and matching remote base, and pushes without force.

Build/test currently accepts only `web`, `ui`, `desktop`, or `bridge` for KantaLibre. It verifies the selected `package.json` SHA-256 and rejects symlink traversal. Execution is dispatched to the existing persistent REA job manager with a bounded timeout; it does not install packages. A Playwright task must declare `--workers=1`. BrawlLibre currently has no package manifests or allowlisted test/build tasks, so those operations fail closed. OpenCV and evidence analysis use REA's existing capabilities; registration adds no dependencies and does not claim an artifact analysis that could not be run.

## Exclusions and limits

The walker excludes VCS metadata, IDE state, dependencies, vendor/package caches, build output, generated trees, logs, temporary data, dotfiles and secret-like paths/extensions. Source and resource size, total bytes hashed per call, file count, stored index size, result count and UTF-8 read size are bounded in code. Binary resources are tracked by digest only; use an existing format-specific inspector to examine them. Symbol matching is lexical and reports candidates, not compiler-resolved definitions.

The reference profile cannot write, create drafts, run scripts, build, test, or perform Git actions. KantaLibre writes are drafts outside the project and Git sync is limited to the pinned remote and `rea/development`. BrawlLibre changes are also drafts outside its checkout until an explicit one-file isolated commit is requested. Its Git operations are pinned to `main` and `integration/vercel`; sync is non-force and compares against that branch's fetched remote base. Existing working files and branch histories are preserved.
