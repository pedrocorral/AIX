"""Leaf: C# text with everything that is not code neutralised, position by position (same length, same lines).

`mask(text)` keeps the code and blanks the rest, so that a brace, a quote or a keyword that survives is code:
- a comment keeps its marker (`//`, `///`, `/*`, `*/`) and loses its text;
- a string keeps its two quotes and loses its text, whatever its form: regular, verbatim (`@"a ""b"" c"`), raw
  (`\"\"\"...\"\"\"`, any number of quotes); one that spans lines becomes `""` and blanks; a character literal
  keeps its two single quotes;
- an interpolated string (`$"..."`, `$@"..."`, `$$\"\"\"...\"\"\"`) becomes `""` followed by its holes, each hole
  written as `(code)`: what a hole computes is code, its format (`{x:N2}`) is not;
- a preprocessor line is blanked, and so is every `#else` / `#elif` branch up to its `#endif`: one branch of a
  conditional is read, the first, which keeps the braces balanced."""
import re

_NEXT = re.compile(r"//|/\*|[$@]*\"|'|^[ \t]*#", re.M)
_NEXT_IN_HOLE = re.compile(r"//|/\*|[$@]*\"|'|::|[(\[{}\]):]")
_CHAR = re.compile(r"'(?:\\.[^'\n]{0,8}|[^'\\\n])'")
_REGULAR = re.compile(r"(?:\\.|[^\"\\\n])*\"?")
_VERBATIM = re.compile(r"(?:\"\"|[^\"])*\"?")
_IN_REGULAR = re.compile(r"\\.|\{+|\"|\n")
_IN_VERBATIM = re.compile(r"\"\"|\{+|\"")
_CONDITIONAL = re.compile(r"^[ \t]*#[ \t]*(if|endif)\b", re.M)
_DIRECTIVE = re.compile(r"[ \t]*#[ \t]*(\w*)")
_QUOTES = re.compile('"+')


