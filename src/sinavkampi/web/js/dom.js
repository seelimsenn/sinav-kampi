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
  node.append(...children.flat(3).filter((child) => child !== null && child !== undefined && child !== false));
  return node;
}

const ICONS = {
  previous: "M15 5l-7 7 7 7",
  next: "M9 5l7 7-7 7",
  close: "M6 6l12 12M18 6L6 18",
  settings: "M4 8h9M17 8h3M4 16h3M11 16h9M15 5.5v5M9 13.5v5",
  up: "M5 15l7-7 7 7",
  sun: "M12 8a4 4 0 100 8 4 4 0 000-8zM12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M19.1 4.9L17 7M7 17l-2.1 2.1",
  moon: "M20 14.5A8.5 8.5 0 019.5 4a8.5 8.5 0 1010.5 10.5z",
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
  parent.replaceChildren(...children.flat(2).filter((c) => c !== null && c !== undefined && c !== false && c !== ""));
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
