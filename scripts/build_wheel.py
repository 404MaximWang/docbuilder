"""Build a self-contained Python wheel for kleio-runtime."""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import io
import os
import pathlib
import stat
import tarfile
import zipfile

PACKAGE_NAME = "kleio_runtime"
DISTRIBUTION_NAME = "kleio-runtime"
EXECUTABLE_FILENAMES = frozenset({"x2t", "docbuilder", "allfontsgen"})
CORE_DIRS = ("sdkjs", "empty")
AUX_DIRS = ("dictionaries", "fonts", "include")
AUX_FILES = ("cmap.bin",)
FIXED_ZIP_TIME = (2026, 12, 25, 0, 0, 0)

DOCT_RENDERER_CONFIG = """<Settings>
  <file>./sdkjs/common/Native/native.js</file>
  <file>./sdkjs/common/Native/jquery_native.js</file>
  <file>./sdkjs/vendor/xregexp/xregexp-all-min.js</file>
  <allfonts>./sdkjs/common/AllFonts.js</allfonts>
  <sdkjs>./sdkjs</sdkjs>
  <dictionaries>./dictionaries</dictionaries>
</Settings>
"""


def _hash_digest(data: bytes) -> str:
    digest = hashlib.sha256(data).digest()
    return "sha256=" + base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _is_forbidden_name(name: str) -> bool:
    return name == "__pycache__" or name == ".DS_Store" or name.startswith("._")


def _is_executable_relpath(rel: str) -> bool:
    if rel in EXECUTABLE_FILENAMES:
        return True
    if "/" not in rel and rel.endswith((".dylib", ".so", ".dll", ".exe")):
        return True
    return ".so." in rel and "/" not in rel


def _iter_clean_tree(root: pathlib.Path) -> list[tuple[str, bytes]]:
    if not root.is_dir():
        raise FileNotFoundError(f"Missing directory: {root}")
    collected: list[tuple[str, bytes]] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        current = pathlib.Path(dirpath)
        clean_dirs: list[str] = []
        for dirname in sorted(dirnames):
            if _is_forbidden_name(dirname):
                continue
            subdir = current / dirname
            if subdir.is_symlink():
                raise ValueError(f"Unexpected symlink directory: {subdir}")
            clean_dirs.append(dirname)
        dirnames[:] = clean_dirs
        for filename in sorted(filenames):
            if _is_forbidden_name(filename):
                continue
            src = current / filename
            if src.is_symlink():
                raise ValueError(f"Unexpected symlink file: {src}")
            if not src.is_file():
                raise ValueError(f"Unexpected non-regular file: {src}")
            rel = src.relative_to(root).as_posix()
            collected.append((rel, src.read_bytes()))
    if not collected:
        raise RuntimeError(f"No valid files collected from directory: {root}")
    return collected


def _collect_aux_from_dir(aux_dir: pathlib.Path) -> dict[str, tuple[bytes, int]]:
    entries: dict[str, tuple[bytes, int]] = {}
    for dirname in AUX_DIRS:
        sub = aux_dir / dirname
        if not sub.is_dir():
            raise FileNotFoundError(f"Missing auxiliary directory '{dirname}' in {aux_dir}")
        for rel, data in _iter_clean_tree(sub):
            entries[f"{dirname}/{rel}"] = (data, 0o644)
    for filename in AUX_FILES:
        src = aux_dir / filename
        if not src.is_file() or src.is_symlink():
            raise FileNotFoundError(f"Missing auxiliary file '{filename}' in {aux_dir}")
        entries[filename] = (src.read_bytes(), 0o644)
    return entries


