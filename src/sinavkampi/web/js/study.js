// Reading a note: its topics, the page in the middle, the lesson and the questions about it.
import * as api from "./api.js";
import { announce, h, icon, redraw } from "./dom.js";
import { errorText, listPages, t } from "./i18n.js";
import { fly, glide, play } from "./motion.js";
import { openPage } from "./pagebox.js";
import { drawParts, formulaList, garbledNote, groups, prose, questionText, rich, solutionBlock, steps } from "./parts.js";
import { light, loaded, pageImage, sheet } from "./sheet.js";

const POLL = 1500;

/** The paragraphs of a lesson in reading order. */
const paragraphs = (lesson) => lesson?.sections.flatMap((s) => [s.why, s.what, s.how]) ?? [];

/** An example the app built itself, said to be so. */
const ownExample = (example) => [
  h("p", { class: "tag" }, t("ownExampleNote")),
  ...questionText(example.prompt_parts, "problem"),
  steps(example.steps),
  h("p", { class: "verdict" }, t("answerIs", example.answer)),
];

export class StudyView {
  constructor(context) {
    this.context = context;
    this.docId = context.address.docId;
    this.doc = null;
    this.topic = null; // the id of the topic being read; null on the overview
    this.lessons = new Map(); // topic id -> what the server said last
    this.turns = [];
    this.page = 1; // the page shown beside the lesson
    this.asking = null; // AbortController of the reply being written
    this.timer = null;
    this.alive = true;
  }

  async open(main) {
    this.main = main;
    const [doc, turns] = await Promise.all([api.get(`/docs/${this.docId}`), api.get(`/docs/${this.docId}/turns`)]);
    if (!this.alive) return;
    this.doc = doc;
    this.turns = turns;
    this.build();
    await this.show(this.context.address);
  }

  close() {
    this.alive = false;
    clearTimeout(this.timer);
    this.asking?.abort();
  }

  relabel() {
    this.build();
    this.render({ still: true });
  }

  publish() {
    this.context.setDoc({
      id: this.docId,
      title: this.doc.title,
      missed: this.doc.missed,
      place: this.topic ?? this.doc.place,
    });
  }

  build() {
    this.nav = h("nav", { class: "topics", "aria-label": t("topics") });
    this.center = h("div", { class: "center" });
    this.side = h("aside", { class: "side" });
    this.root = h("div", { class: "study" }, this.nav, this.center, this.side);
    this.main.replaceChildren(this.root);
  }

  /** Where the page and its highlights are now, so that they can move from there. */
  places() {
    const page = this.root.querySelector(".sheet")?.getBoundingClientRect();
    const boxes = [...this.root.querySelectorAll(".sheet [data-box]")].map((n) => n.getBoundingClientRect());
    const notes = [...this.center.querySelectorAll(".part.note p")].map((n) => n.getBoundingClientRect());
    return { page, boxes, notes };
  }

  async show(address) {
    const topics = this.doc.topics;
    const next = Number.isInteger(address.topic) && topics[address.topic] ? address.topic : null;
    const before = this.shown ? this.places() : null;
    const from = this.topic;
    this.topic = next;
    if (next === null && from !== null) this.doc.place = from;
    this.publish();
    clearTimeout(this.timer);
    if (next !== null) {
      this.page = topics[next].pages[0];
      await this.fetchLesson(next);
      if (!this.alive || this.topic !== next) return;
    } else {
      this.cursor = topics[this.doc.place] ? this.doc.place : 0;
      if (topics[this.cursor]?.written) await this.fetchLesson(this.cursor, { peek: true });
    }
    scrollTo(0, 0);
    this.render();
    await this.move(before, from);
    this.shown = true;
    this.poll();
  }

