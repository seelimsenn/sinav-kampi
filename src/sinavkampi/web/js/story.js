// What the app does, scene by scene, shown with its real output on the sample note.
import { h } from "./dom.js";
import { t } from "./i18n.js";
import { fly, isCalm, play } from "./motion.js";
import { drawParts, formulaList, prose, questionText, rich, solutionBlock, steps } from "./parts.js";
import { sheet } from "./sheet.js";

const figure = (value, label) => h("div", { class: "figure" }, h("b", {}, value), h("span", {}, label));

/** A page of the sample with the places the sentences come from already lit. */
function page(demo, number, sentences = []) {
  const rects = sentences.flatMap((s) => (s.page === number ? (s.rects ?? []) : []));
  const node = sheet({
    src: demo.sheets[number],
    ratio: demo.ratio,
    label: demo.title,
    marks: rects.length ? [{ key: 0, rects }] : [],
  });
  for (const line of node.querySelectorAll(".hl")) line.classList.add("on");
  return node;
}

/** A strip of light goes from the line of the page to the paragraph it became. */
function lineToParagraph(node) {
  const from = node.querySelector(".sheet .hl");
  const to = node.querySelector(".part.note p");
  if (!from || !to || to.getBoundingClientRect().top > innerHeight) return;
  play(to, [{ opacity: 0.2 }, { opacity: 0.2, offset: 0.6 }, { opacity: 1 }], { duration: 900 });
  fly(from.getBoundingClientRect(), to.getBoundingClientRect());
}

const turn = (asked) =>
  h(
    "div",
    { class: "turn" },
    h("p", { class: "question" }, asked.question),
    prose(asked.reply.sentences),
    formulaList(asked.reply.formulas),
    solutionBlock(asked.reply.solution),
  );

/** A graded question as the exam shows it: the right option, and the one picked if wrong. */
const question = (q) => [
  h("div", { class: "prompt" }, questionText(q.prompt_parts)),
  q.sort === "family" && h("p", { class: "quiet" }, t("ownQuestion")),
  q.options.length > 0 &&
    h(
      "div",
      { class: "options" },
      q.options.map((option, i) =>
        h(
          "div",
          { class: `option ${option === q.answer ? "right" : option === q.picked ? "bad" : ""}` },
          h("span", {}, drawParts(q.options_parts[i])),
        ),
      ),
    ),
];

/** Each scene: the sentence, the big object in the middle and, at the side, a number if any. */
function scenes(demo) {
  const [section] = demo.lesson.sections;
  const told = [...section.why, ...section.what];
  const noted = told.find((s) => s.page);
  const solution = demo.lesson.sections.map((s) => s.solution).find(Boolean);
  const own = demo.lesson.own_examples?.[0];
  return [
    {
      text: t("scene.topics"),
      object: () => [
        page(demo, demo.lesson.pages[0]),
        h("ol", { class: "scene-topics" }, demo.topics.map((title) => h("li", {}, title))),
      ],
      number: () => figure(demo.topics.length, t("scene.topicCount")),
    },
    {
      text: t("scene.lesson"),
      object: () => [
        noted && page(demo, noted.page, told),
        h("div", { class: "scene-text" }, h("h3", {}, rich(section, "title")), prose(section.why), prose(section.what), prose(section.how)),
      ],
      enter: lineToParagraph,
    },
    section.formulas.length > 0 && {
      text: t("scene.formula"),
      object: () => [h("div", { class: "scene-text" }, formulaList(section.formulas, { titled: false }))],
    },
    solution && {
      text: t("scene.steps"),
      object: () => [h("div", { class: "scene-text" }, solutionBlock(solution))],
      number: () => figure(solution.steps.length, t("scene.stepCount")),
    },
    own && {
      text: t("scene.own"),
      object: () => [
        h(
          "div",
          { class: "scene-text" },
          h("p", { class: "tag" }, t("ownExampleNote")),
          questionText(own.prompt_parts, "problem"),
          steps(own.steps),
          h("p", { class: "verdict" }, t("answerIs", own.answer)),
        ),
      ],
    },
    demo.ask && {
      text: t("scene.ask"),
      object: () => [h("div", { class: "scene-text" }, turn(demo.ask))],
    },
    demo.more && {
      text: t("scene.more"),
      object: () => [h("div", { class: "scene-text" }, turn(demo.more))],
    },
    demo.hard && {
      text: t("scene.hard"),
      object: () => [h("div", { class: "scene-text" }, question(demo.hard), steps(demo.hard.steps))],
    },
    demo.missed && {
      text: t("scene.missed"),
      object: () => [
        h(
          "div",
          { class: "scene-text" },
          question(demo.missed),
          h("p", { class: "why" }, drawParts([demo.missed.why])),
        ),
      ],
    },
  ].filter(Boolean);
}

