# Changelog

## 0.3.1 — Long-running analysis diagnostics

- Show asynchronous progress sequence, elapsed time and separate operation and worker heartbeats.
- Distinguish requested timeouts from reported idle windows, RPC expiration and provider inactivity.
- Surface suspected stalls and unconfirmed cleanup without treating elapsed time alone as failure.

## 0.3.0 — Local supervision and selective discovery

- Added optional silent dashboard supervision with single-instance locking, bounded retries, parent disconnect handling and rotating diagnostics.
- Added offline lookup of exported MCP catalogs. Stale and inconsistent page observations no longer produce a complete catalog digest.
- Reuse sanitized event summaries for unchanged files. Hide Java and Node diagnostic subprocesses on Windows.
- Fixed JDK discovery in the optional installer and updated the serial dashboard smoke test for three clients.
- No private engine, provider binaries, personal tunnels or client registrations are included. See [operational limits](docs/OPERATIONS.md).


## 0.2.0 — MCP catalog, runtime setup, and safe recovery

- Observed paginated MCP `tools/list` dynamically for ChatGPT, Claude and Codex; records only total, completion state, protocol version and catalog digest, without a hard-coded expected tool count.
- Added Codex stdio proxy attribution, separate investigation key/store defaults and a generated TOML entry that does not overwrite Codex configuration.
- Passed an explicitly selected JDK/Ghidra environment to newly started MCP child processes. Added read-only Java 25/Ghidra 12.2+ detection and an opt-in installer for Temurin 25 and checksum-verified Ghidra 12.2.
- Added Windows portable update staging, archive/path/native-manifest verification, a retained rollback folder, and a content-verified analysis-store backup/restore utility.
- Preserved the existing AppData configuration, credentials paths, tunnels and analysis stores; diagnostics and the dashboard never restart services or terminate workers.
- Added timeout and cleanup-unconfirmed status recognition, catalog privacy coverage, clean-install/update/rollback and store integrity regression tests.
- Added a non-terminating orphan-worker candidate signal and an active Java executable-path check to expose stale JDK 21 processes after JDK 25 is configured.
- The private REA daemon/mux/worker implementation is not in this public repository; runtime-level worker lifecycle fixes remain owned by the authorized REA runtime.

## 0.1.1 — Reliability and visual documentation

- Hardened daemon and MCP client attribution by checking script identity instead of arbitrary substrings.
- Kept the MCP proxy operating when its local telemetry directory is unavailable.
- Preserved client enablement and ChatGPT investigation keys across configuration updates.
- Validated local configuration shapes and normalized invalid operation timestamps and durations.
- Isolated demo mode from real configuration by default; improved synthetic history and process examples.
- Added actual dashboard screenshots, reproducible screenshot tooling, brand artwork, and contribution guides.
- Added regression coverage for these issues; the Windows workflow compiles the native collectors and verifies the portable archive.

## 0.1.0 — Initial integration

- ChatGPT daemon and Claude stdio observation, local dashboard, diagnostics and setup.
- C# and Rust process/socket collectors, Python service, and Node MCP telemetry proxy.
- Windows CI and portable package with precompiled collectors.
