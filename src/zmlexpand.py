# Copyright (C) 2018-2026 by xcentaurix
# License: GNU General Public License v3.0


# Expands the constructs of ZAML - the "for" loop, the tables and boxes, the lists and pagers (see below) - into the
# plain elements zml2xml.py writes as XML. This is a line-based
# text expander, not a general-purpose implementation, deliberately -
# it only ever needs to find one specific block shape and copy/substitute
# its lines, so it doesn't need (and shouldn't pull in) a real parser.
# A table is found the same way, but has to know what its cells hold:
# its block is read with zmlparser.py's ZmlParser and written back out.
#
# Syntax:
#   - for:
#       var: "$i"
#       range: [0, 5]
#       body:
#         - xmlinc:
#             file: "screenpart_PrimeCell"
#             index: "$i"
#             position: "$i*$screen_width/6,0"
#
# "var" names the token exactly as it's written in body ("$i", with the
# $), rather than a separate bare name you'd have to mentally re-prefix -
# what you declare is what you'll see used below it. The $/quotes are
# optional (plain "var: i" still works) so existing files aren't broken.
#
# A loop iterates over either "range: [start, end]" (inclusive, numeric)
# or "values: [a, b, c]" (a literal list, iterated in order, duplicates
# allowed) - exactly one of the two, never both. Values may be quoted
# ("text1") or bare (text1); quotes are stripped, same as "var".
#
# expands into one copy of body per iteration, spliced in place of the
# single "for" list item at the same indentation, with every occurrence
# of $i in each copy replaced by that iteration's value (the range
# number, or the literal value text) as plain text - the same "$var
# embeds in a literal" convention xmlinc itself uses (e.g. "list$i"), so
# nothing downstream needs to know a loop produced the result. Nesting
# works: an inner "for" inside a "body" is left untouched during the
# outer loop's own pass (its lines are just copied and $-substituted
# like any other body line) and gets expanded on the next pass over the
# whole file.
#
# A malformed "for" item (missing var/range/body) is left in the output
# untouched rather than silently dropped, so a typo fails loudly further
# down the pipeline (zml2xml/xmlinc won't recognize "for:") instead of
# quietly vanishing.
#
# TABLES
#
# ZAML's second construct lays elements out in rows and columns, the way the tables of the other markup languages do: the
# <table>/<tr>/<td> of HTML (colspan, rowspan, cellspacing), the column specification of LaTeX's tabular, the "*" widths of
# XAML's Grid. The table computes where every cell is; what is in a cell is placed relative to it:
#
#   - table:
#       position: "$x,$y"          # the top left corner of the table (default "0,0")
#       width: "$width"            # the width of the table: only needed with a "*" column
#       height: "$height"          # the height of the table: only needed with a "*" row
#       columns: [85, "*", 60]     # the column widths: a number or a formula, "*" the rest ("2*" twice as much of it)
#       rows: [45, 45, "*"]        # the row heights, the same way; rows beyond the list have the height of its last entry
#       spacing: "8,4"             # the space between the columns and between the rows ("8": both)
#       body:
#         - row:
#             - cell:
#                 children:
#                   - widget:
#                       name: "title"
#                       font: "md_title_large"
#             - cell:
#                 colspan: 2         # over two columns (and the space between them)
#                 children:
#                   - widget:
#                       name: "info"
#                       position: "center,4"
#                       size: "200,e-8"
#         - row:
#             - cell: {}             # an empty cell
#
# Cells are filled in the order of HTML: from left to right, a cell skips the columns that a rowspan of a row above holds.
# A row with fewer cells than columns leaves the rest empty; more cells than columns is an error.
#
# What a cell holds (the elements in its "children", each one of them, not what they hold) is placed in the cell:
#   - position "a,b" is relative to the top left corner of the cell; without a position an element is in that corner.
#     A coordinate can also be "center" (centered in the cell, by the size of the element), "e" or "e-8" (from the end
#     of the cell: its width or height, minus 8), "c" or "c+4" (from its middle) - enigma2's own position keywords,
#     resolved against the cell. "center" alone centers in both directions.
#   - size "w,h": a coordinate can be "e"/"e-8" (the width or height of the cell, minus 8) or "50%" of it; without a
#     size an element fills the cell. An <xmlinc> gets no size it does not have (a part has its own params for that); its
#     width and height params are written like a size: "e" (the size of the cell), "e-8", "50%".
#     A list (a "list" below, or a widget with an itemHeight) without a size fills the width of the cell, and its height
#     rounded down to a whole number of rows (the itemHeight): no half row at the bottom. A list that is to have the whole
#     height of the cell anyway is given the size "e,e"; a list that is to show a number of rows (7*$list_item_height) is given
#     that size, or its cell that height. A list that is narrower than the cell has the size "e-175,fit": the width as given,
#     the height fitted.
#   - a table in a cell is placed the same way, and without width/height it gets the size of the cell.
# Elements that are not drawn (global, param, convert, ...) are left as they are.
#
# A table can also lay out the fields of a TemplatedMultiContent(Ex) template (the "fields" of a convert's "cell"): its
# cells then hold text/icon/progress fields, which get their position and size like an element (a "raw" field is left as
# it is). Note that "e"/"c" in such a field are the table's (from the end/middle of the table cell), not the ones of
# TemplatedMultiContentEx, and a formula that is not plain numbers is evaluated by Python when the list is drawn, where
# "/" gives a float, which a position or size of a template must not be: the table divides with "//", and a formula of
# your own in a template should too.
#
# The formulas are written out (e.g. "85+8+$width-85-60-2*8", which the compiler evaluates) and folded where they are plain
# numbers, so the result is plain elements that know nothing of tables. A table that can not be laid out (no
# columns, a "*" without a width, too many cells in a row) is reported and left in the output as it is, so it fails
# further down instead of vanishing, like a malformed "for". Tables are expanded after the "for" loops, so a loop can make
# the rows or the cells of a table, and a table can hold loops; comments inside a table are not kept.
#
# BOXES
#
# A vbox (hbox) is a stack: its items one below the other (side by side), without the rows and cells of a table.
#
#   - vbox:
#       position: "0,0"
#       width: "$width"
#       height: "$height"
#       padding: "8"               # "all", "left,right" or "left,right,top,bottom" (a table has it too)
#       spacing: 2                 # between neighbouring items
#       body:
#         - widget: {name: "title", height: 45}          # every item says its height (hbox: width), like a row of a table
#         - space: 12                                    # a gap of its own, instead of the spacing there
#         - cell: {height: "*", children: [...]}         # several elements in one place
#         - include: {file: "screenpart_Pager", height: 25, connection: "list"}
#
# An item fills the box in the other direction. An include is given the width and height of its place.
#
# PAGER
#
# A list with "pager: true" (a "list", or a widget with an itemHeight) is a whole number of rows high and has the page indicator
# (screenpart_Pager) below it, in its cell or box or, outside of one, in its own size. "pager" can also be a mapping: align
# ("center", the default: in the middle of what is left below the rows; "bottom"; "list": right under the last row), height (25),
# gap (2: the least between rows and indicator), maxPages.
#
# LISTS
#
# A list is a Listbox widget whose rows are drawn by a TemplatedMultiContent template, the row being a table:
#
#   - list:
#       source: "streams"                      # every key but item and converter is an attribute of the widget
#       position: "0,261"
#       size: "$width,7*$list_item_height"
#       itemCornerRadius: "$radius_item"
#       converter: "TemplatedMultiContent"     # the default; or COCTemplatedMultiContentEx, ...
#       item:
#         height: "$list_item_height"          # the height of a row (the itemHeight of the template), needed
#         width: "$width"                      # the width of a row: by default the width of the list's size, or - a list in the cell
#                                              # of a table, without a size - the width of the cell (and its height a whole number of rows)
#         padding: "$list_indent,$list_indent" # around the table: "all", "left,right" or "left,right,top,bottom"
#         fonts: ["md_body_medium"]            # by default the fonts that the fields name, in their order
#         scrollbarMode: "showNever"           # selectionEnabled, scrollbarMode, orientation, itemWidth, border, vars:
#                                              # the keys of the template (see zml2xml.py's fromDomainCell)
#         columns: [60, 310, "*", 32]          # the table of the row: columns, rows (by default one row, the whole
#         spacing: "10"                        # height), spacing and body, as above; its cells hold the fields
#         body:
#           - row:
#               - cell: {children: [{text: {font: "md_body_medium", flags: RT_HALIGN_RIGHT|RT_VALIGN_CENTER, value: 2}}]}
#               - ...
#               - cell: {children: [{icon: {position: "0,center", size: "32,32", flags: BT_SCALE, value: 6}}]}
#
# It becomes a <widget render="Listbox"> (render can be given) with a <convert> whose "cell" holds the fields of the table;
# a list item is expanded before the tables, so a "for" can make its rows or cells like in any other table.
#
# A list with several styles (the "templates" of TemplatedMultiContent: the source of the list says which one is drawn,
# "default" otherwise) has "items" instead of "item", a mapping of the style names to items like the one above, each with
# its own height, table, selectionEnabled, scrollbarMode and itemWidth; "base: name" takes everything from an item above that
# the item does not give itself (a style that differs only in selectionEnabled). The styles share one list of fonts: "fonts" of the
# list, by default the ones their fields name. It becomes a convert with "cells" (see zml2xml.py's fromDomainCells):
#
#   - list:
#       source: "streams"
#       size: "$width,7*$list_item_height"
#       fonts: ["md_body_medium", "md_body_small"]
#       items:
#         default: {height: "$list_item_height", selectionEnabled: true, columns: [60, "*"], body: [...]}
#         notselected: {base: "default", selectionEnabled: false}


