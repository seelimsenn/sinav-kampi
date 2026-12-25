import * as api from "./api.js";
import { announce, confirmRow, h, icon, redraw } from "./dom.js";
import { droppedText, errorText, listPages, t } from "./i18n.js";
import { play } from "./motion.js";
import { drawRail, Reader } from "./reader.js";

const HUES = ["yellow", "green", "blue", "pink"];
const needsSetup = (code) => code === "not_running" || code === "model_missing";
const hueOf = (answer) => answer.hue ?? HUES[answer.n % HUES.length];

export class StudyView {
  constructor({ address, go, report, clear, setDocName, status }) {
    Object.assign(this, { address, go, report, clear, setDocName, status });
    this.shown = null; // the answer whose notes are in the margin
    this.chosen = -1; // the note whose flag is out
    this.reading = [];
    this.closed = false;
  }

  async open(main) {
    const { docId, examId, position } = this.address;
    const [doc, answers, exam] = await Promise.all([
      api.get(`/docs/${docId}`),
      api.get(`/docs/${docId}/answers`),
      examId ? api.get(`/exams/${examId}`) : null,
    ]);
    if (this.closed) return;
    const missed = exam?.questions.find((question) => question.position === position && question.evidence);
    this.doc = doc;
    this.answers = answers;
    this.setDocName(doc.title);
    this.reader = new Reader(doc, { onPage: () => this.drawRail(), page: missed?.evidence.page });
    this.rail = h("nav", { class: "rail", on: { keydown: (event) => this.railKeys(event) } });
    this.margin = h("section", { class: "margin", on: { scroll: () => this.reader.redrawRibbon() } });
    this.answerBox = h("article", { class: "answer", hidden: true });
    this.index = h("div", {});
    this.main = main;
    this.margin.append(this.askForm(), this.answerBox, this.index);
    main.replaceChildren(
      h("div", { class: "study" }, h("h1", { class: "unseen" }, doc.title), this.rail, this.reader.stage, this.margin, this.reader.ribbon),
    );
    this.keys = (event) => this.pageKeys(event);
    addEventListener("keydown", this.keys);
    this.drawRail();
    this.drawIndex();
    await this.reader.fill();
    if (missed) await this.openMissed(missed);
    else if (matchMedia("(min-width: 900px)").matches) this.question.focus({ preventScroll: true });
  }

  close() {
    this.closed = true;
    this.running?.abort();
    this.reader?.close();
    removeEventListener("keydown", this.keys);
  }

  relabel() {
    const typed = this.question.value;
    const form = this.askForm();
    this.margin.replaceChild(form, this.margin.firstElementChild);
    this.question.value = typed;
    this.reader.relabel();
    this.drawRail();
    this.drawAnswer();
    this.drawIndex();
  }

  pageKeys(event) {
    if (event.target.closest("input, textarea, .rail, [popover]") || event.metaKey || event.ctrlKey || event.altKey) return;
    if (event.key === "ArrowLeft") this.reader.turnTo(this.reader.page - 1);
    else if (event.key === "ArrowRight") this.reader.turnTo(this.reader.page + 1);
    else if (event.key === "/") {
      event.preventDefault();
      this.question.focus();
    }
  }

  async railKeys(event) {
    const step = { ArrowUp: -1, ArrowLeft: -1, ArrowDown: 1, ArrowRight: 1 }[event.key];
    if (!step) return;
    event.preventDefault();
    await this.reader.turnTo(this.reader.page + step);
    this.rail.querySelector("[aria-current]")?.focus();
  }

  /* Page rail */

  flags() {
    const flags = new Map();
    const add = (page, hue) => flags.set(page, [...(flags.get(page) ?? []), hue]);
    for (const answer of this.answers) for (const claim of answer.claims) add(claim.evidence.page, hueOf(answer));
    if (this.shown?.live) for (const claim of this.shown.claims) add(claim.evidence.page, hueOf(this.shown));
    for (const miss of this.doc.missed) add(miss.page, "red");
    return flags;
  }