  /** The one movement of the app: lines of the page become the lesson, and go back. */
  async move(before, from) {
    const page = this.root.querySelector(".sheet");
    if (!page) return;
    await loaded(page);
    if (before?.page) glide(page, before.page);
    if (this.topic !== null) {
      const boxes = [...page.querySelectorAll("[data-box]")];
      const notes = [...this.center.querySelectorAll(".part.note p")];
      const sources = before && from === null && before.boxes.length ? before.boxes : boxes.map((b) => b.getBoundingClientRect());
      notes.slice(0, 5).forEach((note, i) => {
        const source = sources[i];
        const to = note.getBoundingClientRect();
        if (!source || to.top > innerHeight) return;
        play(note.parentElement, [{ opacity: 0.2 }, { opacity: 0.2, offset: 0.6 }, { opacity: 1 }], {
          duration: 1000,
          delay: i * 90,
        });
        fly(source, to, i * 90);
      });
    } else if (before?.notes.length) {
      const boxes = [...page.querySelectorAll("[data-box]")];
      before.notes.slice(0, 5).forEach((note, i) => {
        const target = boxes[i]?.getBoundingClientRect();
        if (target && note.top < innerHeight && note.bottom > 0) fly(note, target, i * 70);
      });
    }
  }

  // `peek` shows where the student is on the overview without counting the topic as read.
  async fetchLesson(topic, { peek = false } = {}) {
    const held = this.lessons.get(topic);
    if (held?.state === "ready" && !held.checking && (peek || !held.peeked)) return;
    try {
      const found = await api.get(`/docs/${this.docId}/topics/${topic}${peek ? "?peek=true" : ""}`);
      this.lessons.set(topic, { ...found, peeked: peek });
    } catch (error) {
      // A lesson that is already on the page stays there.
      this.lessons.set(topic, held?.state === "ready" ? { ...held, checking: false } : { state: "failed", error: error.code });
      this.context.report(error);
    }
  }

  /** Asks again while the open lesson is being written, and keeps the progress fresh. */
  poll() {
    clearTimeout(this.timer);
    const open = this.topic === null ? null : this.lessons.get(this.topic);
    const waiting = open?.state === "making" || Boolean(open?.checking);
    const preparing = this.topic === null && this.doc.progress.busy;
    if (!waiting && !preparing) return;
    this.timer = setTimeout(async () => {
      try {
        if (waiting) {
          const topic = this.topic;
          const before = this.lessons.get(topic);
          await this.fetchLesson(topic);
          if (!this.alive || this.topic !== topic) return;
          const now = this.lessons.get(topic);
          if (now.state === "making") this.drawDraft();
          else if (before.state === "ready") {
            if (!now.checking) this.render({ still: true });
          } else {
            this.doc = await api.get(`/docs/${this.docId}`);
            this.render({ still: true });
            await this.move(null, topic);
            announce(this.doc.topics[topic].title);
          }
        } else {
          this.doc = await api.get(`/docs/${this.docId}`);
          if (!this.alive || this.topic !== null) return;
          this.drawTopics();
          this.drawNumbers();
        }
      } catch (error) {
        this.context.report(error);
      }
      if (this.alive) this.poll();
    }, POLL);
  }

  render({ still = false } = {}) {
    this.root.className = this.topic === null ? "study overview" : "study reading";
    this.drawTopics();
    if (this.topic === null) this.drawOverview();
    else this.drawReading(still);
  }

  drawTopics() {
    const list = h(
      "ol",
      {},
      this.doc.topics.map((topic) =>
        h(
          "li",
          {},
          h(
            "a",
            {
              href: `#/d/${this.docId}/t/${topic.id}`,
              "aria-current": topic.id === (this.topic ?? this.cursor) ? "true" : null,
            },
            h("span", { class: "title" }, topic.title),
            h(
              "span",
              { class: "meta" },
              topic.written && h("span", { class: "done", title: t("written"), "aria-label": t("written") }),
              topic.missed > 0 && h("span", { class: "missed" }, t("missedHere", topic.missed)),
            ),
          ),
        ),
      ),
    );
    const current = this.doc.topics[this.topic ?? this.cursor];
    const wasOpen = this.nav.querySelector("details")?.open;
    redraw(
      this.nav,
      h(
        "details",
        { open: wasOpen ?? !matchMedia("(max-width: 860px)").matches },
        h("summary", {}, t("topics"), current && h("span", { class: "quiet" }, current.title)),
        list,
      ),
    );
    if (matchMedia("(max-width: 860px)").matches) this.nav.querySelector("details").open = false;
  }

  // --- overview -------------------------------------------------------------------------

