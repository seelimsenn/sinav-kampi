"""Turns a formula in LaTeX into a MathML tree that the page can build element by element.

The formula comes from a model that read an untrusted file, and the converter copies some of its
input through as it is. Nothing is therefore sent as markup: the converter's output is parsed and
only known elements and attributes survive into a tree of [tag, attributes, children or text].
"""

# ruff: noqa: SIM905  (long name lists read better as one string)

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


def from_latex(latex: str) -> list | None:
    """The tree of a formula, or None when it cannot be drawn safely: show it as text then."""
    latex = latex.strip().strip("$").strip()
    if not latex or len(latex) > MAX_LATEX:
        return None
    try:
        root = ElementTree.fromstring(convert(latex, display="block"))
        return _tree(root, [MAX_NODES])
    except Exception:  # the converter fails in many ways on a malformed formula
        return None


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