import re
from zmlparser import ZmlParser, Commented, HexInt, INCLUDE_TAGS


FOR_ITEM_RE = re.compile(r'^(?P<indent>[ \t]*)-\s+for:\s*$')
VAR_LINE_RE = re.compile(r'^[ \t]+var:\s*"?\$?(\w+)"?\s*$')
RANGE_LINE_RE = re.compile(r'^[ \t]+range:\s*\[\s*(-?\d+)\s*,\s*(-?\d+)\s*\]\s*$')
VALUES_LINE_RE = re.compile(r'^[ \t]+values:\s*\[(?P<items>.*)\]\s*$')
BODY_LINE_RE = re.compile(r'^[ \t]+body:\s*$')


def indentLen(line):
    return len(line) - len(line.lstrip(" \t"))


def parseValuesList(itemsText):
    """Splits a "values: [a, "b", c]" payload into ["a", "b", "c"],
    stripping surrounding quotes per item (same convention as "var")."""
    values = []
    for part in itemsText.split(","):
        part = part.strip()
        if not part:
            continue
        if len(part) >= 2 and part[0] == part[-1] and part[0] in "'\"":
            part = part[1:-1]
        values.append(part)
    return values


def expandOnce(text, origins):
    """One pass over the file: expands every "for" item found at any
    indentation level, leaving everything else untouched. Returns
    (new_text, changed). origins, the source line of each line of text,
    becomes that of the new text."""
    lines = text.split("\n")
    out = []
    made = []   # the origin of each line of out
    changed = False
    i = 0
    n = len(lines)
    while i < n:
        m = FOR_ITEM_RE.match(lines[i])
        if not m:
            out.append(lines[i])
            made.append(origins[i])
            i += 1
            continue

        item_indent = m.group("indent")
        var_name = None
        var_range = None
        var_values = None
        body_lines = []
        body_origins = []
        in_body = False
        j = i + 1
        while j < n:
            raw = lines[j]
            if raw.strip() == "":
                if in_body:
                    body_lines.append(raw)
                    body_origins.append(origins[j])
                j += 1
                continue
            if indentLen(raw) <= len(item_indent):
                break
            if not in_body:
                mv = VAR_LINE_RE.match(raw)
                mr = RANGE_LINE_RE.match(raw)
                mvals = VALUES_LINE_RE.match(raw)
                mb = BODY_LINE_RE.match(raw)
                if mv:
                    var_name = mv.group(1)
                elif mr:
                    var_range = (int(mr.group(1)), int(mr.group(2)))
                elif mvals:
                    var_values = parseValuesList(mvals.group("items"))
                elif mb:
                    in_body = True
                j += 1
                continue
            body_lines.append(raw)
            body_origins.append(origins[j])
            j += 1

        # blank lines after the last line of the body (before the next item, or the end of the file) are not part of
        # it: they follow the last iteration once, instead of being repeated after every one
        trailing_blank = []
        trailing_origins = []
        while body_lines and body_lines[-1].strip() == "":
            trailing_blank.append(body_lines.pop())
            trailing_origins.append(body_origins.pop())

        if var_name is None or not body_lines or (var_range is None and not var_values):
            out.append(lines[i])
            made.append(origins[i])
            i += 1
            continue

        changed = True
        first_content = next(bl for bl in body_lines if bl.strip() != "")
        shift = indentLen(first_content) - len(item_indent)
        var_re = re.compile(r'\$' + re.escape(var_name) + r'(?![A-Za-z0-9_])')

        if var_values is not None:
            iter_values = var_values
        else:
            start, end = var_range
            iter_values = [str(v) for v in range(start, end + 1)]

        for value in iter_values:
            for bl, origin in zip(body_lines, body_origins):
                made.append(origin)
                if bl.strip() == "":
                    out.append("")
                    continue
                dedented = bl[shift:] if 0 < shift <= len(bl) else bl
                out.append(var_re.sub(lambda _m, v=value: v, dedented))
        out.extend(trailing_blank)
        made.extend(trailing_origins)

        i = j

    origins[:] = made
    return "\n".join(out), changed


