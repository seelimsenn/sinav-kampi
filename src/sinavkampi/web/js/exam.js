import * as api from "./api.js";
import { announce, confirmRow, h, icon, redraw } from "./dom.js";
import { errorText, formatDate, listPages, t } from "./i18n.js";
import { play } from "./motion.js";

const LETTERS = ["A", "B", "C", "D"];
const POLL_MS = 1000;

export class ExamView {
  constructor({ address, go, report, clear, setDocName, status }) {
    Object.assign(this, { address, go, report, clear, setDocName, status });
    this.at = 0;
    this.confirming = false;
    this.closed = false;
    this.settings = { count: 5, kind: "both" };
    this.saving = Promise.resolve();
  }

  async open(main) {
    const { docId, examId } = this.address;
    const [doc, exams, exam] = await Promise.all([
      api.get(`/docs/${docId}`),
      api.get(`/docs/${docId}/exams`),
      examId ? api.get(`/exams/${examId}`) : null,
    ]);
    if (this.closed) return;
    Object.assign(this, { doc, exams, exam, main });
    this.setDocName(doc.title);
    if (exam) this.at = Math.max(0, exam.questions.findIndex((question) => !question.given));
    this.sheet = h("section", { class: "sheet exam-sheet" });
    this.side = h("aside", { class: "strip" });
    main.replaceChildren(h("div", { class: "exam" }, this.sheet, this.side));
    this.keys = (event) => this.answerKeys(event);
    addEventListener("keydown", this.keys);
    this.draw();
    this.follow();
  }

  close() {
    this.closed = true;
    clearTimeout(this.timer);
    removeEventListener("keydown", this.keys);
  }

  relabel() {
    this.draw();
  }

  /** Takes a newer copy of the exam from the server. */
  adopt(fresh) {
    // While answering, keep the questions already here: the inputs on screen are bound to them, and
    // an answer given while the request was out is newer than what it brought back.
    if (["making", "open"].includes(fresh.status)) {
      const known = new Map(this.exam.questions.map((question) => [question.position, question]));
      fresh.questions = fresh.questions.map((question) => known.get(question.position) ?? question);
    }
    this.exam = fresh;
  }

  draw() {
    const { exam } = this;
    if (!exam) this.drawSetup();
    else if (exam.status === "finished") this.drawResult();
    else if (exam.status === "grading") this.drawWaiting(t("grading"));
    else if (exam.questions.length) this.drawQuestion();
    else if (exam.status === "making") this.drawWaiting(t("waitingFirst"), t("waitingFirstText"));
    else this.drawNoQuestions();
  }

  /** New questions and grades arrive while the exam is open. */
  follow() {
    clearTimeout(this.timer);
    if (!this.exam || !["making", "grading"].includes(this.exam.status)) return;
    this.timer = setTimeout(async () => {
      try {
        await this.saving;
        const before = this.exam;
        const fresh = await api.get(`/exams/${before.id}`);
        if (this.closed) return;
        this.adopt(fresh);
        // Grading gave up and reopened the exam: say so instead of silently going back.
        if (before.status === "grading" && fresh.status === "open") this.report({ code: "unexpected" });
        if (!before.questions.length && fresh.questions.length) announce(t("questionOf", 1, fresh.count));
        const moved = ["finished", "grading"].includes(fresh.status) || before.status === "grading";
        const sameSheet = before.questions.length > 0 && !moved;
        if (sameSheet) {
          this.drawStrip();
          this.drawSteps();
        }
        else if (fresh.status !== before.status || fresh.questions.length !== before.questions.length) this.draw();
        this.follow();
      } catch (error) {
        this.report(error);
      }
    }, POLL_MS);
  }

  /* Setting up */

  drawSetup() {
    const choice = (name, value, label) =>
      h(
        "label",
        {},
        h("input", {
          type: "radio",
          name,
          value: String(value),
          checked: this.settings[name] === value,
          on: { change: () => (this.settings[name] = value) },
        }),
        label,
      );
    this.sheet.className = "sheet exam-sheet setup";
    this.sheet.replaceChildren(
      h("h1", {}, t("examTitle")),
      h(
        "form",
        { on: { submit: (event) => (event.preventDefault(), this.make()) } },
        h(
          "fieldset",
          {},
          h("legend", {}, t("howMany")),
          h("div", { class: "choices" }, [5, 10, 15].map((count) => choice("count", count, String(count)))),
        ),
        h(
          "fieldset",
          {},
          h("legend", {}, t("whichKind")),
          h(
            "div",
            { class: "choices names" },
            choice("kind", "choice", t("kindChoice")),
            choice("kind", "short", t("kindShort")),
            choice("kind", "both", t("kindBoth")),
          ),
        ),
        h("button", { class: "act main", type: "submit" }, t("makeExam")),
        h("p", { class: "quiet" }, t("makeHint")),
      ),
    );
    redraw(
      this.side,
      h("h2", {}, t("exams")),
      this.exams.length
        ? h("ul", {}, this.exams.map((exam) => this.examRow(exam)))
        : h("p", { class: "quiet making" }, t("noExams")),
    );
  }

