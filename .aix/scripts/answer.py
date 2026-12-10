"""Leaf: one question to the person at the keyboard. No input at all is no answer: Windows reports its empty device
(NUL) as a terminal, so a command run from a script or with `< NUL` would otherwise ask and stop with EOFError."""


def ask(question: str, default=""):
    """The answer typed, stripped; default when there is no input to read."""
    try:
        return input(question).strip()
    except EOFError:
        print()
        return default
