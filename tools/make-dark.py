"""Generate the dark-mode copy of a diagram source.

usage: python3 tools/make-dark.py foo.src.html   # writes foo-dark.src.html

Only edit the light source; the dark one is derived from it by swapping colors.
Unknown colors are left as-is and reported, so add them to COLORS.
"""
import re
import sys
from pathlib import Path

# light -> dark. Background matches Material's slate scheme.
COLORS = {
    "#fff": "#1e2129", "#111": "#ececec", "#222": "#ececec", "#555": "#b4b8c2",
    "#666": "#9ea3ad", "#1f3b70": "#8fb4ff", "#b0461d": "#ff9e6e",
    "#e6f4ea": "#1d3527", "#3a9a5b": "#4fc47e", "#efe8fb": "#2c2443",
    "#7b57c9": "#a688f2", "#fdf1e3": "#3a2c1b", "#d9893a": "#eaa35c",
    "#7a8ca8": "#8697b5", "#444": "#c4c7ce", "#888": "#8a8f99",
    "#f6f6f6": "#272b36", "#bbb": "#4a4f5c",
}
# Plain text boxes were white; in dark mode they need to stand out from the page.
BOX_FIX = (".t{fill:#1e2129", ".t{fill:#262a36")

src = Path(sys.argv[1])
if not src.name.endswith(".src.html"):
    sys.exit("expected a *.src.html file")
unknown = set()

def swap(m):
    c = m.group(0).lower()
    if c not in COLORS:
        unknown.add(c)
    return COLORS.get(c, c)

out = re.sub(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b", swap, src.read_text())
out = out.replace(*BOX_FIX)
dst = src.with_name(src.name.replace(".src.html", "-dark.src.html"))
dst.write_text(out)
print(f"wrote {dst}")
if unknown:
    print("colors without a dark mapping:", ", ".join(sorted(unknown)), file=sys.stderr)
