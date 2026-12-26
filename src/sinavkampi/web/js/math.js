// Formulas arrive as trees of [tag, attributes, children or text] that the server has checked;
// they are built node by node, so nothing in them can become markup.

const MATHML = "http://www.w3.org/1998/Math/MathML";

export function math(tree) {
  const [tag, attributes, content] = tree;
  const node = document.createElementNS(MATHML, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (typeof content === "string") node.textContent = content;
  else node.append(...content.map(math));
  return node;
}

/** The formula, or its LaTeX as text when the server could not draw it. */
export function formula(item) {
  if (!item.tree) {
    const code = document.createElement("code");
    code.textContent = item.latex;
    return code;
  }
  return math(item.tree);
}
