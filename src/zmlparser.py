# Copyright (C) 2018-2026 by xcentaurix
# License: GNU General Public License v3.0


# The parser of ZAML (.zml/.zmlinc), and what the converter (zml2xml.py) and the expansion of the constructs (zmlexpand.py)
# share. ZAML is written in the syntax of YAML, of which a skin needs only a part: block mappings and lists, flow lists and
# mappings, quoted and bare scalars, "|" blocks and comments on lines of their own. This is a hand-rolled parser for exactly
# that, not a general YAML implementation, on purpose: it needs nothing beyond what ships with Python (the box has no more),
# like xmlinc.py's own XML parser.
#
# A quoted and a bare scalar both parse to a Python str: the distinction is gone after parsing.


# The include of ZAML is "include"; the compiler knows it as <xmlinc>, the name it has always had in the XML (and that a source
# still may use).
INCLUDE_TAGS = {"include", "xmlinc"}


ESCAPES = {"\\": "\\", '"': '"', "n": "\n", "t": "\t", "r": "\r"}


def unescapeString(text):
    """Inverse of xml2zml.py's zmlScalar(): turns \\\\, \\", \\n, \\t, \\r
    back into their literal characters. Without this, a quoted scalar that
    came from multi-line source text (e.g. a <convert> body xml2zml.py
    couldn't match to the domain schema) round-trips as a single escaped
    line but gets read back with the backslash sequences still literal,
    corrupting the reconstructed Python/XML content."""
    result = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n and text[i + 1] in ESCAPES:
            result.append(ESCAPES[text[i + 1]])
            i += 2
            continue
        result.append(ch)
        i += 1
    return "".join(result)


class HexInt(int):
    """An int parsed from a bare "0x..." scalar - carries that forward
    so pyVal() renders it back as hex source, the inverse of xml2zml.py's
    HexInt (see that file for why: preserve whichever base the original
    Python literal actually used, not a key-name guess)."""


class Commented:
    """Wraps a parsed sequence item together with a standalone comment line
    that preceded it in the source, if any, and the (1-based) line the item
    starts on."""

    def __init__(self, value, comment=None, line=None):
        self.value = value
        self.comment = comment
        self.line = line


