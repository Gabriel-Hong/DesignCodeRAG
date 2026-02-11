"""Generate raccoon pixel art Rich markup — v4: R1 design (21 wide × 15 tall)."""

# Color palette
COLORS = {
    None:  None,
    "K":   "#1a1a1a",     # pupil / nose
    "M":   "#3d3028",     # eye mask
    "D":   "#6B5344",     # dark brown (ear outer)
    "B":   "#8B7355",     # border/outline
    "T":   "#C4A882",     # tan (main fur)
    "L":   "#DCCBB0",     # light (ear inner highlight)
    "C":   "#EDE3D4",     # cream (muzzle)
    "W":   "#FFFFFF",     # white (eye highlight, stripes)
}

_ = None
K, M, D, B, T, L, C, W = "K", "M", "D", "B", "T", "L", "C", "W"

# R1: 21 wide × 15 tall (center axis at col 10)
R = [
    #0  1  2  3  4  5  6  7  8  9 10 11 12 13 14 15 16 17 18 19 20
    [_, _, _, _, B, B, B, _, _, _, _, _, _, _, B, B, B, _, _, _, _],  # 0  ear tips
    [_, _, _, B, D, D, D, B, _, _, _, _, _, B, D, D, D, B, _, _, _],  # 1  ears
    [_, _, _, B, D, L, D, B, _, _, _, _, _, B, D, L, D, B, _, _, _],  # 2  ear inner
    [_, _, _, B, T, T, T, T, B, B, B, B, B, T, T, T, T, B, _, _, _],  # 3  forehead
    [_, _, _, B, T, T, T, W, T, T, T, T, T, W, T, T, T, B, _, _, _],  # 4  forehead stripes
    [_, _, B, T, M, M, M, W, M, M, L, M, M, W, M, M, M, T, B, _, _],  # 5  mask
    [_, _, B, M, M, W, W, K, K, M, T, M, K, K, W, W, M, M, B, _, _],  # 6  big eyes top
    [_, _, B, M, M, W, W, K, K, T, T, T, K, K, W, W, M, M, B, _, _],  # 7  big eyes bottom
    [_, _, B, T, M, M, M, M, T, T, T, T, T, M, M, M, M, T, B, _, _],  # 8  below mask
    [_, B, T, T, T, T, T, C, C, C, K, C, C, C, T, T, T, T, T, B, _],  # 9  nose (cheeks bulge)
    [_, B, T, T, T, T, T, T, C, C, C, C, C, T, T, T, T, T, T, B, _],  # 10 below nose
    [_, B, T, T, T, T, T, T, T, T, T, T, T, T, T, T, T, T, T, B, _],  # 11 max cheeks
    [_, _, B, T, T, T, T, T, T, T, T, T, T, T, T, T, T, T, B, _, _],  # 12 jaw
    [_, _, _, B, B, T, T, T, T, T, T, T, T, T, T, T, B, B, _, _, _],  # 13 jaw taper
    [_, _, _, _, _, B, B, B, B, B, B, B, B, B, B, B, _, _, _, _, _],  # 14 chin
]

WIDTH = 21

# Validate dimensions and symmetry
for i, row in enumerate(R):
    assert len(row) == WIDTH, f"Row {i} has {len(row)} cols, expected {WIDTH}"
for i, row in enumerate(R):
    for j in range(WIDTH // 2):
        assert row[j] == row[WIDTH - 1 - j], (
            f"Row {i} col {j}={row[j]} != col {WIDTH-1-j}={row[WIDTH-1-j]}"
        )

PAD = "      "  # 6 spaces


def make_line(top_row, bot_row):
    parts = []
    for t, b in zip(top_row, bot_row):
        tc, bc = COLORS[t], COLORS[b]
        if tc is None and bc is None:
            parts.append((" ", None))
        elif tc and bc is None:
            parts.append(("\u2580", tc))
        elif tc is None and bc:
            parts.append(("\u2584", bc))
        elif tc == bc:
            parts.append(("\u2588", tc))
        else:
            parts.append(("\u2580", f"{tc} on {bc}"))
    merged = []
    for char, color in parts:
        if merged and merged[-1][1] == color:
            merged[-1] = (merged[-1][0] + char, color)
        else:
            merged.append((char, color))
    result = PAD
    for chars, color in merged:
        result += chars if color is None else f"[{color}]{chars}[/]"
    return result


# 15 rows → pairs (0,1), (2,3), ..., (12,13), then row 14 alone
lines = []
for i in range(0, len(R) - 1, 2):
    lines.append(make_line(R[i], R[i + 1]))
# Last row (14) — only bottom half, use empty row as top
if len(R) % 2 == 1:
    empty_row = [None] * WIDTH
    lines.append(make_line(empty_row, R[-1]))

print("RACCOON_LINES: list[str] = [")
for line in lines:
    print(f'    "{line}",')
print("]")

print("\n--- Preview ---")
import re
for line in lines:
    print(re.sub(r'\[/?[^\]]*\]', '', line))