BOX_TAGS = {"vbox", "hbox"}
LAYOUT_TAGS = {"table"} | BOX_TAGS
LAYOUT_ITEM_RE = re.compile(r'^(?P<indent>[ \t]*)-\s+(?:table|vbox|hbox):\s*$')
WIDGET_ITEM_RE = re.compile(r'^(?P<indent>[ \t]*)-\s+widget:')
PAGER_KEY_RE = re.compile(r'(^|[\s{,])pager:', re.M)
PAGER_PART = "screenpart_Pager"
STAR_RE = re.compile(r'^\s*(\d*)\s*\*\s*$')
NUMERIC_RE = re.compile(r'^[\d\s+\-*/().]+$')
# the elements that are not drawn: a cell leaves them as they are; and the "raw" field of a TemplatedMultiContent cell, which
# has its pos/size in the kwargs of its call
NOT_PLACED = {"global", "local", "param", "default", "defaults", "convert", "applet", "layout", "raw"}


class TableError(ValueError):
    pass


def term(value):
    """A part of a formula: a number or a single $name as it is, anything else in parentheses."""
    text = str(value).strip()
    if re.fullmatch(r'-?\d+|\$\w+', text):
        return text
    return f"({text})"


def fold(text):
    """A formula of plain numbers becomes its value (if that is a whole number), anything else stays a formula."""
    text = str(text).strip()
    if NUMERIC_RE.match(text):
        try:
            value = eval(text, {"__builtins__": {}}, {})  # pylint: disable=eval-used
        except (SyntaxError, ZeroDivisionError, TypeError):
            return text
        if float(value).is_integer():
            return str(int(value))
    return text


def plus(*parts):
    """The sum of the parts that are not 0, folded."""
    parts = [str(p).strip() for p in parts if str(p).strip() not in ("", "0", "+0", "-0")]
    if not parts:
        return "0"
    # a sum needs no parentheses around its parts: "a" and "-8" give "a-8", "a" and "$b-1" give "a+$b-1"
    return fold("".join(p if i == 0 or p[0] in "+-" else "+" + p for i, p in enumerate(parts)))


def splitPair(value):
    """ "a,b" -> ("a", "b"), split on the comma outside parentheses; one value is both."""
    text = str(value)
    depth = 0
    for i, ch in enumerate(text):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "," and depth == 0:
            return text[:i].strip(), text[i + 1:].strip()
    return text.strip(), text.strip()


