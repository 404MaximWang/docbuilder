# docbuilder

Community source-built Python wheels for ONLYOFFICE Document Builder (`10.0.0`) with the `sdkjs-forms` addon enabled.

## Overview

This repository packages prebuilt Python wheels compiled directly from the open-source upstream ONLYOFFICE repositories rather than proprietary binary distributions. Every wheel bundles the Python wrapper, native shared libraries, JavaScript engine assets, form extensions, fonts, and conversion binaries into a self-contained distribution.

## Supported Platforms

| Operating System | Architecture | Wheel Tag | Status |
| --- | --- | --- | --- |
| Linux | x86_64 | `py3-none-manylinux_2_17_x86_64` | Available in Releases |
| Linux | ARM64 (aarch64) | `py3-none-manylinux_2_17_aarch64` | Available in Releases |
| Windows | x86_64 (AMD64) | `py3-none-win_amd64` | Pending release upload |
| Windows | ARM64 | `py3-none-win_arm64` | Pending release upload |

## Installation

Download the matching wheel file for your operating system and CPU architecture from the GitHub Releases page, then install it with `pip` or `uv`:

- Download the `.whl` artifact matching your platform from the latest release.
- Install the downloaded wheel file into a Python 3.8+ virtual environment.

## Upstream Sources and Build Configuration

All artifacts in this release are built from the upstream ONLYOFFICE `master` branch corresponding to build version `10.0.0`, with the following configuration:

- Build orchestration: `ONLYOFFICE/build_tools`
- Core engine and converters: `ONLYOFFICE/core`
- Editor runtime and extensions: `ONLYOFFICE/sdkjs` and `ONLYOFFICE/sdkjs-forms`
- Auxiliary assets: `ONLYOFFICE/core-fonts`, `ONLYOFFICE/dictionaries`, `ONLYOFFICE/document-templates`, and `ONLYOFFICE/web-apps`
- Enabled module and addon: `builder` with `sdkjs-forms`

Windows ARM64 packages are cross-compiled on an x86_64 Windows host using Visual Studio 2019 ARM64 toolchains and ship minified JavaScript runtime bundles in place of host-generated binary snapshots.

## Local Wheel Packaging

To assemble a wheel locally from a compiled distribution archive (`.tar.gz` for Linux or `.zip` for Windows), run `scripts/build_wheel.py` with Python 3.8+ and pass the archive path, target platform tag, and version string.

## License

This distribution is licensed under the GNU Affero General Public License v3.0 (`AGPL-3.0`). See [LICENSE](LICENSE) for the full license text and upstream compliance terms.
