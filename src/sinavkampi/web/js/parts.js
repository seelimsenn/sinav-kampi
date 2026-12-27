// The pieces a lesson, a reply and a solution are made of.
import { h } from "./dom.js";
import { listPages, t } from "./i18n.js";
import { formula, math } from "./math.js";

/** Sentences in a row from the same page, or all added by the model, make one paragraph. */
export function groups(sentences) {
  const found = [];
  for (const sentence of sentences) {
    const last = found.at(-1);
    if (last && last.page === sentence.page) last.sentences.push(sentence);
    else found.push({ page: sentence.page, sentences: [sentence] });
  }
  return found;
}

/** Text the server has cut into strings and formula trees, ready to be put in an element. */
// A formula too long for a line of a phone cannot break, so it gets its own line that scrolls.
const drawPart = (part) => {
  if (typeof part === "string") return part;
  return JSON.stringify(part).length > 700 ? h("span", { class: "long-math" }, math(part)) : math(part);
};
export const drawParts = (parts) => parts.map(drawPart);

/** `item[key]`, with its formulas drawn where the server found any. */
export const rich = (item, key = "text") => (item[`${key}_parts`] ? drawParts(item[`${key}_parts`]) : item[key]);

/**
 * `onPage(page, rects)` shows where a paragraph comes from; `onPoint(sentence, tapped)` is told
 * which sentence is pointed at, and null when it no longer is.
 */
export function prose(sentences, { onPage, onPoint } = {}) {
  let note = 0;
  const pointed = (sentence) => ({
    class: "said",
    on: {
      mouseenter: (event) => {
        event.currentTarget.classList.add("lit");
        onPoint?.(sentence);
      },
      mouseleave: (event) => {
        event.currentTarget.classList.remove("lit");
        onPoint?.(null);
      },
      click: (event) => {
        event.currentTarget.classList.add("lit");
        onPoint?.(sentence, true, event.currentTarget);
      },
    },
  });
  return groups(sentences).map((group) => {
    const fromNote = group.page !== null;
    const text = group.sentences.flatMap((s) => [h("span", fromNote ? pointed(s) : {}, rich(s)), " "]);
    const rects = group.sentences.flatMap((s) => s.rects ?? []);
    const tag = fromNote
      ? h(
          "button",
          {
            class: "tag from",
            type: "button",
            title: t("showLine", group.page),
            on: { click: (event) => onPage?.(group.page, rects, event.currentTarget.parentElement.querySelector("p")) },
          },
          t("fromPage", group.page),
        )
      : h("span", { class: "tag", title: t("addedMore") }, t("added"));
    return h(
      "div",
      { class: fromNote ? "part note" : "part added", "data-group": fromNote ? note++ : null },
      tag,
      h("p", {}, text),
    );
  });
}

export function formulaList(list, { titled = true } = {}) {
  if (!list?.length) return null;
  return h(
    "section",
    { class: "formulas" },
    titled && h("h2", {}, t("formulas")),
    list.map((item) =>
      h(
        "div",
        { class: "formula" },
        h("div", { class: "drawn" }, formula(item)),
        item.meaning && h("p", {}, rich(item, "meaning")),
        item.symbols.length > 0 &&
          h(
            "dl",
            {},
            item.symbols.map((symbol) => h("div", {}, h("dt", {}, formula(symbol)), h("dd", {}, rich(symbol, "meaning")))),
          ),
      ),
    ),
  );
}

/** The paragraphs of a question; its processes come as a table. */
export function questionText(list, className = null) {
  return list.map((part) =>
    part.rows
      ? h(
          "table",
          { class: "processes" },
          h("thead", {}, h("tr", {}, part.head.map((cell) => h("th", { scope: "col" }, cell)))),
          h(
            "tbody",
            {},
            part.rows.map(([name, ...rest]) =>
              h("tr", {}, h("th", { scope: "row" }, name), rest.map((cell) => h("td", {}, cell))),
            ),
          ),
        )
      : h("p", { class: className }, drawParts(part)),
  );
}

const laid = new WeakSet(); // schedules whose animation has already played

/** A schedule as a strip of time. The sentence under it says the same in words. */
function timeline(segments) {
  const total = segments.at(-1)[2];
  const first = !laid.has(segments);
  laid.add(segments);
  return h(
    "div",
    { class: first ? "gantt play" : "gantt", "aria-hidden": "true" },
    segments.map(([name, start, end], i) => {
      const cell = h(
        "span",
        { class: name.toLowerCase() },
        name,
        i === 0 && h("i", { class: "zero" }, start),
        h("i", {}, end),
      );
      cell.style.setProperty("--n", end - start);
      cell.style.setProperty("--at", start / total);
      return cell;
    }),
  );
}

/** The line of the note that computed a number a step brings in, with the way to its page. */
function cameFrom(source, onPage) {
  const open = (event) => onPage(source.page, source.rects ?? [], event.currentTarget.parentElement);
  return h(
    "p",
    { class: "came-from" },
    h("span", {}, `${source.value} = ${source.operation}`),
    onPage
      ? h(
          "button",
          { type: "button", "aria-label": t("page", source.page), on: { click: open } },
          `(${t("pageShort", source.page)})`,
        )
      : h("span", {}, `(${t("pageShort", source.page)})`),
  );
}

/**
 * Numbered steps, each with the formula and the value the computer got. `wrong` marks one;
 * `onPage` shows the page a number comes from.
 */
export function steps(list, wrong = -1, onPage = null) {
  return h(
    "ol",
    { class: "steps" },
    list.map((step, i) =>
      h(
        "li",
        { class: i === wrong ? "bad" : null },
        step.gantt && timeline(step.gantt),
        step.say && h("p", {}, rich(step, "say")),
        step.tree &&
          h("div", { class: "calc" }, math(step.tree), h("span", { class: "eq" }, "="), h("b", {}, step.value)),
        step.sources?.map((source) => cameFrom(source, onPage)),
        step.why && h("p", { class: "step-why" }, rich(step, "why")),
      ),
    ),
  );
}

/** Says which of these pages have formulas that the file itself has wrong, if any has. */
export function garbledNote(doc, pages) {
  const bad = (doc.garbled ?? []).filter((page) => pages.includes(page));
  return bad.length ? h("p", { class: "garbled" }, t("garbled", listPages(bad))) : null;
}

export function solutionBlock(solution, onPage = null) {
  if (!solution) return null;
  const last = solution.steps.at(-1);
  const verdicts = {
    matches: () => t("matches", solution.note),
    differs: () => t("differs", solution.note, last.value),
    unchecked: () => t("unchecked"),
  };
  return h(
    solution.folded ? "details" : "section",
    { class: "worked" },
    solution.folded ? h("summary", {}, t("workedBefore")) : h("h2", {}, t("worked")),
    solution.problem && h("p", { class: "problem" }, rich(solution, "problem")),
    steps(solution.steps, -1, onPage),
    h("p", { class: `verdict ${solution.status}` }, verdicts[solution.status]?.() ?? ""),
    !solution.agreed && h("p", { class: "verdict differs" }, t("agreedNot")),
  );
}