def trackSizes(specs, total, gap, what):
    """The sizes of the columns (or rows): numbers and formulas as they are, the "*" ones share what is left of total."""
    stars = {}
    fixed = []
    for i, spec in enumerate(specs):
        m = STAR_RE.match(str(spec))
        if m:
            stars[i] = int(m.group(1) or 1)
        else:
            fixed.append(str(spec))
    if not stars:
        return [fold(str(s)) for s in specs]
    if total is None:
        raise TableError(f'a "*" in the {what} needs the {"width" if what == "columns" else "height"} of the table')
    rest = "-".join([term(total)] + [term(f) for f in fixed] + ([f"{len(specs) - 1}*{term(gap)}"] if len(specs) > 1 and str(gap) != "0" else []))
    weights = sum(stars.values())
    unit = f"({rest})//{weights}" if weights != 1 else rest
    return [fold(f"{stars[i]}*{term(unit)}" if stars[i] != 1 else unit) if i in stars else fold(str(spec)) for i, spec in enumerate(specs)]


def spanSize(sizes, start, span, gap):
    parts = list(sizes[start:start + span])
    if span > 1 and str(gap) != "0":
        parts.append(f"{span - 1}*{term(gap)}")
    return plus(*parts)


def offsets(sizes, gap):
    """Where each column (or row) starts: the sizes before it and a gap after each of them."""
    return [plus(*sizes[:i], *([f"{i}*{term(gap)}"] if i and str(gap) != "0" else [])) for i in range(len(sizes))]


def cellSizeComponent(comp, cell):
    """A size coordinate of an element in a cell: "e"/"e-8" from the size of the cell, "50%" of it, else as it is."""
    comp = str(comp).strip()
    if comp.startswith("e") and (len(comp) == 1 or comp[1] in "+-"):
        return plus(cell, comp[1:])
    m = re.fullmatch(r'(\d+(?:\.\d+)?)%', comp)
    if m:
        return fold(f"{term(cell)}*{m.group(1)}//100")
    return comp


def cellPosComponent(comp, origin, cell, size):
    """A position coordinate of an element in a cell, from the origin of the cell (see the module docstring)."""
    comp = str(comp).strip()
    if comp == "center":
        return plus(origin, f"({term(cell)}-{term(size)})//2") if size is not None else origin
    if comp.startswith("e") and (len(comp) == 1 or comp[1] in "+-"):
        return plus(origin, cell, comp[1:])
    if comp.startswith("c") and (len(comp) == 1 or comp[1] in "+-"):
        return plus(origin, f"{term(cell)}//2", comp[1:])
    return plus(origin, comp)


# The width of a list without a size is not known when its rows are made (the table of a row needs it for its "*" columns): the
# rows are made with this variable as the width, which the cell that places the list replaces by its own width (substituteListWidth).
# A list that no cell places is left with it: the compiler reports it as a variable that is not defined.
LIST_WIDTH = "$__list_width"


def substituteListWidth(value, width):
    """*value* (a parsed element) with LIST_WIDTH replaced by *width* everywhere in it."""
    if isinstance(value, Commented):
        return Commented(substituteListWidth(value.value, width), value.comment, value.line)
    if isinstance(value, dict):
        return {k: substituteListWidth(v, width) for k, v in value.items()}
    if isinstance(value, list):
        return [substituteListWidth(v, width) for v in value]
    if isinstance(value, str) and LIST_WIDTH in value:
        return value.replace(LIST_WIDTH, term(width))
    return value


def listItemHeight(tag, body):
    """The height of a row of a list that a cell holds (a widget with an itemHeight of its own, or the Listbox that a "list"
    made, the itemHeight of the cell of its template - of the default style if it has several), None for anything else and
    for a list that lies down (orientation): its rows are as wide as they are high."""
    if tag != "widget" or not isinstance(body, dict) or "orientation" in body:
        return None
    height = body.get("itemHeight")
    if height is None and str(body.get("render", "")) == "Listbox":
        for child in items(body.get("children")):
            ctag, convert = unwrapItem(child)
            if ctag != "convert" or not isinstance(convert, dict):
                continue
            cell = convert.get("cell")
            if cell is None and isinstance(convert.get("cells"), dict):
                cell = convert["cells"].get("default")
            if isinstance(cell, dict):
                height = cell.get("itemHeight")
                break
    height = str(height).strip() if height is not None else ""
    return height if height and height != "0" and (height.isdigit() or "$" in height) else None


def placeInCell(tag, body, x, y, w, h):
    """The element tag/body of a cell at x,y with the size w,h: its position (and size) in the coordinates of the table."""
    if tag in NOT_PLACED:
        return body
    body = dict(body) if isinstance(body, dict) else {}
    sw = sh = None
    if tag in LAYOUT_TAGS:
        body.setdefault("width", w)
        body.setdefault("height", h)
        sw, sh = body["width"], body["height"]
    elif "size" in body:
        a, b = splitPair(body["size"])
        sw = cellSizeComponent(a, w)
        if b == "fit":   # the height of a list: the cell's, rounded down to a whole number of rows (the width as it is given)
            rows = listItemHeight(tag, body)
            if rows is None:
                raise TableError('"fit" is the height of a list (a "list" or a widget with an itemHeight)')
            sh = fold(f"{term(h)}//{term(rows)}*{term(rows)}")
        else:
            sh = cellSizeComponent(b, h)
        body["size"] = f"{sw},{sh}"
    elif tag not in INCLUDE_TAGS:
        sw, sh = w, h
        rows = listItemHeight(tag, body)
        if rows is not None:   # a list: its rows are as wide as the cell, a whole number of them high
            sh = fold(f"{term(h)}//{term(rows)}*{term(rows)}")
            body = substituteListWidth(body, w)
        body["size"] = f"{sw},{sh}"
    else:
        # a part: its width/height params (if it has them) can be given like a size, "e" being the size of the cell
        if "width" in body:
            body["width"] = cellSizeComponent(body["width"], w)
        if "height" in body:
            body["height"] = cellSizeComponent(body["height"], h)
        sw, sh = body.get("width"), body.get("height")
    position = str(body.pop("position", "0,0")).strip()
    if position == "center":
        position = "center,center"
    a, b = splitPair(position)
    body["position"] = f"{cellPosComponent(a, x, w, sw)},{cellPosComponent(b, y, h, sh)}"
    if "size" in body:
        body["size"] = body.pop("size")   # position before size, as the skins write them
    return body


