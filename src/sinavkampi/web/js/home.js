// The opening: your notes, and what the app does with one, shown on the sample note.
import * as api from "./api.js";
import { announce, confirmRow, h, icon, redraw } from "./dom.js";
import { t } from "./i18n.js";
import { pageImage, sheet } from "./sheet.js";
import { story } from "./story.js";

export class HomeView {
  constructor(context) {
    this.context = context;
    this.alive = true;
    this.docs = [];
    this.demo = null;
    this.timer = null;
  }

  async open(main) {
    this.left = h("div", { class: "hero-text" });
    this.object = h("div", { class: "hero-object" });
    this.right = h("div", { class: "hero-numbers" });
    this.hero = h("section", { class: "hero" }, this.left, this.object, this.right);
    this.below = h("div", {});
    main.replaceChildren(this.hero, this.below);
    this.input = h("input", {
      type: "file",
      accept: "application/pdf,.pdf",
      class: "unseen",
      tabindex: "-1",
      on: { change: () => this.upload(this.input.files[0]) },
    });
    main.append(this.input);
    this.drop = (event) => {
      event.preventDefault();
      if (event.type === "drop") this.upload(event.dataTransfer.files[0]);
    };
    addEventListener("dragover", this.drop);
    addEventListener("drop", this.drop);
    [this.docs, this.demo] = await Promise.all([api.get("/docs"), loadDemo()]);
    if (!this.alive) return;
    this.render();
    this.poll();
  }

  close() {
    this.alive = false;
    clearTimeout(this.timer);
    removeEventListener("dragover", this.drop);
    removeEventListener("drop", this.drop);
    this.stopStory?.();
  }

  relabel() {
    this.render();
  }

  poll() {
    clearTimeout(this.timer);
    if (!this.docs.some((doc) => doc.status === "preparing")) return;
    this.timer = setTimeout(async () => {
      try {
        const before = this.docs.filter((d) => d.status === "preparing").map((d) => d.id);
        this.docs = await api.get("/docs");
        if (!this.alive) return;
        const done = this.docs.find((d) => before.includes(d.id) && d.status === "ready");
        // The note just added is opened as soon as it can be read.
        if (done && this.opening === done.id) return this.context.go(`/d/${done.id}`);
        this.drawText();
        if (done) this.drawObject();
      } catch (error) {
        this.context.report(error);
      }
      this.poll();
    }, 800);
  }

  render() {
    this.drawText();
    this.drawObject();
    this.stopStory?.();
    this.stopStory = null;
    if (!this.demo) return this.below.replaceChildren();
    const { node, stop } = story(this.demo, () => this.input.click());
    this.stopStory = stop;
    this.below.replaceChildren(node);
  }

  /** The note to go on with: the one read last, else the newest that can be read. */
  current() {
    const ready = this.docs.filter((d) => d.status === "ready");
    return ready.find((d) => d.reading?.last) ?? ready[0];
  }

  drawText() {
    const doc = this.current();
    const add = h(
      "button",
      { class: this.docs.length ? "plain" : "button", type: "button", on: { click: () => this.input.click() } },
      this.docs.length ? t("addAnother") : t("choosePdf"),
    );
    const sample = h("button", { class: "plain", type: "button", on: { click: () => this.sample() } }, t("openSample"));
    const others = this.docs.filter((d) => d !== doc);
    const resume = doc?.reading && [
      h("p", { class: "quiet" }, doc.title),
      h("h1", {}, doc.reading.title),
      h(
        "a",
        { class: "button", href: `#/d/${doc.id}/t/${doc.reading.topic}` },
        t(doc.reading.started ? "resumeButton" : "startButton"),
      ),
      h("a", { class: "plain whole", href: `#/d/${doc.id}` }, t("openNote")),
    ];
    const parts = this.docs.length
      ? [
          resume || h("h1", {}, t("goOn")),
          (resume ? others : this.docs).length > 0 && [
            resume && h("h2", { class: "shelf-title" }, t("otherNotes")),
            h("ul", { class: "shelf" }, (resume ? others : this.docs).map((d) => this.row(d))),
          ],
        ]
      : [h("h1", {}, t("pitch")), h("p", { class: "quiet" }, t("pitchMore"))];
    redraw(this.left, ...parts, h("p", { class: "actions" }, add, sample), h("p", { class: "quiet small" }, t("dropHint")));
  }

