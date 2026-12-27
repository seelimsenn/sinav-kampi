// The desk: the course you are on, where you stopped, what comes next and what went wrong.
// And, on its own page, what the app does with a note.
import * as api from "./api.js";
import { announce, confirmRow, h, icon, redraw } from "./dom.js";
import { t } from "./i18n.js";
import { pageImage, sheet } from "./sheet.js";
import { isCalm } from "./motion.js";
import { firstSight, story } from "./story.js";

export class HomeView {
  constructor(context) {
    this.context = context;
    this.alive = true;
    this.docs = [];
    this.demo = null;
    this.timer = null;
  }

  async open(main) {
    this.desk = h("div", { class: "desk" });
    this.input = h("input", {
      type: "file",
      accept: "application/pdf,.pdf",
      class: "unseen",
      tabindex: "-1",
      on: { change: () => this.upload(this.input.files[0]) },
    });
    main.replaceChildren(this.desk, this.input);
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
    this.stopShow?.();
    clearTimeout(this.timer);
    removeEventListener("dragover", this.drop);
    removeEventListener("drop", this.drop);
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
        this.render();
      } catch (error) {
        this.context.report(error);
      }
      this.poll();
    }, 800);
  }

  /** The note to go on with: the one read last, else the newest that can be read. */
  current() {
    const ready = this.docs.filter((d) => d.status === "ready");
    return ready.find((d) => d.reading?.last) ?? ready[0];
  }

  render() {
    const doc = this.current();
    const add = h(
      "button",
      { class: this.docs.length ? "plain" : "button", type: "button", on: { click: () => this.input.click() } },
      this.docs.length ? t("addAnother") : t("choosePdf"),
    );
    const sample = h("button", { class: "plain", type: "button", on: { click: () => this.sample() } }, t("openSample"));
    this.stopShow?.();
    this.stopShow = null;
    if (!this.docs.length && this.demo) return this.welcome(add, sample);
    this.desk.className = "desk";
    const others = this.docs.filter((d) => d !== doc);
    const shelf = others.length > 0 && [
      doc && h("h2", {}, t("desk.otherNotes")),
      h("ul", { class: "shelf" }, others.map((d) => this.row(d))),
    ];
    redraw(
      this.desk,
      doc?.reading && [this.now(doc), this.weak(doc)],
      !this.docs.length &&
        h("section", { class: "now" }, h("h1", {}, t("desk.empty")), h("p", { class: "quiet" }, t("desk.emptyMore"))),
      h(
        "section",
        { class: "notes" },
        shelf,
        h("p", { class: "actions" }, add, sample, h("a", { class: "plain", href: "#/tour" }, t("desk.tour"))),
        h("p", { class: "quiet small" }, t("dropHint")),
      ),
    );
  }

  /** An empty desk says what to do and shows the app at work; the tour follows below. */
  welcome(add, sample) {
    const show = firstSight(this.demo);
    const tour = story(this.demo, () => this.input.click());
    this.stopShow = () => {
      show?.stop();
      tour.stop();
    };
    const down = () => tour.node.scrollIntoView({ behavior: isCalm() ? "auto" : "smooth" });
    this.desk.className = "welcome-page";
    redraw(
      this.desk,
      h(
        "section",
        { class: "welcome" },
        h(
          "div",
          { class: "welcome-say" },
          h("h1", {}, t("desk.empty")),
          h("p", { class: "quiet" }, t("desk.emptyMore")),
          h("p", { class: "actions" }, add, sample, h("button", { class: "plain", type: "button", on: { click: down } }, t("desk.tour"))),
          h("p", { class: "quiet small" }, t("dropHint")),
        ),
        show?.node,
      ),
      tour.node,
    );
  }

  now(doc) {
    const reading = doc.reading;
    const address = `#/d/${doc.id}`;
    const opened = new Set(reading.opened);
    const ticks = Array.from({ length: reading.topics }, (_, id) =>
      h("li", { class: `${opened.has(id) ? "read" : ""}${id === reading.topic ? " here" : ""}` }),
    );
    const page = sheet({ src: pageImage(doc.id, reading.page, 800), ratio: 0.707, label: t("openNote") });
    // The real shape of the page is known only once it has loaded.
    const image = page.querySelector("img");
    image.addEventListener("load", () => {
      const ratio = image.naturalWidth / image.naturalHeight;
      page.style.aspectRatio = ratio;
      page.style.setProperty("--ratio", ratio);
    });
    return h(
      "section",
      { class: "now" },
      h("p", { class: "course" }, doc.title),
      h("p", { class: "quiet" }, t(reading.started ? "desk.leftAt" : "desk.startAt")),
      h("h1", {}, reading.title),
      h("a", { class: "button go", href: `${address}/t/${reading.topic}` }, t(reading.started ? "desk.go" : "desk.begin")),
      h("a", { class: "desk-page", href: address, "aria-label": t("openNote") }, page),
      h("ol", { class: "ticks", "aria-hidden": "true" }, ticks),
      h("p", { class: "quiet" }, reading.read ? t("desk.progress", reading.read, reading.topics) : t("desk.nothingRead", reading.topics)),
      reading.next &&
        h("p", { class: "next-topic" }, h("span", { class: "quiet" }, t("desk.next")), " ", h("a", { href: `${address}/t/${reading.next.topic}` }, reading.next.title)),
    );
  }

  weak(doc) {
    const address = `#/d/${doc.id}`;
    const { weak } = doc.reading;
    const exam = doc.last_exam;
    return h(
      "section",
      { class: "weak" },
      h("h2", {}, t("desk.weak")),
      weak.length > 0
        ? [
            h(
              "ul",
              {},
              weak.map((w) =>
                h("li", {}, h("a", { href: `${address}/t/${w.topic}` }, w.title), h("span", { class: "count" }, t("desk.wrong", w.missed))),
              ),
            ),
            h("a", { class: "button ghost", href: `${address}/missed` }, t("desk.redo")),
          ]
        : [
            h("p", { class: "quiet" }, t(exam ? "desk.noWrong" : "desk.noExam")),
            h("a", { class: "button ghost", href: `${address}/test` }, t("flow.test")),
          ],
      exam && h("p", { class: "quiet" }, t("desk.lastExam", exam.correct, exam.total)),
    );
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

/** What the app does with a note, scene by scene, on the sample. */
export class TourView {
  constructor(context) {
    this.context = context;
    this.alive = true;
    this.demo = null;
  }

  async open(main) {
    this.input = h("input", {
      type: "file",
      accept: "application/pdf,.pdf",
      class: "unseen",
      tabindex: "-1",
      on: { change: () => this.upload() },
    });
    this.node = h("div", {});
    main.replaceChildren(this.node, this.input);
    this.demo = await loadDemo();
    if (this.alive) this.relabel();
  }

  close() {
    this.alive = false;
    this.stop?.();
  }

  relabel() {
    this.stop?.();
    this.stop = null;
    if (!this.demo) return this.node.replaceChildren(h("p", { class: "empty quiet" }, t("desk.noTour")));
    const { node, stop } = story(this.demo, () => this.input.click());
    this.stop = stop;
    this.node.replaceChildren(node);
  }

  async upload() {
    const file = this.input.files[0];
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    try {
      this.context.clear();
      await api.post("/docs", form);
      this.context.go("/");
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
