# Copyright (C) 2018-2026 by xcentaurix
# License: GNU General Public License v3.0


# Draws the tables of a ZAML source (.zml/.zmlinc) as an SVG: every table, its rows and columns, and its cells as boxes, each
# labelled with its place (row, column) and the line it is written on in the source - to find a cell in the file, and the
# cell a line of the file is. Only the tables are drawn, not what is in the cells.
#
# The tables are laid out by zml2yml itself (its tableHook), so the drawing is the layout the skin gets: the source is
# expanded with a marker element added for every table, row, column and cell, compiled like yml2svg does it (the includes
# of the source, the shared definitions of Common: fonts, radii, frames, lists, globals ...) and the markers are drawn.
# The tables in the template of a ZAML list are not drawn.
#
# usage: zmltables.py -i <source .zml/.zmlinc> -o <dst .svg> [--size WxH] [-c commondir] [--srcdir dir]

import argparse
import os
import re
import subprocess
import sys
import tempfile

import zml2yml
import xml2svg
from FileUtils import readFile, writeFile
from yml2xml import Commented
from xmlinc import Element

MARK = "zt:"   # the name of a marker element: zt:<kind>:<fields separated by ":">, numbers only (the compiler evaluates
               # an attribute with a formula in it); a size is the one of the marker's box
INCLUDES = ("fonts", "colors", "radii", "frames", "lists", "screenpart_globals", "globals", "display_globals")
TABLE_RE = re.compile(r'^(?P<indent>[ \t]*)-\s+table:\s*$')
ROW_RE = re.compile(r'^(?P<indent>[ \t]*)-\s+row:\s*$')
CELL_RE = re.compile(r'^(?P<indent>[ \t]*)-\s+cell:\s*$')
FLOW_CELL_RE = re.compile(r'^(?P<head>[ \t]*-\s+cell:\s*)\{(?P<body>.*)\}\s*$')
LIST_RE = re.compile(r'^(?P<indent>[ \t]*)-\s+list:\s*$')
# the colours of the tables by their depth (a table in a cell of another one is one deeper)
TABLE_COLORS = ["#1f5fbf", "#c0392b", "#1e8449", "#8e44ad", "#b9770e"]
FONT_W = 6.6   # the width of a character of the labels (monospace, 11 px)


def annotate(text):
    """The source with the line of every table and cell in it (a key __line of the table/cell, which layoutTable
    leaves alone), and {line of a table: [line of each of its rows]}. Not the tables in a list (their cells are the
    fields of a template)."""
    out, rowLines = [], {}
    tables = []      # (indent, line) of the tables the current line is in
    listIndent = None
    for number, line in enumerate(text.split("\n"), 1):
        indent = len(line) - len(line.lstrip(" \t"))
        if line.strip() and listIndent is not None and indent <= listIndent:
            listIndent = None
        if listIndent is not None or not line.strip():
            out.append(line)
            continue
        while tables and indent <= tables[-1][0]:
            tables.pop()
        if LIST_RE.match(line):
            listIndent = indent
            out.append(line)
            continue
        m = TABLE_RE.match(line)
        if m:
            tables.append((indent, number))
            rowLines[number] = []
            out.append(line)
            out.append(m.group("indent") + "    __line: " + str(number))
            continue
        if ROW_RE.match(line) and tables:
            rowLines[tables[-1][1]].append(number)
        m = CELL_RE.match(line)
        if m:
            out.append(line)
            out.append(m.group("indent") + "    __line: " + str(number))
            continue
        m = FLOW_CELL_RE.match(line)
        if m:
            body = m.group("body").strip()
            out.append(f'{m.group("head")}{{__line: {number}{", " + body if body else ""}}}')
            continue
        out.append(line)
    return "\n".join(out), rowLines


def marker(name, x, y, w, h):
    return Commented({"eLabel": {"name": MARK + name, "position": f"{x},{y}", "size": f"{w},{h}"}})


def makeHook(rowLines):
    def hook(table, g):
        line = table.get("__line")
        if line is None:      # a table of a list template, or one a loop made
            return []
        line = int(line)
        rows = rowLines.get(line, [])
        tx, ty = g["x"], g["y"]
        made = [marker(f'table:{line}:{len(g["widths"])}:{len(g["heights"])}', tx, ty, g["width"], g["height"])]
        for c, (cx, cw) in enumerate(zip(g["xs"], g["widths"])):
            made.append(marker(f"column:{line}:{c + 1}", zml2yml.plus(tx, cx), ty, cw, g["height"]))
        for r, (ry, rh) in enumerate(zip(g["ys"], g["heights"])):
            rowLine = rows[r] if r < len(rows) else ""
            made.append(marker(f"row:{line}:{r + 1}:{rowLine}", tx, zml2yml.plus(ty, ry), g["width"], rh))
        for r, c, rowspan, colspan, x, y, w, h, cell in g["cells"]:
            made.append(marker(f'cell:{line}:{r + 1}:{c + 1}:{rowspan}:{colspan}:{cell.get("__line", "")}', x, y, w, h))
        return made
    return hook