def items(value):
    """The items of a block sequence (a list of Commented), whatever form an empty one has."""
    if not value:
        return []
    return value if isinstance(value, list) else [value]


def plainList(value):
    """A list of values, written short ([85, "*"]) or long (one "- 85" a line, which the parser gives as Commented items)."""
    if not isinstance(value, list):
        return value
    return [v.value if isinstance(v, Commented) else v for v in value]


def unwrapItem(item):
    value = item.value if isinstance(item, Commented) else item
    if not isinstance(value, dict) or len(value) != 1:
        raise TableError(f"expected a single element, got {value!r}")
    return next(iter(value.items()))


# Called by layoutTable with the geometry of every table it lays out, if set (zmltables.py draws the tables with it):
# tableHook(table, geometry) returns the elements to add to the ones of the cells (a list of Commented). geometry is a dict:
# x, y (the table's position), widths, heights, xs, ys (the column/row sizes and offsets, formulas), gx, gy (the spacing),
# width, height (the whole table), cells: a list of (row, column, rowspan, colspan, x, y, w, h, cell) of the cells.
tableHook = None


def layoutTable(table):
    """The elements of the cells of a table, placed: a list of Commented({tag: body})."""
    if not isinstance(table, dict):
        raise TableError("a table needs columns, rows and a body")
    columns = plainList(table.get("columns"))
    rows = plainList(table.get("rows"))
    if not isinstance(columns, list) or not columns:
        raise TableError("columns: [width, ...] is missing")
    if not isinstance(rows, list) or not rows:
        raise TableError("rows: [height, ...] is missing")
    gx, gy = splitPair(table.get("spacing", 0))
    tx, ty = splitPair(table.get("position", "0,0"))
    width, height = table.get("width"), table.get("height")
    if "padding" in table:
        left, right, top, bottom = padding4(table["padding"])
        tx, ty = plus(tx, left), plus(ty, top)
        width = plus(width, f"-{term(left)}", f"-{term(right)}") if width is not None else None
        height = plus(height, f"-{term(top)}", f"-{term(bottom)}") if height is not None else None
    body = items(table.get("body"))
    rowSpecs = list(rows) + [rows[-1]] * max(0, len(body) - len(rows))
    widths = trackSizes(columns, width, gx, "columns")
    heights = trackSizes(rowSpecs, height, gy, "rows")
    xs, ys = offsets(widths, gx), offsets(heights, gy)
    held = set()   # (row, column) of the slots that a cell of a row above holds with its rowspan
    result = []
    cellGeometry = []
    for r, rowItem in enumerate(body):
        tag, cells = unwrapItem(rowItem)
        if tag != "row":
            raise TableError(f"row {r + 1}: expected a row, got {tag}")
        c = 0
        for cellItem in items(cells):
            tag, cell = unwrapItem(cellItem)
            if tag != "cell":
                raise TableError(f"row {r + 1}: expected a cell, got {tag}")
            cell = cell if isinstance(cell, dict) else {}
            while (r, c) in held:
                c += 1
            colspan, rowspan = int(cell.get("colspan", 1)), int(cell.get("rowspan", 1))
            if c + colspan > len(widths):
                raise TableError(f"row {r + 1}: the cells need more than the {len(widths)} columns")
            if r + rowspan > len(heights):
                raise TableError(f"row {r + 1}: a rowspan of {rowspan} goes beyond the last row")
            for rr in range(r, r + rowspan):
                for cc in range(c, c + colspan):
                    held.add((rr, cc))
            x, y = plus(tx, xs[c]), plus(ty, ys[r])
            w, h = spanSize(widths, c, colspan, gx), spanSize(heights, r, rowspan, gy)
            cellGeometry.append((r, c, rowspan, colspan, x, y, w, h, cell))
            for child in items(cell.get("children")):
                ctag, cbody = unwrapItem(child)
                comment = child.comment if isinstance(child, Commented) else None
                parts = splitPager(ctag, cbody, w, h) if ctag == "widget" and isinstance(cbody, dict) and "pager" in cbody else [(ctag, cbody)]
                for ptag, pbody in parts:
                    result.append(Commented({ptag: placeInCell(ptag, pbody, x, y, w, h)}, comment, getattr(child, "line", None)))
                    comment = None
            c += colspan
    if tableHook is not None:
        result.extend(tableHook(table, {
            "x": tx, "y": ty, "widths": widths, "heights": heights, "xs": xs, "ys": ys, "gx": gx, "gy": gy,
            "width": spanSize(widths, 0, len(widths), gx), "height": spanSize(heights, 0, len(heights), gy),
            "cells": cellGeometry}))
    return result


