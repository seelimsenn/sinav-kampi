import * as api from "./api.js";
import { h, icon, redraw } from "./dom.js";
import { ExamView } from "./exam.js";
import { errorText, lang, switchLang, t } from "./i18n.js";
import { LibraryView } from "./library.js";
import { StudyView } from "./study.js";

// Addresses: #/  ·  #/d/<doc>  ·  #/d/<doc>/exam  ·  #/d/<doc>/exam/<exam>
//            #/d/<doc>/missed/<exam>/<position>  (a wrong answer, opened on its page)

const main = document.getElementById("main");
const bar = document.getElementById("bar");
const notices = document.getElementById("notices");

const app = { status: null, view: null, docName: "", problem: null };

export const go = (path) => {
  if (location.hash === `#${path}`) route();
  else location.hash = path;
};

function readAddress() {
  const [, kind, docId, place, examId, position] = location.hash.replace(/^#/, "").split("/");
  if (kind !== "d" || !docId) return { name: "library" };
  if (place === "exam") return { name: "exam", docId, examId };
  return { name: "study", docId, examId: place === "missed" ? examId : null, position: Number(position) };
}

async function route() {
  const address = readAddress();
  app.view?.close();
  app.view = null;
  app.problem = null;
  drawNotices();
  drawBar(address);
  const Views = { library: LibraryView, study: StudyView, exam: ExamView };
  const view = new Views[address.name]({ address, status: () => app.status, go, report, clear, setDocName });
  app.view = view;
  try {
    await view.open(main);
  } catch (error) {
    if (app.view !== view) return;
    report(error);
    if (error.code === "not_found") go("/");
  }
}

function setDocName(name) {
  app.docName = name;
  const place = bar.querySelector(".doc-name");
  if (place) place.textContent = name;
  document.title = name ? `${name}, Sınav kampı` : "Sınav kampı";
}

function drawBar(address = readAddress()) {
  document.getElementById("skip").textContent = t("skip");
  const inDocument = address.name !== "library";
  if (!inDocument) setDocName("");
  const mode = (name, path) =>
    h("a", { href: `#${path}`, "aria-current": address.name === name ? "page" : null }, t(name));
  const dark = document.documentElement.dataset.theme === "dark";
  const themeButton = h(
    "button",
    {
      class: "icon",
      type: "button",
      title: t(dark ? "toLight" : "toDark"),
      "aria-label": t(dark ? "toLight" : "toDark"),
      on: { click: () => (window.toggleTheme(), drawBar()) },
    },
    icon("theme"),
  );
  redraw(
    bar,
    h("a", { class: "wordmark", href: "#/" }, "Sınav kampı"),
    h("span", { class: "doc-name" }, inDocument ? app.docName : ""),
    inDocument
      ? h("nav", { class: "modes" }, mode("study", `/d/${address.docId}`), mode("exam", `/d/${address.docId}/exam`))
      : "",
    h(
      "div",
      { class: "tools" },
      h(
        "button",
        {
          class: "icon lang",
          type: "button",
          "aria-label": t("otherLangName"),
          lang: lang() === "tr" ? "en" : "tr",
          on: { click: changeLanguage },
        },
        t("otherLang"),
      ),
      themeButton,
      h(
        "button",
        {
          class: "icon",
          type: "button",
          title: t("settings"),
          "aria-label": t("settings"),
          popovertarget: "settings",
        },
        icon("settings"),
      ),
    ),
  );
  drawSettings();
}

function changeLanguage() {
  switchLang();
  drawBar();
  drawNotices();
  app.view?.relabel();
}

function drawSettings() {
  document.getElementById("settings")?.remove();
  const { status } = app;
  if (!status) return;
  const names = status.models.includes(status.chat_model) ? status.models : [status.chat_model, ...status.models];
  const row = (name) =>
    h(
      "label",
      {},
      h("input", {
        type: "radio",
        name: "chat-model",
        value: name,
        checked: name === status.chat_model,
        on: { change: () => chooseModel(name) },
      }),
      h("span", {}, name),
      !status.models.includes(name) && h("span", { class: "quiet" }, t("notInstalled")),
    );
  document.body.append(
    h(
      "div",
      { class: "settings", id: "settings", popover: "auto", role: "dialog", "aria-labelledby": "settings-title" },
      h("h2", { id: "settings-title" }, t("modelTitle")),
      h("p", { class: "quiet" }, t("modelText")),
      h("div", { class: "models", role: "radiogroup", "aria-label": t("modelTitle") }, names.map(row)),
      h(
        "p",
        { class: "quiet" },
        `${t("embedModel")}: ${status.embed_model}${status.embed_ready ? "" : `, ${t("notInstalled")}`}`,
      ),
    ),
  );
}

async function chooseModel(name) {
  try {
    await api.put("/settings", { chat_model: name });
    await refreshStatus();
  } catch (error) {
    report(error);
  }
}

// A new attempt takes the last complaint down.
function clear() {
  app.problem = null;
  drawNotices();
}

// Problems are shown as a line under the bar, with the command that fixes them.
function report(error) {
  if (error.name === "AbortError") return;
  if (!error.code) console.error(error);
  app.problem = error.code ?? "unexpected";
  // These two come with a command, which the fresh status knows.
  if (["not_running", "model_missing"].includes(app.problem)) refreshStatus();
  else drawNotices();
}

function drawNotices() {
  const { status, problem } = app;
  const lines = [];
  const add = (code, command) =>
    lines.push(h("p", { class: "notice" }, h("span", {}, errorText(code), " ", command && h("code", {}, command))));
  if (problem && !["not_running", "model_missing"].includes(problem)) add(problem);
  if (status && !status.running) add("not_running", "ollama serve");
  else if (status && !status.chat_ready) add("model_missing", `ollama pull ${status.chat_model}`);
  else if (status && !status.embed_ready) add("embed_missing", `ollama pull ${status.embed_model}`);
  // Unchanged lines are left alone, so a screen reader does not read them again.
  const text = lines.map((line) => line.textContent).join("\n");
  if (text !== app.noticeText) notices.replaceChildren(...lines);
  app.noticeText = text;
  document.documentElement.style.setProperty("--notice-height", `${notices.offsetHeight}px`);
}

async function refreshStatus() {
  try {
    app.status = await api.get("/status");
    if (app.problem === "server_gone") app.problem = null;
  } catch (error) {
    app.problem = error.code;
  }
  drawNotices();
  if (!document.getElementById("settings")?.matches(":popover-open")) drawSettings();
}

addEventListener("hashchange", route);
addEventListener("focus", refreshStatus);
await refreshStatus();
await route();
