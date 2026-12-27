# Sınav kampı

A study app for lecture PDFs that runs entirely on your own computer. It teaches the note topic by topic, answers when you say you did not understand, sets an exam with worked solutions and keeps what you got wrong. What comes from your note carries a line in the margin and its page; what the model added is marked as added.

![A page of the note; opening its topic sends the highlighted lines to their place in the lesson](docs/images/open-topic.gif)

*Recorded from the running app on the sample note with `qwen3.5:9b`.*

| The desk you come back to | The same in the evening |
|---|---|
| ![The desk: the topic you stopped at, what comes next and where you are weak](docs/images/desk-830.png) | ![The desk in the dark view](docs/images/desk-830-dark.png) |

| A lesson, beside the page | A follow-up question |
|---|---|
| ![A lesson; the sentence under the pointer and the place of the page it comes from are lit](docs/images/lesson.png) | ![Asked for another example, the app sets and solves one of its own](docs/images/ask.png) |

| One exam question, checked | On a phone |
|---|---|
| ![A question with its step-by-step solution](docs/images/exam.png) | ![The same lesson on a phone screen](docs/images/lesson-390.png) |

## What it does

- **Reads PDFs** with page numbers, joined hyphenated words, repaired Turkish letters and marked powers. It puts back the tall brackets that equation editors draw as shapes, and turns round the lines that come out of the file back to front. A page with formulas is also read from its picture, because the text of a PDF loses fractions. Scanned pages are reported, not silently skipped.
- **Teaches each topic**, in the note's order, one part for each idea or method it teaches: first why it is needed, then what it says, the formulas with every symbol, how it is used, and a worked example step by step. Then a common mistake and a question to check yourself, which has passed the same checks as an exam question; if none passes, there is none. Lessons are written in the background after a PDF is opened, and the one you open goes first.
- **Opens on your desk.** With no note yet, a page of the sample note turns into a lesson beside the button that takes your PDF, and the tour follows below. After that: the course you are on, the topic you stopped at with one button back to it, the next one, and the topics you still have wrong answers in. All of it from what you actually did.
- **Marks the source of every sentence.** "From the note, p. 7" is shown only when the quote is found on that page and a second reading agrees that the quote says it. Point at the sentence and that place of the page lights up. Everything else is marked as added explanation.
- **Reads a second time the sentences that could turn something round** (a "not", "at least", "the opposite", "grows", "memory" and the like), added explanation included: the wrong event ("fewer than two work" for "fewer than two fail"), a value turned into its reciprocal or complement, a property the thing does not have. What that reading finds false is taken away. The sentence above each step of a calculation is written from the formula alone.
- **Remembers the conversation.** "I did not get it", "explain more" and "one more example" refer to the last answer, and "example 5" finds that heading, or the line inside a section that opens it, and gives the model its whole pages. Asked about a numbered example or "this example", it works it out first and shows the steps and the result; a sum the model leaves open gets its result from the code. Asked for more detail, it writes under every step why it is taken and where its numbers come from, and tops a short answer up to at least five sentences. "Another example" of one of the thirteen methods below is built by code, not by the model.
- **Sets exams** on three levels: easy (recall), medium and hard. Every delivered question has a solution. When fewer questions can be made than asked, it says how many and why. Processes are set out as a table, and a solved schedule is drawn as a strip of time.
- **Writes the calculation questions itself, by code.** For thirteen standard methods (FCFS, SJF, shortest remaining time, priority and round robin scheduling; Bayes, binomial, Poisson, exponential, uniform, polynomial density, discrete distribution, sum of independent variables) the app picks the numbers, computes the answer and every step, and makes the wrong options from real mistakes. They appear at once, need no model (an exam on a named method starts even when Ollama is off) and are marked "the app's own question". Each method is asked in several ways, 111 kinds in all: a finishing time, an unknown burst time, a newcomer, a conditional probability, a median, an inverse question. One kind never comes twice in a row or more than twice in an exam, and a second question on the same knowledge waits until nothing else is left. A topic gets a method only when its title or text names it; a title naming another subject (a normal distribution that mentions the binomial) is not overruled by the text. At most a third of such an exam are questions about ideas, written by the model. The same code puts a worked example of the method under the lesson, marked as not from your note.
- **Leaves the rest to the model, and says so.** A note without any of these methods gets model-written questions, each computed by the app and read a second time; on hard there may be few or none, and the app says that the note has too little to calculate.
- **Lets code decide the arithmetic.** Where the model writes a calculation, it writes expressions, definite integrals included; the app computes them with its own parser (no `eval`), draws them as formulas, and drops a question unless a second solution from the question alone gives the same number. A choice question of the model is kept only when a second reading, which reasons first and does not know the marked option, picks that one and nothing else, and it is dropped when its wording holds numbers to work with, because no code checks that sum. When the note prints a result that the computation does not reproduce, the solution says so.
- **Shows where a number in a step comes from.** If the note computed it on the example's page or the one before ("0,2 · 0,7 = 0,14"), that line stands under the step with a link to its page. Code finds it and checks its arithmetic; no model is asked.
- **Keeps your mistakes** with their solutions. Try one again from the list; it leaves when you get it right.
- Paper by day and a dark view by night, following the system until you choose. Turkish interface, switchable to English. Keyboard and phone friendly.