  examRow(exam) {
    const title =
      exam.status === "finished"
        ? t("examRow", exam.correct, exam.total)
        : t(exam.status === "making" ? "examMaking" : "examOpen");
    return h(
      "li",
      { class: "exam-row" },
      h("a", { href: `#/d/${this.doc.id}/exam/${exam.id}` }, h("strong", {}, title), h("span", { class: "quiet" }, formatDate(exam.created_at))),
      h(
        "button",
        {
          class: "icon",
          type: "button",
          title: t("removeExam"),
          "aria-label": `${t("removeExam")}: ${title}, ${formatDate(exam.created_at)}`,
          on: { click: () => ((this.removing = exam.id), this.drawSetup()) },
        },
        icon("close"),
      ),
      this.removing === exam.id &&
        confirmRow(t("confirmRemoveExam"), t("delete"), t("keep"), () => this.removeExam(exam), () => {
          this.removing = null;
          this.drawSetup();
        }),
    );
  }

  async removeExam(exam) {
    try {
      await api.remove(`/exams/${exam.id}`);
      this.exams = this.exams.filter((other) => other !== exam);
      this.drawSetup();
    } catch (error) {
      this.report(error);
    }
  }

  async make() {
    if (this.busy) return;
    this.busy = true;
    this.clear();
    const kinds = this.settings.kind === "both" ? ["choice", "short"] : [this.settings.kind];
    try {
      const { id } = await api.post(`/docs/${this.doc.id}/exams`, { count: this.settings.count, kinds });
      // Stays busy: this screen is on its way out, and a second press must not make a second exam.
      if (!this.closed) this.go(`/d/${this.doc.id}/exam/${id}`);
    } catch (error) {
      this.busy = false;
      this.report(error);
    }
  }

  drawWaiting(title, text) {
    this.sheet.className = "sheet exam-sheet";
    const cancel = this.exam.status === "making" &&
      h("button", { class: "act", type: "button", on: { click: () => this.cancelMaking() } }, t("keep"));
    this.sheet.replaceChildren(h("h1", {}, title), ...[text && h("p", { class: "lead" }, text), cancel].filter(Boolean));
    announce(title);
    this.drawStrip();
  }

  async cancelMaking() {
    try {
      await api.remove(`/exams/${this.exam.id}`);
      if (!this.closed) this.go(`/d/${this.doc.id}/exam`);
    } catch (error) {
      this.report(error);
    }
  }

  drawNoQuestions() {
    this.sheet.className = "sheet exam-sheet setup";
    this.sheet.replaceChildren(
      h("h1", {}, t("noQuestions")),
      h("p", { class: "quiet" }, this.exam.error ? errorText(this.exam.error) : t("noQuestionsMore")),
      h("a", { class: "act main", href: `#/d/${this.doc.id}/exam` }, t("newExam")),
    );
    this.drawStrip();
  }

  /* Answering */

  get question() {
    return this.exam.questions[this.at];
  }

  drawQuestion() {
    const { question, exam } = this;
    this.sheet.className = "sheet exam-sheet";
    this.body = h(
      "div",
      { class: "question" },
      h("div", {}, h("p", { class: "count" }, t("questionOf", this.at + 1, Math.max(exam.count, exam.questions.length))), h("h1", { tabindex: "-1", id: "question-title" }, question.prompt)),
      question.kind === "choice" ? this.options(question) : this.shortField(question),
      h("div", { class: "steps" }),
    );
    this.sheet.replaceChildren(this.body);
    this.drawSteps();
    this.drawStrip();
  }

  drawSteps() {
    const { question, exam } = this;
    const step = (label, run, disabled, kind = "act") =>
      h("button", { class: kind, type: "button", disabled, on: { click: run } }, label);
    redraw(
      this.body.querySelector(".steps"),
      step(t("previousQuestion"), () => this.goTo(this.at - 1), this.at === 0),
      ...(question.kind === "choice" ? [step(t("clearAnswer"), () => this.give(""), !question.given)] : []),
      step(t("nextQuestion"), () => this.goTo(this.at + 1), this.at === exam.questions.length - 1, "act main"),
    );
  }

