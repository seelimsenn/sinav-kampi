import * as api from "./api.js";
import { h, icon, redraw, svg } from "./dom.js";
import { t } from "./i18n.js";
import { isCalm, play } from "./motion.js";

const NARROW = matchMedia("(max-width: 899px)");
const ZOOMS = [0.7, 0.85, 1, 1.2, 1.45, 1.75, 2.1];
const IMAGE_WAIT_MS = 250;
const WIDEST = 860; // px at zoom 1: an A4 page a little larger than in print

/** The page on the desk, the film over a quoted line, and the ribbon that ties it to its note. */
export class Reader {
  constructor(doc, { onPage, page = 1 }) {
    this.doc = doc;
    this.onPage = onPage;
    this.page = page;
    this.zoom = NARROW.matches ? 3 : 2; // on a phone the text just fits, margins cropped
    this.asText = false;
    this.mark = null; // { evidence, hue, anchor }
    this.build();
  }

  build() {
    this.films = h("div", { class: "films" });
    this.image = h("img", { alt: "", draggable: false });
    this.sheet = h("div", { class: "sheet" }, this.image, this.films);
    this.desk = h("div", { class: "desk", tabindex: "0", on: { scroll: () => this.redrawRibbon() } }, this.sheet);
    this.pager = h("div", { class: "pager" });
    this.stage = h("section", { class: "stage" }, this.pager, this.desk);
    this.ribbonPath = svg("path");
    this.ribbon = svg("svg", { class: "ribbon", "aria-hidden": "true" });
    this.ribbon.append(this.ribbonPath);
    this.resizer = new ResizeObserver(() => this.layout());
    this.resizer.observe(this.desk);
    this.drawPager();
  }

  close() {
    this.resizer.disconnect();
  }

  relabel() {
    this.drawPager();
    this.fill();
  }

  drawPager() {
    const total = this.doc.page_count;
    const button = (name, label, run, disabled) =>
      h("button", { class: "icon", type: "button", title: label, "aria-label": label, disabled, on: { click: run } }, icon(name));
    this.field = h("input", { type: "text", inputmode: "numeric", value: String(this.page), "aria-label": t("goToPage") });
    const jump = (event) => {
      event.preventDefault();
      const wanted = Math.min(total, Math.max(1, Number.parseInt(this.field.value, 10) || this.page));
      this.field.value = wanted;
      if (wanted !== this.page) this.turnTo(wanted);
    };
    redraw(
      this.pager,
      button("previous", t("previousPage"), () => this.turnTo(this.page - 1), this.page <= 1),
      h("form", { on: { submit: jump, focusout: jump } }, this.field, h("span", {}, t("pageOf", total))),
      button("next", t("nextPage"), () => this.turnTo(this.page + 1), this.page >= total),
      h("span", { class: "gap" }),
      button("minus", t("zoomOut"), () => this.setZoom(this.zoom - 1), this.zoom <= 0),
      button("plus", t("zoomIn"), () => this.setZoom(this.zoom + 1), this.zoom >= ZOOMS.length - 1),
      h(
        "button",
        {
          class: "icon",
          type: "button",
          title: t(this.asText ? "showSheet" : "showText"),
          "aria-label": t("showText"),
          "aria-pressed": String(this.asText),
          on: { click: () => this.toggleText() },
        },
        icon("text"),
      ),
    );
  }

  setZoom(zoom) {
    const before = this.sheet.offsetHeight ? this.desk.scrollTop / this.sheet.offsetHeight : 0;
    this.zoom = zoom;
    this.layout();
    this.desk.scrollTop = before * this.sheet.offsetHeight;
    this.drawPager();
  }

  toggleText() {
    this.asText = !this.asText;
    this.drawPager();
    this.fill();
  }

  layout() {
    const room = this.desk.clientWidth;
    if (!room) return;
    const base = NARROW.matches ? room : Math.min(room - 8, WIDEST);
    this.sheet.style.setProperty("--sheet-width", `${Math.round(base * ZOOMS[this.zoom])}px`);
    if (!this.asText) this.loadImage();
    if (!this.mark) this.restLeft();
    this.redrawRibbon();
  }

