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
    this.tried = new Map(); // question index -> {given, correct} of this visit's try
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

  async retry(question, i, given) {
    const attempt = { given, correct: undefined };
    this.tried.set(i, attempt);
    this.render();
    const reply = await api.post(`/docs/${this.docId}/missed/${question.exam}/${question.position}`, { given });
    attempt.correct = reply.correct;
    if (!this.alive) return;
    this.render();
    if (!reply.correct) return;
    // The number in the bar is the server's, so it falls as soon as the question leaves the list.
    const doc = await api.get(`/docs/${this.docId}`);
    if (!this.alive) return;
    this.context.setDoc({ id: this.docId, title: doc.title, missed: doc.missed, place: doc.place });
  }

  item(question, i) {
    const attempt = this.tried.get(i);
    // Closed until the student answers again: the list is for trying, not for reading off.
    const shown = attempt ? question : { ...question, answer: undefined };
    return h(
      "article",
      { class: "question" },
      h("p", { class: "about" }, [question.topic, question.level && t(`levels.${question.level}`)].filter(Boolean).join(" · ")),
      questionBody(shown, {
        chosen: attempt?.given ?? "",
        name: `missed-${i}`,
        choose: (value) => this.retry(question, i, value),
      }),
      attempt && [
        attempt.correct !== undefined &&
          h("p", { class: "verdict", role: "status" }, attempt.correct ? t("leftList") : t("stillOnList")),
        explanation(question, attempt.given, (evidence) => openPage(this.docId, this.doc.sheets, evidence)),
        h(
          "p",
          { class: "actions" },
          attempt.correct === false &&
            h(
              "button",
              {
                class: "button ghost",
                type: "button",
                on: {
                  click: () => {
                    this.tried.delete(i);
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
