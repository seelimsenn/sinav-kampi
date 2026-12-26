// Five scenes of what the app does, shown with its real output on the sample note.
import { h } from "./dom.js";
import { t } from "./i18n.js";
import { math } from "./math.js";
import { fly, isCalm, play } from "./motion.js";
import { steps } from "./parts.js";
import { sheet } from "./sheet.js";

const figure = (value, label) => h("div", { class: "figure" }, h("b", {}, value), h("span", {}, label));

function page(demo, which) {
  const { src, rects = [] } = demo[which];
  const node = sheet({ src, ratio: demo.ratio, label: demo.title, marks: rects.length ? [{ key: 0, rects }] : [] });
  for (const line of node.querySelectorAll(".hl")) line.classList.add("on");
  return node;
}

/** Each scene: the sentence, the big object in the middle and, at the side, a number if any. */
function scenes(demo) {
  return [
    {
      text: t("scene.topics"),
      object: () => [
        page(demo, "page"),
        h("ol", { class: "scene-topics" }, demo.topics.map((title) => h("li", {}, title))),
      ],
      number: () => figure(demo.topics.length, t("scene.topicCount")),
    },
    {
      text: t("scene.mark"),
      object: () => [
        page(demo, "sentence"),
        h(
          "div",
          { class: "scene-lines" },
          h("div", { class: "part note" }, h("span", { class: "tag from" }, t("fromPage", demo.sentence.number)), h("p", {}, h("mark", {}, demo.sentence.text))),
          h("div", { class: "part added" }, h("span", { class: "tag" }, t("added")), h("p", {}, demo.added.text)),
        ),
      ],
      enter: (node) => {
        const from = node.querySelector(".sheet .hl");
        const to = node.querySelector(".part.note p");
        if (!from || !to) return;
        play(to, [{ opacity: 0.2 }, { opacity: 0.2, offset: 0.6 }, { opacity: 1 }], { duration: 900 });
        fly(from.getBoundingClientRect(), to.getBoundingClientRect());
      },
    },
    {
      text: t("scene.formula"),
      object: () => [
        h(
          "div",
          { class: "scene-formula" },
          math(demo.formula.tree),
          h(
            "dl",
            {},
            demo.formula.symbols.map((symbol) => h("div", {}, h("dt", {}, math(symbol.tree)), h("dd", {}, symbol.meaning))),
          ),
        ),
      ],
    },
    {
      text: t("scene.steps"),
      object: () => [h("div", { class: "scene-steps" }, h("p", { class: "problem" }, demo.problem), steps(demo.steps))],
      number: () => figure(demo.steps.length, t("scene.stepCount")),
    },
    {
      text: t("scene.exam"),
      object: () => [
        h(
          "div",
          { class: "scene-question" },
          h("p", { class: "prompt" }, demo.question.prompt),
          h(
            "div",
            { class: "options" },
            demo.question.options.map((option) =>
              h(
                "div",
                {
                  class: `option ${option === demo.question.answer ? "right" : option === demo.question.picked ? "bad" : ""}`,
                },
                h("span", {}, option),
              ),
            ),
          ),
          h("p", { class: "why" }, demo.question.why),
        ),
      ],
    },
  ];
}

export function story(demo, choose) {
  const list = scenes(demo);
  const note = h("p", { class: "quiet small" }, t("scene.fromSample"));
  const end = h(
    "div",
    { class: "story-end" },
    h("button", { class: "button", type: "button", on: { click: choose } }, t("choosePdf")),
    note,
  );
  const panel = (scene) =>
    h(
      "div",
      { class: "scene" },
      h("h2", {}, scene.text),
      h("div", { class: "scene-object" }, scene.object()),
      h("div", { class: "scene-number" }, scene.number?.()),
    );

  if (isCalm()) {
    return { node: h("div", { class: "story still" }, list.map(panel), end), stop: () => {} };
  }

  const stage = h("div", { class: "stage-pin" });
  const ticks = h(
    "div",
    { class: "ticks", "aria-hidden": "true" },
    list.map(() => h("span", {})),
  );
  const track = h("div", { class: "story" }, stage);
  track.style.setProperty("--scenes", list.length);
  let shown = -1;
  const show = (i) => {
    if (i === shown) return;
    shown = i;
    const scene = panel(list[i]);
    stage.replaceChildren(scene, ticks);
    [...ticks.children].forEach((tick, k) => tick.classList.toggle("on", k === i));
    play(scene, [{ opacity: 0 }, { opacity: 1 }], { duration: 450 });
    requestAnimationFrame(() => list[i].enter?.(scene));
  };
  let queued = false;
  const onScroll = () => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => {
      queued = false;
      const box = track.getBoundingClientRect();
      const span = box.height - stage.offsetHeight;
      // Nothing is played before the reader has reached the scenes.
      if (box.top > innerHeight * 0.6) return;
      const done = Math.min(Math.max((stage.getBoundingClientRect().top - box.top) / span, 0), 0.999);
      show(Math.floor(done * list.length));
    });
  };
  addEventListener("scroll", onScroll, { passive: true });
  addEventListener("resize", onScroll);
  onScroll();
  return {
    node: h("div", {}, track, end),
    stop: () => {
      removeEventListener("scroll", onScroll);
      removeEventListener("resize", onScroll);
    },
  };
}
