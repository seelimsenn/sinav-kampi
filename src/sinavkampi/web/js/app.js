import * as api from "./api.js";
import { h, icon, redraw } from "./dom.js";
import { ExamView } from "./exam.js";
import { HomeView, TourView } from "./home.js";
import { errorText, lang, switchLang, t } from "./i18n.js";
import { MissedView } from "./missed.js";
import { StudyView } from "./study.js";
import { WaitingView } from "./waiting.js";

// Addresses: #/  ·  #/tour  ·  #/d/<doc>  ·  #/d/<doc>/t/<topic>  ·  #/d/<doc>/test  ·  #/d/<doc>/test/<exam>
//            #/d/<doc>/missed

const main = document.getElementById("main");
const bar = document.getElementById("bar");
const notices = document.getElementById("notices");
const VIEWS = { home: HomeView, tour: TourView, study: StudyView, test: ExamView, missed: MissedView };

const app = { status: null, view: null, key: "", doc: null, problem: null };

export const go = (path) => {
  if (location.hash === `#${path}`) route();
  else location.hash = path;
};

function readAddress() {
  const [, kind, docId, place, value] = location.hash.replace(/^#/, "").split("/");
  if (kind !== "d" || !docId) return { name: kind === "tour" ? "tour" : "home" };
  if (place === "test") return { name: "test", docId, examId: value ?? null };
  if (place === "missed") return { name: "missed", docId };
  return { name: "study", docId, topic: place === "t" ? Number(value) : null };
}

async function route() {
  const address = readAddress();
  const key = `${address.name}:${address.docId ?? ""}`;
  app.problem = null;
  drawNotices();
  // Going from topic to topic keeps the page on screen, so it can move rather than be redrawn.
  const stays = key === app.key && address.name === "study";
  if (!stays) {
    app.view?.close();
    app.view = null;
    if (app.doc?.id !== address.docId) app.doc = null;
    drawBar(address);
    scrollTo(0, 0);
    const context = { address, status: () => app.status, go, report, clear, setDoc, command };
    app.view = new VIEWS[address.name](context);
    app.key = key;
  } else drawBar(address);
  const view = app.view;
  try {
    if (stays) await view.show(address);
    else await view.open(main);
  } catch (error) {
    if (app.view !== view) return;
    report(error);
    if (error.code === "not_found") go("/");
  }
}

/** Show the note's progress in place of a page that cannot be drawn yet. */
function wait() {
  if (app.view instanceof WaitingView) return;
  app.view?.close();
  app.key = ""; // the page asked for is built anew when the note is ready
  const reopen = () => {
    app.view = null;
    route();
  };
  app.view = new WaitingView({ address: readAddress(), go, report, clear, reopen });
  app.view.open(main);
}

/** What the bar needs to know about the open document: {id, title, missed, place}. */
function setDoc(doc) {
  app.doc = doc;
  document.title = doc ? `${doc.title}, Sınav kampı` : "Sınav kampı";
  drawBar();
}

function drawBar(address = readAddress()) {
  document.getElementById("skip").textContent = t("skip");
  const inDocument = Boolean(address.docId);
  if (!inDocument) document.title = "Sınav kampı";
  const doc = app.doc?.id === address.docId ? app.doc : null;
  const link = (name, path, label, extra) =>
    h("a", { href: `#${path}`, "aria-current": address.name === name ? "page" : null }, label, extra);
  const base = `/d/${address.docId}`;
  const flow =
    inDocument &&
    h(
      "nav",
      { class: "flow" },
      link("study", Number.isInteger(doc?.place) ? `${base}/t/${doc.place}` : base, t("flow.read")),
      link("test", `${base}/test`, t("flow.test")),
      link("missed", `${base}/missed`, t("flow.missed"), doc?.missed ? h("sup", {}, doc.missed) : null),
    );
  redraw(
    bar,
    h("a", { class: "wordmark", href: "#/" }, "Sınav kampı"),
    inDocument ? h("span", { class: "doc-name" }, doc?.title ?? "") : "",
    flow || "",
    h(
      "div",
      { class: "tools" },
      h(
        "button",
        {
          class: "icon",
          type: "button",
          "aria-label": t("otherLangName"),
          lang: lang() === "tr" ? "en" : "tr",
          on: { click: changeLanguage },
        },
        t("otherLang"),
      ),
      themeButton(),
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

function themeButton() {
  const label = t(theme.dark() ? "lightView" : "darkView");
  const press = () => {
    theme.toggle();
    drawBar();
  };
  return h(
    "button",
    { class: "icon", type: "button", title: label, "aria-label": label, on: { click: press } },
    icon(theme.dark() ? "sun" : "moon"),
  );
}

function changeLanguage() {
  switchLang();
  drawBar();
  drawNotices();
  app.view?.relabel();
}

function drawSettings() {
  if (document.getElementById("settings")?.matches(":popover-open")) return;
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
  if (error.code === "not_ready" && readAddress().docId) return wait();
  if (!error.code) console.error(error);
  app.problem = error.code ?? "unexpected";
  // These two come with a command, which the fresh status knows.
  if (["not_running", "model_missing"].includes(app.problem)) refreshStatus();
  else drawNotices();
}

/** What to type in a terminal to mend a problem, if typing mends it. */
function command(code) {
  if (code === "not_running") return "ollama serve";
  if (code === "model_missing" && app.status) return `ollama pull ${app.status.chat_model}`;
  return null;
}

function drawNotices() {
  const { status, problem } = app;
  const lines = [];
  const add = (code, command) =>
    lines.push(h("p", { class: "notice" }, h("span", {}, errorText(code), " ", command && h("code", {}, command))));
  if (problem && !["not_running", "model_missing"].includes(problem)) add(problem);
  if (status && !status.running) add("not_running", command("not_running"));
  else if (status && !status.chat_ready) add("model_missing", command("model_missing"));
  else if (status && !status.embed_ready) add("embed_missing", `ollama pull ${status.embed_model}`);
  // Unchanged lines are left alone, so a screen reader does not read them again.
  const text = lines.map((line) => line.textContent).join("\n");
  if (text !== app.noticeText) notices.replaceChildren(...lines);
  app.noticeText = text;
}

async function refreshStatus() {
  try {
    app.status = await api.get("/status");
    if (app.problem === "server_gone") app.problem = null;
  } catch (error) {
    app.problem = error.code;
  }
  drawNotices();
  drawSettings();
}

addEventListener("hashchange", route);
addEventListener("focus", refreshStatus);
theme.onSystem(() => drawBar());
await refreshStatus();
await route();