  options(question) {
    const option = (text, index) =>
      h(
        "div",
        {},
        h(
          "label",
          {},
          h("input", {
            type: "radio",
            name: "option",
            value: text,
            checked: question.given === text,
            on: { change: () => this.give(text, question) },
          }),
          h("span", { class: "bubble", "aria-hidden": "true" }, h("span", {}, LETTERS[index])),
          h("span", {}, text),
        ),
      );
    return h("div", { class: "options", role: "radiogroup", "aria-labelledby": "question-title" }, question.options.map(option));
  }

  shortField(question) {
    const give = () => this.give(field.value.trim(), question);
    const field = h("input", {
      id: "short-answer",
      type: "text",
      maxLength: 200,
      autocomplete: "off",
      placeholder: t("shortHint"),
      value: question.given ?? "",
      on: {
        input: give,
        change: give,
        keydown: (event) => {
          if (event.key !== "Enter" || event.isComposing) return;
          give();
          if (this.at < this.exam.questions.length - 1) this.goTo(this.at + 1);
        },
      },
    });
    return h("div", { class: "short" }, h("label", { for: "short-answer" }, t("yourAnswer")), field);
  }

  answerKeys(event) {
    if (!this.body?.isConnected || event.metaKey || event.ctrlKey || event.altKey) return;
    if (event.target.closest('input[type="text"], [popover]')) return;
    const index = LETTERS.indexOf(event.key.toUpperCase());
    if (index >= 0 && this.question.kind === "choice") {
      const input = this.body.querySelectorAll('input[type="radio"]')[index];
      input?.click();
    } else if (event.key === "ArrowRight" && !event.target.closest(".options")) this.goTo(this.at + 1);
    else if (event.key === "ArrowLeft" && !event.target.closest(".options")) this.goTo(this.at - 1);
  }

  give(text, question = this.question) {
    const { exam } = this;
    if ((question.given ?? "") === text) return;
    question.given = text;
    this.confirming = false;
    if (text === "" && question.kind === "choice") {
      this.drawQuestion();
      this.body.querySelector("input")?.focus();
    } else {
      this.drawSteps();
      this.drawStrip();
    }
    // One save at a time, so a late reply never overwrites a newer answer.
    this.saving = this.saving
      .then(() => api.put(`/exams/${exam.id}/responses/${question.position}`, { given: text }))
      .catch((error) => {
        question.given = null;
        this.report(error);
        if (this.closed) return;
        if (question.kind === "choice" && question === this.question) this.drawQuestion();
        else this.drawStrip();
      });
  }

  async goTo(index) {
    if (index < 0 || index >= this.exam.questions.length || index === this.at) return;
    const direction = Math.sign(index - this.at);
    const leaving = this.body;
    this.at = index;
    this.confirming = false;
    await play(
      leaving,
      [{ opacity: 1, transform: "none" }, { opacity: 0, transform: `translateX(${direction * -36}px)` }],
      { duration: 110, easing: "ease-in", fill: "forwards" },
    );
    if (this.closed || this.at !== index) return;
    this.drawQuestion();
    (this.body.querySelector("#short-answer") ?? this.body.querySelector("h1")).focus({ preventScroll: true });
    play(this.body, [{ opacity: 0, transform: `translateX(${direction * 44}px)` }, { opacity: 1, transform: "none" }]);
  }

  /* Answer sheet in the margin */

  drawStrip() {
    const { exam } = this;
    const answering = ["making", "open"].includes(exam.status);
    const row = (question, index) => {
      const letter = question.kind === "choice" ? LETTERS[question.options.indexOf(question.given)] : null;
      return h(
        "li",
        { "data-filled": question.given ? "" : null },
        h(
          "button",
          {
            class: "go",
            type: "button",
            "aria-current": index === this.at ? "true" : null,
            "aria-label": `${t("questionOf", index + 1, exam.questions.length)}, ${question.given || t("blank")}`,
            on: { click: () => this.goTo(index) },
          },
          h("span", {}, String(index + 1)),
          h("span", { class: "bubble" }, h("span", {}, letter ?? "")),
          h("span", { class: "given" }, question.kind === "short" ? (question.given ?? "") : ""),
        ),
      );
    };
    const blanks = exam.questions.filter((question) => !question.given).length;
    const parts = [h("h2", {}, t("answers"))];
    if (exam.questions.length) parts.push(h("ol", { class: "go-list" }, exam.questions.map(row)));
    if (exam.status === "making" && exam.questions.length)
      parts.push(h("p", { class: "quiet making" }, t("makingMore", exam.questions.length, exam.count)));
    else if (answering && exam.questions.length < exam.count)
      parts.push(h("p", { class: "quiet making" }, t("madeFewer", exam.questions.length, exam.count)));
    if (answering && exam.questions.length) parts.push(this.finishPart(blanks));
    if (exam.rejected > 0) parts.push(h("p", { class: "quiet making" }, t("rejected", exam.rejected)));
    redraw(this.side, ...parts);
  }

