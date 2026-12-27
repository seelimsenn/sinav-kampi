// A note that an older version of the app had read is read again when the app starts. Its pages
// wait for that here and then open by themselves.
import * as api from "./api.js";
import { h, redraw } from "./dom.js";
import { errorText, t } from "./i18n.js";

const POLL = 1000;

export class WaitingView {
  constructor(context) {
    this.context = context;
    this.doc = null;
    this.timer = null;
    this.alive = true;
  }

  open(main) {
    this.root = h("div", { class: "exam preparing" });
    main.replaceChildren(this.root);
    this.render();
    this.look();
  }

  close() {
    this.alive = false;
    clearTimeout(this.timer);
  }

  relabel() {
    this.render();
  }

  render() {
    const failed = this.doc?.status === "failed";
    const percent = Math.round((this.doc?.progress ?? 0) * 100);
    redraw(
      this.root,
      this.doc && h("p", { class: "quiet" }, this.doc.title),
      h("h1", {}, failed ? errorText(this.doc.error) : t("waiting.title")),
      !failed && h("p", { role: "status" }, t("preparing", percent)),
      !failed && h("progress", { max: "100", value: String(percent), "aria-label": t("waiting.title") }),
      !failed && h("p", { class: "quiet" }, t("waiting.more")),
      failed && h("p", {}, h("a", { class: "button ghost", href: "#/" }, t("waiting.back"))),
    );
  }

  async look() {
    try {
      const found = (await api.get("/docs")).find((d) => d.id === this.context.address.docId);
      if (!this.alive) return;
      this.context.clear();
      if (!found) return this.context.go("/");
      if (found.status === "ready") return this.context.reopen();
      this.doc = found;
      this.render();
      if (found.status === "failed") return;
    } catch (error) {
      if (!this.alive) return;
      this.context.report(error);
    }
    this.timer = setTimeout(() => this.look(), POLL);
  }
}