def compileMarkers(yml, srcdir, commondir, size):
    """The marker elements of the expanded source, compiled (numbers), and the size of the canvas."""
    with tempfile.TemporaryDirectory() as tmp:
        ymlFile = os.path.join(tmp, "source.ymlinc")
        xmlFile = os.path.join(tmp, "source.xmlinc")
        writeFile(ymlFile, yml)
        here = os.path.dirname(os.path.abspath(__file__))
        subprocess.run([sys.executable, os.path.join(here, "yml2xml.py"), "-i", ymlFile, "-o", xmlFile], check=True,
                       stdout=subprocess.DEVNULL)
        # the shared definitions first (Common/src/skin/<skin>, the common dir of the build), the source's own after them: it wins
        cmndir = os.path.join(commondir, os.path.basename(os.path.abspath(srcdir))) if commondir else srcdir
        includes = []
        incdirs = [srcdir] if os.path.normcase(os.path.abspath(cmndir)) == os.path.normcase(os.path.abspath(srcdir)) else [cmndir, srcdir]
        for n, incdir in enumerate(incdirs):
            for name in INCLUDES:
                if os.path.isfile(os.path.join(incdir, name + ".xmlinc")):
                    includes.append(os.path.join(incdir, name + ".xmlinc"))
                elif os.path.isfile(os.path.join(incdir, name + ".ymlinc")):
                    converted = os.path.join(tmp, f"{n}_{name}.xmlinc")
                    subprocess.run([sys.executable, os.path.join(here, "yml2xml.py"), "-i", os.path.join(incdir, name + ".ymlinc"),
                                    "-o", converted], check=True, stdout=subprocess.DEVNULL)
                    includes.append(converted)
        parsed, _colors = xml2svg.compileSource(xmlFile, cmndir, includes, size, srcdir)
    nodes = parsed if isinstance(parsed, list) else [parsed]
    canvas = None
    found = []

    def collect(nodes):
        for node in nodes:
            if not isinstance(node, Element):
                continue
            name = node.attrs.get("name", "")
            if name.startswith(MARK):
                found.append(node)
            elif node.children and node.tag != "screen":
                collect(node.children)
    for node in nodes:
        if isinstance(node, Element) and node.tag == "screen":
            dims = node.attrs.get("size") or node.attrs.get("resolution")
            if dims and re.fullmatch(r"\d+,\d+", dims):
                canvas = tuple(int(v) for v in dims.split(","))
            collect(node.children or [])
    collect([n for n in nodes if not (isinstance(n, Element) and n.tag == "screen")])
    return found, canvas


def box(node):
    x, y = (int(float(v)) for v in node.attrs["position"].split(","))
    w, h = (int(float(v)) for v in node.attrs["size"].split(","))
    return x, y, w, h


def text(x, y, label, color="#000000", size=11, anchor="start", bold=False):
    weight = ' font-weight="bold"' if bold else ""
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" text-anchor="{anchor}"{weight}>'
            f'{xml2svg.escapeXml(label)}</text>')


