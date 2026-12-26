# Sınav kampı

A study app for lecture PDFs that runs entirely on your own computer. Ask a question and every sentence of the answer comes with a quote that the code has found on the page. Then sit a mock exam made from the same PDF; each wrong answer opens the page that settles it.

![A question is typed, the answer arrives, and a flag is pulled from the note to the highlighted line on the page](docs/images/ask.gif)

*Recorded from the running app with `qwen3.5:4b`; waits longer than 1.2 s are shortened.*

| Study: a note, its quote and the line on the page | A question the note does not answer |
|---|---|
| ![Study screen with the answer on the right and the quoted sentence highlighted on the PDF page](docs/images/study.png) | ![The app says the answer is not in the document and lists the closest places](docs/images/not-in-document.png) |

| Mock exam | Result | A wrong answer, opened on its page |
|---|---|---|
| ![One exam question with four options and an answer sheet in the margin](docs/images/exam-question.png) | ![Exam result listing the questions, with red flags on the wrong ones](docs/images/exam-result.png) | ![The PDF page that settles a missed question, marked in red](docs/images/missed-question.png) |

## What it does

- **Reads PDFs** with page numbers, joined hyphenated words, repaired Turkish letters and marked powers (`2^n`). Scanned pages are reported instead of silently skipped.
- **Searches** by keyword (BM25), by meaning (embeddings) and by both combined.
- **Answers with evidence.** The model has to copy the words it relies on. The code looks for them on the page, shows the whole sentence they belong to, checks the numbers, and drops what it cannot confirm. When the document has no answer, the app says so.
- **Makes mock exams** with multiple-choice and short-answer questions. A question is kept only if its quote is on the page, its options are sound, the numbers in it are in the passage and those in its answer are in the quote, a second reading of the passage without the marked answer agrees, the quote backs that answer, and the model, shown the question alone, judges that it can be answered as written.
- **Shows the page.** Clicking a source opens the PDF page with the passage highlighted.
- Turkish interface, switchable to English. Light and dark. Keyboard and phone friendly.

## Install