class _Mask:
    def __init__(self, text: str):
        self.text, self.out = text, list(text)

    def blank(self, start: int, end: int):
        for k in range(start, min(end, len(self.out))):
            if self.out[k] not in "\r\n":
                self.out[k] = " "

    def code(self, i: int, hole: int = 0) -> int:
        """Code from `i`: the whole text, or one hole of an interpolated string up to its closing brace (returned)."""
        rx, depth = (_NEXT_IN_HOLE if hole else _NEXT), 0
        while True:
            m = rx.search(self.text, i)
            if not m:
                return len(self.text)
            tok = m.group(0)
            skip = self._skipper(tok)
            if skip:
                i = skip(m.start(), tok)
                continue
            i = m.end()
            depth += (tok in "([{") - (tok in ")]}")
            if depth < 0:
                return m.start()
            if tok == ":" and depth == 0:
                return self._format(m.start())

    def _skipper(self, tok: str):
        """What reads past a token that opens something that is not code; None for a bracket or a colon."""
        if tok.endswith('"'):
            return self._string
        if tok.endswith("#"):
            return self._directive
        return {"//": self._line_comment, "/*": self._block_comment, "'": self._char}.get(tok)

    def _format(self, start: int) -> int:
        """`{total:N2}`: the format of a hole is text; the hole's closing brace is returned."""
        end = self.text.find("}", start)
        end = len(self.text) if end < 0 else end
        self.blank(start, end)
        return end

    def _eol(self, i: int) -> int:
        end = self.text.find("\n", i)
        return len(self.text) if end < 0 else end

    def _line_comment(self, start: int, _tok: str) -> int:
        end, k = self._eol(start), start
        while k < end and self.text[k] == "/":
            k += 1
        self.blank(k, end)
        return end

    def _block_comment(self, start: int, _tok: str) -> int:
        close = self.text.find("*/", start + 2)
        end = len(self.text) if close < 0 else close
        k = start + 2
        while k < end and self.text[k] == "*":
            k += 1
        self.blank(k, end)
        return min(end + 2, len(self.text))

    def _char(self, start: int, _tok: str) -> int:
        m = _CHAR.match(self.text, start)
        if not m:
            return start + 1
        self.blank(start + 1, m.end() - 1)
        return m.end()

    def _directive(self, start: int, _tok: str) -> int:
        end = self._eol(start)
        if _DIRECTIVE.match(self.text, start).group(1) in ("else", "elif"):
            end = self._endif(end)
        self.blank(start, end)
        return end

    def _endif(self, i: int) -> int:
        """End of the `#endif` line that closes the conditional whose `#else` or `#elif` is just before `i`."""
        depth = 0
        for m in _CONDITIONAL.finditer(self.text, i):
            depth += 1 if m.group(1) == "if" else -1
            if depth < 0:
                return self._eol(m.start())
        return len(self.text)

    # ---- strings ------------------------------------------------------------------------------------------------

    def _string(self, start: int, tok: str) -> int:
        """Any string literal starting at `start`, `tok` being its prefix and first quote: the index after it."""
        first = start + len(tok) - 1
        quotes = _QUOTES.match(self.text, first).end() - first
        raw = quotes >= 3 and "@" not in tok
        body = first + (quotes if raw else 1)
        if "$" in tok:
            return self._interpolated(start, body, _raw_rx(quotes) if raw else _IN_VERBATIM if "@" in tok else _IN_REGULAR, tok.count("$") if raw else 0)
        end = self._plain_end(body, quotes if raw else 0, "@" in tok)
        self.blank(start, end)
        self.out[first] = self.out[self._closing(start, first, end)] = '"'
        return end

    def _closing(self, start: int, first: int, end: int) -> int:
        """Where the closing quote is written: in place, or beside the opening one for a string over several lines
        (a reader of one line at a time must not pair the quotes of two strings): after it, or before it when the
        line ends there (`@"` then a new line)."""
        if "\n" not in self.text[first:end]:
            return end - 1
        return first + 1 if self.text[first + 1] not in "\r\n" else max(first - 1, start)

    def _plain_end(self, body: int, raw_quotes: int, verbatim: bool) -> int:
        """Index after the closing quote of a string without holes whose text starts at `body`."""
        if raw_quotes:
            m = re.compile('"{%d,}' % raw_quotes).search(self.text, body)
            return m.end() if m else len(self.text)
        return (_VERBATIM if verbatim else _REGULAR).match(self.text, body).end()

    def _interpolated(self, start: int, body: int, rx, raw_dollars: int) -> int:
        """`""` then the holes as `(code)`: the text between the holes is blanked once they are known."""
        end, holes = self._holes(body, rx, raw_dollars)
        for a, b in zip([start] + [h[1] for h in holes], [h[0] for h in holes] + [end]):
            self.blank(a, b)
        self.out[start] = self.out[start + 1] = '"'
        return end

    def _holes(self, body: int, rx, raw_dollars: int) -> tuple:
        """(index after the string, the (start, end) of each hole) for an interpolated string whose text starts at `body`."""
        i, holes, width = body, [], raw_dollars or 1
        while True:
            m = rx.search(self.text, i)
            if not m:
                return len(self.text), holes
            tok, i = m.group(0), m.end()
            if _closes(tok, raw_dollars):
                return i, holes
            if tok[0] == "{" and _opens_hole(len(tok), raw_dollars):
                holes.append((i - width, self._hole(i - width, width)))
                i = holes[-1][1]

    def _hole(self, start: int, width: int) -> int:
        """One hole whose `width` opening braces start at `start`: `(`, its code, `)`; the index after it."""
        close = self.code(start + width, hole=width)
        self.blank(start, start + width)
        self.blank(close, close + width)
        if close < len(self.out):
            self.out[start], self.out[close] = "(", ")"
        return min(close + width, len(self.text))


def _opens_hole(braces: int, raw_dollars: int) -> bool:
    """A run of `{`: in a raw string as many as the `$` signs open a hole; elsewhere `{{` is a literal brace."""
    return braces >= raw_dollars if raw_dollars else braces % 2 == 1


def _closes(tok: str, raw_dollars: int) -> bool:
    """The quotes that end the string (`""` inside a verbatim one is a quote of the text), or the end of the line."""
    return tok == "\n" or (tok[0] == '"' and (raw_dollars > 0 or len(tok) == 1))


def _raw_rx(quotes: int):
    return re.compile('"{%d,}|\\{+' % quotes)


def mask(text: str) -> str:
    """The C# text with comments, strings, character literals and preprocessor lines neutralised (module docstring)."""
    m = _Mask(text.replace("\ufeff", " "))   # the byte order mark Visual Studio writes is no code
    m.code(0)
    return "".join(m.out)
