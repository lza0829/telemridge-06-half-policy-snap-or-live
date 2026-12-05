#!/usr/bin/env python3
"""免 root 为 Playwright 自带 Chromium 补齐 Debian12 运行库：
拉取 Packages 索引 -> 下载所需 deb -> dpkg-deb -x 解到 /tmp/chrome-deps/root。
仅用于本机浏览器走查，不属于应用交付物。
"""
from __future__ import annotations

import gzip
import os
import subprocess
import sys
import urllib.request

MIRROR = "https://deb.debian.org/debian"
INDEX_URL = f"{MIRROR}/dists/bookworm/main/binary-amd64/Packages.gz"
ROOT = "/tmp/chrome-deps/root"
DEBDIR = "/tmp/chrome-deps/debs"
os.makedirs(DEBDIR, exist_ok=True)
os.makedirs(ROOT, exist_ok=True)

PACKAGES = [
    # glib / 基础
    "libglib2.0-0", "libffi8", "libpcre2-8-0", "zlib1g", "libstdc++6", "libgcc-s1",
    # nss / nspr
    "libnspr4", "libnss3",
    # dbus / expat
    "libdbus-1-3", "libexpat1",
    # X11 / xcb
    "libx11-6", "libxau6", "libxdmcp6", "libxcb1", "libxcomposite1", "libxdamage1",
    "libxext6", "libxfixes3", "libxrandr2", "libxrender1", "libxkbcommon0",
    "libxi6", "libxcb-render0", "libxcb-shm0",
    "libavahi-client3", "libavahi-common3",
    "libdrm2", "libgbm1", "libwayland-server0", "libwayland-client0",
    # audio
    "libasound2",
    # atk / at-spi
    "libatk1.0-0", "libatk-bridge2.0-0", "libatspi2.0-0",
    # cairo / pango / 字体栈
    "libcairo2", "libpixman-1-0", "libpng16-16", "libfreetype6", "libfontconfig1",
    "libharfbuzz0b", "libgraphite2-3", "libpango-1.0-0", "libpangocairo-1.0-0",
    "libthai0", "libdatrie1", "libfribidi0",
    # cups / gnutls 链
    "libcups2", "libgnutls30", "libnettle8", "libhogweed6", "libgmp10",
    "libtasn1-6", "libunistring2", "libidn2-0",
]


def fetch(url: str, dest: str | None = None) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "chrome-deps-setup/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    if dest:
        with open(dest, "wb") as f:
            f.write(data)
    return data


def parse_packages_index(raw: bytes) -> dict[str, dict[str, str]]:
    text = gzip.decompress(raw).decode("utf-8", "replace")
    pkgs: dict[str, dict[str, str]] = {}
    for stanza in text.split("\n\n"):
        if not stanza.strip():
            continue
        fields: dict[str, str] = {}
        last_key = None
        for line in stanza.splitlines():
            if line[0].isspace():
                if last_key:
                    fields[last_key] += "\n" + line.strip()
            else:
                if ":" in line:
                    k, v = line.split(":", 1)
                    fields[k.strip()] = v.strip()
                    last_key = k.strip()
        name = fields.get("Package")
        if name:
            pkgs[name] = fields
    return pkgs


def main() -> int:
    print("下载 Packages 索引 ...")
    idx_path = "/tmp/chrome-deps/Packages.gz"
    fetch(INDEX_URL, idx_path)
    pkgs = parse_packages_index(open(idx_path, "rb").read())
    print(f"索引中 {len(pkgs)} 个包")

    for name in PACKAGES:
        info = pkgs.get(name)
        if not info:
            print(f"  ! 索引中找不到 {name}")
            continue
        filename = info["Filename"]
        deb_path = os.path.join(DEBDIR, os.path.basename(filename))
        if not os.path.exists(deb_path):
            url = f"{MIRROR}/{filename}"
            try:
                fetch(url, deb_path)
                print(f"  下载 {name} {info.get('Version')} -> {os.path.getsize(deb_path)//1024} KB")
            except Exception as e:
                print(f"  ! 下载失败 {name}: {e}")
                continue
        else:
            print(f"  已存在 {name}")
        r = subprocess.run(["dpkg-deb", "-x", deb_path, ROOT], capture_output=True, text=True)
        if r.returncode != 0:
            print(f"  ! 解包失败 {name}: {r.stderr.strip()}")
    print("解包完成 ->", ROOT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