You need [uv](https://docs.astral.sh/uv/) and [Ollama](https://ollama.com). uv installs Python 3.12 if it is missing.

```bash
ollama pull qwen3.5:4b
ollama pull qwen3-embedding:0.6b
```

```bash
git clone <this repository>
cd sinav-kampi
uv sync
uv run sinav-kampi
```

The app opens at `http://127.0.0.1:8765`. "Örnek ders notunu aç" (or "Open the sample note") loads the sample document, so you can try it without a PDF of your own.

| Setting | Default | |
|---|---|---|
| `SINAV_KAMPI_MODEL` | `qwen3.5:4b` | any chat model installed in Ollama; can also be changed in the app |
| `SINAV_KAMPI_EMBED_MODEL` | `qwen3-embedding:0.6b` | the model for search by meaning |
| `SINAV_KAMPI_DATA` | `data` | where your documents and exams are kept; ignored by git |
| `SINAV_KAMPI_PORT` | `8765` | also `--port` |
| `SINAV_KAMPI_OLLAMA_URL` | `http://127.0.0.1:11434` | must be on this computer |

Without the embedding model the app still works, with keyword search only.

## Results

All numbers come from the sample note: 13 pages, 64 passages, 47 questions it answers and 20 it does not (`evaluation/questions.json`), on an Apple M5 with 16 GB, plugged in, with Ollama 0.40.25. **The set is small.** One question moves a rate by 2 to 5 points, so small differences mean nothing.

### Search

A hit means a passage from an expected page is among the first k. The app gives the model the first 6 of the combined search.

| Search | hit@1 | hit@3 | hit@6 | MRR@10 | expected sentence in the first 6 |
|---|---|---|---|---|---|
| Keyword (BM25) | 28/47 | 34/47 | 40/47 | 0.681 | 38/47 |
| Meaning (embeddings) | 37/47 | 41/47 | 42/47 | 0.840 | 40/47 |
| Combined | 35/47 | 42/47 | 45/47 | 0.828 | 44/47 |

Combined search does not rank best: meaning alone puts the right page first more often. It is used because it misses least within six passages, which is what the model reads. Keyword search is weak on questions in other words and in English, yet it is the only one that puts the right page first for all 8 questions typed without Turkish letters.

![Hit counts of the three search modes, all questions and by kind of question](docs/figures/search-modes.svg)

### Answers (`qwen3.5:4b`)

| 47 questions the note answers | |
|---|---|
| Answered, each with a quote on an expected page | 36 |
| Refused although the note answers it | 7 |
| Nothing shown, because no claim passed the checks | 4 |
| Claims shown / dropped by the checks | 38 / 4 |
| Shown quotes found on their page by a second, separate check | 38 of 38 |
| Seconds per answer, median / longest | 5.6 / 12.9 |

| 20 questions the note does not answer | |
|---|---|
| "Not in the document" | 17 |
| Nothing shown, because no claim passed the checks | 2 |
| Answered anyway | 1 |

The counts do not say whether a claim is right. All 38 shown claims were read once against their quotes: 36 say what the quote says, 1 is muddled, and **1 says the opposite** ("the negation of *both happened* is *neither happened*", where the quoted sentence says *at least one did not happen*). The support check let it through.

![Outcomes for questions with and without an answer in the note](docs/figures/answers.svg)

### Mock exams (`qwen3.5:4b`, 3 exams of 5 questions, fixed seeds)

| | |
|---|---|
| Questions made of those asked for | 15 of 15 |
| Drafts that passed every check | 15 of 31 |
| Seconds per accepted question | 12 |
| Most common reasons for rejection | cannot be worked out without data it does not give (6); points at something the student cannot see, second reading disagrees, quote does not state the answer (2 each) |

Whether a question is good is not something the checks measure. All 15 were read once against the note: **9 are clear and correct, 6 are not**. Three still leave out what is needed to answer them (how many pastries are taken from the box, which event `A` is, how many copies are on the shelf). One has a marked answer that says more than the note does ("discrete random variable" where the note only says that a number goes with each outcome), one calls the number of ordered codes a number of "combinations", and one is so open that another answer would also be right. This is the weakest part of the app. The check that reads each question on its own was worded on questions from earlier runs and does not carry over reliably to new ones; in this run it also turned down a question that did state all its numbers. The seeds of these exams had not been used before.

### Reproduce

```bash
uv run python evaluation/run.py retrieval
uv run python evaluation/run.py answers
uv run python evaluation/run.py exam
uv run python evaluation/run.py report
```

The first three need Ollama. Raw results, with every claim, quote and question, are in `evaluation/results/`. Answers are written at temperature 0 and exams with fixed seeds, yet counts can still move a little between runs.

## How it works

```
PDF ─ pages with character positions ─ passages of 60–140 words, never across a page
                                              │
question ─┬─ BM25 over 5-letter word stems ───┤
          └─ cosine over embeddings ──────────┴─ reciprocal rank fusion ─ 6 passages
                                                                              │
          page and highlight ─ checks: quote on page, numbers, support ─ model: claims with quotes
```

| File | Job |
|---|---|
| `reading.py`, `repair.py` | PDF to clean text; each character remembers its place on the page |
| `chunking.py`, `search.py` | passages, BM25, meaning, fusion |
| `ollama.py` | JSON answers that follow a schema, embeddings |
| `quotes.py`, `answering.py` | finding quotes, checking and streaming claims |
| `exam.py`, `examroom.py`, `grading.py` | writing, filtering, sitting and grading exams |
| `library.py`, `store.py` | documents, answers and exams in one SQLite file |
| `server.py`, `web/` | FastAPI on `127.0.0.1` and a hand-written interface without a build step |

**Finding a quote.** Case, Turkish marks, spacing and punctuation are ignored. A slightly wrong copy is accepted only if the numbers, negations and operators are identical. What is shown is always the page's own text, never the model's copy, and it is widened to the whole sentence, so a quote cannot stop just before a "not". A claim that is not word for word that sentence gets a second, short model call: does the sentence back it?

**The document is not trusted.** Its text goes to the model between marks that cannot be forged from inside the text, and it reaches the screen only as plain text under a strict content security policy. The server listens on `127.0.0.1` and refuses requests that come from other sites.

## Limits

- **A quote on the page is not the same as a true answer.** The code proves that the words are there. Whether they back the claim is judged by the same small model that wrote it, so errors can be shared. Read the highlighted sentence.
- **Some right answers are lost.** If the model skips words in the middle of its quote or changes a word that matters, the claim is dropped, and there is no second try.
- **No OCR.** A scanned page is reported and left out, and words that are only part of a picture are not read. Labels stored as text inside a drawn figure are read as ordinary text, without the drawing.
- **Reading order** is the order stored in the PDF. Complex layouts, tables and formulas can come out jumbled; powers are written as `2^n`.
- **A sentence that runs onto the next page** is cut at the page end, both in the quote and in what the check sees.
- **The mock exam is only as good as the model.** The checks remove many unbacked and broken questions, not all of them: some still lack data or are vaguely worded; see the reading of the 15 questions above. A written answer can be graded wrongly; you can overrule that grade.
- **Without the embedding model** only keyword search runs, so a question in other words or in another language may find nothing.
- **One user, one computer.** There are no accounts. Anyone who can open programs on your computer can read `data/`.
- **Small test.** One 13-page document, with questions written by the same hand as the document. The numbers above compare methods; they do not promise the same result on your PDF.

## Development

```bash
uv run pytest
uv run ruff check .
```

The tests do not need a model. `uv run --with playwright python docs/screenshots.py` takes the pictures in this file from the running app (it needs Chrome and Ollama).

## Licences

The code is under the [MIT licence](LICENSE).

| Part | Licence |
|---|---|
| Sample lecture note, written for this project | CC BY 4.0 |
| [`qwen3.5:4b`](https://ollama.com/library/qwen3.5) (not included) | Apache-2.0 |
| [`qwen3-embedding:0.6b`](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B) (not included) | Apache-2.0 |
| [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) and PDFium | Apache-2.0 / BSD-3-Clause |
| Hanken Grotesk and Source Serif Pro, in `web/fonts` | SIL Open Font License 1.1 |

## Türkçe özet

Sınav kampı, ders PDF'i üzerinden çalışan ve her şeyi kendi bilgisayarınızda yapan bir çalışma uygulamasıdır. Sorduğunuz sorunun cevabındaki her cümle, kodun sayfada bulduğu bir alıntıyla ve sayfa numarasıyla gelir; kaynağa tıklayınca PDF sayfası açılır ve satır boyanır. Cevap belgede yoksa "Belgede yok" der. Aynı PDF'ten çoktan seçmeli ve kısa cevaplı deneme sınavı hazırlar; yanlış yaptığınız soru sizi ilgili sayfaya götürür. Kurulum: [uv](https://docs.astral.sh/uv/) ve [Ollama](https://ollama.com) kurulu olsun, iki modeli indirin, `uv sync` ve `uv run sinav-kampi` yazın.