def boxTable(tag, box):
    """The table that a vbox (hbox) is: one column (row) whose rows (columns) are its items, the spacing and the spaces
    empty rows (columns) between them."""
    if not isinstance(box, dict):
        raise TableError(f"a {tag} needs a body")
    unknown = set(box) - {"position", "width", "height", "padding", "spacing", "body", "__line"}
    if unknown:
        raise TableError(f"a {tag} has no {', '.join(sorted(unknown))}")
    main, cross = ("height", "width") if tag == "vbox" else ("width", "height")
    spacing = str(box.get("spacing", 0)).strip()
    sizes, cells = [], []
    previous = False   # the item before is an element, not a space: the spacing goes between it and the next one
    for item in items(box.get("body")):
        itag, body = unwrapItem(item)
        comment = item.comment if isinstance(item, Commented) else None
        if itag == "space":
            sizes.append(body)
            cells.append(Commented({"cell": {}}, comment))
            previous = False
            continue
        if previous and spacing != "0":
            sizes.append(spacing)
            cells.append(Commented({"cell": {}}))
        previous = True
        if not isinstance(body, dict):
            raise TableError(f"{tag}: {itag} is not a mapping")
        body = dict(body)
        if main not in body:
            raise TableError(f'{tag}: every item needs its {main} (a number, a formula or "*"), {itag} has none')
        sizes.append(body.pop(main))
        if itag == "cell":
            cells.append(Commented({"cell": body}, comment))
            continue
        if itag in INCLUDE_TAGS:   # a part is given the size of its place
            body[main] = "e"
            body.setdefault(cross, "e")
        elif itag not in LAYOUT_TAGS and cross in body:   # an element narrower than the box
            size = [body.pop(cross), "fit" if listItemHeight(itag, body) is not None else "e"]
            body["size"] = ",".join(str(v) for v in (size if tag == "vbox" else reversed(size)))
        cells.append(Commented({"cell": {"children": [Commented({itag: body}, comment, getattr(item, "line", None))]}}))
    if tag == "vbox":
        table = {"columns": ["*"], "rows": sizes, "body": [Commented({"row": [cell]}, cell.comment) for cell in cells]}
    else:
        table = {"columns": sizes, "rows": ["*"], "body": [Commented({"row": cells})]}
    table.update({key: box[key] for key in ("position", "width", "height", "padding", "__line") if key in box})
    return table


def layout(tag, value):
    """The elements of a table or a box, placed."""
    return layoutTable(value if tag == "table" else boxTable(tag, value))


def splitPager(tag, body, w, h):
    """A list with "pager": [(tag, body) of the list, a whole number of rows high, and of the include of the page indicator],
    both in the coordinates of the space the list is in: the cell of a table or box of the size w x h, or, with w None,
    the list's own size."""
    body = dict(body)
    options = body.pop("pager")
    if options is False:
        return [(tag, body)]
    options = {} if options is True else options
    if not isinstance(options, dict) or set(options) - {"align", "height", "gap", "maxPages"}:
        raise TableError("pager: true, or a mapping of align, height, gap, maxPages")
    rows = listItemHeight(tag, body)
    if rows is None:
        raise TableError("a pager needs a list with a known row height (the height of its item, or an itemHeight)")
    connection = body.get("name") or body.get("source")
    if not connection:
        raise TableError("a pager needs a list with a name or a source")
    sw, sh = splitPair(body["size"]) if "size" in body else ("e", "e")
    x, y = splitPair(body.get("position", "0,0"))
    if any(re.match(r"(center|[ec](?![\w(])|.*%)", str(v)) for v in (x, y)):
        raise TableError("a list with a pager is placed by numbers, not by center, e, c or %")
    if w is None:
        if "size" not in body or any(re.match(r"(fit$|e(?![\w(])|.*%)", v) for v in (sw, sh)):
            raise TableError("a pager needs a cell or box that places the list, or a size of the list")
    else:
        sw = cellSizeComponent(sw, w)
        sh = h if sh == "fit" else cellSizeComponent(sh, h)
    height, gap = str(options.get("height", 25)), str(options.get("gap", 2))
    listHeight = fold(f"({term(sh)}-{term(height)}-{term(gap)})//{term(rows)}*{term(rows)}")
    align = str(options.get("align", "center"))
    if align == "center":
        offset = plus(listHeight, f"({term(sh)}-{term(listHeight)}-{term(height)})//2")
    elif align == "bottom":
        offset = plus(sh, f"-{term(height)}")
    elif align == "list":
        offset = plus(listHeight, gap)
    else:
        raise TableError(f'pager: align is "center", "bottom" or "list", not {align}')
    body = substituteListWidth(body, sw)
    body["position"] = f"{x},{y}"
    body["size"] = f"{sw},{listHeight}"
    include = {"file": PAGER_PART, "position": f"{x},{plus(y, offset)}", "width": sw, "height": height, "connection": connection}
    if "maxPages" in options:
        include["pager_max_pages"] = str(options["maxPages"])
    return [(tag, body), ("include", include)]


def placePager(tag, value):
    """A widget with a pager that no table or box places: the list and its page indicator (None: this widget has none)."""
    if not isinstance(value, dict) or "pager" not in value:
        return None
    return [Commented({ptag: pbody}) for ptag, pbody in splitPager(tag, value, None, None)]


def zmlScalar(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, HexInt):
        return hex(value)
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return "[" + ", ".join(zmlScalar(v.value if isinstance(v, Commented) else v) for v in value) + "]"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{k}: {zmlScalar(v)}" for k, v in value.items()) + "}"
    text = str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\t", "\\t").replace("\r", "\\r")
    return f'"{text}"'


def sourceLines(value, origins, start):
    """Gives every item of a parsed block (value, whose first line is line *start* of the text, counted from 0) the line
    of the source it comes from instead of its line in the block."""
    if isinstance(value, Commented):
        if value.line is not None:
            value.line = origins[start + value.line - 1]
        sourceLines(value.value, origins, start)
    elif isinstance(value, dict):
        for v in value.values():
            sourceLines(v, origins, start)
    elif isinstance(value, list):
        for v in value:
            sourceLines(v, origins, start)