  /** Turning by hand puts the flag away; following evidence keeps it. */
  async turnTo(number, { keepMark = false } = {}) {
    if (number < 1 || number > this.doc.page_count) return;
    if (!keepMark) this.clearMark();
    if (number === this.page && this.shown === number) return;
    const direction = Math.sign(number - this.page) || 1;
    this.page = number;
    this.onPage(number);
    this.drawPager();
    this.desk.scrollTop = 0;
    await this.fill();
    await play(
      this.sheet,
      [
        { opacity: 0.2, transform: `translateX(${direction * 28}px)` },
        { opacity: 1, transform: "none" },
      ],
      { duration: 260 },
    );
  }

  /** Puts the current page on the sheet, as an image or as text. */
  async fill() {
    const number = this.page;
    const turn = (this.turn = (this.turn ?? 0) + 1);
    this.shown = number;
    const status = this.doc.sheets[number - 1].status;
    this.desk.setAttribute("aria-label", t("pageN", number));
    this.sheet.querySelector(".page-text, .page-note")?.remove();
    this.image.hidden = this.films.hidden = this.asText;
    if (this.asText) {
      const { text } = await api.get(`/docs/${this.doc.id}/pages/${number}/text`);
      if (this.turn !== turn) return;
      this.sheet.append(
        status === "text"
          ? this.textPage(text)
          : h("p", { class: "page-note" }, t(status === "scanned" ? "noText" : "blankPage")),
      );
      this.redrawRibbon();
      return;
    }
    this.image.alt = t("pageN", number);
    this.image.style.aspectRatio = String(this.doc.sheets[number - 1].ratio);
    await this.loadImage();
    this.restLeft();
  }

  /** On a narrow screen the page starts at its text, not at its empty margin. */
  restLeft() {
    if (NARROW.matches) this.desk.scrollLeft = this.asText ? 0 : this.sheet.offsetWidth * 0.08;
  }

  textPage(text) {
    const box = h("div", { class: "page-text", lang: "" });
    const evidence = this.mark?.evidence;
    if (evidence?.page !== this.page) box.append(text);
    else {
      const chars = Array.from(text);
      const part = (from, to) => chars.slice(from, to).join("");
      box.append(
        part(0, evidence.start),
        h("mark", { "data-hue": this.mark.hue }, part(evidence.start, evidence.end)),
        part(evidence.end),
      );
    }
    return box;
  }

  async loadImage() {
    const needed = this.sheet.clientWidth * Math.min(devicePixelRatio, 2);
    const width = Math.min(2400, Math.max(600, Math.ceil(needed / 300) * 300));
    const address = `/api/docs/${this.doc.id}/pages/${this.page}/image?w=${width}`;
    if (this.image.getAttribute("src") === address) return;
    this.image.src = address;
    // Space for the page is already reserved, so a slow image never holds up the flag.
    await Promise.race([this.image.decode().catch(() => {}), new Promise((done) => setTimeout(done, IMAGE_WAIT_MS))]);
  }

  /** Follows a note to its line: turn the page if needed, pull the flag, lay the film. */
  async follow(evidence, hue, anchor) {
    const mark = { evidence, hue, anchor };
    this.mark = mark;
    this.films.replaceChildren();
    this.ribbon.style.visibility = "hidden";
    if (evidence.page !== this.page || this.shown !== this.page) await this.turnTo(evidence.page, { keepMark: true });
    else if (this.asText) await this.fill();
    if (this.mark !== mark) return;
    this.layFilms();
    this.bringIntoView();
    this.ribbon.dataset.hue = hue;
    this.redrawRibbon();
    this.ribbon.style.visibility = "";
    await play(this.ribbon, [{ clipPath: "inset(0 0 0 100%)" }, { clipPath: "inset(0 0 0 0)" }], { duration: 220 });
    this.redrawRibbon();
  }

  layFilms() {
    const { evidence, hue } = this.mark;
    this.films.dataset.hue = hue;
    const percent = (value) => `${value * 100}%`;
    const box = (kind, { x, y, w, h: height }) => {
      const node = h("i", { class: kind });
      const slack = kind === "film" ? 0.004 : 0;
      node.style.left = percent(x - slack);
      node.style.top = percent(y - 0.0025);
      node.style.width = percent(w + slack * 2);
      node.style.height = percent(height + 0.005);
      return node;
    };
    const [first] = evidence.rects;
    if (!first) return;
    const start = first.x + first.w + 0.004;
    const nodes = [box("strap", { ...first, x: start, w: 1 - start }), ...evidence.rects.map((rect) => box("film", rect))];
    this.films.replaceChildren(...nodes);
    nodes.forEach((node, index) =>
      play(node, [{ clipPath: "inset(0 0 0 100%)" }, { clipPath: "inset(0 0 0 0)" }], {
        duration: 380,
        delay: 120 + Math.min(index, 6) * 70,
      }),
    );
  }

