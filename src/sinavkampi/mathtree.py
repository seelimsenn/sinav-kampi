"""Turns a formula in LaTeX into a MathML tree that the page can build element by element.

The formula comes from a model that read an untrusted file, and the converter copies some of its
input through as it is. Nothing is therefore sent as markup: the converter's output is parsed and
only known elements and attributes survive into a tree of [tag, attributes, children or text].
"""

# ruff: noqa: SIM905  (long name lists read better as one string)

import re
from xml.etree import ElementTree  # the input is the converter's own output, without a DTD

from latex2mathml.converter import convert

MAX_LATEX = 400
MAX_NODES = 250

_TAGS = frozenset(
    """math mrow mi mn mo mtext mspace msup msub msubsup mfrac msqrt mroot mtable mtr mtd
    munder mover munderover mstyle mpadded""".split()
)
_LEAVES = frozenset(("mi", "mn", "mo", "mtext", "mspace"))
_ATTRIBUTES = frozenset(
    """linethickness displaystyle mathvariant stretchy columnalign accent accentunder fence
    separator lspace rspace width movablelimits largeop symmetric minsize maxsize""".split()
)


class _Refused(ValueError):
    pass


# What a sentence holds that should be typeset: $...$, and the plain forms a model or a note
# writes without the signs: P(B | A), E(X), B1, Bn.
_IN_TEXT = re.compile(
    r"\$(?P<latex>[^$]{1,200})\$"
    r"|(?<![\w\\])(?P<call>(?:P|E|F|Var)\([^()$]{1,60}\))"
    # Bare "n" only after a consonant: "En", "In", "An" and "On" are words.
    r"|(?<![\w\\])(?P<base>[A-Z])_?(?P<sub>\d{1,2}|(?<=_)[nij]|(?<=[B-DF-HJ-NP-TV-Z])n)(?!\w)"
)
_PLAIN = str.maketrans({"|": r" \mid ", "λ": r"\lambda ", "≤": r"\le ", "≥": r"\ge "})


# Signs a model writes as LaTeX commands in the middle of a sentence, without dollar signs.
_BARE = re.compile(r"\\(cdot|times|dots|ldots|mid|le|ge|approx)(?![a-z])")
_SIGNS = {
    "cdot": "·",
    "times": "×",
    "dots": "…",
    "ldots": "…",
    "mid": "|",
    "le": "≤",
    "ge": "≥",
    "approx": "≈",
}


def _words(text: str) -> str:
    return _BARE.sub(lambda found: _SIGNS[found[1]], text)


def inline(text: str) -> list | None:
    """The sentence as strings and formula trees in reading order, or None if it has no
    formula."""
    parts: list = []
    end = 0
    for found in _IN_TEXT.finditer(text):
        if latex := found["latex"]:
            source = latex
        elif call := found["call"]:
            source = call.translate(_PLAIN).replace("Var(", r"\mathrm{Var}(")
        else:
            source = f"{found['base']}_{{{found['sub']}}}"
        tree = from_latex(source, display="inline")
        if tree is None and not found["latex"]:
            continue
        parts.append(_words(text[end : found.start()]))
        parts.append(tree if tree is not None else found["latex"])
        end = found.end()
    if not end and not _BARE.search(text):
        return None
    parts.append(_words(text[end:]))
    return [part for part in parts if part != ""]


def from_latex(latex: str, display: str = "block") -> list | None:
    """The tree of a formula, or None when it cannot be drawn safely: show it as text then."""
    latex = latex.strip().strip("$").strip()
    if not latex or len(latex) > MAX_LATEX:
        return None
    try:
        root = ElementTree.fromstring(convert(latex, display="block"))
        tree = _tree(root, [MAX_NODES])
        if _DECIMAL_COMMA.search(latex):
            _join_decimals(tree)
        tree[1]["display"] = display
        return tree
    except Exception:  # the converter fails in many ways on a malformed formula
        return None


_DECIMAL_COMMA = re.compile(r"\d,\d")  # written without a space: 0,5 and not (1, 2)


def _join_decimals(node: list) -> None:
    """A number with a decimal comma as one number: the converter sets the comma apart."""
    tag, _, children = node
    if tag in _LEAVES:
        return
    joined: list = []
    for child in children:
        _join_decimals(child)
        if (
            child[0] == "mn"
            and len(joined) >= 2
            and joined[-1][0] == "mo"
            and joined[-1][2] == ","
            and joined[-2][0] == "mn"
        ):
            joined.pop()
            joined[-1] = ["mn", joined[-1][1], f"{joined[-1][2]},{child[2]}"]
        else:
            joined.append(child)
    node[2] = joined


def _tree(node: ElementTree.Element, budget: list[int]) -> list:
    budget[0] -= 1
    tag = node.tag.rsplit("}", 1)[-1]
    if tag not in _TAGS or budget[0] < 0:
        raise _Refused
    attributes = {k: v for k, v in node.attrib.items() if k in _ATTRIBUTES}
    if tag == "math":
        attributes = {"display": "block"}
    if tag in _LEAVES:
        if len(node):
            raise _Refused
        return [tag, attributes, (node.text or "").replace("\xa0", " ")]
    return [tag, attributes, [_tree(child, budget) for child in node]]