def emitMapping(mapping, indent, out, where=None):
    for key, value in mapping.items():
        if isinstance(value, list) and any(isinstance(v, Commented) for v in value):
            out.append(f"{indent}{key}:")
            emitSequence(value, indent + "  ", out, where)
        elif isinstance(value, dict) and value:
            out.append(f"{indent}{key}:")
            emitMapping(value, indent + "  ", out, where)
        elif isinstance(value, str) and "\n" in value:
            out.append(f"{indent}{key}: |")
            out.extend(f"{indent}  {line}" if line else "" for line in value.split("\n"))
        else:
            out.append(f"{indent}{key}: {zmlScalar(value)}")


def emitSequence(sequence, indent, out, where=None):
    """A block sequence: an element is "- tag:" with its attributes 4 deeper, like the skins write them. where, if given,
    gets for each line of out the source line of the innermost item it belongs to (None: of no item with a line)."""
    for item in sequence:
        first = len(out)
        value = item.value if isinstance(item, Commented) else item
        if isinstance(item, Commented) and item.comment:
            out.append(f"{indent}# {item.comment}")
        if isinstance(value, dict) and len(value) == 1 and isinstance(next(iter(value.values())), dict):
            tag, body = next(iter(value.items()))
            if body:
                out.append(f"{indent}- {tag}:")
                emitMapping(body, indent + "    ", out, where)
            else:
                out.append(f"{indent}- {tag}: {{}}")
        elif isinstance(value, dict) and value:
            start = len(out)   # after the comment of the item
            emitMapping(value, indent + "  ", out, where)
            out[start] = f"{indent}- " + out[start][len(indent) + 2:]
        else:
            out.append(f"{indent}- {zmlScalar(value)}")
        if where is not None:
            where.extend([None] * (len(out) - len(where)))
            line = getattr(item, "line", None)
            for k in range(first, len(out)):
                if where[k] is None:
                    where[k] = line


# the keys of a list's item that are the keys of the TemplatedMultiContent cell (see zml2xml.py's fromDomainCell), not of the table
CELL_KEYS = ("fonts", "selectionEnabled", "scrollbarMode", "orientation", "itemWidth", "border", "vars")
LIST_ITEM_RE = re.compile(r'^(?P<indent>[ \t]*)-\s+list:\s*$')


def padding4(value):
    """padding="a" (all sides), "left,right" or "left,right,top,bottom" - the way enigma2's service list templates write it."""
    parts = [p.strip() for p in str(value).split(",")] if value not in (None, "") else ["0"]
    if len(parts) == 1:
        parts = parts * 4
    elif len(parts) == 2:
        parts = parts + ["0", "0"]
    elif len(parts) != 4:
        raise TableError(f'padding "{value}": one, two or four values')
    return parts


def collectFonts(table, fonts):
    """The fonts of the text fields in the cells of a table (and of the tables in them), in order, each once."""
    for rowItem in items(table.get("body") if isinstance(table, dict) else None):
        _tag, cells = unwrapItem(rowItem)
        for cellItem in items(cells):
            _tag, cell = unwrapItem(cellItem)
            for child in items(cell.get("children") if isinstance(cell, dict) else None):
                tag, body = unwrapItem(child)
                if tag in LAYOUT_TAGS:
                    collectFonts(body if tag == "table" else boxTable(tag, body), fonts)
                elif isinstance(body, dict) and "font" in body and body["font"] not in fonts:
                    fonts.append(body["font"])
    return fonts


def buildCell(item, listWidth, name):
    """The TemplatedMultiContent cell of one item of a list (a row drawn by a table): (cell, the fonts its fields name)."""
    if not isinstance(item, dict):
        raise TableError(f"the item {name} of the list is not a mapping")
    item = dict(item)
    if "height" not in item:
        raise TableError(f"the item {name} of the list needs a height (the height of a row)")
    height = str(item.pop("height"))
    width = item.pop("width", listWidth)
    left, right, top, bottom = padding4(item.pop("padding", None))
    cell = {"itemHeight": int(height) if re.fullmatch(r"[0-9]+", height) else height}
    for key in CELL_KEYS:
        if key in item:
            cell[key] = item.pop(key)
    if "border" in cell and width is not None:
        cell["width"] = width   # the border is drawn over the whole item
    table = {"position": f"{left},{top}"}
    if width is not None:
        table["width"] = plus(width, f"-{term(left)}", f"-{term(right)}")
    table["height"] = plus(height, f"-{term(top)}", f"-{term(bottom)}")
    item.setdefault("rows", ["*"])
    table.update(item)   # columns, rows, spacing, body
    cell["fields"] = [Commented({"table": table})]
    return cell, collectFonts(table, [])


