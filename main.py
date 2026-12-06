#!/usr/bin/env python3
"""One Egg, One Legendary Breakfast — push entry writer.

Writes the push breakfast photograph to the competition output path
(/output/entry.png, or $MAKEFUN_OUTPUT_DIR/entry.png when set). The gate
accepts a whole PNG or JPEG of at most 1 MiB and 1024x1024 pixels; the
shipped photograph is a 1024x1024 JPEG, validated here before writing.
Standard library only; deterministic: every run writes identical bytes.
"""

import os
import stat
import sys
from pathlib import Path

MAX_BYTES = 1_048_576  # 1 MiB gate cap
JPEG_SOI = b"\xff\xd8"
JPEG_EOI = b"\xff\xd9"


def output_dir() -> Path:
    env = os.environ.get("MAKEFUN_OUTPUT_DIR", "").strip()
    if env:
        return Path(env)
    return Path("/output")


def jpeg_dimensions(data: bytes) -> tuple[int, int]:
    """Read (width, height) from the JPEG start-of-frame segment."""
    pos = 2  # skip SOI
    while pos + 4 <= len(data):
        if data[pos] != 0xFF:
            raise ValueError("entry.jpg has a malformed JPEG segment")
        marker = data[pos + 1]
        if marker in (0xC0, 0xC1, 0xC2):  # SOF0/SOF1/SOF2 carry dimensions
            height = int.from_bytes(data[pos + 5 : pos + 7], "big")
            width = int.from_bytes(data[pos + 7 : pos + 9], "big")
            return width, height
        seg_len = int.from_bytes(data[pos + 2 : pos + 4], "big")
        if seg_len < 2:
            raise ValueError("entry.jpg has a malformed JPEG segment length")
        pos += 2 + seg_len
    raise ValueError("entry.jpg has no JPEG start-of-frame segment")


def load_image() -> bytes:
    here = Path(__file__).resolve().parent
    data = (here / "entry.jpg").read_bytes()
    if len(data) == 0 or len(data) > MAX_BYTES:
        raise ValueError(f"entry.jpg size {len(data)} outside gate cap")
    if not data.startswith(JPEG_SOI) or not data.endswith(JPEG_EOI):
        raise ValueError("entry.jpg is not a whole JPEG (SOI/EOI markers missing)")
    width, height = jpeg_dimensions(data)
    if width > 1024 or height > 1024:
        raise ValueError(f"entry.jpg dimensions {width}x{height} exceed 1024x1024 gate cap")
    return data


def main() -> int:
    data = load_image()
    out_dir = output_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "entry.png"
    tmp = out_dir / ".entry.png.tmp"
    # Write, flush and fsync the staging file before the rename, then
    # fsync the directory after it: the grader must never observe a
    # truncated or missing entry.png, even if the sandbox loses power
    # between the write and the rename.
    with open(tmp, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.chmod(tmp, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)  # 0644
    os.replace(tmp, target)
    dir_fd = os.open(out_dir, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
    if target.read_bytes() != data:
        raise OSError("entry.png read-back mismatch after rename")
    return 0


if __name__ == "__main__":
    sys.exit(main())
