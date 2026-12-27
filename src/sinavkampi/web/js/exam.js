// "Test yourself": choose a level, answer one question at a time, see the solution at once.
import * as api from "./api.js";
import { announce, confirmRow, h, icon, redraw } from "./dom.js";
import { errorText, formatDate, t } from "./i18n.js";
import { openPage } from "./pagebox.js";
import { garbledNote } from "./parts.js";
import { explanation, questionBody } from "./question.js";

const POLL = 1500;
const COUNTS = [5, 10, 15];
const LEVELS = ["easy", "medium", "hard"];

export class ExamView {
  constructor(context) {
    this.context = context;
    this.docId = context.address.docId;
    this.examId = context.address.examId;
    this.exam = null;
    this.exams = [];
    this.at = 0;
    this.chosen = "";
    this.checking = false;
    this.alive = true;
    this.timer = null;
    this.choice = {
      count: Number(localStorage.getItem("examCount")) || 10,
      level: localStorage.getItem("examLevel") || "medium",
    };
  }

  async open(main) {
    this.root = h("div", { class: "exam" });
    main.replaceChildren(this.root);
    this.doc = await api.get(`/docs/${this.docId}`);
    if (!this.alive) return;
    this.context.setDoc({ id: this.docId, title: this.doc.title, missed: this.doc.missed, place: this.doc.place });
    if (this.examId) {
      this.exam = await api.get(`/exams/${this.examId}`);
      const first = this.exam.questions.findIndex((q) => !q.grade);
      this.at = Math.max(0, first);
    } else this.exams = await api.get(`/docs/${this.docId}/exams`);
    if (!this.alive) return;
    this.render();
    this.poll();
  }

  close() {
    this.alive = false;
    clearTimeout(this.timer);
  }

  relabel() {
    this.render();
  }

  render() {
    if (!this.exam) this.drawSetup();
    else if (this.exam.status === "finished") this.drawResult();
    else this.drawQuestion();
  }

  // --- setting up -------------------------------------------------------------------------

  drawSetup() {
    const about = h("p", { class: "quiet level-about" }, t(`levelMore.${this.choice.level}`));
    const segmented = (name, values, current, label, change) =>
      h(
        "fieldset",
        {},
        h("legend", {}, label),
        h(
          "div",
          { class: "choice" },
          values.map(([value, text]) =>
            h(
              "label",
              {},
              h("input", { type: "radio", name, value, checked: value === current, on: { change: () => change(value) } }),
              h("span", {}, text),
            ),
          ),
        ),
      );
    const form = h(
      "form",
      {
        class: "setup",
        on: {
          submit: (event) => {
            event.preventDefault();
            this.start();
          },
        },
      },
      h("h1", {}, t("examTitle")),
      segmented("count", COUNTS.map((n) => [n, String(n)]), this.choice.count, t("howMany"), (n) => {
        this.choice.count = n;
        localStorage.setItem("examCount", n);
      }),
      segmented("level", LEVELS.map((l) => [l, t(`levels.${l}`)]), this.choice.level, t("level"), (level) => {
        this.choice.level = level;
        localStorage.setItem("examLevel", level);
        about.textContent = t(`levelMore.${level}`);
      }),
      about,
      h("button", { class: "button", type: "submit" }, t("makeExam")),
      h("p", { class: "wrong refused", role: "alert" }),
    );
    redraw(this.root, form, this.exams.length > 0 && this.history());
  }

  history() {
    return h(
      "section",
      { class: "history" },
      h("h2", {}, t("exams")),
      h(
        "ul",
        {},
        this.exams.map((exam) => {
          const row = h(
            "li",
            {},
            h(
              "a",
              { href: `#/d/${this.docId}/test/${exam.id}` },
              h("b", {}, exam.status === "finished" ? t("examRow", exam.correct, exam.total) : t("examOpen")),
              h("span", { class: "quiet" }, [exam.level && t(`levels.${exam.level}`), formatDate(exam.created_at)].filter(Boolean).join(", ")),
            ),
            h("button", { class: "icon", type: "button", "aria-label": t("removeExam"), on: { click: () => ask() } }, icon("close")),
          );
          const ask = () => {
            if (row.querySelector(".confirm")) return;
            row.append(
              confirmRow(t("confirmRemoveExam"), t("remove"), t("keep"), () => this.remove(exam.id), () =>
                row.querySelector(".confirm").remove(),
              ),
            );
          };
          return row;
        }),
      ),
    );
  }