  drawOverview() {
    const { topics, place, sheets } = this.doc;
    const scanned = sheets.filter((s) => s.status === "scanned").map((s) => s.number);
    if (!topics.length) {
      redraw(this.center, h("p", { class: "empty" }, t("allScanned")));
      this.side.replaceChildren();
      return;
    }
    const topic = topics[this.cursor];
    const lesson = this.lessons.get(this.cursor)?.lesson;
    const number = topic.pages[0];
    const boxes = this.boxes(paragraphs(lesson), number);
    const picture = this.sheet(number, boxes);
    redraw(this.center, h("div", { class: "stage" }, picture));
    this.numbers = h("div", { class: "numbers" });
    this.drawNumbers();
    redraw(
      this.side,
      h(
        "div",
        { class: "intro" },
        h("h1", {}, place === null ? t("begin", topic.title) : t("resume", topic.title)),
        h("a", { class: "button", href: `#/d/${this.docId}/t/${topic.id}` }, t(place === null ? "startButton" : "resumeButton")),
        this.numbers,
        scanned.length > 0 && h("p", { class: "quiet" }, t("scannedNotice", listPages(scanned), scanned.length)),
      ),
    );
  }

  drawNumbers() {
    if (!this.numbers) return;
    const { progress, topics, reading } = this.doc;
    const figure = (value, label) => h("div", { class: "figure" }, h("b", {}, value), h("span", {}, label));
    redraw(
      this.numbers,
      figure(`${reading?.read ?? 0}/${topics.length}`, t("readCount")),
      figure(progress.lessons, t("lessonsReady")),
      figure(progress.pool, t("questionsReady")),
    );
  }

  /** One box for each paragraph of the lesson that comes from this page: around its lines. */
  boxes(lists, page) {
    const found = [];
    lists
      .flatMap(groups)
      .filter((group) => group.page !== null)
      .forEach((group, key) => {
        if (group.page !== page) return;
        const rects = group.sentences.flatMap((s) => s.rects ?? []);
        if (rects.length) found.push({ key, rects });
      });
    return found;
  }

  sheet(number, marks) {
    const info = this.doc.sheets[number - 1];
    const node = sheet({
      src: pageImage(this.docId, number),
      ratio: info.ratio,
      marks,
      label: t("page", number),
    });
    for (const mark of marks) node.querySelector(`[data-key="${mark.key}"]`)?.setAttribute("data-box", "");
    return node;
  }

  // --- reading ----------------------------------------------------------------------------

  // The sentences written so far. They carry no page yet: they are not matched with the note.
  drawDraft() {
    const sentences = this.lessons.get(this.topic)?.draft ?? [];
    for (const parts of sentences.slice(this.draft.children.length)) this.draft.append(h("p", {}, drawParts(parts)));
  }

  /** What went wrong, with the command that mends it where there is one. */
  explain(code) {
    const command = this.context.command(code);
    return [errorText(code), command && [" ", h("code", {}, command)]];
  }

  drawReading(still) {
    const topic = this.doc.topics[this.topic];
    const state = this.lessons.get(this.topic) ?? { state: "making" };
    const next = this.doc.topics[this.topic + 1];
    const body = h("article", { class: "lesson" }, h("h1", {}, topic.title));
    const warning = garbledNote(this.doc, topic.pages);
    if (warning) body.append(warning);
    if (state.state === "ready") body.append(...this.lessonBody(state.lesson, state.checking));
    else if (state.state === "failed")
      body.append(
        h("p", {}, t("lessonFailed"), " ", state.error && this.explain(state.error)),
        h("button", { class: "button", type: "button", on: { click: () => this.again() } }, t("tryAgain")),
      );
    else {
      this.draft = h("div", { class: "draft" });
      body.append(
        h("p", { class: "waiting" }, t("writingLesson")),
        h("p", { class: "quiet" }, t("writingMore")),
        this.draft,
      );
      this.drawDraft();
    }
    if (next)
      body.append(h("a", { class: "button next", href: `#/d/${this.docId}/t/${next.id}` }, t("nextTopic", next.title)));
    else body.append(h("a", { class: "button next", href: `#/d/${this.docId}/test` }, t("testTopics")));

    this.talk = h("section", { class: "talk", "aria-label": t("askTitle") });
    this.drawTalk();
    const keep = still ? this.input?.value : "";
    redraw(this.center, body, this.talk, this.askForm());
    if (keep) this.input.value = keep;
    this.drawSide();
  }

