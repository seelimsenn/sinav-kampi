// A page of the note as it looks, with lines highlighted on it.
import { h } from "./dom.js";

export const pageImage = (docId, number, width = 1000) =>
  `/api/docs/${docId}/pages/${number}/image?w=${width}`;

// A marked line of the page. It is seen only when it also has the class "on".
function line(rect, attributes) {
  const node = h("span", { class: "hl", ...attributes });
  node.style.left = `${rect.x * 100 - 0.4}%`;
  node.style.top = `${rect.y * 100}%`;
  node.style.width = `${rect.w * 100 + 0.8}%`;
  node.style.height = `${rect.h * 100}%`;
  return node;
}

/** Lights these places of a sheet, in place of what was lit before. */
export function light(sheetNode, rects) {
  for (const old of sheetNode.querySelectorAll(".hl.lit")) old.remove();
  sheetNode.append(...rects.map((rect) => line(rect, { class: "hl on lit" })));
}

/** `marks`: [{rects, key}] on this page; a key ties a highlight to a paragraph. */
export function sheet({ src, ratio, marks = [], label }) {
  const node = h(
    "figure",
    { class: "sheet" },
    h("img", { src, alt: label }),
    marks.flatMap((mark) => mark.rects.map((rect) => line(rect, { "data-key": mark.key }))),
  );
  node.style.aspectRatio = ratio;
  node.style.setProperty("--ratio", ratio);
  return node;
}

export const loaded = (node) =>
  node
    .querySelector("img")
    .decode()
    .catch(() => {});