  async remove(id) {
    try {
      await api.remove(`/exams/${id}`);
      this.exams = this.exams.filter((exam) => exam.id !== id);
      this.render();
    } catch (error) {
      this.context.report(error);
    }
  }

  async start() {
    const button = this.root.querySelector(".setup .button");
    const refused = this.root.querySelector(".setup .refused");
    button.disabled = true;
    refused.replaceChildren();
    try {
      this.context.clear();
      const { id } = await api.post(`/docs/${this.docId}/exams`, this.choice);
      this.context.go(`/d/${this.docId}/test/${id}`);
    } catch (error) {
      button.disabled = false;
      this.context.report(error);
      // said where the student is looking, not only at the top of the page
      const command = this.context.command(error.code);
      refused.append(errorText(error.code ?? "unexpected"), " ", command ? h("code", {}, command) : "");
    }
  }

  // --- answering ----------------------------------------------------------------------------

  poll() {
    clearTimeout(this.timer);
    if (this.exam?.status !== "making") return;
    this.timer = setTimeout(async () => {
      try {
        const before = this.exam.questions.length;
        const exam = await api.get(`/exams/${this.exam.id}`);
        if (!this.alive) return;
        const changed = exam.questions.length !== before || exam.status !== "making";
        const waiting = !this.exam.questions[this.at];
        this.exam = exam;
        if (changed && (waiting || exam.status === "finished")) this.render();
        else if (changed) this.drawFoot();
      } catch (error) {
        this.context.report(error);
      }
      if (this.alive) this.poll();
    }, POLL);
  }

  drawQuestion() {
    const { exam } = this;
    const question = exam.questions[this.at];
    this.foot = h("div", { class: "foot" });
    if (!question) {
      const none = exam.status !== "making";
      redraw(
        this.root,
        h(
          "div",
          { class: "card-less waiting-question" },
          none
            ? [h("h1", {}, t("noQuestions")), this.fewer(), h("a", { class: "button", href: `#/d/${this.docId}/test` }, t("newExam"))]
            : [
                h("p", { class: "waiting" }, exam.questions.length ? t("waitingNext") : t("waitingFirst")),
                h("p", { class: "quiet" }, t("waitingFirstText")),
              ],
        ),
        this.foot,
      );
      this.drawFoot();
      return;
    }
    const graded = Boolean(question.grade);
    const chosen = graded ? question.given : this.chosen;
    const checkButton = h(
      "button",
      { class: "button", type: "submit", disabled: this.checking || !chosen.trim() },
      this.checking ? t("checking") : t("check"),
    );
    const form = h(
      "form",
      {
        class: "question",
        on: {
          submit: (event) => {
            event.preventDefault();
            this.check();
          },
        },
      },
      h(
        "p",
        { class: "about" },
        [t("questionOf", this.at + 1, exam.count), exam.level && t(`levels.${exam.level}`), question.topic]
          .filter(Boolean)
          .join(" · "),
      ),
      garbledNote(this.doc, this.doc.topics.find((topic) => topic.title === question.topic)?.pages ?? []),
      questionBody(question, {
        chosen,
        locked: this.checking,
        choose: (value) => {
          this.chosen = value;
          checkButton.disabled = !value.trim();
        },
      }),
      !graded && checkButton,
      graded && this.verdict(question),
    );
    redraw(this.root, form, this.foot);
    this.drawFoot();
  }

  verdict(question) {
    const { correct, method, note } = question.grade;
    const last = this.at >= (this.exam.status === "making" ? this.exam.count : this.exam.questions.length) - 1;
    return h(
      "div",
      { class: "after" },
      h(
        "p",
        { class: `verdict-line ${correct ? "right" : "bad"}` },
        h("b", {}, correct ? t("right") : t("wrongAnswer")),
        !correct && ` ${t("rightIs", question.answer)}`,
      ),
      note === "needs_review" && h("p", { class: "quiet" }, t("needsReview")),
      !correct &&
        method === "model" &&
        h("button", { class: "plain", type: "button", on: { click: () => this.countRight() } }, t("countRight")),
      explanation(question, question.given, (evidence) => openPage(this.docId, this.doc.sheets, evidence)),
      h(
        "button",
        { class: "button", type: "button", on: { click: () => (last ? this.finish() : this.turn(this.at + 1)) } },
        last ? t("finish") : t("next"),
      ),
    );
  }

