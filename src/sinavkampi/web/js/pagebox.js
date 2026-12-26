// A page of the note over the current screen, with the source line highlighted.
import { h, icon } from "./dom.js";
import { t } from "./i18n.js";
import { pageImage, sheet } from "./sheet.js";

export function openPage(docId, sheets, evidence) {
  const info = sheets[evidence.page - 1];
  const picture = sheet({
    src: pageImage(docId, evidence.page, 1400),
    ratio: info.ratio,
    marks: [{ key: 0, rects: evidence.rects ?? [] }],
    label: t("page", evidence.page),
  });
  for (const line of picture.querySelectorAll(".hl")) line.classList.add("on");
  const box = h(
    "dialog",
    { class: "pagebox", "aria-label": t("page", evidence.page), on: { close: () => box.remove() } },
    h(
      "div",
      { class: "pagebox-bar" },
      h("span", {}, t("page", evidence.page)),
      h("button", { class: "icon", type: "button", "aria-label": t("closePage"), on: { click: () => box.close() } }, icon("close")),
    ),
    picture,
  );
  box.addEventListener("click", (event) => event.target === box && box.close());
  document.body.append(box);
  box.showModal();
}
