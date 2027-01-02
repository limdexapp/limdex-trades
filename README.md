# Limdex Trades

Generate, review, and send Roblox limiteds trades on Windows.

[Download](https://limdex.app/downloads#trades) · [Watch Demo](https://youtu.be/W3pvJc9zuN4) · [Guide](https://limdex.app/docs-trade-bot) · [Discord](https://discord.gg/fBh9XFJJyP) · [Limdex Hub](https://github.com/limdexapp/limdex)

[![Release](https://img.shields.io/github/v/release/limdexapp/limdex-trades?label=release)](https://github.com/limdexapp/limdex-trades/releases/latest)
[![Checks](https://github.com/limdexapp/limdex-trades/actions/workflows/checks.yml/badge.svg)](https://github.com/limdexapp/limdex-trades/actions/workflows/checks.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/hero-dark.webp">
  <source media="(prefers-color-scheme: light)" srcset="docs/screenshots/hero-light.webp">
  <img src="docs/screenshots/hero-dark.webp" alt="Limdex Trades sending prepared Roblox limited trades">
</picture>

- **Generate offers:** build upgrade and downgrade proposals across your tradable inventory.
- **Review & protect:** compare sides, edit offers, and exclude copies you want to keep.
- **Prepare & send:** match owners, enforce recipient filters, and send prepared queues automatically.
- **Connect optional tools:** import shortlists from Limdex Catalog and sync local sessions with [Credential Sync](https://limdex.app/downloads#credential-sync).

## Install

Download the Windows x64 or x86 installer from [limdex.app/downloads#trades](https://limdex.app/downloads#trades), verify the SHA-256 hash on the agreement page, and run Setup. Manual ZIP extraction, runtime notes, and troubleshooting are in [docs/setup.md](docs/setup.md).

Limdex is for ages 13+ (13–17 require parent or guardian review of the [Terms of Use](https://limdex.app/docs-terms)). Follow each provider’s rules and use automation only with permission.

## Build from source

With Windows x64 and Python 3.12 (clone into `Trade Bot Ecosystem` when testing alongside sibling apps):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
python tools/run_checks.py
```

For release ZIP packaging (`x64` or `x86`):

```powershell
$arch = 'x64'  # or 'x86'
python -I tools/release_env.py --arch $arch
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.lock.txt
.\build.bat
python tools/prepare_release.py --exe UnifiedApp.exe --arch $arch
```

[Setup](docs/setup.md) · [Architecture](docs/architecture.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT License](LICENSE)