  get pointing() {
    return {
      onPage: (page, rects, from) => this.turnTo(page, true, rects, from),
      onPoint: (sentence, tapped, from) => this.point(sentence, tapped, from),
    };
  }

  /** Lights on the page beside the lesson what the sentence pointed at comes from. */
  point(sentence, tapped = false, from = null) {
    if (!sentence) {
      for (const line of this.side.querySelectorAll(".hl.lit")) line.remove();
      return;
    }
    if (sentence.page !== this.page) this.turnTo(sentence.page);
    const picture = this.side.querySelector(".sheet");
    if (picture) light(picture, sentence.rects ?? []);
    if (tapped) {
      this.side.classList.add("open");
      this.toPage(from, picture);
    }
  }

  /** The words go to the place of the page they came from. */
  toPage(from, picture) {
    const line = picture?.querySelector(".hl.lit");
    if (from && line) fly(from.getClientRects()[0], line.getBoundingClientRect());
  }

  lessonBody(lesson, checking) {
    const several = lesson.sections.length > 1;
    return [
      h(
        "p",
        { class: "key" },
        h("span", { class: "key-note" }, t("fromPage", lesson.pages[0])),
        h("span", { class: "key-added" }, t("added")),
      ),
      ...lesson.sections.flatMap((section) => [
        several && h("h2", {}, rich(section, "title")),
        ...prose(section.why, this.pointing),
        ...prose(section.what, this.pointing),
        formulaList(section.formulas, { titled: false }),
        ...prose(section.how, this.pointing),
        solutionBlock(section.solution, this.pointing.onPage),
      ]),
      lesson.unsolved?.length &&
        h(
          "p",
          {},
          t("solvedInNote"),
          " ",
          h(
            "button",
            {
              class: "plain",
              type: "button",
              on: { click: () => openPage(this.docId, this.doc.sheets, { page: lesson.unsolved[0] }) },
            },
            t("page", listPages(lesson.unsolved)),
          ),
        ),
      ...(lesson.own_examples ?? []).map((example) =>
        h("section", { class: "worked" }, h("h2", {}, t("ownExample")), ...ownExample(example)),
      ),
      lesson.examples?.length &&
        h(
          "section",
          {},
          h("h2", {}, t("workedElsewhere")),
          h(
            "ul",
            {},
            ...lesson.examples.map((found) =>
              h("li", {}, h("a", { href: `#/d/${this.docId}/t/${found.id}` }, found.title), ` (${t("fromPage", found.page)})`),
            ),
          ),
        ),
      lesson.mistake && h("section", {}, h("h2", {}, t("mistake")), h("p", {}, rich(lesson, "mistake"))),
      checking && h("section", { class: "check" }, h("h2", {}, t("checkSelf")), h("p", { class: "tag" }, t("checking"))),
      !checking && lesson.check && this.checkView(lesson.check),
      h("button", { class: "plain", type: "button", on: { click: () => this.again() } }, t("writeAgain")),
    ].filter(Boolean);
  }

  checkView(check) {
    const section = h(
      "section",
      { class: "check" },
      h("h2", {}, t("checkSelf")),
      h("div", { class: "asked" }, questionText(check.prompt_parts)),
    );
    if (check.options) {
      const verdict = h("p", { class: "verdict", role: "status" });
      const note = h("p", { class: "why" });
      const why = h(
        "div",
        { class: "explanation", hidden: true },
        verdict,
        note,
        check.why && h("p", { class: "quiet" }, rich(check, "why")),
        check.steps?.length > 0 && [h("h3", {}, t("solution")), steps(check.steps)],
      );
      const buttons = check.options.map((option, i) =>
        h(
          "button",
          {
            class: "option",
            type: "button",
            on: {
              click: (event) => {
                buttons.forEach((button, k) => {
                  button.disabled = true;
                  if (check.options[k] === check.answer) button.classList.add("right");
                });
                const right = option === check.answer;
                if (!right) event.currentTarget.classList.add("bad");
                verdict.textContent = right ? t("right") : `${t("wrongAnswer")} ${t("rightIs", check.answer)}`;
                note.textContent = right ? "" : (check.notes?.[option] ?? "");
                why.hidden = false;
              },
            },
          },
          h("span", {}, drawParts(check.options_parts[i])),
        ),
      );
      section.append(h("div", { class: "options" }, buttons), why);
    } else {
      const answer = h(
        "div",
        { class: "answer", hidden: true },
        steps(check.steps),
        h("b", {}, check.answer),
      );
      const reveal = (event) => {
        answer.hidden = false;
        event.currentTarget.remove();
      };
      section.append(
        h("button", { class: "button ghost", type: "button", on: { click: reveal } }, t("showAnswer")),
        answer,
      );
    }
    return section;
  }

