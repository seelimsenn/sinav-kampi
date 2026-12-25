import * as api from "./api.js";
import { announce, confirmRow, h, icon, redraw } from "./dom.js";
import { errorText, t } from "./i18n.js";

const POLL_MS = 700;

export class LibraryView {
  constructor({ go, report }) {
    Object.assign(this, { go, report, docs: [], confirming: null, closed: false });
  }

  async open(main) {
    this.main = main;
    // A file dropped anywhere would otherwise make the browser leave the app.
    this.drag = new AbortController();
    const listen = (type, handler) => addEventListener(type, handler, { signal: this.drag.signal });
    listen("dragover", (event) => (event.preventDefault(), this.sheet?.classList.add("over")));
    listen("dragleave", (event) => event.relatedTarget || this.sheet?.classList.remove("over"));
    listen("drop", (event) => {
      event.preventDefault();
      this.sheet?.classList.remove("over");
      const [file] = event.dataTransfer.files;
      if (file) this.upload(file);
    });
    this.docs = await api.get("/docs");
    if (this.closed) return;
    this.draw();
    this.watch();
  }

  close() {
    this.closed = true;
    clearTimeout(this.timer);
    this.drag?.abort();
  }

  relabel() {
    this.draw();
  }

  draw() {
    this.shelf = h("section", { class: "shelf", "aria-labelledby": "shelf-title" });
    this.main.replaceChildren(h("div", { class: "library" }, this.openSheet(), this.shelf));
    this.shownOnce = true;
    this.placeHeadlineFlag();
    this.drawShelf();
  }

  openSheet() {
    const [before, filmed] = t("openTitle");
    const picker = h("input", {
      type: "file",
      accept: "application/pdf,.pdf",
      class: "unseen",
      tabindex: "-1",
      "aria-hidden": "true",
      on: { change: () => picker.files[0] && this.upload(picker.files[0]) },
    });
    this.sheet = h(
      "section",
      // The headline's flag is pulled once, not again on a language switch.
      { class: this.shownOnce ? "sheet open-sheet seen" : "sheet open-sheet" },
      h("h1", {}, before, h("span", { class: "filmed" }, filmed)),
      h("p", {}, t("openText")),
      h(
        "div",
        { class: "row" },
        h("button", { class: "act main", type: "button", on: { click: () => picker.click() } }, t("choosePdf")),
        h("button", { class: "act", type: "button", on: { click: () => this.openSample() } }, t("openSample")),
        picker,
      ),
      h("p", { class: "quiet drop-hint" }, t("dropHint")),
    );
    return this.sheet;
  }

  // The film over the headline word is one flag: it runs to the sheet's edge and sticks out.
  placeHeadlineFlag() {
    const place = () => {
      const word = this.sheet.querySelector(".filmed");
      if (!word) return;
      const sheet = this.sheet.getBoundingClientRect();
      const box = word.getBoundingClientRect();
      const top = `${box.top - sheet.top + box.height * 0.36}px`;
      const [strap, flag] = this.headlineFlag;
      strap.style.top = flag.style.top = top;
      strap.style.left = `${box.right - sheet.left}px`;
      strap.style.right = "0";
    };
    this.headlineFlag = [h("span", { class: "edge-strap" }), h("span", { class: "edge-flag" })];
    this.sheet.append(...this.headlineFlag);
    place();
    document.fonts.ready.then(place);
    new ResizeObserver(place).observe(this.sheet);
  }

  drawShelf() {
    redraw(
      this.shelf,
      h("h2", { id: "shelf-title" }, t("shelf")),
      this.docs.length
        ? h("ul", {}, this.docs.map((doc) => this.row(doc)))
        : h("p", { class: "empty" }, t("shelfEmpty")),
    );
  }

  row(doc) {
    const facts = {
      preparing: () => t("preparing", Math.round(doc.progress * 100)),
      failed: () => `${t("prepareFailed")} ${errorText(doc.error)}`,
      ready: () =>
        [t("pages", doc.page_count), doc.last_exam && t("lastExam", doc.last_exam.correct, doc.last_exam.total)]
          .filter(Boolean)
          .join(", "),
    }[doc.status]();
    const body = [
      h("strong", {}, doc.title),
      h("span", { class: doc.status === "failed" ? "error" : "quiet" }, facts),
    ];
    const bar = doc.status === "preparing" && h("div", { class: "progress" }, h("span", {}));
    if (bar) bar.firstChild.style.transform = `scaleX(${doc.progress})`;
    return h(
      "li",
      {},
      h(
        "div",
        { class: "entry" },
        doc.status === "ready" ? h("a", { href: `#/d/${doc.id}` }, body) : h("a", {}, body),
        h(
          "button",
          {
            class: "icon",
            type: "button",
            title: t("removeDoc", doc.title),
            "aria-label": t("removeDoc", doc.title),
            on: { click: () => ((this.confirming = doc.id), this.drawShelf(), this.focusConfirm()) },
          },
          icon("close"),
        ),
      ),
      bar,
      this.confirming === doc.id &&
        confirmRow(t("confirmRemove"), t("remove"), t("keep"), () => this.removeDoc(doc), () => {
          this.confirming = null;
          this.drawShelf();
        }),
    );
  }

  focusConfirm() {
    this.shelf.querySelector(".confirm button:last-child")?.focus();
  }

  async removeDoc(doc) {
    try {
      await api.remove(`/docs/${doc.id}`);
      this.confirming = null;
      await this.refresh();
    } catch (error) {
      this.report(error);
    }
  }

  async upload(file) {
    const form = new FormData();
    form.append("file", file);
    await this.add(() => api.post("/docs", form));
  }

  async openSample() {
    await this.add(() => api.post("/docs/sample"));
  }

  async add(send) {
    try {
      const { id } = await send();
      if (this.closed) return;
      this.openWhenReady = id;
      await this.refresh();
      this.watch();
    } catch (error) {
      this.report(error);
    }
  }

  async refresh() {
    this.docs = await api.get("/docs");
    if (!this.closed) this.drawShelf();
  }

  // Follows a document while it is being prepared, then opens the one just added.
  watch() {
    clearTimeout(this.timer);
    const added = this.docs.find((doc) => doc.id === this.openWhenReady);
    if (added?.status === "ready") return this.go(`/d/${added.id}`);
    if (added?.status === "failed") announce(t("prepareFailed"));
    if (!this.docs.some((doc) => doc.status === "preparing")) return;
    this.timer = setTimeout(async () => {
      try {
        await this.refresh();
        if (!this.closed) this.watch();
      } catch (error) {
        this.report(error);
      }
    }, POLL_MS);
  }
}
