// All text goes through textContent, so nothing from a document or a model can become markup.

const SVG = "http://www.w3.org/2000/svg";

export function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (name === "on") {
      for (const [event, handler] of Object.entries(value)) node.addEventListener(event, handler);
    } else if (name === "class") node.className = value;
    else if (name in node && typeof value !== "string") node[name] = value;
    else node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...children.flat().filter((child) => child !== null && child !== undefined && child !== false));
  return node;
}

const ICONS = {
  previous: "M15 5l-7 7 7 7",
  next: "M9 5l7 7-7 7",
  minus: "M5 12h14",
  plus: "M5 12h14M12 5v14",
  text: "M5 6h14M5 10h14M5 14h14M5 18h8",
  close: "M6 6l12 12M18 6L6 18",
  theme: "M12 4a8 8 0 1 0 0 16zM12 4a8 8 0 0 1 0 16",
  settings: "M4 8h9M17 8h3M4 16h3M11 16h9M15 5.5v5M9 13.5v5",
};

export function icon(name) {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(SVG, "path");
  path.setAttribute("d", ICONS[name]);
  svg.append(path);
  return svg;
}

export function svg(tag, attributes = {}) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  return node;
}

/** Replaces the children, but keeps the keyboard focus on the control in the same place. */
export function redraw(parent, ...children) {
  const controls = () => [...parent.querySelectorAll("a, button, input, textarea, summary")];
  const at = controls().indexOf(document.activeElement);
  parent.replaceChildren(...children);
  if (at >= 0) controls()[at]?.focus({ preventScroll: true });
}

/** "Are you sure" in place, under the thing that would be deleted. */
export function confirmRow(question, yes, no, onYes, onNo) {
  return h(
    "div",
    { class: "confirm", role: "group", "aria-label": question },
    h("span", {}, question),
    h("button", { class: "act small", type: "button", on: { click: onYes } }, yes),
    h("button", { class: "act small", type: "button", on: { click: onNo } }, no),
  );
}

export function announce(text) {
  document.getElementById("live").textContent = text;
}