  async again() {
    const topic = this.topic;
    try {
      this.context.clear();
      this.lessons.set(topic, await api.post(`/docs/${this.docId}/topics/${topic}/again`));
      this.render({ still: true });
      this.poll();
    } catch (error) {
      this.context.report(error);
    }
  }

  drawSide() {
    const topic = this.doc.topics[this.topic];
    const pages = topic.pages.includes(this.page) ? topic.pages : [this.page, ...topic.pages].sort((a, b) => a - b);
    const lesson = this.lessons.get(this.topic)?.lesson;
    const picture = this.sheet(this.page, this.boxes(paragraphs(lesson), this.page));
    const at = pages.indexOf(this.page);
    const step = (name, label, to) =>
      h(
        "button",
        {
          class: "icon",
          type: "button",
          "aria-label": label,
          disabled: to === undefined,
          on: { click: () => this.turnTo(to) },
        },
        icon(name),
      );
    redraw(
      this.side,
      h(
        "div",
        { class: "paper" },
        h("div", { class: "stage" }, picture),
        h(
          "div",
          { class: "pager" },
          step("previous", t("previousPage"), pages[at - 1]),
          h("span", {}, t("page", this.page)),
          step("next", t("nextPage"), pages[at + 1]),
          h("button", { class: "icon close", type: "button", "aria-label": t("closePage"), on: { click: () => this.side.classList.remove("open") } }, icon("close")),
        ),
      ),
    );
  }

  turnTo(page, reveal = false, rects = [], from = null) {
    this.page = page;
    this.drawSide();
    const picture = this.side.querySelector(".sheet");
    if (picture && rects.length) light(picture, rects);
    if (reveal) {
      this.side.classList.add("open");
      if (from) this.toPage(from, picture);
      else play(this.side.querySelector(".sheet"), [{ transform: "scale(0.97)" }, { transform: "none" }], { duration: 500 });
    }
  }

  // --- questions --------------------------------------------------------------------------

  askForm() {
    this.input = h("input", {
      type: "text",
      name: "question",
      maxLength: 500,
      autocomplete: "off",
      placeholder: t("askHint"),
      "aria-label": t("askLabel"),
    });
    this.sendButton = h("button", { class: "button", type: "submit" }, t("ask"));
    const quick = t("quick").map((text) =>
      h("button", { class: "plain", type: "button", on: { click: () => this.ask(text) } }, text),
    );
    return h(
      "form",
      {
        class: "ask",
        on: {
          submit: (event) => {
            event.preventDefault();
            if (this.asking) this.asking.abort();
            else this.ask(this.input.value);
          },
        },
      },
      this.turns.some((turn) => this.topicOf(turn) === this.topic) && h("div", { class: "quick" }, quick),
      h("div", { class: "row" }, this.input, this.sendButton),
    );
  }

  // An answer saved before there was a conversation has no topic: it goes to the topic of
  // the page it quotes, or to the first one.
  topicOf(turn) {
    if (turn.topic !== null) return turn.topic;
    const page = turn.reply.sentences.find((sentence) => sentence?.page)?.page;
    const found = this.doc.topics.findIndex((topic) => topic.pages.includes(page));
    return Math.max(found, 0);
  }

  drawTalk() {
    const turns = this.turns.filter((turn) => this.topicOf(turn) === this.topic || turn.live);
    redraw(
      this.talk,
      turns.length === 0 && h("h2", {}, t("askTitle")),
      turns.map((turn) => this.turnView(turn)),
    );
  }