def buildList(spec):
    """A list: a Listbox widget whose rows are drawn by a TemplatedMultiContent template, the fields of which a table lays out;
    with "items" one template for each style (the "templates" of TemplatedMultiContent)."""
    if not isinstance(spec, dict) or ("item" in spec) == ("items" in spec):
        raise TableError("a list needs an item, or items (a mapping of styles to items)")
    spec = dict(spec)
    converter = spec.pop("converter", "TemplatedMultiContent")
    listWidth = splitPair(spec["size"])[0] if "size" in spec else LIST_WIDTH   # without a size: the width of the cell that places it
    # the template needs the list of its fonts (a field refers to one by its place in it): by default the ones its fields
    # name - zml2xml makes it from the fields itself only for fonts written as "Family;Size", not for the names of the skin
    if "item" in spec:
        listFonts = plainList(spec.pop("fonts", None))   # the fonts can be given to the list, as with items, or to the item
        cell, fonts = buildCell(spec.pop("item"), listWidth, "")
        if listFonts and "fonts" in cell:
            raise TableError("fonts are given to the list and to its item: give them once")
        if "fonts" not in cell and (listFonts or fonts):
            cell["fonts"] = [Commented(font) for font in (listFonts or fonts)]
        convert = {"type": converter, "cell": cell}
    else:
        items_ = spec.pop("items")
        if not isinstance(items_, dict) or "default" not in items_:
            raise TableError('items: a mapping of styles to items, with a "default" one')
        fonts = plainList(spec.pop("fonts", None))   # shared by the styles
        cells = {}
        named = []
        resolved = {}
        for name, item in items_.items():
            if isinstance(item, dict) and "base" in item:
                # base: an item above, of which this one takes everything it does not give itself
                base = str(item["base"])
                if base not in resolved:
                    raise TableError(f"the item {name}: its base {base} is not an item above it")
                item = {**resolved[base], **{k: v for k, v in item.items() if k != "base"}}
            resolved[name] = item
            cells[name], itemFonts = buildCell(item, listWidth, name)
            if "fonts" in cells[name]:
                raise TableError(f"the item {name}: the styles share their fonts, give them to the list (fonts)")
            named.extend(f for f in itemFonts if f not in named)
        convert = {"type": converter}
        if fonts or named:
            convert["fonts"] = [f if isinstance(f, Commented) else Commented(f) for f in (fonts or named)]
        convert["cells"] = cells
    widget = {"render": "Listbox"}
    widget.update(spec)
    widget["children"] = [Commented({"convert": convert})]
    return [Commented({"widget": widget})]


def expandBlocks(text, origins, itemRe, build, what, reported=None, needs=None):
    """One pass over the file: every item that itemRe finds ("- table:", "- list:") is replaced by what build() makes of it.
    Returns (new_text, changed). reported: the items already reported as wrong in an earlier pass (they are left as they
    are, and seen again). build(tag, value) returns the items to put in its place, or None to leave it as it is. needs: only
    the items whose text it matches are read. origins, the source line of each line of text, becomes that of the new text."""
    lines = text.split("\n")
    out = []
    new_origins = []
    changed = False
    i, n = 0, len(lines)
    while i < n:
        m = itemRe.match(lines[i])
        if not m:
            out.append(lines[i])
            new_origins.append(origins[i])
            i += 1
            continue
        indent = m.group("indent")
        j = i + 1
        while j < n and (lines[j].strip() == "" or indentLen(lines[j]) > len(indent)):
            j += 1
        while j > i + 1 and lines[j - 1].strip() == "":   # the blank lines after the item are not part of it
            j -= 1
        block = [line[len(indent):] if line.startswith(indent) else line.lstrip(" \t") for line in lines[i:j]]
        if needs is not None and not needs.search("\n".join(block)):
            out.append(lines[i])
            new_origins.append(origins[i])
            i += 1
            continue
        try:
            parsed = ZmlParser("\n".join(block)).parseDocument()
            sourceLines(parsed, origins, i)
            tag, value = unwrapItem(parsed[0])
            made = build(tag, value)
        except (ValueError, IndexError, TypeError) as err:   # (a TableError is a ValueError)
            key = "\n".join(block)
            if reported is None or key not in reported:
                print(f"ERROR: {what} at line {origins[i]}: {err} - left as it is")
                if reported is not None:
                    reported.add(key)
            out.extend(lines[i:j])
            new_origins.extend(origins[i:j])
            i = j
            continue
        if made is None:   # nothing to do here: go on with the lines inside
            out.append(lines[i])
            new_origins.append(origins[i])
            i += 1
            continue
        first, where = len(out), []
        emitted = []
        emitSequence(made, indent, emitted, where)
        out.extend(emitted)
        # a line of no item with a line of its own is one of the construct itself
        new_origins.extend(where[k - first] if where[k - first] is not None else origins[i] for k in range(first, len(out)))
        changed = True
        i = j
    origins[:] = new_origins
    return "\n".join(out), changed


def expandTables(text, origins, reported=None):
    """One pass: every "table", "vbox" and "hbox" item is replaced by the elements of its cells."""
    return expandBlocks(text, origins, LAYOUT_ITEM_RE, layout, "table or box", reported)


def expandPagers(text, origins, reported=None):
    """One pass: every widget that still has a "pager" (no table or box places it) is replaced by the list and its page indicator."""
    return expandBlocks(text, origins, WIDGET_ITEM_RE, placePager, "pager", reported, needs=PAGER_KEY_RE)


def expandLists(text, origins, reported=None):
    """One pass: every "list" item is replaced by its Listbox widget (with a table in its template, expanded afterwards)."""
    return expandBlocks(text, origins, LIST_ITEM_RE, lambda _tag, value: buildList(value), "list", reported)


def expand(text, origins=None):
    """The ZAML source text with its loops, lists, tables, boxes and pagers expanded. origins: a list that is filled with the
    source line (counted from 1) of each line of the result - where an element of it was written, for --marks."""
    origins = [] if origins is None else origins
    origins[:] = range(1, len(text.split("\n")) + 1)
    changed = True
    reported = set()
    while changed:
        text, changed = expandOnce(text, origins)
        if not changed:   # the loops first: they may make the rows or cells of a table, and a table may hold loops
            text, changed = expandLists(text, origins, reported)
        if not changed:   # then the lists, which make tables
            text, changed = expandTables(text, origins, reported)
        if not changed:   # then the pagers of the lists that nothing placed
            text, changed = expandPagers(text, origins, reported)
    return text
