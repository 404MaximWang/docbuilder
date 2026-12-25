# kleio-runtime

Self-contained Python runtime wheels for Kleio powered by customized ONLYOFFICE Document Builder (`10.0.5`).

## Overview

`kleio-runtime` (`v0.1.0`) packages the Python binding (`kleio_runtime`), native shared libraries, JavaScript engine assets (`sdkjs` with `sdkjs-forms` enabled), font tables (`AllFonts.js`), empty document templates, dictionaries, and conversion binaries into a self-contained wheel with `@loader_path` rpaths and preserved Mach-O signatures.

Engine highlights (`10.0.5`):

- Built-in Kleio Layer 1 RPC helpers
- OMML math AST support
- Save-rewrite fixes and `sdkjs-forms` enabled

## Supported Platforms

| Operating System | Architecture | Wheel Tag | Status |
| --- | --- | --- | --- |
| macOS | Apple Silicon (`arm64`) | `py3-none-macosx_11_0_arm64` | Available (`v0.1.0`) |

## Installation

Install directly from GitHub Releases with `uv` or `pip`:

```bash
uv pip install https://github.com/404MaximWang/kleio-runtime/releases/download/v0.1.0/kleio_runtime-0.1.0-py3-none-macosx_11_0_arm64.whl
```

## Public API

`import kleio_runtime` exposes `__version__` (`"0.1.0"`), `__engine_version__` (`"10.0.5"`), `get_runtime_dir()`, `CDocBuilder`, `CDocBuilderValue`, `CDocBuilderContext`, `CDocBuilderContextScope`, `FileTypes`, and `registerLibrary`.

## Local Wheel Packaging

Run `scripts/build_wheel.py` against a compiled `deploy/mac_arm64` directory:

```bash
python3 scripts/build_wheel.py \
  --deploy-dir /Users/maxim/work/DocumentBuilder/deploy/mac_arm64 \
  --aux-wheel /Users/maxim/work/DocumentBuilder/deploy/docbuilder-10.0.5-py3-none-macosx_11_0_arm64.whl \
  --platform-tag macosx_11_0_arm64 \
  --version 0.1.0
```

## License

Licensed under the GNU Affero General Public License v3.0 (`AGPL-3.0-only`). See [LICENSE](LICENSE) for details.