class ZmlParser():
    """Reads the syntax of ZAML: the part of YAML a skin needs."""
    def __init__(self, text):
        # entry = (indent, content, is_comment, rest, tabbed): indent counts the leading SPACES only; rest is the line
        # from there on, exactly as written (a tab and a "#" stay), which is what a "|" block scalar needs - the
        # Python of an <applet> indents with tabs and has comment lines of its own; tabbed says that tabs are part
        # of the leading whitespace, which is only legal inside such a block scalar (see parseDocument)
        # and line is the 1-based line number in the source, which the --marks output points back to
        self.entries = []
        blank = []   # the whitespace-only lines since the last entry: only a block scalar keeps them
        for lineno, raw in enumerate(text.split("\n"), 1):
            raw = raw.rstrip("\r")
            stripped = raw.rstrip()
            if not stripped.strip():
                blank.append(raw)
                continue
            tabbed = "\t" in stripped[:len(stripped) - len(stripped.lstrip(" \t"))]
            indent = len(stripped) - len(stripped.lstrip(" "))
            content = stripped.strip()
            is_comment = content.startswith("#")
            self.entries.append((indent, content[1:].strip() if is_comment else content, is_comment, raw[indent:], tabbed, blank, lineno))
            blank = []
        self.pos = 0
        self.root_line = None
        self.scalar_entries = set()   # the entries that are the content of a block scalar

    def peek(self):
        return self.entries[self.pos] if self.pos < len(self.entries) else None

    def parseDocument(self):
        self.root_line = next((e[6] for e in self.entries if not e[2]), None)   # where the root element starts
        document = self.parseBlock(0)
        for i, entry in enumerate(self.entries):
            if entry[4] and i not in self.scalar_entries:
                print("ERROR: tab used for indentation - indentation must be spaces")
        return document

    def parseBlock(self, indent):
        i = self.pos
        while i < len(self.entries) and self.entries[i][2]:  # skip leading comments
            i += 1
        first = self.entries[i] if i < len(self.entries) else None
        if first is None or first[0] < indent:
            return None
        if first[1].startswith("- "):
            return self.parseSequence(indent)
        return self.parseMapping(indent)

    def parseSequence(self, indent):
        result = []
        pending_comment = None
        while True:
            e = self.peek()
            if e is None or e[0] != indent:
                break
            _, content, is_comment = e[:3]
            if is_comment:
                pending_comment = content
                self.pos += 1
                continue
            if not content.startswith("- "):
                break
            self.pos += 1
            value = self.parseSequenceItem(content[2:], indent + 2)
            result.append(Commented(value, pending_comment, e[6]))
            pending_comment = None
        return result

    def parseSequenceItem(self, first_line, item_indent):
        if not first_line:
            return self.parseBlock(item_indent)
        # A quoted string or flow list/dict is always a self-contained
        # scalar, even if its own content happens to contain a literal ":"
        # (e.g. a "var:" binding string like "ih := 70") - only bare,
        # unquoted "key: value" text is actually this item's own inline
        # mapping shorthand.
        if first_line.startswith(('"', "[", "{")) or ":" not in first_line:
            return self.parseScalar(first_line)
        node = {}
        self.parseInlineKey(node, first_line, item_indent)
        while True:
            e = self.peek()
            if e is None or e[0] != item_indent or e[1].startswith("- "):
                break
            if e[2]:
                self.pos += 1  # skip stray comments between an item's own keys
                continue
            self.pos += 1
            self.parseInlineKey(node, e[1], item_indent)
        return node

    def parseMapping(self, indent):
        node = {}
        while True:
            e = self.peek()
            if e is None or e[0] != indent:
                break
            _, content, is_comment = e[:3]
            if is_comment:
                self.pos += 1  # standalone comments before/between keys aren't tracked
                continue
            if content.startswith("- "):
                break
            self.pos += 1
            self.parseInlineKey(node, content, indent)
        return node

    def parseInlineKey(self, node, line, indent):
        key, _, rest = line.partition(":")
        key = key.strip()
        rest = rest.strip()
        if rest == "|":
            node[key] = self.parseBlockScalar(indent + 2)
        elif rest == "":
            node[key] = self.parseBlock(indent + 2)
        else:
            node[key] = self.parseScalar(rest)

    def parseBlockScalar(self, indent):
        # e[1] is that line's content with ALL its own leading whitespace
        # already stripped (same tokenization every other line gets) - e[0]
        # is the leading-space count that got stripped, so re-adding
        # e[0]-indent spaces recovers exactly how much further than the
        # block's own baseline that line was indented, not just the bare
        # dedented text every other parseX() here works with.
        lines = []
        while True:
            e = self.peek()
            if e is None or e[0] < indent:
                break
            self.scalar_entries.add(self.pos)
            self.pos += 1
            lines.extend(line[indent:] for line in e[5])   # whitespace-only lines inside the block (not the trailing ones)
            lines.append(" " * (e[0] - indent) + e[3])
        return "\n".join(lines)

    def parseScalar(self, text):
        if text.startswith('"') and text.endswith('"'):
            return unescapeString(text[1:-1])
        if text.startswith("[") and text.endswith("]"):
            return [self.parseScalar(item) for item in splitFlowItems(text[1:-1])]
        if text.startswith("{") and text.endswith("}"):
            result = {}
            for item in splitFlowItems(text[1:-1]):
                k, _, v = item.partition(":")
                result[k.strip()] = self.parseScalar(v.strip())
            return result
        low = text.lower()
        if low == "true":
            return True
        if low == "false":
            return False
        if low in {"null", "~"}:
            return None
        try:
            return HexInt(text, 16) if low.startswith("0x") else int(text)
        except ValueError:
            pass
        try:
            return float(text)
        except ValueError:
            pass
        return text  # bare scalar - stays a plain str, see module docstring


def splitFlowItems(inner):
    inner = inner.strip()
    if not inner:
        return []
    items = []
    depth = 0
    in_quote = False
    current = ""
    for ch in inner:
        if ch == '"':
            in_quote = not in_quote
            current += ch
        elif ch in "[{" and not in_quote:
            depth += 1
            current += ch
        elif ch in "]}" and not in_quote:
            depth -= 1
            current += ch
        elif ch == "," and depth == 0 and not in_quote:
            items.append(current.strip())
            current = ""
        else:
            current += ch
    if current.strip():
        items.append(current.strip())
    return items
