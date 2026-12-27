# Sınav kampı

A study app for lecture PDFs that runs entirely on your own computer. It teaches the note topic by topic, answers when you say you did not understand, sets an exam with worked solutions and keeps what you got wrong. What comes from your note carries a line in the margin and its page; what the model added is marked as added.

![A page of the note; opening its topic sends the highlighted lines to their place in the lesson](docs/images/open-topic.gif)

*Recorded from the running app on the sample note with `qwen3.5:9b`.*

| The desk you come back to | The same in the evening |
|---|---|
| ![The desk: the topic you stopped at, what comes next and where you are weak](docs/images/desk-830.png) | ![The desk in the dark view](docs/images/desk-830-dark.png) |

| A lesson, beside the page | A follow-up question |
|---|---|
| ![A lesson; the sentence under the pointer and the place of the page it comes from are lit](docs/images/lesson.png) | ![The app explains again with another example](docs/images/ask.png) |

| One exam question, checked | On a phone |
|---|---|
| ![A question with its step-by-step solution](docs/images/exam.png) | ![The same lesson on a phone screen](docs/images/lesson-390.png) |

## What it does

- **Reads PDFs** with page numbers, joined hyphenated words, repaired Turkish letters and marked powers. It puts back the tall brackets that equation editors draw as shapes, and turns round the lines that come out of the file back to front. A page with formulas is also read from its picture, because the text of a PDF loses fractions. Scanned pages are reported, not silently skipped.
- **Teaches each topic**, in the note's order, one part for each idea or method it teaches: first why it is needed, then what it says, the formulas with every symbol, how it is used, and a worked example step by step. Then a common mistake and a question to check yourself, which has passed the same checks as an exam question; if none passes, there is none. Lessons are written in the background after a PDF is opened, and the one you open goes first.
- **Opens on your desk.** The course you are on, the topic you stopped at with one button back to it, the next one, and the topics you still have wrong answers in. All of it from what you actually did.
- **Marks the source of every sentence.** "From the note, p. 7" is shown only when the quote is found on that page and a second reading agrees that the quote says it. Point at the sentence and that place of the page lights up. Everything else is marked as added explanation.
- **Reads a second time the sentences that could turn something round** (a "not", "at least", "the opposite", "grows", "memory" and the like), added explanation included: the wrong event ("fewer than two work" for "fewer than two fail"), a value turned into its reciprocal or complement, a property the thing does not have. What that reading finds false is taken away. The sentence above each step of a calculation is written from the formula alone.
- **Remembers the conversation.** "I did not get it", "explain more" and "one more example" refer to the last answer, and "example 5" finds that heading and gives the model its whole pages. About an example whose lesson is written, the answer shows the calculation already checked there.
- **Sets exams** on three levels: easy (recall), medium and hard. Every delivered question has a solution. When fewer questions can be made than asked, it says how many and why.
- **Writes the calculation questions itself, by code.** For thirteen standard methods (FCFS, SJF, shortest remaining time, priority and round robin scheduling; Bayes, binomial, Poisson, exponential, uniform, polynomial density, discrete distribution, sum of independent variables) the app picks the numbers, computes the answer and every step, and makes the wrong options from real mistakes. They appear at once, need no model and are marked "the app's own question". A topic gets a method only when its title or text names it; a title naming another subject (a normal distribution that mentions the binomial) is not overruled by the text. At most a third of such an exam are questions about ideas, written by the model. The same code puts a worked example of the method under the lesson, marked as not from your note.
- **Leaves the rest to the model, and says so.** A note without any of these methods gets model-written questions, each computed by the app and read a second time; on hard there may be few or none, and the app says that the note has too little to calculate.
- **Lets code decide the arithmetic.** Where the model writes a calculation, it writes expressions, definite integrals included; the app computes them with its own parser (no `eval`), draws them as formulas, and drops a question unless a second solution from the question alone gives the same number. A choice question of the model is kept only when a second reading, which reasons first and does not know the marked option, picks that one and nothing else. When the note prints a result that the computation does not reproduce, the solution says so.
- **Keeps your mistakes** with their solutions, until you get them right.
- Paper by day and a dark view by night, following the system until you choose. Turkish interface, switchable to English. Keyboard and phone friendly.

## Install

