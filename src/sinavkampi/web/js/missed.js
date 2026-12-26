// The questions that were answered wrongly and not rightly since.
import * as api from "./api.js";
import { h, redraw } from "./dom.js";
import { t } from "./i18n.js";
import { openPage } from "./pagebox.js";
import { explanation, questionBody } from "./question.js";

export class MissedView {
  constructor(context) {
    this.context = context;
    this.docId = context.address.docId;
    this.alive = true;
    this.retrying = new Map(); // question index -> what was picked in a new try
  }

  async open(main) {
    this.root = h("div", { class: "exam missed-list" });
    main.replaceChildren(this.root);
    [this.doc, this.questions] = await Promise.all([
      api.get(`/docs/${this.docId}`),
      api.get(`/docs/${this.docId}/missed`),
    ]);
    if (!this.alive) return;
    this.context.setDoc({ id: this.docId, title: this.doc.title, missed: this.doc.missed, place: this.doc.place });
    this.render();
  }

  close() {
    this.alive = false;
  }

  relabel() {
    this.render();
  }

  render() {
    if (!this.questions.length) {
      redraw(
        this.root,
        h(
          "div",
          { class: "setup" },
          h("h1", {}, t("noMissed")),
          h("p", { class: "quiet" }, t("noMissedMore")),
          h("a", { class: "button", href: `#/d/${this.docId}/test` }, t("flow.test")),
        ),
      );
      return;
    }
    redraw(
      this.root,
      h("header", {}, h("h1", {}, t("missedTitle")), h("p", { class: "quiet" }, t("missedMore"))),
      this.questions.map((question, i) => this.item(question, i)),
    );
  }

  item(question, i) {
    const trying = this.retrying.has(i);
    const picked = this.retrying.get(i);
    // A new try hides the answer until an option is picked.
    const shown = trying && !picked ? { ...question, answer: undefined } : question;
    const chosen = trying ? (picked ?? "") : question.given;
    return h(
      "article",
      { class: "question" },
      h("p", { class: "about" }, [question.topic, question.level && t(`levels.${question.level}`)].filter(Boolean).join(" · ")),
      questionBody(shown, {
        chosen,
        name: `missed-${i}`,
        choose: (value) => {
          this.retrying.set(i, value);
          this.render();
        },
      }),
      shown.answer !== undefined && [
        explanation(question, chosen, (evidence) => openPage(this.docId, this.doc.sheets, evidence)),
        h(
          "p",
          { class: "actions" },
          h(
            "button",
            {
              class: "button ghost",
              type: "button",
              on: {
                click: () => {
                  this.retrying.set(i, "");
                  this.render();
                },
              },
            },
            t("retry"),
          ),
          question.topic_id !== null &&
            question.topic_id !== undefined &&
            h("a", { href: `#/d/${this.docId}/t/${question.topic_id}` }, t("readTopic")),
        ),
      ],
    );
  }
}
