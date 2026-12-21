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


def _hash_digest(data: bytes) -> str:
    digest = hashlib.sha256(data).digest()
    return "sha256=" + base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _iter_tar_entries(archive_path: pathlib.Path):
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
            mode = member.mode or 0o644
            yield rel, f.read(), mode


def _iter_zip_entries(archive_path: pathlib.Path):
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
                mode = 0o755 if rel.lower().endswith((".exe", ".dll")) else 0o644
            yield rel, zf.read(info.filename), mode


def _write_zip_entry(zf: zipfile.ZipFile, arcname: str, data: bytes, mode: int, records: list):
    zi = zipfile.ZipInfo(arcname)
    zi.compress_type = zipfile.ZIP_DEFLATED
    zi.external_attr = (stat.S_IFREG | (mode & 0o777)) << 16
    zf.writestr(zi, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    records.append((arcname, _hash_digest(data), str(len(data))))


def build_wheel(
    repo_root: pathlib.Path,
    archive_path: pathlib.Path,
    platform_tag: str,
    version: str,
    outdir: pathlib.Path,
) -> pathlib.Path:
    outdir.mkdir(parents=True, exist_ok=True)
    wheel_name = f"docbuilder-{version}-py3-none-{platform_tag}.whl"
    wheel_path = outdir / wheel_name
    dist_info = f"docbuilder-{version}.dist-info"

    if archive_path.suffix == ".zip":
        entries = _iter_zip_entries(archive_path)
    elif archive_path.name.endswith(".tar.gz"):
        entries = _iter_tar_entries(archive_path)
    else:
        raise ValueError(f"Unsupported archive format: {archive_path}")

    readme_bytes = (repo_root / "README.md").read_bytes()
    license_bytes = (repo_root / "LICENSE").read_bytes()
    init_bytes = (repo_root / "src" / "docbuilder" / "__init__.py").read_bytes()

    metadata_text = "\n".join([
        "Metadata-Version: 2.1",
        "Name: docbuilder",
        f"Version: {version}",
        "Summary: Source-built Python wheels for ONLYOFFICE Document Builder with sdkjs-forms enabled.",
        "Home-page: https://github.com/404MaximWang/docbuilder",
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

    records = []
    with zipfile.ZipFile(wheel_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for rel, data, mode in entries:
            _write_zip_entry(zf, f"docbuilder/{rel}", data, mode, records)

        _write_zip_entry(zf, "docbuilder/__init__.py", init_bytes, 0o644, records)
        _write_zip_entry(zf, f"{dist_info}/METADATA", metadata_text.encode("utf-8"), 0o644, records)
        _write_zip_entry(zf, f"{dist_info}/WHEEL", wheel_meta_text.encode("utf-8"), 0o644, records)
        _write_zip_entry(zf, f"{dist_info}/licenses/LICENSE", license_bytes, 0o644, records)
        _write_zip_entry(zf, f"{dist_info}/top_level.txt", b"docbuilder\n", 0o644, records)

        records.append((f"{dist_info}/RECORD", "", ""))
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerows(records)
        zi = zipfile.ZipInfo(f"{dist_info}/RECORD")
        zi.compress_type = zipfile.ZIP_DEFLATED
        zi.external_attr = (stat.S_IFREG | 0o644) << 16
        zf.writestr(zi, buf.getvalue().encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)

    return wheel_path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", required=True, type=pathlib.Path)
    parser.add_argument("--platform-tag", required=True)
    parser.add_argument("--version", default="10.0.0")
    parser.add_argument("--outdir", default=pathlib.Path("dist"), type=pathlib.Path)
    args = parser.parse_args()

    repo_root = pathlib.Path(__file__).resolve().parent.parent
    wheel_path = build_wheel(repo_root, args.archive, args.platform_tag, args.version, args.outdir)
    print(f"Built {wheel_path} ({wheel_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