You need [uv](https://docs.astral.sh/uv/) and [Ollama](https://ollama.com). uv installs Python 3.12 if it is missing.

```bash
ollama pull qwen3.5:9b
ollama pull qwen3-embedding:0.6b
```

```bash
git clone <this repository>
cd sinav-kampi
uv sync
uv run sinav-kampi
```

The app opens at `http://127.0.0.1:8765`. "Örnek notla dene" loads the sample document, so you can try it without a PDF of your own.

| Setting | Default | |
|---|---|---|
| `SINAV_KAMPI_MODEL` | `qwen3.5:9b` | any chat model installed in Ollama that can read pictures; can also be changed in the app |
| `SINAV_KAMPI_EMBED_MODEL` | `qwen3-embedding:0.6b` | the model for search by meaning |
| `SINAV_KAMPI_DATA` | `data` | where your documents and exams are kept; ignored by git |
| `SINAV_KAMPI_PORT` | `8765` | also `--port` |
| `SINAV_KAMPI_OLLAMA_URL` | `http://127.0.0.1:11434` | must be on this computer |

Without the embedding model the app still works, with keyword search only. On a computer with little memory, `qwen3.5:4b` is faster and clearly weaker at writing calculation questions.

## Results

TODO

## How it works

```
PDF ─ pages with character positions ─ topics from the headings ─ (formula pages read from their pictures)
                                              │
          ┌───────────────────────────────────┼──────────────────────────────┐
       lesson                          question in the chat               exam question
   sentences + quotes             topics found by heading or search    a new situation + solution
          │                                    │                             │
   quote on the page?                 same checks, streamed          code computes, second solver
   does it say that?                  as it is written                must reach the same number

topic names a known method ─▶ question, steps and wrong options built by code (no model)
```

| File | Job |
|---|---|
| `reading.py`, `repair.py` | PDF to clean text; each character remembers its place on the page |
| `outline.py`, `route.py` | topics of a document, and which of them a question is about |
| `chunking.py`, `search.py` | passages, BM25, meaning, fusion |
| `tutor.py`, `quotes.py` | lessons and replies, with each sentence's source |
| `calc.py`, `solution.py`, `mistakes.py`, `mathtree.py` | arithmetic, step-by-step solutions, wrong options, formulas as MathML |
| `families.py` | calculation questions built by code, one family per method |
| `quiz.py`, `examroom.py`, `grading.py` | writing, filtering, sitting and grading exams |
| `studio.py` | the background queue: lessons, then a stock of questions; steps aside when you ask something |
| `library.py`, `store.py`, `ollama.py` | documents and everything else in one SQLite file; the model |
| `server.py`, `web/` | FastAPI on `127.0.0.1` and a hand-written interface without a build step |

**The document is not trusted.** Its text goes to the model between marks that cannot be forged from inside the text, and it reaches the screen only as plain text and as formulas built element by element, under a strict content security policy. The server listens on `127.0.0.1` and refuses requests that come from other sites.

## Limits

- **The checks are the same small model reading itself.** The code proves a quoted sentence's words are on the page; whether they back it, and whether an added explanation is true, is judged by the model that wrote it. It misses some false sentences and takes away some true ones. Read the highlighted line, and do not learn from added explanation alone.
- **Code-built questions cover only thirteen methods** of operating systems (scheduling) and probability. They use a handful of story patterns, so after a few exams they read alike; the numbers change, the shape does not. A method is found by name: a slide that teaches it without naming it gets nothing, and one that only mentions it can get it.
- **A computed number can answer the wrong question** (model-written calculations). The arithmetic is right by construction; whether it is the arithmetic the question asks for rests on two solutions by one model agreeing.
- **A topic whose slides are all picture gets no lesson** and no question; the app says so instead of writing from the title.
- **It is slow on a laptop.** See the times above. The first lesson of a new document shows its sentences as they are written, before they are checked; the rest is prepared in the background. While an exam is being written, a lesson that is not ready yet waits for it.
- **Formulas of slides come from a picture reading** by the model, which can misread a symbol.
- **Some files have wrong superscripts inside them.** Certain equation fonts give their small glyphs the wrong code points, so that "x²" arrives as "x(". The app cannot repair this; it names the affected pages above the lesson, the answer and the question, and asks you to check formulas against the page.
- **No OCR for scanned pages.** They are reported and left out.
- **One user, one computer.** There are no accounts. Anyone who can open programs on your computer can read `data/`.
- **Small test.** The numbers below come from two short notes written for this project; they do not promise the same on your PDF.

## Development

```bash
uv run pytest
uv run ruff check .
```

The tests do not need a model. Every code-built family is checked on 200 random draws per level by a second road: the numbers are read back from the question's words and the result is worked out another way (the schedule one time unit at a time, the binomial by listing every sequence, integrals by summing strips). `uv run --with playwright python docs/screenshots.py` takes the pictures in this file from the running app (it needs Chrome and Ollama), and `uv run python docs/demo.py` writes the example shown on the opening page.

## Licences

The code is under the [MIT licence](LICENSE).

| Part | Licence |
|---|---|
| Sample lecture note, written for this project | CC BY 4.0 |
| [`qwen3.5:9b` and `qwen3.5:4b`](https://ollama.com/library/qwen3.5) (not included) | Apache-2.0 |
| [`qwen3-embedding:0.6b`](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B) (not included) | Apache-2.0 |
| [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) and PDFium | Apache-2.0 / BSD-3-Clause |
| Hanken Grotesk, in `web/fonts` | SIL Open Font License 1.1 |
| [latex2mathml](https://github.com/roniemartinez/latex2mathml) | MIT |

## Türkçe özet

Sınav kampı, ders PDF'i üzerinden çalışan ve her şeyi kendi bilgisayarınızda yapan bir çalışma uygulamasıdır. Belgeyi konu konu anlatır, anlamadığınız yeri sorduğunuzda konuşmayı hatırlayarak tekrar anlatır, üç zorlukta çözümlü sınav hazırlar (süreç sıralama ve olasılıkta on üç yöntemin hesap sorularını doğrudan kod kurar; kavram soruları ile anlatımı yerel model yazar) ve yanlışlarınızı saklar. Nottan gelen cümle sayfa numarasıyla, modelin eklediği açıklama "ek açıklama" diye gösterilir. Hesapları model değil kod yapar. Kurulum: [uv](https://docs.astral.sh/uv/) ve [Ollama](https://ollama.com) kurulu olsun, `ollama pull qwen3.5:9b` ve `ollama pull qwen3-embedding:0.6b`, sonra `uv sync` ve `uv run sinav-kampi`.
