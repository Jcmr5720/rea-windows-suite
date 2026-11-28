# Changelog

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
