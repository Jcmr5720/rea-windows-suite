# Contributing / Cómo colaborar

Thank you for helping improve REA Windows Suite. Issues and pull requests are welcome in English or Spanish. The public suite integrates with an authorized REA runtime; it does not distribute the private engine.

1. Open an issue describing the problem or proposal (include version, Windows version, and reproducible steps). Use demo data whenever possible.
2. Make a small, focused change with tests. Do not alter MCP payload bytes, runtime coordination or tunnel authentication.
3. Run the checks below before submitting a pull request.

```powershell
$env:PYTHONPATH = 'apps/dashboard'
python -m unittest discover -s tests -v
node --test --test-concurrency=1 tests/proxy.test.cjs tests/dashboard.test.cjs
python scripts/build_portable.py
```

The Windows CI also parses `setup/install_toolchain.ps1`; it never installs software during regression runs. Integration tests use temporary directories and mock toolchains. Do not run setup, update, backup, or repair commands against a maintainer's live REA installation in CI.

For screenshot changes, install the optional development tools `playwright` and `Pillow`, install Chromium using `python -m playwright install chromium`, then run `python scripts/capture_demo.py`. It uses one browser and one page, with no parallel E2E execution. All screenshots must be made from demo mode.

**Privacy:** never commit tokens, private runtime binaries, full user paths, real logs, analysis-store snapshots, or MCP request/response contents. See [security](SECURITY.md) and [third-party notices](docs/THIRD_PARTY.md).

Please do not use fake stars, downloads, reviews or synthetic benchmarks to promote the project.

Maintainers can publish a permanent portable release by running **Publish verified portable release** from GitHub Actions on `main`, with the successful CI run ID and its matching version. The workflow verifies the artifact, publishes a SHA-256 checksum, and never overwrites an existing release.
