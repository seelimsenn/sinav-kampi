# How the lessons, the tutor and the exams are judged

Written before anything was measured. A result counts only against these rules.

## Documents

- **Tuning:** the sample note in `sample/`, and one real course slide deck that stays on the
  author's computer. Prompts and checks may be changed after looking at their output.
- **Held out:** a second note in `sample/`, written after the code is frozen. It is run once and
  nothing is changed afterwards. Only held-out numbers are reported as results in the README.

## Tutor: three questions

Asked in this order, in one conversation.

| Question | Passes only if |
|---|---|
| "explain example N, I did not get it" | every step of the solution is there and in order, the final number is right, the pages are linked, nothing false is said |
| "explain it in more detail" | it is about the same example, says more than the first answer, is not "not in the document", nothing false is said |
| "what is <main concept>" | the definition comes first, the text reads as one explanation, nothing is said twice, the formula is right |

## Lessons: five topics

A lesson is **flawless** if all of these hold, read against the note:

1. it says in plain words what the topic is and what it is for;
2. every formula is right and every symbol in it is explained;
3. a worked example of the note, if the topic has one, is solved step by step with the right result;
4. the "common mistake" is really a mistake;
5. the answer of the self-check question is right;
6. no statement in it is false;
7. every sentence marked as coming from the note is on the page it names.

## Exams: twenty questions

Two exams of ten, one on Orta (medium) and one on Zor (hard). Every question is solved by hand.

A question is **flawless** if all of these hold:

- it can be answered from the question alone plus the formulas of the course;
- exactly one option is right (or, without options, the marked answer is right);
- every step of the printed solution is right;
- the language is clear Turkish (or the language of the note);
- it does not test the same knowledge as another question of the same exam;
- it asks for more than recalling one word.

Each question is counted as **flawless**, **flawed** (usable, but one of the points above is not
quite met) or **wrong** (marked answer or solution is wrong, or it cannot be answered).

**Targets:** at least 9 of 10 requested questions are delivered in each exam, and at least 85 % of
the delivered questions are flawless. A missed target is reported as it is.

## Models

`qwen3.5:4b`, `qwen3.5:9b` and `gemma4:12b` get the same small set: reading two formula pages
from their pictures, writing one lesson and writing four calculation questions. Compared: seconds
per task, memory while loaded (16 GB machine), and errors found by hand.