  drawFoot() {
    if (!this.foot?.isConnected) return;
    const { exam } = this;
    const total = exam.status === "making" ? exam.count : exam.questions.length;
    const dots = Array.from({ length: total }, (_, i) => {
      const question = exam.questions[i];
      const state = !question ? "coming" : !question.grade ? "open" : question.grade.correct ? "right" : "bad";
      return h("button", {
        type: "button",
        class: `dot ${state}`,
        "aria-label": t("questionOf", i + 1, total),
        "aria-current": i === this.at ? "step" : null,
        disabled: !question,
        on: { click: () => this.turn(i) },
      });
    });
    const answered = exam.questions.some((q) => q.grade);
    redraw(
      this.foot,
      h("div", { class: "dots" }, dots),
      h(
        "div",
        { class: "foot-actions" },
        exam.status === "making" &&
          exam.questions.length > 0 &&
          h("button", { class: "plain", type: "button", on: { click: () => this.stop() } }, t("stopHere")),
        answered && h("button", { class: "plain", type: "button", on: { click: () => this.finish() } }, t("finish")),
      ),
    );
  }

  turn(index) {
    this.at = index;
    this.chosen = "";
    scrollTo(0, 0);
    this.render();
  }

  async check() {
    const position = this.exam.questions[this.at].position;
    this.checking = true;
    this.render();
    try {
      this.exam = await api.post(`/exams/${this.exam.id}/responses/${position}/check`, { given: this.chosen });
      const grade = this.exam.questions[this.at].grade;
      announce(grade.correct ? t("right") : t("wrongAnswer"));
    } catch (error) {
      this.context.report(error);
    }
    this.checking = false;
    if (this.alive) this.render();
  }

  async act(path, body) {
    try {
      this.exam = await api.post(`/exams/${this.exam.id}${path}`, body);
      if (this.alive) this.render();
    } catch (error) {
      this.context.report(error);
    }
  }

  countRight() {
    return this.act(`/responses/${this.exam.questions[this.at].position}/review`, { correct: true });
  }

  stop() {
    return this.act("/stop", {});
  }

  async finish() {
    await this.act("/finish", {});
    scrollTo(0, 0);
    this.doc = await api.get(`/docs/${this.docId}`);
    this.context.setDoc({ id: this.docId, title: this.doc.title, missed: this.doc.missed, place: this.doc.place });
  }

  // --- result ---------------------------------------------------------------------------------

  fewer() {
    const { exam } = this;
    if (exam.questions.length >= exam.count) return null;
    const reasons = Object.entries(exam.rejected_by ?? {}).sort((a, b) => b[1] - a[1]);
    return h(
      "div",
      { class: "fewer" },
      h("p", {}, t("made", exam.questions.length, exam.count)),
      exam.level === "hard" &&
        !exam.questions.some((q) => q.sort === "family") &&
        h("p", {}, t("noHardSums")),
      exam.questions.some((q) => q.sort === "family") && h("p", {}, t("kindLimit")),
      reasons.length > 0 && [
        h("p", { class: "quiet" }, t("whyFewer")),
        h("ul", { class: "quiet" }, reasons.map(([code, n]) => h("li", {}, `${n} × ${t(`rejected.${code}`)}`))),
      ],
    );
  }

  drawResult() {
    const { questions } = this.exam;
    const right = questions.filter((q) => q.grade?.correct).length;
    const missed = questions.map((q, i) => [q, i]).filter(([q]) => !q.grade?.correct);
    redraw(
      this.root,
      h(
        "div",
        { class: "result" },
        h(
          "h1",
          { class: "figure" },
          h("b", {}, `${right}/${questions.length}`),
          h("span", {}, t("score")),
        ),
        h("p", {}, missed.length ? t("resultSome") : t("resultAll")),
        this.fewer(),
        h("a", { class: "button", href: `#/d/${this.docId}/test` }, t("newExam")),
        h(
          "div",
          { class: "review" },
          missed.map(([question, i]) =>
            h(
              "details",
              {},
              h("summary", {}, h("span", {}, `${i + 1}. ${question.prompt.split("\n\n")[0]}`)),
              questionBody(question, { chosen: question.given, locked: true, name: `q${i}` }),
              explanation(question, question.given, (evidence) => openPage(this.docId, this.doc.sheets, evidence)),
            ),
          ),
        ),
      ),
    );
  }
}
