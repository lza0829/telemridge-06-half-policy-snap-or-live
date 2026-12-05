#!/usr/bin/env python3
"""免 root 为浏览器走查补字体（中文用文泉驿正黑，拉丁用 DejaVu）。
下载 deb -> 解到 /tmp/font-root；随后由 /tmp/fonts/fonts.conf 指过去。
仅用于本机浏览器验证，不属于应用交付物。用 python -I 运行。
"""
from __future__ import annotations

import gzip
import os
import subprocess
import urllib.request

MIRROR = "https://deb.debian.org/debian"
INDEX_URL = f"{MIRROR}/dists/bookworm/main/binary-amd64/Packages.gz"
ROOT = "/tmp/font-root"
DEBDIR = "/tmp/font-debs"
os.makedirs(DEBDIR, exist_ok=True)

PACKAGES = ["fonts-wqy-zenhei", "fonts-wqy-microhei", "fonts-dejavu-core"]


def fetch(url: str, dest: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "font-setup/1.0"})
    with urllib.request.urlopen(req, timeout=90) as r:
        data = r.read()
    with open(dest, "wb") as f:
        f.write(data)
    return data


def parse_index(raw: bytes) -> dict[str, dict[str, str]]:
    text = gzip.decompress(raw).decode("utf-8", "replace")
    pkgs: dict[str, dict[str, str]] = {}
    for stanza in text.split("\n\n"):
        if not stanza.strip():
            continue
        fields: dict[str, str] = {}
        last = None
        for line in stanza.splitlines():
            if line[0].isspace():
                if last:
                    fields[last] += "\n" + line.strip()
            elif ":" in line:
                k, v = line.split(":", 1)
                fields[k.strip()] = v.strip()
                last = k.strip()
        if fields.get("Package"):
            pkgs[fields["Package"]] = fields
    return pkgs


def main() -> int:
    idx_path = "/tmp/font-Packages.gz"
    if not os.path.exists(idx_path):
        print("下载 Packages 索引 ...")
        fetch(INDEX_URL, idx_path)
    pkgs = parse_index(open(idx_path, "rb").read())
    print(f"索引包数 {len(pkgs)}")
    for name in PACKAGES:
        info = pkgs.get(name)
        if not info:
            print(f"  ! 找不到 {name}")
            continue
        url = f"{MIRROR}/{info['Filename']}"
        deb_path = os.path.join(DEBDIR, os.path.basename(info["Filename"]))
        if not os.path.exists(deb_path):
            print(f"下载 {name} {info.get('Version')} ...")
            try:
                fetch(url, deb_path)
            except Exception as e:
                print(f"  ! 下载失败 {name}: {e}")
                continue
        r = subprocess.run(["dpkg-deb", "-x", deb_path, ROOT], capture_output=True, text=True)
        print(f"  解包 {name}: rc={r.returncode} {r.stderr.strip()[:200]}")
    print("字体文件：")
    for dirpath, _dirs, files in os.walk(os.path.join(ROOT, "usr", "share", "fonts")):
        for f in files:
            p = os.path.join(dirpath, f)
            print(" ", p, os.path.getsize(p) // 1024, "KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
