#!/usr/bin/env python3
"""DoodlebookRust asset pipeline: copy the real DoodlebookOS extras into WinRust's assets.

Sources (read-only, never compiled): DoodlebookOS-main/extras/{fonts/GoogleSansFlex, wallpapers, cursors}
  - GoogleSansFlex variable TTF + OFL.txt -> assets/fonts/GoogleSansFlex.ttf + assets/fonts/OFL.txt
  - DoodlebookOS_Wallpaper_{LIGHT,DARK}.jpeg -> assets/wallpapers/doodlebook-{light,dark}.jpg (32-byte placeholders skipped)
  - real Xcursor files -> assets/cursors/<name>.cur (multi-size Windows CUR, straight-alpha 32bpp, hotspots logged to
    assets/cursors/hotspots.txt)
  - assets/icons/<module>/<a|b|c><look>.ico for every module whose windows carry style icons, looks 0..9, generated
    by scripts/make-icons.mjs (Edge/Chrome); missing modules keep their exe-only fallback.

Usage:
  python -X utf8 scripts/sync_doodlebook_assets.py [--source PATH] [--verify] [--self-test] [--skip-icons]
"""
from __future__ import annotations

import argparse
import os
import struct
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ASSETS = REPO / "assets"
DEFAULT_SOURCE = REPO.parent / "DoodlebookOS-main"

FONT_SRC = "extras/fonts/GoogleSansFlex"
WALLPAPER_SRC = "extras/wallpapers"
CURSOR_SRC = "extras/cursors/DoodlebookOS-Cursors/cursors"

# 7 real cursors shipped by DoodlebookOS-Cursors; the other theme entries are tiny text symlink placeholders.
CURSOR_ROLES = {
    "default": ("Arrow", "Normal select"),
    "pointer": ("Hand", "Link select / pointing hand"),
    "text": ("IBeam", "Text select"),
    "ew-resize": ("SizeWE", "Horizontal resize"),
    "ns-resize": ("SizeNS", "Vertical resize"),
    "nwse-resize": ("SizeNWSE", "Diagonal resize 1"),
    "nesw-resize": ("SizeNESW", "Diagonal resize 2"),
}
ICON_MODULES = [
    "app", "calc", "devices", "disks", "events", "explorer", "notepad", "notify",
    "photoview", "player", "regedit", "rtaskmgr", "rust-search", "settings", "topbar", "wiztree",
]
LOOKS = range(10)  # 0..7 WinRust looks + 8 doodlebook-light + 9 doodlebook-dark
VARIANTS = ("a", "b", "c")
WINDOW_SIZES = (16, 20, 24, 32, 48)
MAX_CURSOR = 256
XCURSOR_IMAGE = 0xFFFD0002


def parse_xcursor(data: bytes) -> list[dict]:
    """Decode an Xcursor file into its images: [{size, w, h, xhot, yhot, argb:[u32]}], sorted by size."""
    if len(data) < 16 or data[:4] != b"Xcur":
        raise ValueError("not an Xcursor file")
    header_len, version, ntoc = struct.unpack_from("<III", data, 4)
    if header_len < 16 or version != 0x10000 or ntoc == 0 or 16 + 12 * ntoc > len(data):
        raise ValueError("bad Xcursor header")
    images = {}
    for i in range(ntoc):
        ctype, subtype, pos = struct.unpack_from("<III", data, 16 + 12 * i)
        if ctype != XCURSOR_IMAGE:
            continue
        if pos + 36 > len(data):
            raise ValueError("truncated Xcursor image header")
        chunk_hdr, kind, _sub, _ver = struct.unpack_from("<IIII", data, pos)
        if chunk_hdr != 36 or kind != XCURSOR_IMAGE:
            raise ValueError("bad Xcursor image chunk")
        w, h, xhot, yhot, _delay = struct.unpack_from("<IIIII", data, pos + 16)
        n = w * h
        if w == 0 or h == 0 or pos + 36 + 4 * n > len(data):
            raise ValueError("bad Xcursor image size")
        pixels = struct.unpack_from(f"<{n}I", data, pos + 36)
        size = subtype or max(w, h)
        if size not in images:
            images[size] = {"size": size, "w": w, "h": h, "xhot": min(xhot, w - 1), "yhot": min(yhot, h - 1), "argb": pixels}
    if not images:
        raise ValueError("no image chunks in Xcursor file")
    return [images[k] for k in sorted(images)]