  /** Scrolls the page so the quoted line sits beside its note. */
  bringIntoView() {
    const targets = [...this.sheet.querySelectorAll(this.asText ? "mark" : ".film")];
    if (!targets.length) return;
    const desk = this.desk.getBoundingClientRect();
    const line = targets[0].getBoundingClientRect();
    const leftmost = Math.min(...targets.map((target) => target.getBoundingClientRect().left));
    const note = this.mark.anchor?.getBoundingClientRect();
    const beside = note && !NARROW.matches ? note.top + 24 - desk.top : desk.height * 0.3;
    const place = Math.min(Math.max(beside, 48), desk.height - 160);
    this.desk.scrollTo({
      top: this.desk.scrollTop + line.top - desk.top - place,
      left: this.desk.scrollLeft + leftmost - desk.left - 16,
      behavior: isCalm() ? "instant" : "smooth",
    });
  }

  clearMark() {
    this.mark = null;
    this.films.replaceChildren();
    this.ribbon.style.visibility = "hidden";
  }

  /** A band from the page's edge to the note, held inside both scrolling panes. */
  redrawRibbon() {
    const line = this.asText ? this.sheet.querySelector("mark") : this.films.querySelector(".strap");
    const anchor = this.mark?.anchor;
    if (!line || !anchor?.isConnected || NARROW.matches) {
      this.ribbon.style.visibility = "hidden";
      return;
    }
    const frame = this.ribbon.parentNode.getBoundingClientRect();
    const desk = this.desk.getBoundingClientRect();
    const pane = anchor.closest(".margin").getBoundingClientRect();
    const from = line.getBoundingClientRect();
    const to = anchor.getBoundingClientRect();
    const left = Math.min(this.sheet.getBoundingClientRect().right, desk.right);
    const width = to.left - left;
    const height = Math.min(26, this.asText ? 22 : from.height);
    const hold = (value, box) => Math.min(Math.max(value, box.top + 2), box.bottom - 2) - frame.top;
    const y1 = hold(from.top, desk);
    const y2 = hold(this.asText ? from.top + height : from.bottom, desk);
    const y3 = hold(to.top + 18, pane);
    const y4 = hold(to.top + 40, pane);
    const bend = width * 0.55;
    this.ribbon.style.left = `${left - frame.left}px`;
    this.ribbon.setAttribute("width", width);
    this.ribbon.setAttribute("height", frame.height);
    this.ribbonPath.setAttribute(
      "d",
      `M0 ${y1}C${bend} ${y1} ${width - bend} ${y3} ${width} ${y3}V${y4}C${width - bend} ${y4} ${bend} ${y2} 0 ${y2}Z`,
    );
    this.ribbon.style.visibility = "";
  }
}

/** One sliver per page. Flags show where answers came from and where the exam went wrong. */
export function drawRail(rail, doc, { page, reading = [], flags = new Map(), onTurn }) {
  rail.setAttribute("aria-label", t("rail"));
  rail.classList.toggle("many", doc.page_count > 45);
  redraw(
    rail,
    ...doc.sheets.map(({ number, status }) => {
      const hues = [...new Set(flags.get(number) ?? [])].slice(-4);
      const words = [t("pageN", number)];
      if (status === "scanned") words.push(t("scannedPage"));
      if (hues.includes("red")) words.push(t("missedFlag"));
      if (hues.some((hue) => hue !== "red")) words.push(t("askedFlag"));
      return h(
        "a",
        {
          href: `#page-${number}`,
          class: [status === "scanned" && "scanned", reading.includes(number) && "read-now"].filter(Boolean).join(" ") || null,
          title: words.join(", "),
          "aria-label": words.join(", "),
          "aria-current": number === page ? "true" : null,
          // One tab stop for the whole rail; the arrow keys move along it.
          tabindex: number === page ? "0" : "-1",
          on: { click: (event) => (event.preventDefault(), onTurn(number)) },
        },
        h("span", { class: "sliver" }, String(number)),
        hues.length > 0 && h("span", { class: "flags" }, hues.map((hue) => h("i", { "data-hue": hue }))),
      );
    }),
  );
}