/** The highlighted lines of the sample page light up once and travel to where the lesson says them. */
function arrive(node, counts) {
  const lines = [...node.querySelectorAll(".sheet .hl")];
  const paragraphs = [...node.querySelectorAll(".part.note p")];
  let first = 0;
  paragraphs.forEach((paragraph, i) => {
    const own = lines.slice(first, first + counts[i]);
    first += counts[i];
    const delay = 300 + i * 900;
    for (const line of own) setTimeout(() => line.classList.add("on"), delay);
    play(paragraph, [{ opacity: 0.15 }, { opacity: 1 }], { delay: delay + 600, duration: 500 });
    if (own[0] && paragraph.getBoundingClientRect().top < innerHeight)
      fly(own[0].getBoundingClientRect(), paragraph.getBoundingClientRect(), delay + 200);
  });
}

let played = false; // once a visit: a change of language or theme does not replay it

/** The first screen of an empty desk, beside its buttons: a page of the sample becoming a lesson. */
export function firstSight(demo) {
  const [section] = demo.lesson.sections;
  const noted = [...section.why, ...section.what, ...section.how].filter((s) => s.page === 7).slice(0, 2);
  if (!noted.length) return null;
  const sheetNode = page(demo, 7, noted);
  const node = h(
    "div",
    { class: "welcome-show" },
    sheetNode,
    h(
      "div",
      { class: "scene-text" },
      h("h3", {}, rich(section, "title")),
      noted.map((sentence) => prose([sentence])),
      h("p", { class: "quiet small" }, t("scene.fromSample")),
    ),
  );
  let seen;
  if (!played && !isCalm()) {
    for (const line of node.querySelectorAll(".hl")) line.classList.remove("on");
    seen = new IntersectionObserver(
      (entries) => {
        if (!entries.some((entry) => entry.isIntersecting)) return;
        seen.disconnect();
        played = true;
        arrive(node, noted.map((s) => s.rects?.length ?? 0));
      },
      { rootMargin: "0px 0px -15% 0px" },
    );
    seen.observe(sheetNode);
  }
  return { node, stop: () => seen?.disconnect() };
}

export function story(demo, choose) {
  const panel = (scene) =>
    h(
      "section",
      { class: "scene" },
      h("h2", {}, scene.text),
      h("div", { class: "scene-object" }, scene.object()),
      h("div", { class: "scene-number" }, scene.number?.()),
    );
  const list = scenes(demo);
  const panels = list.map(panel);
  // Each scene moves once, when the reader first reaches it.
  const seen = new IntersectionObserver(
    (entries) => {
      for (const entry of entries.filter((e) => e.isIntersecting)) {
        seen.unobserve(entry.target);
        const scene = list[panels.indexOf(entry.target)];
        play(entry.target, [{ opacity: 0, transform: "translateY(18px)" }, { opacity: 1, transform: "none" }], {
          duration: 500,
        }).then(() => scene.enter?.(entry.target));
      }
    },
    { rootMargin: "0px 0px -35% 0px" },
  );
  for (const node of panels) seen.observe(node);
  const end = h(
    "div",
    { class: "story-end" },
    h("button", { class: "button", type: "button", on: { click: choose } }, t("choosePdf")),
    h("p", { class: "quiet small" }, t("scene.fromSample")),
  );
  return { node: h("div", { class: "story" }, panels, end), stop: () => seen.disconnect() };
}