def _dib_size(w: int, h: int) -> int:
    return 40 + w * h * 4 + ((w + 31) // 32 * 4) * h


def xcursor_to_cur(data: bytes) -> tuple[bytes, list[dict]]:
    """Convert Xcursor bytes to a multi-size Windows .cur (type 2, 32bpp straight alpha, hotspots in the entries)."""
    images = [img for img in parse_xcursor(data) if 0 < img["w"] <= MAX_CURSOR and 0 < img["h"] <= MAX_CURSOR]
    if not images:
        raise ValueError("no cursor image fits Windows' 256 px limit")
    entries, blobs, off = [], [], 6 + 16 * len(images)
    for img in images:
        w, h = img["w"], img["h"]
        dib = bytearray(40)
        struct.pack_into("<IiiHHIIiiII", dib, 0, 40, w, h * 2, 1, 32, 0, w * h * 4, 0, 0, 0, 0)
        xor = bytearray()
        for y in range(h - 1, -1, -1):  # BMP rows are bottom-up
            row = img["argb"][y * w:(y + 1) * w]
            for p in row:
                a = (p >> 24) & 255
                if a == 0:
                    xor += b"\x00\x00\x00\x00"
                else:
                    b, g, r = p & 255, (p >> 8) & 255, (p >> 16) & 255
                    if a != 255:  # Xcursor stores premultiplied ARGB; CUR wants straight alpha
                        r = min(255, (r * 255 + a // 2) // a)
                        g = min(255, (g * 255 + a // 2) // a)
                        b = min(255, (b * 255 + a // 2) // a)
                    xor += bytes((b, g, r, a))
        stride = ((w + 31) // 32) * 4
        mask = bytearray()
        for y in range(h - 1, -1, -1):
            row = img["argb"][y * w:(y + 1) * w]
            bits = bytearray(stride)
            for x, p in enumerate(row):
                if ((p >> 24) & 255) == 0:
                    bits[x // 8] |= 0x80 >> (x % 8)
            mask += bits
        blob = bytes(dib) + bytes(xor) + bytes(mask)
        entries.append({"size": img["size"], "w": w, "h": h, "xhot": img["xhot"], "yhot": img["yhot"], "bytes": len(blob)})
        blobs.append((img, blob, off))
        off += len(blob)
    head = bytearray(6 + 16 * len(images))
    struct.pack_into("<HHH", head, 0, 0, 2, len(images))  # reserved, type=2 (cursor), count
    for i, (img, blob, o) in enumerate(blobs):
        e = 6 + 16 * i
        w8 = 0 if img["w"] >= 256 else img["w"]
        h8 = 0 if img["h"] >= 256 else img["h"]
        # For CUR entries wPlanes/wBitCount hold the hotspot (x, y).
        struct.pack_into("<BBBBHHII", head, e, w8, h8, 0, 0, img["xhot"], img["yhot"], len(blob), o)
    return bytes(head) + b"".join(b for _, b, _ in blobs), entries


def build_cur_self_test() -> None:
    """Builds a synthetic 2-image Xcursor and checks the CUR entries, hotspots and pixel conversion."""
    def chunk(w, h, xhot, yhot, pixels):
        # chunk header: 36, type, subtype(w), version, w, h, xhot, yhot, delay = 36 bytes before pixels
        body = struct.pack("<IIIIIIIII", 36, XCURSOR_IMAGE, w, 1, w, h, xhot, yhot, 0)
        return body + struct.pack(f"<{len(pixels)}I", *pixels)
    imgs = [(24, chunk(24, 24, 2, 3, [0x80FF0000] * (24 * 24))), (32, chunk(32, 32, 3, 4, [0x00000000] * (32 * 32)))]
    hdr_len = 16 + 12 * len(imgs)
    pos, toc, body = hdr_len, b"", b""
    for size, c in imgs:
        toc += struct.pack("<III", XCURSOR_IMAGE, size, pos)
        body += c
        pos += len(c)
    xcur = b"Xcur" + struct.pack("<III", 16, 0x10000, len(imgs)) + toc + body
    cur, entries = xcursor_to_cur(xcur)
    assert cur[:2] == b"\x00\x00" and struct.unpack_from("<HH", cur, 2) == (2, 2), "CUR header"
    assert [(e["w"], e["xhot"], e["yhot"]) for e in entries] == [(24, 2, 3), (32, 3, 4)], entries
    for i, e in enumerate(entries):
        w8, h8, _cc, _r, hx, hy, n, off = struct.unpack_from("<BBBBHHII", cur, 6 + 16 * i)
        assert (w8, h8, hx, hy) == (e["w"], e["h"], e["xhot"], e["yhot"])
        assert n == _dib_size(e["w"], e["h"]), (n, _dib_size(e["w"], e["h"]))
        _hdr, bw, bh2, planes, bpp = struct.unpack_from("<IiiHH", cur, off)
        assert (_hdr, bw, bh2, planes, bpp) == (40, e["w"], e["h"] * 2, 1, 32)
    # first pixel of the first image in the bottom-up XOR block: premultiplied 0x80FF0000 -> straight red 0xFF
    first = 6 + 16 * 2 + 40
    b, g, r, a = cur[first:first + 4]
    assert (b, g, r, a) == (0, 0, 255, 0x80), (b, g, r, a)
    print("self-test ok: Xcursor -> CUR round trip, hotspots in ICONDIRENTRY, straight-alpha pixels")


def write_if_changed(path: Path, data: bytes) -> bool:
    if path.is_file() and path.read_bytes() == data:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return True


def real_files(folder: Path, pattern: str, min_size: int) -> list[Path]:
    out = []
    for p in sorted(folder.glob(pattern)):
        if p.is_file() and p.stat().st_size >= min_size:
            out.append(p)
    return out


def sync_fonts(source: Path) -> list[tuple[Path, Path]]:
    src = source / FONT_SRC
    ttfs = real_files(src, "*.ttf", 1024)
    if not ttfs:
        raise SystemExit(f"missing Google Sans Flex TTF under {src}")
    ops = [(ttfs[0], ASSETS / "fonts" / "GoogleSansFlex.ttf")]
    ofl = src / "OFL.txt"
    if ofl.is_file():
        ops.append((ofl, ASSETS / "fonts" / "OFL.txt"))
    else:
        print("warning: OFL.txt missing in", src)
    return ops


def sync_wallpapers(source: Path) -> list[tuple[Path, Path]]:
    src = source / WALLPAPER_SRC
    ops = []
    for name, stem in (("LIGHT", "doodlebook-light"), ("DARK", "doodlebook-dark")):
        cands = [p for p in sorted(src.glob(f"DoodlebookOS_Wallpaper_{name}.*")) if p.stat().st_size >= 1024]
        if not cands:
            raise SystemExit(f"missing real DoodlebookOS wallpaper {name} under {src} (32-byte placeholders are skipped)")
        suffix = ".png" if cands[0].suffix.lower() == ".png" else ".jpg"
        ops.append((cands[0], ASSETS / "wallpapers" / f"{stem}{suffix}"))
    return ops


def sync_cursors(source: Path) -> list[Path]:
    src = source / CURSOR_SRC
    if not src.is_dir():
        raise SystemExit(f"missing cursor folder {src}")
    placeholders = [p.name for p in sorted(src.iterdir()) if p.is_file() and p.stat().st_size < 1024]
    if placeholders:
        print(f"cursor placeholders skipped ({len(placeholders)} tiny theme entries)")
    log = ["# DoodlebookOS cursors converted to Windows .cur by scripts/sync_doodlebook_assets.py",
           "# file\tWindows role\tdescription\tsizes (px: hotspot x,y)"]
    written = []
    for name, (role, desc) in CURSOR_ROLES.items():
        p = src / name
        if not p.is_file():
            # Symlinked cursors may carry a hash name in the archive; the real files keep their theme names.
            matches = [q for q in src.iterdir() if q.is_file() and q.stat().st_size >= 1024 and q.name == name]
            if not matches:
                print(f"warning: cursor {name} not found in {src}; skipped")
                continue
            p = matches[0]
        cur, entries = xcursor_to_cur(p.read_bytes())
        dst = ASSETS / "cursors" / f"{name}.cur"
        changed = write_if_changed(dst, cur)
        written.append(dst)
        spots = " ".join(f"{e['size']}:{e['xhot']},{e['yhot']}" for e in entries)
        print(f"cursor {name}.cur <- {p.name} [{role}] {spots} ({'updated' if changed else 'unchanged'})")
        log.append(f"{name}.cur\t{role}\t{desc}\t{spots}")
    write_if_changed(ASSETS / "cursors" / "hotspots.txt", ("\n".join(log) + "\n").encode("utf-8"))
    return written


def icons_missing() -> list[Path]:
    missing = []
    for mod in ICON_MODULES:
        for v in VARIANTS:
            for look in LOOKS:
                p = ASSETS / "icons" / mod / f"{v}{look}.ico"
                if not p.is_file() or p.stat().st_size < 64:
                    missing.append(p)
    return missing


def rc_missing_looks() -> list[str]:
    bad = []
    for rc in [REPO / "app.rc", REPO / "plugins" / "wintools" / "app.rc", *sorted((REPO / "plugins").glob("*/app.rc")), REPO / "ReShell" / "app.rc"]:
        if not rc.is_file():
            continue
        text = rc.read_text(encoding="utf-8", errors="replace")
        if "// window icons by style and variant" in text and not ("a9.ico" in text and "a8.ico" in text):
            bad.append(str(rc.relative_to(REPO)))
    return bad


def generate_icons() -> None:
    script = REPO / "scripts" / "make-icons.mjs"
    print("generating icons with", script)
    subprocess.run(["node", str(script)], cwd=str(REPO), check=True)


def verify() -> list[str]:
    errors = []
    for rel, minimum in [
        ("fonts/GoogleSansFlex.ttf", 100_000), ("fonts/OFL.txt", 100),
        ("wallpapers/doodlebook-light.jpg", 1000), ("wallpapers/doodlebook-dark.jpg", 1000),
        ("cursors/hotspots.txt", 50),
    ]:
        p = ASSETS / rel
        if not p.is_file() or p.stat().st_size < minimum:
            errors.append(f"missing/too small: assets/{rel}")
    for name in CURSOR_ROLES:
        p = ASSETS / "cursors" / f"{name}.cur"
        if not p.is_file() or p.stat().st_size < 500:
            errors.append(f"missing cursor: assets/cursors/{name}.cur")
    miss = icons_missing()
    if miss:
        errors.append(f"{len(miss)} icon(s) missing, e.g. {miss[0].relative_to(REPO).as_posix()}")
    for rc in rc_missing_looks():
        errors.append(f"app.rc lacks looks 8/9 (run node scripts/make-icons.mjs): {rc}")
    return errors


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", type=Path, default=Path(os.environ.get("DOODLEBOOK_OS_DIR", DEFAULT_SOURCE)))
    ap.add_argument("--verify", action="store_true", help="only check that the committed assets exist")
    ap.add_argument("--self-test", action="store_true", help="run pure cursor-conversion tests and exit")
    ap.add_argument("--skip-icons", action="store_true", help="do not invoke scripts/make-icons.mjs")
    args = ap.parse_args()
    if args.self_test:
        build_cur_self_test()
        return 0
    if args.verify:
        errs = verify()
        for e in errs:
            print("ERROR:", e, file=sys.stderr)
        if errs:
            return 1
        print(f"doodlebook assets ok ({len(ICON_MODULES)} icon modules x {len(VARIANTS) * len(LOOKS)} looks, {len(CURSOR_ROLES)} cursors)")
        return 0
    source = args.source.resolve()
    if not source.is_dir():
        print(f"error: DoodlebookOS source not found at {source} (set --source or DOODLEBOOK_OS_DIR)", file=sys.stderr)
        return 1
    for src, dst in sync_fonts(source) + sync_wallpapers(source):
        changed = write_if_changed(dst, src.read_bytes())
        print(f"asset {dst.relative_to(REPO).as_posix()} <- {src.name} ({src.stat().st_size} B, {'updated' if changed else 'unchanged'})")
    sync_cursors(source)
    if icons_missing():
        if args.skip_icons:
            print("icons missing and --skip-icons set; skipping icon generation")
        else:
            generate_icons()
    else:
        print("icons already up to date")
    errs = verify()
    for e in errs:
        print("ERROR:", e, file=sys.stderr)
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