  turnView(turn) {
    const { reply } = turn;
    const elsewhere = turn.topic !== null && turn.topic !== this.topic && this.doc.topics[turn.topic];
    const messages = { not_in_document: t("notInDocument"), unverified: t("unverified"), stopped: t("stopped") };
    return h(
      "div",
      { class: turn.waiting && reply.sentences.length ? "turn unchecked" : "turn" },
      h("p", { class: "question" }, turn.question),
      elsewhere &&
        h("p", { class: "quiet" }, h("a", { href: `#/d/${this.docId}/t/${turn.topic}` }, elsewhere.title)),
      reply.formulas?.length || reply.solution ? garbledNote(this.doc, this.doc.topics[turn.topic]?.pages ?? []) : null,
      prose(reply.sentences.filter(Boolean), this.pointing),
      formulaList(reply.formulas),
      solutionBlock(reply.solution, this.pointing.onPage),
      reply.example && h("div", { class: "worked" }, ...ownExample(reply.example)),
      messages[reply.status] && h("p", { class: "quiet" }, messages[reply.status]),
      turn.error && h("p", { class: "wrong" }, this.explain(turn.error)),
      turn.waiting && h("p", { class: "waiting" }, turn.waiting),
      turn.id &&
        h("button", { class: "plain remove", type: "button", on: { click: () => this.forget(turn) } }, t("removeTurn")),
    );
  }

  async forget(turn) {
    try {
      await api.remove(`/turns/${turn.id}`);
      this.turns = this.turns.filter((other) => other !== turn);
      this.drawTalk();
    } catch (error) {
      this.context.report(error);
    }
  }

  async ask(text) {
    const question = text.trim();
    if (question.length < 2 || this.asking) return;
    this.context.clear();
    const at = this.topic;
    const turn = {
      question,
      topic: at,
      live: true,
      waiting: t("searching"),
      reply: { status: "", sentences: [], formulas: [], solution: null },
    };
    this.turns.push(turn);
    this.input.value = "";
    const asking = (this.asking = new AbortController());
    this.sendButton.textContent = t("stop");
    this.drawTalk();
    this.talk.lastElementChild.scrollIntoView({ block: "start", behavior: "smooth" });
    let drawn = null;
    const redrawTalk = () => {
      drawn ??= requestAnimationFrame(() => {
        drawn = null;
        if (this.alive && this.topic === at) this.drawTalk();
      });
    };
    try {
      for await (const event of api.stream(`/docs/${this.docId}/ask`, { question, topic: at }, asking.signal)) {
        if (event.type === "topic") {
          turn.topic = event.id;
          turn.waiting = t("thinking", event.title);
          if (event.id === at) this.page = event.pages[0];
        } else if (event.type === "sentence") {
          turn.reply.sentences[event.i] = { text: event.text, text_parts: event.text_parts, page: null };
          turn.waiting = t("notYetChecked");
        } else if (event.type === "source") {
          const { type, i, ...source } = event;
          turn.reply.sentences[i] = source;
        } else if (event.type === "drop") {
          turn.reply.sentences[event.i] = null; // the note says otherwise
        } else if (event.type === "formulas" || event.type === "solution" || event.type === "example") {
          turn.reply[event.type] = event[event.type];
        } else if (event.type === "done") {
          turn.reply.status = event.status;
          turn.id = event.id;
          turn.waiting = null;
          announce(turn.reply.sentences.filter(Boolean).map((s) => s.text.replaceAll("$", "")).join(" "));
        } else if (event.type === "error") {
          turn.error = event.code;
          turn.waiting = null;
        }
        redrawTalk();
      }
    } catch (error) {
      turn.waiting = null;
      if (error.name === "AbortError") turn.reply.status = "stopped";
      else {
        turn.error = error.code ?? "unexpected";
        if (error.code !== "not_found") this.context.report(error);
      }
    }
    turn.waiting = null;
    this.asking = null;
    if (!this.alive) return;
    this.sendButton.textContent = t("ask");
    const value = this.input.value;
    if (this.topic === at) {
      this.drawTalk();
      this.center.querySelector(".ask").replaceWith(this.askForm());
      this.input.value = value;
      this.drawSide();
    }
    // The question may have stopped the lesson that was being written; ask for it again.
    this.poll();
  }
}