  finishPart(blanks) {
    if (this.exam.status === "making")
      return h(
        "div",
        { class: "finish" },
        h("button", { class: "act", type: "button", on: { click: () => this.stopMaking() } }, t("stopMaking")),
      );
    if (this.confirming)
      return h(
        "div",
        { class: "finish", role: "group" },
        h("p", {}, t("blanks", blanks)),
        h("button", { class: "act main", type: "button", on: { click: () => this.finish() } }, t("finishAnyway")),
        h("button", { class: "act", type: "button", on: { click: () => ((this.confirming = false), this.drawStrip()) } }, t("backToExam")),
      );
    const press = () => {
      if (!blanks) return this.finish();
      this.confirming = true;
      this.drawStrip();
      this.side.querySelector(".finish .main").focus();
    };
    return h("div", { class: "finish" }, h("button", { class: "act main", type: "button", on: { click: press } }, t("finish")));
  }

  async stopMaking() {
    try {
      this.adopt(await api.post(`/exams/${this.exam.id}/stop`));
      this.drawStrip();
      this.follow();
    } catch (error) {
      this.report(error);
    }
  }

  async finish() {
    if (this.busy) return;
    this.busy = true;
    this.clear();
    try {
      await this.saving;
      this.exam = await api.post(`/exams/${this.exam.id}/finish`);
      if (this.closed) return;
      this.draw();
      this.follow();
    } catch (error) {
      this.report(error);
    } finally {
      this.busy = false;
    }
  }

  /* Results */

  drawResult() {
    const { questions } = this.exam;
    const wrong = questions.filter((question) => !question.grade.correct);
    const pages = [...new Set(wrong.map((question) => question.evidence.page))].sort((a, b) => a - b);
    const title = t("resultTitle", questions.length - wrong.length, questions.length);
    this.sheet.className = "sheet exam-sheet result";
    redraw(
      this.sheet,
      h("h1", {}, title),
      h("p", { class: "lead" }, wrong.length ? t("resultPages", listPages(pages)) : t("resultAll")),
      h("ol", {}, questions.map((question, index) => this.resultRow(question, index))),
    );
    this.side.replaceChildren(
      h("a", { class: "act main", href: `#/d/${this.doc.id}/exam` }, t("newExam")),
      ...(this.exam.rejected > 0 ? [h("p", { class: "quiet making" }, t("rejected", this.exam.rejected))] : []),
    );
    announce(title);
    if (this.unrolled) return; // the flags come out once, not after every correction
    this.unrolled = true;
    this.sheet.querySelectorAll(".turn-back").forEach((flag, index) =>
      play(flag, [{ clipPath: "inset(0 100% 0 0)" }, { clipPath: "inset(0 0 0 0)" }], { duration: 320, delay: 120 + index * 70 }),
    );
  }

  resultRow(question, index) {
    const { grade, evidence } = question;
    const place = `#/d/${this.doc.id}/missed/${this.exam.id}/${question.position}`;
    return h(
      "li",
      {},
      h("span", { class: "no" }, String(index + 1)),
      h(
        "div",
        {},
        h("h2", {}, h("span", { class: "unseen" }, t(grade.correct ? "correct" : "wrong"), ". "), question.prompt),
        h(
          "dl",
          {},
          h("dt", {}, t("given")),
          h("dd", { class: grade.correct || !question.given ? null : "wrong" }, question.given || t("blank")),
          (!grade.correct || grade.method === "model") && [h("dt", {}, t("right")), h("dd", {}, question.answer)],
        ),
        h("q", { class: "from-page" }, evidence.quote),
        this.selfCheck(question),
      ),
      grade.correct
        ? h("a", { class: "see", href: place }, t("seePage", evidence.page))
        : h("a", { class: "turn-back", href: place }, t("turnBack", evidence.page)),
    );
  }

  /** The student has the last word on written answers: a model or the number rules can be wrong. */
  selfCheck({ position, grade, kind }) {
    const judged = ["model", "self"].includes(grade.method) || grade.note === "needs_review";
    if (kind !== "short" || (!judged && (grade.method !== "number" || grade.correct))) return null;
    const why = grade.method === "self" ? "bySelf" : grade.note === "needs_review" ? "needsReview" : "byModel";
    const change = async () => {
      try {
        this.exam = await api.post(`/exams/${this.exam.id}/responses/${position}/review`, { correct: !grade.correct });
        this.drawResult();
      } catch (error) {
        this.report(error);
      }
    };
    return h(
      "div",
      { class: "by-model quiet" },
      h("span", {}, t(why)),
      h("button", { class: "act small", type: "button", on: { click: change } }, t(grade.correct ? "countWrong" : "countRight")),
    );
  }
}
