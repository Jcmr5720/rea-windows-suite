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

Use the existing MCP operation with `path: "@mu-season6-reference"`, `"@kantalibre"` or `"@brawllibre"`; append a relative directory/file for narrowing. `search` queries indexed lexical symbols, not arbitrary semantic meaning. Results contain SHA-256 identities so callers can cite/reuse unchanged evidence. `read` rejects binary assets. `write`/`patch` store an external draft after an expected-SHA check; they never alter the selected project working tree. Script `run` is unavailable. `git_commit` uses a temporary Git index and refuses a stale base or any extra changed path. BrawlLibre commit creation requires the current branch and head as preconditions plus an explicit target branch. `git_status` reports both authorized branch heads. BrawlLibre `git_sync` is incoming-only: it requires a clean worktree, the current authorized branch and its exact expected HEAD, fetches that branch, refuses divergence, and applies only `merge --ff-only`; it never pushes or forces.

Build/test accepts `web`, `ui`, `desktop`, or `bridge` for KantaLibre. BrawlLibre task allowlists are `upstream/brawl-draft/frontend` and `upstream/brawl-stars-explorer` for the pinned npm build, plus `scripts/local-ci` and `upstream/brawl-draft/backend` for the serial `scripts/local-ci/backend-tests.py` launcher. Each task verifies a bounded manifest hash and rejects symlink traversal; npm builds also verify the lockfile. Execution uses the existing persistent REA job manager with a bounded timeout and reports its real exit code. Dependency installation is limited to the pinned npm lockfile or the Python 3.13 local-CI launcher when its isolated environment is absent. Playwright is restricted to `--workers=1`. OpenCV and evidence analysis use REA's existing capabilities; registration adds no dependencies.

## Exclusions and limits

The walker excludes VCS metadata, IDE state, dependencies, vendor/package caches, build output, generated trees, logs, temporary data, dotfiles and secret-like paths/extensions. Source and resource size, total bytes hashed per call, file count, stored index size, result count and UTF-8 read size are bounded in code. Binary resources are tracked by digest only; use an existing format-specific inspector to examine them. Symbol matching is lexical and reports candidates, not compiler-resolved definitions.

The reference profile cannot write, create drafts, run scripts, build, test, or perform Git actions. KantaLibre writes are drafts outside the project and Git sync is limited to the pinned remote and `rea/development`. BrawlLibre changes are also drafts outside its checkout until an explicit one-file isolated commit is requested. Its Git operations are pinned to `main` and `integration/vercel`; sync is incoming-only, clean-tree and fast-forward-only. Diverged histories are refused without modifying either branch. Existing working files and branch histories are preserved.
