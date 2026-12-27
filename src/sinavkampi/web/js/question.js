// One exam question: before it is checked, and after, with its solution.
import { h } from "./dom.js";
import { t } from "./i18n.js";
import { drawParts, rich, steps } from "./parts.js";

/**
 * `question` carries the answer and the solution only once it has been graded.
 * `choose(option)` is called when an option is picked.
 */
export function questionBody(question, { chosen = "", choose, locked = false, name = "answer" }) {
  const known = question.answer !== undefined;
  const wrongStep = known && question.sort === "find_error" ? question.options.indexOf(question.answer) : -1;
  const options = question.options.length
    ? h(
        "div",
        { class: "options", role: "radiogroup" },
        question.options.map((option, i) => {
          let state = "";
          if (known && option === question.answer) state = "right";
          else if (known && option === chosen) state = "bad";
          const parts = question.options_parts?.[i] ?? [option];
          return h(
            "label",
            { class: `option ${state}` },
            h("input", {
              type: "radio",
              name,
              value: option,
              checked: option === chosen,
              disabled: locked || known,
              on: { change: () => choose?.(option) },
            }),
            h("span", {}, drawParts(parts)),
          );
        }),
      )
    : h("input", {
        class: "written",
        type: "text",
        name,
        value: chosen,
        maxLength: 200,
        disabled: locked || known,
        "aria-label": t("yourAnswer"),
        on: { input: (event) => choose?.(event.target.value) },
      });
  return [
    h("div", { class: "prompt" }, question.prompt_parts.map((parts) => h("p", {}, drawParts(parts)))),
    question.sort === "family" && h("p", { class: "quiet" }, t("ownQuestion")),
    question.shown?.length > 0 &&
      h("section", { class: "given-solution" }, h("h3", {}, t("asSolved")), steps(question.shown, wrongStep)),
    options,
  ].filter(Boolean);
}

/** Why the answer is what it is: the mistake behind the chosen option, the steps, the page. */
export function explanation(question, given, openPage) {
  const note = question.notes?.[given];
  return h(
    "div",
    { class: "explanation" },
    note && h("p", { class: "why" }, note),
    question.explanation && h("p", { class: "why" }, rich(question, "explanation")),
    question.steps?.length > 0 && h("section", {}, h("h3", {}, t("solution")), steps(question.steps)),
    question.evidence &&
      h(
        "button",
        { class: "plain", type: "button", on: { click: () => openPage(question.evidence) } },
        t(question.sort === "family" ? "methodInNote" : "fromNote", question.evidence.page),
      ),
  );
}