def render(markers, canvas, title):
    tables, rows, columns, cells = {}, [], [], []
    for node in markers:
        kind, *fields = node.attrs["name"][len(MARK):].split(":")
        entry = (fields, box(node))
        if kind == "table":
            tables[fields[0]] = entry
        elif kind == "row":
            rows.append(entry)
        elif kind == "column":
            columns.append(entry)
        elif kind == "cell":
            cells.append(entry)

    def depth(line):
        x, y, w, h = tables[line][1]
        return sum(1 for other, (_f, (ox, oy, ow, oh)) in tables.items()
                   if other != line and ox <= x and oy <= y and x + w <= ox + ow and y + h <= oy + oh)
    color = {line: TABLE_COLORS[depth(line) % len(TABLE_COLORS)] for line in tables}

    w, h = canvas
    margin, left, header = 24, 80, 40   # left: room for the labels of the rows (r12 345) of a table at the left edge
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w + left + margin}" height="{h + 2 * margin + header}" '
           f'viewBox="0 0 {w + left + margin} {h + 2 * margin + header}" font-family="monospace">',
           f'<rect x="0" y="0" width="{w + left + margin}" height="{h + 2 * margin + header}" fill="#f4f4f4"/>',
           text(margin, 26, f"{title} ({w}x{h}) - tables, rows (r), columns (c), cells: the numbers are the lines of the source",
                "#111111", 14, bold=True),
           f'<g transform="translate({left},{margin + header})">',
           f'<rect x="0" y="0" width="{w}" height="{h}" fill="#ffffff" stroke="#999999"/>']
    labels = []
    # the rows and columns as bands, every second one tinted
    for fields, (x, y, bw, bh) in rows:
        line, r, rowLine = fields
        if int(r) % 2 == 0:
            out.append(f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" fill="{color[line]}" fill-opacity="0.06"/>')
        out.append(f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" fill="none" stroke="{color[line]}" stroke-opacity="0.35" '
                   f'stroke-dasharray="4 3"><title>table line {line}: row {r} (height {bh}){", line " + rowLine if rowLine else ""}</title></rect>')
        if bh >= 10:
            labels.append(text(x - 3, y + min(bh, 22) - 4 if bh < 22 else y + 13, f"r{r}" + (f" {rowLine}" if rowLine else ""),
                               color[line], 10, "end"))
    for fields, (x, y, bw, bh) in columns:
        line, c = fields
        if int(c) % 2 == 0:
            out.append(f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" fill="{color[line]}" fill-opacity="0.06"/>')
        out.append(f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" fill="none" stroke="{color[line]}" stroke-opacity="0.35" '
                   f'stroke-dasharray="4 3"><title>table line {line}: column {c} (width {bw})</title></rect>')
        label = f"c{c}"
        if bw >= len(label) * FONT_W:
            labels.append(text(x + bw / 2, y - 3, label, color[line], 10, "middle"))
    # the cells, each with its place and its line
    for fields, (x, y, bw, bh) in cells:
        line, r, c, rowspan, colspan, cellLine = fields
        span = (f" {rowspan}x{colspan}" if rowspan != "1" or colspan != "1" else "")
        out.append(f'<rect x="{x}" y="{y}" width="{max(bw, 1)}" height="{max(bh, 1)}" fill="none" stroke="{color[line]}" stroke-width="1.5">'
                   f'<title>table line {line}: row {r}, column {c}{", spans " + rowspan + " rows x " + colspan + " columns" if span else ""}'
                   f'{", line " + cellLine if cellLine else ""} ({bw}x{bh})</title></rect>')
        for label in (f"r{r}c{c}{span} {cellLine}".strip(), cellLine, ""):
            if label and len(label) * FONT_W + 6 <= bw and bh >= 14:
                labels.append(text(x + 3, y + 12, label, color[line], 11, bold=True))
                break
    # the tables, with their line, on top
    for line, (fields, (x, y, bw, bh)) in tables.items():
        _line, ncols, nrows = fields
        out.append(f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" fill="none" stroke="{color[line]}" stroke-width="3">'
                   f'<title>table line {line}: {ncols} columns, {nrows} rows ({bw}x{bh})</title></rect>')
        labels.append(text(x + bw, y - 3, f"table {line} ({ncols}x{nrows})", color[line], 11, "end", True))
    out.append('<g pointer-events="none" stroke="#ffffff" stroke-width="3" stroke-opacity="0.85" stroke-linejoin="round" '
               'paint-order="stroke">')
    out.extend(labels)
    out.append("</g></g></svg>")
    return "\n".join(out) + "\n"


def parseArgs(argv):
    parser = argparse.ArgumentParser(prog="zmltables.py")
    parser.add_argument("-i", dest="src", required=True, help="source .zml/.zmlinc file")
    parser.add_argument("-o", dest="dst", required=True, help="output .svg file")
    parser.add_argument("--size", dest="size", help="WxH: the canvas, and $width/$height of a part (default: the size of its "
                        "screen, else 1920x1080)")
    parser.add_argument("-c", dest="common", help="the shared skin dir (Common/src/skin); default: next to SkinForge")
    parser.add_argument("--srcdir", dest="srcdir", help="the dir the includes of the source are looked up in (default: its own)")
    return parser.parse_args(argv)


def main(argv):
    args = parseArgs(argv)
    src = os.path.normpath(args.src)
    srcdir = os.path.normpath(args.srcdir or os.path.dirname(os.path.abspath(src)))
    commondir = args.common
    if commondir is None:
        guess = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "Common", "src", "skin")
        commondir = os.path.normpath(guess) if os.path.isdir(guess) else None
    annotated, rowLines = annotate(readFile(src))
    zml2yml.tableHook = makeHook(rowLines)
    try:
        yml = zml2yml.zml2yml(annotated)
    finally:
        zml2yml.tableHook = None
    if "__line:" in yml:   # a table that could not be laid out (reported by zml2yml) is left as it is
        yml = re.sub(r"^[ \t]*__line: \d+\n", "", yml, flags=re.M)
        yml = re.sub(r"\{__line: \d+(, )?", "{", yml)
    markers, canvas = compileMarkers(yml, srcdir, commondir, args.size)
    if args.size:
        canvas = tuple(int(v) for v in args.size.lower().split("x"))
    if not markers:
        print(f"no tables in {src}")
        return
    writeFile(args.dst, render(markers, canvas or (1920, 1080), os.path.basename(src)))
    print(f"wrote: {args.dst} ({sum(1 for m in markers if m.attrs['name'].startswith(MARK + 'table:'))} tables)")


if __name__ == "__main__":
    main(sys.argv[1:])
