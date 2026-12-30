#!/usr/bin/env python3
"""
Rebuild Finch APT repo metadata from .deb files in pool/main/.

Usage:
  python3 rebuild-apt.py [--repo-root .] [--keep-latest] [--no-keep-latest]

Defaults:
  --repo-root: directory containing this script (or cwd)
  --keep-latest: enabled (removes superseded .deb files per package+arch)

Scans pool/main/*.deb, reads control fields via `dpkg-deb -f`, computes
Size/MD5sum/SHA256, writes Packages/Packages.gz for amd64 and arm64,
and regenerates dists/stable/Release with checksums.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import os
import subprocess
import sys
from pathlib import Path
from datetime import datetime, timezone

ARCHES = ["amd64", "arm64"]
FIELDS = [
    "Package", "Version", "Architecture", "Maintainer", "Installed-Size",
    "Depends", "Pre-Depends", "Recommends", "Suggests", "Conflicts",
    "Replaces", "Provides", "Section", "Priority", "Homepage", "Description",
]


def run(cmd: list[str]) -> str:
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"command failed: {' '.join(cmd)}\n{r.stderr.strip()}")
    return r.stdout


def dpkg_version_gt(a: str, b: str) -> bool:
    # Returns True if version a > b
    r = subprocess.run(["dpkg", "--compare-versions", a, "gt", b])
    return r.returncode == 0


def deb_control(deb_path: Path) -> dict[str, str]:
    # Use dpkg-deb -f to read all fields; also request specific ones for consistency
    out = run(["dpkg-deb", "-f", str(deb_path)])
    data: dict[str, str] = {}
    current_key = None
    for line in out.splitlines():
        if line.startswith(" ") and current_key:
            # continuation (Description etc.)
            data[current_key] = data.get(current_key, "") + "\n" + line
        elif ":" in line:
            k, v = line.split(":", 1)
            current_key = k.strip()
            data[current_key] = v.strip()
        else:
            current_key = None
    return data


def file_hashes(path: Path) -> tuple[int, str, str]:
    b = path.read_bytes()
    size = len(b)
    md5 = hashlib.md5(b).hexdigest()
    sha256 = hashlib.sha256(b).hexdigest()
    return size, md5, sha256


def pkg_entry(ctrl: dict[str, str], rel_filename: str, size: int, md5: str, sha256: str) -> str:
    # Build a Packages stanza. Keep common fields in stable order.
    lines = []
    def add(key, value=None):
        v = ctrl.get(key) if value is None else value
        if v is None or v == "":
            return
        # Description may be multiline
        if key == "Description" and "\n" in str(v):
            parts = str(v).split("\n")
            lines.append(f"Description: {parts[0]}")
            for p in parts[1:]:
                lines.append(p if p.startswith(" ") else (" " + p))
        else:
            lines.append(f"{key}: {v}")
    for f in FIELDS:
        add(f)
    add("Filename", rel_filename)
    add("Size", str(size))
    add("MD5sum", md5)
    add("SHA256", sha256)
    return "\n".join(lines) + "\n"


def keep_latest(debs: list[tuple[Path, dict[str, str]]]) -> list[tuple[Path, dict[str, str]]]:
    # group by (Package, Architecture) keep highest Version; delete others from disk
    best: dict[tuple[str, str], tuple[Path, dict[str, str]]] = {}
    for path, ctrl in debs:
        pkg = ctrl.get("Package", "")
        arch = ctrl.get("Architecture", "")
        ver = ctrl.get("Version", "0")
        key = (pkg, arch)
        if key not in best:
            best[key] = (path, ctrl)
        else:
            _, bctrl = best[key]
            bver = bctrl.get("Version", "0")
            try:
                if dpkg_version_gt(ver, bver):
                    old_path, _ = best[key]
                    if old_path.exists() and old_path != path:
                        print(f"Removing superseded: {old_path.name} (kept {path.name})")
                        old_path.unlink()
                    best[key] = (path, ctrl)
                else:
                    if path.exists() and path != best[key][0]:
                        print(f"Removing superseded: {path.name} (kept {best[key][0].name})")
                        path.unlink()
            except Exception as e:
                # Fallback: keep lexicographically greater version, but prefer existing best
                print(f"Version compare warning for {pkg} {arch}: {e}", file=sys.stderr)
                if ver > bver:
                    old_path, _ = best[key]
                    if old_path.exists() and old_path != path:
                        old_path.unlink()
                    best[key] = (path, ctrl)
                else:
                    if path.exists() and path != best[key][0]:
                        path.unlink()
    # return remaining in stable order
    remaining = []
    seen = set()
    for path, ctrl in debs:
        if path.exists():
            k = str(path)
            if k not in seen:
                seen.add(k)
                remaining.append((path, ctrl))
    # but ensure only best ones remain (in case of weirdness)
    best_paths = {str(p) for p, _ in best.values()}
    result = [(p, c) for p, c in remaining if str(p) in best_paths]
    # stable sort
    result.sort(key=lambda x: (x[1].get('Package',''), x[1].get('Architecture',''), x[0].name))
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo-root", default=None, help="Repo root (default: script dir)")
    ap.add_argument("--keep-latest", action="store_true", default=True, help="Keep only latest .deb per package+arch (default)")
    ap.add_argument("--no-keep-latest", dest="keep_latest_flag", action="store_false")
    args = ap.parse_args()

    root = Path(args.repo_root).resolve() if args.repo_root else Path(__file__).resolve().parent
    pool = root / "pool" / "main"
    dists = root / "dists" / "stable"
    pool.mkdir(parents=True, exist_ok=True)
    for arch in ARCHES:
        (dists / "main" / f"binary-{arch}").mkdir(parents=True, exist_ok=True)

    debs: list[tuple[Path, dict[str, str]]] = []
    for deb in sorted(pool.glob("*.deb")):
        try:
            ctrl = deb_control(deb)
        except Exception as e:
            print(f"WARNING: skipping {deb.name}: {e}", file=sys.stderr)
            continue
        # normalize
        if not ctrl.get("Package"):
            print(f"WARNING: skipping {deb.name}: no Package field", file=sys.stderr)
            continue
        debs.append((deb, ctrl))

    if args.keep_latest_flag:
        debs = keep_latest(debs)
        # re-read control in case (should be same) - not necessary
    else:
        # still remove duplicates by exact path
        pass

    # Group by arch
    by_arch: dict[str, list[str]] = {a: [] for a in ARCHES}
    for deb, ctrl in sorted(debs, key=lambda x: (x[1].get('Package',''), x[1].get('Version',''), x[1].get('Architecture',''))):
        arch = ctrl.get("Architecture", "")
        size, md5, sha256 = file_hashes(deb)
        rel = f"pool/main/{deb.name}"
        entry = pkg_entry(ctrl, rel, size, md5, sha256)
        if arch in by_arch:
            by_arch[arch].append(entry)
        elif arch == "all":
            for a in ARCHES:
                by_arch[a].append(entry)
        else:
            print(f"WARNING: unknown arch {arch} for {deb.name}, skipping", file=sys.stderr)

    # Write Packages and Packages.gz
    for arch in ARCHES:
        pkg_dir = dists / "main" / f"binary-{arch}"
        pkg_dir.mkdir(parents=True, exist_ok=True)
        content = "\n".join(by_arch[arch])
        if content and not content.endswith("\n"):
            content += "\n"
        # ensure double-newline separation already present (each entry ends with \n)
        (pkg_dir / "Packages").write_text(content, encoding="utf-8")
        with gzip.open(pkg_dir / "Packages.gz", "wb") as f:
            f.write(content.encode("utf-8"))
        print(f"Wrote {pkg_dir/'Packages'} ({len(by_arch[arch])} entries)")

    # Generate Release
    release_path = dists / "Release"
    # collect files to checksum (relative to dists/stable)
    meta_files = []
    for arch in ARCHES:
        for name in ["Packages", "Packages.gz"]:
            p = dists / "main" / f"binary-{arch}" / name
            if p.exists():
                meta_files.append(p)

    date = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S UTC")
    # Also include Date-like RFC 2822 format acceptable to apt; apt is permissive.
    lines = [
        "Origin: Finch Developer Software",
        "Label: Finch",
        "Suite: stable",
        "Codename: stable",
        "Date: " + date,
        "Architectures: amd64 arm64",
        "Components: main",
        "Description: Finch IDE APT repository",
    ]
    # MD5Sum
    lines.append("MD5Sum:")
    for p in meta_files:
        rel = p.relative_to(dists).as_posix()
        b = p.read_bytes()
        lines.append(f" {hashlib.md5(b).hexdigest()} {len(b):>8} {rel}")
    lines.append("SHA256:")
    for p in meta_files:
        rel = p.relative_to(dists).as_posix()
        b = p.read_bytes()
        lines.append(f" {hashlib.sha256(b).hexdigest()} {len(b):>8} {rel}")
    release_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {release_path}")


if __name__ == "__main__":
    main()
