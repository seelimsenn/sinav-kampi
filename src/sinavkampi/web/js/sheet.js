// A page of the note as it looks, with lines highlighted on it.
import { h } from "./dom.js";

export const pageImage = (docId, number, width = 1000) =>
  `/api/docs/${docId}/pages/${number}/image?w=${width}`;

/** `marks`: [{rects, key}] on this page; a key ties a highlight to a sentence. */
export function sheet({ src, ratio, marks = [], label }) {
  const node = h(
    "figure",
    { class: "sheet" },
    h("img", { src, alt: label }),
    marks.flatMap((mark) =>
      mark.rects.map((rect) => {
        const line = h("span", { class: "hl", "data-key": mark.key });
        line.style.left = `${rect.x * 100 - 0.4}%`;
        line.style.top = `${rect.y * 100}%`;
        line.style.width = `${rect.w * 100 + 0.8}%`;
        line.style.height = `${rect.h * 100}%`;
        return line;
      }),
    ),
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
