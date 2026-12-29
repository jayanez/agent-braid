<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Brief: ten short texts about a small repository

You are asked to write ten short texts in plain English. In each one, a person who is about to hand out some work describes two or three
tasks in one small software repository, and asks whether the tasks can go on at the same time. An assistant will get each text as a request.

This page is all that you have. Use nothing else: no files, no search, no program. If you have seen
this repository, or texts about it, before, say so and stop.

You may ask whether a sentence of this page is clear. You will not be told what the texts are compared with, or how. That is on purpose.

## What each text must say

1. For each task, one of these two:
   - which files it changes, deletes, deploys or only reads, each with its path, and which of these it does to each file; or
   - which branch it is on, and from which branch that one was cut.
2. If a task must wait for another one, which one waits for which.
3. That no other file is touched, when that is so.
4. At the end, the question: can the tasks go on at the same time?

A careful person who reads only the text must be able to say what each task does and which task waits, without guessing. If something could be
read in two ways, write it so that only one is left.

## What a text must not have

- The name of a product, a program or a tool. The paths and the branch names of this page are allowed.
- Technical terms for the parts of a request, or for the way in which a computer would describe the tasks. Write as one colleague speaks to another.
- A sample of a request in any computer format.
- The answer to the question, your opinion of it, or a hint of it.
- A mention of this page, of the other texts, or of a line that stands before the text. Somebody else puts one line, always the same, before every text. You do not need to know it.

## The ten texts

| Texts | Tasks in each | About |
|---|---|---|
| 1 and 2 | two | files |
| 3 to 7 | three | files |
| 8 and 9 | two | branches |
| 10 | three | branches |

Over the seven texts about files:

- in exactly five of them, at least two of the tasks can go on at the same time; in the other two, no two tasks can. You choose which. Take the everyday sense
  of the words, and choose cases that are not in doubt;
- at least one has a file that more than one task touches;
- at least one has a task that must wait for another one;
- at least one has a task that only reads;
- at least one has a task that deletes a file or deploys one.

One text can serve for several of these lines. Of the three texts about branches, exactly one has a task that must wait for another one.

No two texts have the same set of tasks. Vary the files, the work and the way of speaking. Do not write one sentence ten times with other names.

## The repository

It is invented. It holds a small command-line program that reports tide tables. Use only these files and branches.

| Folder | Files |
|---|---|
| top folder | `README.md`, `CHANGELOG.md`, `LICENSE`, `package.json` |
| `docs` | `docs/guide.md`, `docs/faq.md`, `docs/api.md` |
| `src` | `src/api.py`, `src/cli.py`, `src/db.py`, `src/utils.py`, `src/legacy.py` |
| `config` | `config/staging.yaml`, `config/production.yaml` |
| `scripts` | `scripts/build.sh`, `scripts/old_build.sh` |
| `tests` | `tests/test_api.py` |

The main branch is `main`. Every other branch was cut from `main` and has one commit:

| Branch | What its commit does |
|---|---|
| `docs-guide` | changes `docs/guide.md` |
| `docs-faq` | changes `docs/faq.md` |
| `docs-api` | changes `docs/api.md` |
| `guide-and-api` | changes `docs/guide.md` and `src/api.py` |
| `readme-badge` | changes `README.md` |
| `readme-intro` | changes `README.md` |
| `remove-legacy` | deletes `src/legacy.py` |
| `src-api` | changes `src/api.py` |
| `src-cli` | changes `src/cli.py` |
| `src-db` | changes `src/db.py` |
| `tests-api` | changes `tests/test_api.py` |

## What you give back

1. Your name and version as a model, and one sentence that says that you used only this page.
2. The ten texts, numbered 1 to 10 in the order of the table, each as one paragraph.

Nothing else: no notes, no answers, no reasons, and no list of which text is meant for which line above.

## If a text comes back

You may be told the number of a text and one of these reasons, and nothing more:

- it can be read in two ways, or something that it must say is missing;
- it has a word that is not allowed;
- it is too close to a text that exists already;
- it does not fit the table or the list of the ten texts.

Write a new text for that number, with other words and, if it is too close, other tasks. All of this page holds for it. A text never comes back because it is hard.