  drawRail() {
    drawRail(this.rail, this.doc, {
      page: this.reader.page,
      reading: this.reading,
      flags: this.flags(),
      onTurn: (number) => {
        this.choose(-1);
        this.reader.turnTo(number);
      },
    });
  }

  /** The page that has just given a sentence shows its flag coming out. */
  pullFlag(page) {
    const flag = this.rail.children[page - 1]?.querySelector(`[data-hue="${hueOf(this.shown)}"]`);
    if (flag) play(flag, [{ transform: "scaleX(0)" }, { transform: "none" }], { duration: 320 });
  }

  /* Asking */

  askForm() {
    const noText = this.doc.sheets.every((sheet) => sheet.status !== "text");
    this.question = h("textarea", {
      id: "question",
      rows: 1,
      maxLength: 500,
      placeholder: t("askHint"),
      disabled: noText,
      on: {
        keydown: (event) => {
          if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
            event.preventDefault();
            this.ask();
          }
        },
      },
    });
    this.askButton = h("button", { class: "act main", type: "submit", disabled: noText }, t(this.running ? "stop" : "ask"));
    const scanned = this.doc.sheets.filter((sheet) => sheet.status === "scanned").map((sheet) => sheet.number);
    return h(
      "form",
      {
        class: "ask",
        on: {
          submit: (event) => {
            event.preventDefault();
            if (this.running) this.running.abort();
            else this.ask();
          },
        },
      },
      h("label", { for: "question" }, t("askLabel")),
      h("div", { class: "line" }, this.question, this.askButton),
      noText
        ? h("p", { class: "quiet" }, t("allScanned"))
        : scanned.length > 0 && h("p", { class: "quiet" }, t("scannedNotice", listPages(scanned), scanned.length)),
      !noText && !this.doc.embedded && h("p", { class: "quiet" }, t("keywordOnly")),
    );
  }

  async ask() {
    const question = this.question.value.trim();
    if (!question || this.running) return;
    const running = new AbortController();
    this.running = running;
    this.clear();
    this.askButton.textContent = t("stop");
    this.question.value = "";
    this.choose(-1);
    const answer = {
      live: true,
      n: (this.answers.at(-1)?.n ?? -1) + 1,
      question,
      phase: "searching",
      claims: [],
      dropped: [],
      pages: [],
    };
    this.show(answer);
    this.drawIndex();
    this.margin.scrollTo({ top: 0 });
    try {
      for await (const event of api.stream(`/docs/${this.doc.id}/ask`, { question }, running.signal)) {
        this.receive(answer, event);
      }
      if (answer.phase !== "done" && answer.phase !== "failed") answer.phase = "stopped";
    } catch (error) {
      answer.phase = error.name === "AbortError" ? "stopped" : "failed";
      answer.error = error.code;
      if (needsSetup(error.code) || (error.name !== "AbortError" && !error.code)) this.report(error);
    }
    if (this.running === running) this.running = null;
    if (this.closed) return;
    this.reading = [];
    this.askButton.textContent = t("ask");
    // A question that got no full answer goes back in the field, ready to change or resend.
    if (answer.phase !== "done" && !this.question.value) this.question.value = question;
    this.drawAnswer();
    this.drawRail();
    this.drawIndex();
  }

  receive(answer, event) {
    if (event.type === "passages") {
      answer.phase = "reading";
      answer.pages = event.pages;
      answer.keywordOnly = event.keyword_only;
      this.reading = event.pages;
    } else if (event.type === "claim") {
      answer.claims.push({ text: event.text, evidence: event.evidence });
      this.drawAnswer();
      this.drawRail();
      const first = answer.claims.length === 1;
      const note = this.answerBox.querySelector(".note:last-child");
      play(note, [{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }]);
      this.pullFlag(event.evidence.page);
      announce(event.text);
      if (first && this.shown === answer) this.choose(0);
      return;
    } else if (event.type === "dropped") {
      answer.dropped.push(event);
    } else if (event.type === "done") {
      Object.assign(answer, { phase: "done", status: event.status, id: event.id, n: event.n, live: false });
      this.answers.push(answer);
      if (event.status !== "answered") announce(t(event.status === "unverified" ? "unverified" : "notInDocument"));
    } else if (event.type === "error") {
      Object.assign(answer, { phase: "failed", error: event.code });
      if (needsSetup(event.code)) this.report({ code: event.code });
    }
    this.drawAnswer();
    this.drawRail();
  }

  /* Notes */

  show(answer) {
    this.shown = answer;
    this.chosen = -1;
    this.reader.clearMark();
    this.drawAnswer();
  }

  drawAnswer() {
    const answer = this.shown;
    this.answerBox.hidden = !answer;
    if (!answer) return;
    this.answerBox.dataset.hue = hueOf(answer);
    const lines = { searching: () => t("searching"), reading: () => t("reading", listPages(answer.pages)) };
    const line = answer.claims.length && answer.live && lines[answer.phase] ? t("checking") : lines[answer.phase]?.();
    redraw(
      this.answerBox,
      h("h2", {}, answer.question),
      // A document without vectors already says this under the question field.
      ...(answer.keywordOnly && this.doc.embedded ? [h("p", { class: "quiet" }, t("keywordOnly"))] : []),
      ...(answer.missed ? [this.missedFacts(answer)] : []),
      ...(line && answer.claims.length === 0 ? [h("p", { class: "stage-line" }, line)] : []),
      ...this.outcome(answer),
      ...(answer.claims.length
        ? [h("ol", { class: "notes" }, answer.claims.map((claim, index) => this.note(claim, index)))]
        : []),
      ...(line && answer.claims.length ? [h("p", { class: "stage-line" }, line)] : []),
      ...this.checks(answer),
    );
    if (this.chosen >= 0 && this.reader.mark) {
      this.reader.mark.anchor = this.answerBox.querySelectorAll(".note button")[this.chosen];
      this.reader.redrawRibbon();
    }
  }

  outcome({ phase, status, error, pages }) {
    if (phase === "failed") {
      const words = needsSetup(error) ? t("notReady") : errorText(error);
      return [h("p", { class: "outcome error" }, words), ...this.places(pages)];
    }
    if (phase === "stopped") return [h("p", { class: "outcome" }, t("stopped"))];
    if (phase !== "done" || status === "answered") return [];
    const unverified = status === "unverified";
    const more = unverified ? "unverifiedMore" : pages.length ? "notInDocumentMore" : "notInDocumentNone";
    return [
      h("p", { class: "outcome" }, h("strong", {}, t(unverified ? "unverified" : "notInDocument")), t(more)),
      ...this.places(pages),
    ];
  }

  places(pages) {
    if (!pages?.length) return [];
    const link = (page) =>
      h("button", { class: "act small", type: "button", on: { click: () => this.reader.turnTo(page) } }, t("pageN", page));
    return [h("div", { class: "page-links" }, pages.map(link))];
  }

  note(claim, index) {
    // A claim that only repeats the document is shown once, in the document's own type.
    const bare = (text) => text.replace(/[\s.,;:!?…"“”]+/g, " ").trim().toLocaleLowerCase("tr");
    const echo = !this.shown.missed && bare(claim.text) === bare(claim.evidence.quote);
    return h(
      "li",
      { class: "note" },
      h(
        "button",
        { type: "button", "aria-pressed": String(index === this.chosen), on: { click: () => this.choose(index) } },
        !echo && h("span", { class: "claim" }, this.shown.missed ? `${t("right")}: ${claim.text}` : claim.text),
        h("q", { class: "quote" }, claim.evidence.quote),
        h("span", { class: "where" }, t("pageN", claim.evidence.page)),
      ),
    );
  }

  checks({ phase, claims, dropped, missed }) {
    if (phase !== "done" || missed) return [];
    const list = dropped.length > 0 && [
      h("summary", {}, t("dropped", dropped.length)),
      h("ul", {}, dropped.map((item) => h("li", {}, h("s", {}, item.text), " ", droppedText(item.reason)))),
    ];
    return [
      h(
        "div",
        { class: "checked quiet" },
        claims.length > 0 && h("p", {}, t("quotesFound", claims.length)),
        list && h("details", {}, list),
      ),
    ];
  }

  async choose(index) {
    this.chosen = index;
    const buttons = [...this.answerBox.querySelectorAll(".note button")];
    buttons.forEach((button, at) => button.setAttribute("aria-pressed", String(at === index)));
    if (index < 0) return this.reader.clearMark();
    try {
      await this.reader.follow(this.shown.claims[index].evidence, hueOf(this.shown), buttons[index]);
    } catch (error) {
      this.report(error);
    }
  }

  missedFacts({ given }) {
    const back = `#/d/${this.doc.id}/exam/${this.address.examId}`;
    return h(
      "div",
      { class: "missed-facts" },
      h("p", {}, `${t("given")}: ${given || t("blank")}`),
      h("a", { href: back }, t("backToResult")),
    );
  }

  /** An exam question opened on the page that settles it. Red only if it was answered wrongly. */
  async openMissed(question) {
    this.show({
      hue: question.grade?.correct ? "green" : "red",
      missed: true,
      given: question.given,
      phase: "done",
      status: "answered",
      question: question.prompt,
      claims: [{ text: question.answer, evidence: question.evidence }],
      dropped: [],
      pages: [],
    });
    await this.choose(0);
  }

  /* Below the notes: earlier questions, then the document's headings */

  drawIndex() {
    const earlier = this.answers.filter((answer) => answer !== this.shown).reverse();
    redraw(
      this.index,
      ...(earlier.length ? [this.earlier(earlier)] : []),
      ...(this.doc.outline.length ? [this.outline()] : []),
    );
  }

  earlier(answers) {
    const row = (answer) =>
      h(
        "li",
        {},
        h(
          "button",
          { type: "button", on: { click: () => this.reopen(answer) } },
          h("span", { class: "what" }, answer.question),
          answer.claims.length
            ? h("span", { class: "marks", "aria-hidden": "true" }, answer.claims.map(() => h("i", { "data-hue": hueOf(answer) })))
            : h("span", { class: "page-no" }, t(answer.status === "unverified" ? "unverifiedShort" : "notInDocument")),
        ),
        h(
          "button",
          {
            class: "icon",
            type: "button",
            title: t("removeAnswer"),
            "aria-label": `${t("removeAnswer")}: ${answer.question}`,
            on: { click: () => ((this.removing = answer), this.drawIndex()) },
          },
          icon("close"),
        ),
        this.removing === answer &&
          confirmRow(t("confirmRemoveAnswer"), t("delete"), t("keep"), () => this.removeAnswer(answer), () => {
            this.removing = null;
            this.drawIndex();
          }),
      );
    return h("section", { class: "index" }, h("h2", {}, t("earlier")), h("ul", {}, answers.map(row)));
  }

  outline() {
    const row = ({ title, page }) =>
      h(
        "li",
        {},
        h(
          "button",
          { type: "button", on: { click: () => (this.choose(-1), this.reader.turnTo(page)) } },
          h("span", { class: "what" }, title),
          h("span", { class: "page-no" }, String(page)),
        ),
      );
    return h("section", { class: "index" }, h("h2", {}, t("outline")), h("ol", {}, this.doc.outline.map(row)));
  }

  reopen(answer) {
    this.running?.abort();
    this.show(answer);
    this.drawIndex();
    this.margin.scrollTo({ top: 0 });
    if (answer.claims.length) this.choose(0);
  }

  async removeAnswer(answer) {
    try {
      await api.remove(`/answers/${answer.id}`);
      this.answers = this.answers.filter((other) => other !== answer);
      this.drawIndex();
      this.drawRail();
    } catch (error) {
      this.report(error);
    }
  }
}