def _collect_aux_from_wheel(aux_wheel: pathlib.Path) -> dict[str, tuple[bytes, int]]:
    if not aux_wheel.is_file():
        raise FileNotFoundError(f"Missing auxiliary wheel: {aux_wheel}")
    entries: dict[str, tuple[bytes, int]] = {}
    wanted_prefixes = tuple(f"{d}/" for d in AUX_DIRS)
    with zipfile.ZipFile(aux_wheel, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            parts = info.filename.split("/", 1)
            if len(parts) != 2 or parts[0].endswith(".dist-info"):
                continue
            rel = parts[1]
            if rel in AUX_FILES or rel.startswith(wanted_prefixes):
                entries[rel] = (zf.read(info.filename), 0o644)
    for dirname in AUX_DIRS:
        prefix = f"{dirname}/"
        if not any(k.startswith(prefix) for k in entries):
            raise RuntimeError(f"Missing '{dirname}/' in auxiliary wheel: {aux_wheel}")
    for filename in AUX_FILES:
        if filename not in entries:
            raise RuntimeError(f"Missing '{filename}' in auxiliary wheel: {aux_wheel}")
    return entries


def _collect_deploy_entries(
    deploy_dir: pathlib.Path,
    aux_dir: pathlib.Path | None,
    aux_wheel: pathlib.Path | None,
) -> dict[str, tuple[bytes, int]]:
    if not deploy_dir.is_dir():
        raise FileNotFoundError(f"Missing deploy directory: {deploy_dir}")

    entries: dict[str, tuple[bytes, int]] = {}
    entries["DoctRenderer.config"] = (DOCT_RENDERER_CONFIG.encode("utf-8"), 0o644)

    core_files = ["docbuilder.py", *sorted(EXECUTABLE_FILENAMES)]
    shared_libs = sorted(
        p.name
        for p in deploy_dir.iterdir()
        if p.is_file()
        and not p.is_symlink()
        and not _is_forbidden_name(p.name)
        and (p.name.endswith((".dylib", ".so", ".dll")) or ".so." in p.name)
    )
    if not shared_libs:
        raise FileNotFoundError(f"No native shared libraries found in {deploy_dir}")
    core_files.extend(shared_libs)

    for name in core_files:
        src = deploy_dir / name
        if src.is_symlink():
            raise ValueError(f"Unexpected symlink core file: {src}")
        if not src.is_file():
            raise FileNotFoundError(f"Missing core file: {src}")
        mode = 0o755 if _is_executable_relpath(name) else 0o644
        entries[name] = (src.read_bytes(), mode)

    for dirname in CORE_DIRS:
        for rel, data in _iter_clean_tree(deploy_dir / dirname):
            entries[f"{dirname}/{rel}"] = (data, 0o644)

    effective_aux_dir = aux_dir
    if effective_aux_dir is None and all((deploy_dir / d).is_dir() for d in AUX_DIRS) and all(
        (deploy_dir / f).is_file() for f in AUX_FILES
    ):
        effective_aux_dir = deploy_dir

    if effective_aux_dir is not None:
        entries.update(_collect_aux_from_dir(effective_aux_dir))
    elif aux_wheel is not None:
        entries.update(_collect_aux_from_wheel(aux_wheel))
    else:
        raise FileNotFoundError(
            "Auxiliary assets (dictionaries/, fonts/, include/, cmap.bin) not found in deploy_dir; "
            "pass --aux-dir or --aux-wheel."
        )

    return entries


def _iter_tar_entries(archive_path: pathlib.Path) -> dict[str, tuple[bytes, int]]:
    entries: dict[str, tuple[bytes, int]] = {}
    with tarfile.open(archive_path, "r:gz") as tf:
        for member in tf.getmembers():
            if not member.isfile():
                continue
            rel = member.name.lstrip("./")
            if not rel:
                continue
            f = tf.extractfile(member)
            if f is None:
                continue
            mode = member.mode or (0o755 if _is_executable_relpath(rel) else 0o644)
            entries[rel] = (f.read(), mode)
    return entries


def _iter_zip_entries(archive_path: pathlib.Path) -> dict[str, tuple[bytes, int]]:
    entries: dict[str, tuple[bytes, int]] = {}
    with zipfile.ZipFile(archive_path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            rel = info.filename
            if rel.startswith("DocumentBuilder/"):
                rel = rel[len("DocumentBuilder/"):]
            if not rel:
                continue
            mode = (info.external_attr >> 16) & 0xFFFF
            if mode == 0:
                mode = 0o755 if _is_executable_relpath(rel) else 0o644
            entries[rel] = (zf.read(info.filename), mode)
    return entries


def _write_zip_entry(
    zf: zipfile.ZipFile, arcname: str, data: bytes, mode: int, records: list[tuple[str, str, str]]
) -> None:
    zi = zipfile.ZipInfo(filename=arcname, date_time=FIXED_ZIP_TIME)
    zi.compress_type = zipfile.ZIP_DEFLATED
    zi.create_system = 3
    zi.external_attr = (stat.S_IFREG | (mode & 0o777)) << 16
    zf.writestr(zi, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    records.append((arcname, _hash_digest(data), str(len(data))))


def build_wheel(
    repo_root: pathlib.Path,
    platform_tag: str,
    version: str,
    outdir: pathlib.Path,
    deploy_dir: pathlib.Path | None = None,
    archive_path: pathlib.Path | None = None,
    aux_dir: pathlib.Path | None = None,
    aux_wheel: pathlib.Path | None = None,
) -> pathlib.Path:
    if (deploy_dir is None) == (archive_path is None):
        raise ValueError("Specify exactly one of --deploy-dir or --archive")

    if deploy_dir is not None:
        payload = _collect_deploy_entries(deploy_dir, aux_dir=aux_dir, aux_wheel=aux_wheel)
    elif archive_path is not None and archive_path.suffix == ".zip":
        payload = _iter_zip_entries(archive_path)
    elif archive_path is not None and archive_path.name.endswith(".tar.gz"):
        payload = _iter_tar_entries(archive_path)
    else:
        raise ValueError(f"Unsupported archive format: {archive_path}")

    outdir.mkdir(parents=True, exist_ok=True)
    wheel_name = f"{PACKAGE_NAME}-{version}-py3-none-{platform_tag}.whl"
    wheel_path = outdir / wheel_name
    dist_info = f"{PACKAGE_NAME}-{version}.dist-info"

    readme_bytes = (repo_root / "README.md").read_bytes()
    license_bytes = (repo_root / "LICENSE").read_bytes()
    init_bytes = (repo_root / "src" / PACKAGE_NAME / "__init__.py").read_bytes()

    metadata_text = "\n".join([
        "Metadata-Version: 2.1",
        f"Name: {DISTRIBUTION_NAME}",
        f"Version: {version}",
        "Summary: Self-contained Kleio Office runtime powered by customized ONLYOFFICE Document Builder (10.0.5).",
        "Home-page: https://github.com/404MaximWang/kleio-runtime",
        "License: AGPL-3.0-only",
        "Requires-Python: >=3.8",
        "Description-Content-Type: text/markdown",
        "",
        readme_bytes.decode("utf-8"),
    ])
    wheel_meta_text = "\n".join([
        "Wheel-Version: 1.0",
        "Generator: build_wheel.py",
        "Root-Is-Purelib: false",
        f"Tag: py3-none-{platform_tag}",
        "",
    ])

    payload["__init__.py"] = (init_bytes, 0o644)

    records: list[tuple[str, str, str]] = []
    tmp_path = wheel_path.with_name(f".{wheel_path.name}.tmp")
    if tmp_path.exists():
        tmp_path.unlink()

    try:
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
            for rel in sorted(payload):
                data, mode = payload[rel]
                _write_zip_entry(zf, f"{PACKAGE_NAME}/{rel}", data, mode, records)

            _write_zip_entry(
                zf, f"{dist_info}/METADATA", metadata_text.encode("utf-8"), 0o644, records
            )
            _write_zip_entry(
                zf, f"{dist_info}/WHEEL", wheel_meta_text.encode("utf-8"), 0o644, records
            )
            _write_zip_entry(zf, f"{dist_info}/licenses/LICENSE", license_bytes, 0o644, records)
            _write_zip_entry(
                zf, f"{dist_info}/top_level.txt", f"{PACKAGE_NAME}\n".encode("utf-8"), 0o644, records
            )

            records.append((f"{dist_info}/RECORD", "", ""))
            buf = io.StringIO()
            writer = csv.writer(buf, lineterminator="\n")
            writer.writerows(records)
            zi = zipfile.ZipInfo(f"{dist_info}/RECORD", date_time=FIXED_ZIP_TIME)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.create_system = 3
            zi.external_attr = (stat.S_IFREG | 0o644) << 16
            zf.writestr(
                zi, buf.getvalue().encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9
            )

        tmp_path.replace(wheel_path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    return wheel_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deploy-dir", type=pathlib.Path, default=None)
    parser.add_argument("--archive", type=pathlib.Path, default=None)
    parser.add_argument("--aux-dir", type=pathlib.Path, default=None)
    parser.add_argument("--aux-wheel", type=pathlib.Path, default=None)
    parser.add_argument("--platform-tag", default="macosx_11_0_arm64")
    parser.add_argument("--version", default="0.1.0")
    parser.add_argument("--outdir", default=pathlib.Path("dist"), type=pathlib.Path)
    args = parser.parse_args()

    repo_root = pathlib.Path(__file__).resolve().parent.parent
    wheel_path = build_wheel(
        repo_root=repo_root,
        platform_tag=args.platform_tag,
        version=args.version,
        outdir=args.outdir,
        deploy_dir=args.deploy_dir,
        archive_path=args.archive,
        aux_dir=args.aux_dir,
        aux_wheel=args.aux_wheel,
    )
    print(f"Built {wheel_path} ({wheel_path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
