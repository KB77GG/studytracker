"""Read the login QR code the way a phone camera would: from the modules drawn on screen.

The browser test reads the ``<path d="M{x} {y}h1v1h-1z...">`` the login page draws, rebuilds
the module grid and hands it here. Decoding needs no server hook: the simulated phone only
learns what the page shows. Only byte-mode symbols without errors are supported (a rendered
SVG has none). Format bits and masks are decoded independently; the function-pattern
geometry and block tables come from the vendored qrcodegen module of the exported tree.

The decoded text is login material: callers pass it straight to the simulated phone and
never print or store it.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

MASKS = (
    lambda x, y: (x + y) % 2,
    lambda x, y: y % 2,
    lambda x, y: x % 3,
    lambda x, y: (x + y) % 3,
    lambda x, y: (x // 3 + y // 2) % 2,
    lambda x, y: x * y % 2 + x * y % 3,
    lambda x, y: (x * y % 2 + x * y % 3) % 2,
    lambda x, y: ((x + y) % 2 + x * y % 3) % 2,
)
ECC_BY_FORMAT = {1: 0, 0: 1, 3: 2, 2: 3}  # format bits -> ordinal (L, M, Q, H)


def load_qrcodegen(path: Path):
    spec = importlib.util.spec_from_file_location("pwa1_vendor_qrcodegen", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def rows_from_path(d: str) -> list[str]:
    cells = {(int(x), int(y)) for x, y in re.findall(r"M(\d+) (\d+)h1v1h-1z", d)}
    if not cells:
        raise ValueError("no modules in the drawn code")
    size = max(max(x, y) for x, y in cells) + 1
    size = next(s for s in range(21, 178, 4) if s >= size)
    return ["".join("1" if (x, y) in cells else "0" for x in range(size)) for y in range(size)]


def _format(grid) -> tuple[int, int]:
    size = len(grid)
    bit = lambda x, y: 1 if grid[y][x] else 0  # noqa: E731
    first = [bit(8, i) for i in range(6)] + [bit(8, 7), bit(8, 8), bit(7, 8)]
    first += [bit(14 - i, 8) for i in range(9, 15)]
    second = [bit(size - 1 - i, 8) for i in range(8)] + [bit(8, size - 15 + i) for i in range(8, 15)]
    for copy in (first, second):
        value = sum(b << i for i, b in enumerate(copy))
        for data in range(32):
            rem = data
            for _ in range(10):
                rem = (rem << 1) ^ ((rem >> 9) * 0x537)
            if ((data << 10 | rem) ^ 0x5412) == value:
                return ECC_BY_FORMAT[data >> 3], data & 7
    raise ValueError("format information unreadable")


def decode(rows: list[str], qrcodegen_path: Path) -> str:
    q = load_qrcodegen(qrcodegen_path)
    grid = [[c == "1" for c in row] for row in rows]
    size = len(grid)
    version = (size - 17) // 4
    if size != version * 4 + 17 or not 1 <= version <= 40 or any(len(r) != size for r in grid):
        raise ValueError("not a square QR grid")
    ordinal, mask = _format(grid)
    ecl = [q.QrCode.Ecc.LOW, q.QrCode.Ecc.MEDIUM, q.QrCode.Ecc.QUARTILE, q.QrCode.Ecc.HIGH][ordinal]
    # Function modules: geometry only (finders, timing, alignment, format, version areas).
    shell = q.QrCode.__new__(q.QrCode)
    shell._version, shell._size, shell._errcorlvl = version, size, ecl
    shell._modules = [[False] * size for _ in range(size)]
    shell._isfunction = [[False] * size for _ in range(size)]
    shell._draw_function_patterns()
    function = shell._isfunction
    bits = []
    for right in range(size - 1, 0, -2):
        if right <= 6:
            right -= 1
        for vert in range(size):
            for j in range(2):
                x = right - j
                upward = (right + 1) & 2 == 0
                y = (size - 1 - vert) if upward else vert
                if not function[y][x]:
                    bits.append(grid[y][x] ^ (MASKS[mask](x, y) == 0))
    raw = q.QrCode._get_num_raw_data_modules(version) // 8
    codewords = [int("".join("1" if b else "0" for b in bits[i * 8 : i * 8 + 8]), 2) for i in range(raw)]
    blocks_n = q.QrCode._NUM_ERROR_CORRECTION_BLOCKS[ordinal][version]
    ecc_len = q.QrCode._ECC_CODEWORDS_PER_BLOCK[ordinal][version]
    short_n = blocks_n - raw % blocks_n
    short_len = raw // blocks_n
    lengths = [short_len - ecc_len + (0 if i < short_n else 1) for i in range(blocks_n)]
    blocks = [[] for _ in range(blocks_n)]
    index = 0
    for i in range(max(lengths)):
        for j in range(blocks_n):
            if i < lengths[j]:
                blocks[j].append(codewords[index])
                index += 1
    data = [c for block in blocks for c in block]
    stream = "".join(f"{c:08b}" for c in data)
    if stream[:4] != "0100":
        raise ValueError("not a byte-mode symbol")
    count_bits = 8 if version < 10 else 16
    count = int(stream[4 : 4 + count_bits], 2)
    start = 4 + count_bits
    payload = bytes(int(stream[start + 8 * i : start + 8 * i + 8], 2) for i in range(count))
    return payload.decode("utf-8")