  drawObject() {
    const doc = this.current();
    let picture = null;
    let numbers = [];
    const figure = (value, label) => h("div", { class: "figure" }, h("b", {}, value), h("span", {}, label));
    if (doc) {
      const page = doc.reading?.page ?? 1;
      picture = sheet({ src: pageImage(doc.id, page), ratio: this.demo?.ratio ?? 0.707, label: doc.title });
      // The real shape of the page is known only once it has loaded.
      const image = picture.querySelector("img");
      image.addEventListener("load", () => {
        const ratio = image.naturalWidth / image.naturalHeight;
        picture.style.aspectRatio = ratio;
        picture.style.setProperty("--ratio", ratio);
      });
      if (doc.reading) numbers.push(figure(`${doc.reading.read}/${doc.reading.topics}`, t("readCount")));
      if (doc.last_exam) numbers.push(figure(`${doc.last_exam.correct}/${doc.last_exam.total}`, t("score")));
      const href = doc.reading ? `#/d/${doc.id}/t/${doc.reading.topic}` : `#/d/${doc.id}`;
      picture = h("a", { href, class: "open-page", "aria-label": doc.reading?.title ?? doc.title }, picture);
    } else if (this.demo) {
      picture = sheet({ src: this.demo.page.src, ratio: this.demo.ratio, label: this.demo.title });
      numbers = [
        figure(this.demo.pages, t("scene.pageCount")),
        figure(this.demo.topics.length, t("scene.topicCount")),
      ];
    }
    redraw(this.object, picture);
    redraw(this.right, ...numbers, this.demo && h("a", { class: "plain more", href: "#/", on: { click: (e) => this.scrollDown(e) } }, t("scrollOn")));
  }

  scrollDown(event) {
    event.preventDefault();
    this.below.scrollIntoView({ behavior: "smooth" });
  }

  row(doc) {
    const meta =
      doc.status === "preparing"
        ? t("preparing", Math.round(doc.progress * 100))
        : doc.status === "failed"
          ? t("prepareFailed")
          : [t("pages", doc.page_count), doc.last_exam && t("lastExam", doc.last_exam.correct, doc.last_exam.total)]
              .filter(Boolean)
              .join(", ");
    const title =
      doc.status === "ready" ? h("a", { href: `#/d/${doc.id}` }, doc.title) : h("span", {}, doc.title);
    const row = h(
      "li",
      {},
      h("div", {}, title, h("span", { class: "quiet" }, doc.status === "failed" && doc.error ? `${meta} ${t(`errors.${doc.error}`)}` : meta)),
      h("button", { class: "icon", type: "button", "aria-label": t("removeDoc", doc.title), on: { click: () => ask() } }, icon("close")),
    );
    const ask = () => {
      if (row.querySelector(".confirm")) return;
      row.append(
        confirmRow(t("confirmRemove"), t("remove"), t("keep"), () => this.remove(doc.id), () =>
          row.querySelector(".confirm").remove(),
        ),
      );
    };
    return row;
  }

  async remove(id) {
    try {
      await api.remove(`/docs/${id}`);
      this.docs = this.docs.filter((doc) => doc.id !== id);
      this.render();
    } catch (error) {
      this.context.report(error);
    }
  }

  async upload(file) {
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    await this.added(() => api.post("/docs", form));
    this.input.value = "";
  }

  sample() {
    return this.added(() => api.post("/docs/sample"));
  }

  async added(send) {
    try {
      this.context.clear();
      const { id } = await send();
      this.docs = await api.get("/docs");
      this.opening = id;
      if (this.docs.find((d) => d.id === id)?.status === "ready") return this.context.go(`/d/${id}`);
      announce(t("preparing", 0));
      scrollTo(0, 0);
      this.render();
      this.poll();
    } catch (error) {
      this.context.report(error);
    }
  }
}

async function loadDemo() {
  try {
    const response = await fetch("/demo/demo.json");
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}