## Install

You need [uv](https://docs.astral.sh/uv/) and [Ollama](https://ollama.com). uv installs Python 3.12 if it is missing.

```bash
ollama pull qwen3.5:9b
ollama pull qwen3-embedding:0.6b
```

```bash
git clone https://github.com/seelimsenn/sinav-kampi.git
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

Measured on 27 December 2026 with `qwen3.5:9b` on a laptop with 16 GB of memory. The rules were written first, in [evaluation/criteria.md](evaluation/criteria.md). The lesson, tutor and exam numbers come from a second note in `sample/` (three pages on continuous random variables), and every item was read once against the note by a language model, not checked by a person (where the rules say "by hand", this is what was done).

### The code as it is now

**The note is no longer unseen:** it was measured once (below), and the code was changed after reading what came out. The lessons were written by commit `a5d2e61`, the exams by `a356e5c` and the answers of the tutor by `ac56f14`; nothing changed in between touches how an exam question is made.

| | Result | Target |
|---|---|---|
| Lessons with nothing wrong, after the code's repairs (below) | 2 of 5 | |
| Questions to the tutor | 2 of 3 | |
| Exam questions delivered | 20 of 20 | at least 9 of 10 |
| Exam questions with the right marked answer | 20 of 20 | |
| Exam questions with nothing wrong | 15 of 20 (75 %) | at least 85 % |
| Medium exam with nothing wrong | 5 of 10: the other five ask knowledge already asked | at least 85 % |
| Hard exam with nothing wrong | 10 of 10 | at least 85 % |

All twenty exam questions were built by code; every question the model wrote for these exams was turned down by the checks. With few methods in the note, ten questions cannot all ask something new.

Of the three questions, the worked example asked about now comes with every step, its result and a reason under each step. "Explain it in more detail" still fails: the calculation is folded away instead of being printed again, and six new sentences follow, but they stay general, mostly repeat the first answer, and one is garbled.

**The lessons were repaired after they were written.** [tidy.py](src/sinavkampi/tidy.py) takes out two kinds of false sentence and a linking word with nothing before it, puts limits on integrals written without them, corrects one kind of symbol explanation and drops the table lines that explain a bare number. These rules were written **after reading the lessons of this same note**, so they are fitted to it. The app applies them to every lesson; here they were applied to the saved ones (`uv run python evaluation/run.py tidy`, on a copy of `lessons-as-written.json`). In these five lessons they took out a sentence that called a density value a probability and one that said the variance formula holds only for continuous variables, removed one "Bu yüzden", gave two integrals their limits, corrected the meaning of `x` in the exponential formulas and dropped the lines for "1" and "2".

`uv run python evaluation/run.py report --results evaluation/results/after-fixes` prints these results with the reason for every verdict.

### The first run, on the unseen note

| | Result | Target |
|---|---|---|
| Lessons with nothing wrong | 1 of 5 | |
| Questions to the tutor | 1 of 3 | |
| Exam questions delivered | 20 of 20 | at least 9 of 10 |
| Exam questions with the right marked answer | 18 of 20 | |
| Exam questions with nothing wrong | 12 of 20 (60 %) | at least 85 % |
| Exam questions built by code with the right answer | 18 of 18 | |
| Exam questions written by the model with the right answer | 0 of 2 | |

**Most of the targets were missed.** Asked about example 4, the app explained another section; a lesson called a density value a probability; the question under one lesson belonged to another topic; both of the model's exam questions were wrong; and in the medium exam three questions repeated knowledge already asked. These results are in `evaluation/results/`, and `uv run python evaluation/run.py report` prints them.

**Time.** A lesson took 4 to 8 minutes to be written and checked (the app writes them in the background and shows the sentences as they come), an answer 1.5 to 3 minutes (the longest are those asked for in detail, which are written in several passes), an exam of ten 2 to 3 minutes, of which the code-built questions are there at once.

**Search** (47 questions on the first sample note): the right page is among the six passages given to the model for 45 of 47 questions with keyword and meaning search together, 42 with meaning alone and 40 with keywords alone.

**The two second readings** ([review_cases.json](evaluation/review_cases.json)): they stopped 8 of 8 false sentences and none of 10 true ones on these labelled cases. The lessons above show what still passes them.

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
| `tutor.py`, `quotes.py`, `tidy.py` | lessons and replies, with each sentence's source; repairs of known mistakes |
| `calc.py`, `solution.py`, `mistakes.py`, `mathtree.py` | arithmetic, step-by-step solutions, wrong options, formulas as MathML |
| `families.py` | calculation questions built by code, one family per method |
| `quiz.py`, `examroom.py`, `grading.py` | writing, filtering, sitting and grading exams |
| `studio.py` | the background queue: lessons, then a stock of questions; steps aside when you ask something |
| `library.py`, `store.py`, `ollama.py` | documents and everything else in one SQLite file; the model |
| `server.py`, `web/` | FastAPI on `127.0.0.1` and a hand-written interface without a build step |

**The document is not trusted.** Its text goes to the model between marks that cannot be forged from inside the text, and it reaches the screen only as plain text and as formulas built element by element, under a strict content security policy. The server listens on `127.0.0.1` and refuses requests that come from other sites.

## Limits

- **Do not trust the model's own words without reading the page.** In the test above only two lessons of five had nothing wrong, even after the code's repairs. The repairs know only the mistakes seen so far.
- **A sentence that passed the checks can still be loosely put.** Asked about one worked example, the answer spoke of "the probability of a delay in foggy weather" where the note means the probability that it is both foggy and delayed.
- **A source line is often missing.** Under a step it is left out whenever there is doubt: whole numbers; a number whose computation is further back than the page before the example; one the note works out in two different ways or also states as data; one the example computes itself or can make in one operation from what it says before. Two equal numbers can still be unrelated, so check the page the line points to. In a lesson where the app cannot tell which example is being solved, only what the note computes before the topic counts.
- **The checks are the same small model reading itself.** The code proves a quoted sentence's words are on the page; whether they back it, and whether an added explanation is true, is judged by the model that wrote it. It misses some false sentences and takes away some true ones. Read the highlighted line, and do not learn from added explanation alone.
- **Code-built questions cover only thirteen methods** of operating systems (scheduling) and probability. Their stories are few (a waiting bus, a pump, a battery), so after a few exams they read alike. A note with few methods makes an exam that asks the same knowledge in turned-round ways. A method is found by name: a slide that teaches it without naming it gets nothing, and one that only mentions it can get it.
- **A computed number can answer the wrong question** (model-written calculations). The arithmetic is right by construction; whether it is the arithmetic the question asks for rests on two solutions by one model agreeing.
- **A topic whose slides are all picture gets no lesson** and no question; the app says so instead of writing from the title.
- **It is slow on a laptop.** See the times above. The first lesson of a new document shows its sentences as they are written, before they are checked; the rest is prepared in the background. While an exam is being written, a lesson that is not ready yet waits for it.
- **Formulas of slides come from a picture reading** by the model, which can misread a symbol.
- **Some files have wrong superscripts inside them.** Certain equation fonts give their small glyphs the wrong code points, so that "x²" arrives as "x(". The app cannot repair this; it names the affected pages above the lesson, the answer and the question, and asks you to check formulas against the page.
- **No OCR for scanned pages.** They are reported and left out.
- **One user, one computer.** There are no accounts. Anyone who can open programs on your computer can read `data/`.
- **Small test.** The numbers above come from two short notes written for this project; they do not promise the same on your PDF.

## Development

```bash
uv run pytest
uv run ruff check .
```

The tests do not need a model. Every kind of every code-built family is checked on 200 random draws by a second road: the numbers are read back from the question's words and the result is worked out another way (the schedule one time unit at a time, the binomial by listing every sequence, integrals by summing strips). `uv run --with playwright pytest tests/test_pages.py` checks what only a browser can tell, such as that nothing touches the edges of a wide screen or wraps on a phone (it needs Chrome, no model). `uv run --with playwright python docs/screenshots.py` takes the pictures in this file from the running app (it needs Chrome and Ollama), and `uv run python docs/demo.py` writes the example shown on the opening page.

## How I made it

I chose the subject and tried the app myself. I turned down the first version: it was not practical, explained too briefly to study from and asked questions that were too easy. The full explanations and the harder, multi-step questions come from that. I worked with an AI coding assistant (Claude) on the code, the tests and the texts.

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

Konuyu ben seçtim, uygulamayı kendim denedim. İlk sürümü geri çevirdim: pratik değildi, çalışmaya yetmeyecek kadar kısa anlatıyordu ve soruları fazla kolaydı. Tam anlatımlar ve çok adımlı, daha zor sorular bundan doğdu. Kod, testler ve metinlerde yapay zekâ asistanıyla (Claude) çalıştım.
