# 13. Evaluation

## What it does

Tests one idea, an agent or a workflow of any kind, on real cases: at which step does it go wrong, and did a fix help? A person marks a result once; the same result later needs nobody. It also compares approaches. Up to four **variants** answer the same questions, and another model, the **judge**, scores the answers. A variant is an agent, with its own or another prompt and model, a workflow in any version, or a search of knowledge bases on its own.

**One evaluation:** choose questions and variants → see the estimated number of calls → run in the background → read averages, single answers, and how each variant did against the first one, the baseline.

| Part | Details |
|---|---|
| Questions | Upload `.xlsx` or `.csv`, write them, take them from real conversations, or generate them from documents |
| Marks | Good, or wrong and at which step. Remembered per approach, case, and step, so a later run decides by itself |
| Board | The step that breaks, strange signs, and what got better or broke since the last run |
| Cases | A question, or values for several Start fields of a workflow |
| Warnings | Before a start: a missing search tool, a tool that waits for approval, an empty base, sides that are not set up alike |
| Answer scores | Faithfulness, answer relevancy, answer correctness, semantic similarity |
| Search scores | Context precision, context recall, context relevance |
| Own criteria | A plain sentence, judged as pass or fail with a reason |
| Checks without a judge | Contains or does not contain a text, contains the question's texts, is the expected answer, is JSON, is fast or short enough. Free, and always the same result |
| Which part went wrong | A search on its own, whether the right documents were found, and whether a workflow step gave the right label |
| Repeats | Each question asked 1, 3, 5, or 10 times: how steady are the answers? |
| Clear or chance | Each difference from the baseline says whether chance alone could explain it |
| Handoff | A ZIP of plain files that explains one evaluated approach to whoever builds the real product, a person or a coding agent. No model is called |
| Usage | Tokens and time of every answer, compared with the baseline |
| Results | Shown on the page, or downloaded as a spreadsheet |

An agent's tools really run during an evaluation, unless they are turned off for it. Calls that need approval are refused.

**A workflow** gets each question as a chat message, or in one text field of its Start step. Its answer is what its Reply steps say, or what its End step names. Replies are not sent to anyone. Other steps that change something outside really run, so the admin confirms them first. A workflow that waits for a person is refused.

**Not supported yet:** regular expressions as checks, files and images as inputs, a run where no step really sends, conversations of several turns, scoring live conversations, and sending traces to an outside service.

## Technology and techniques

| Need | What we use | Why |
|---|---|---|
| Scoring | Ragas 0.4.4 behind our own port, loaded only in the worker | The API stays light, and the library can be replaced |
| Judge | A model the admin chooses, through the workspace's providers | Its key and the outbound rules stay the usual ones |
| Fair comparison | Only questions that both variants answered are counted | One failure does not change the result |
| Own criteria | Pass or fail instead of a scale | Judges agree with themselves more often |
| Checks | Our own comparisons; `jsonschema` for JSON | Each is one line. Texts are compared after Unicode NFC, without case |
| Repeats | Averaged per question first | Every question weighs the same, however often it was answered |
| Is a difference real | `scipy`: a bootstrap interval for scores, an exact sign test for passes | Statistics are easy to get wrong by hand |
| Marks once | The approval ("golden master") testing of software: a SHA-256 of each step's result, compared with those a person marked | Free, and only what changed is shown |
| Text that differs each time | A judge compares it with the answer marked good, when the admin wants that | It may say "the same", never "wrong" |
| Long runs | A few answers per task, then the next task | Chats are not blocked, and a stopped run can continue |
| Generated questions | One call writes a question, a second call checks it | Weak questions are dropped before a person sees them |
| Review | Generated questions must be accepted first | Models also write wrong questions and answers |
| Kept results | Questions, prompts, models, and workflow graphs are copied at the start | Later edits do not change old results |
| Record of the setup | Knowledge bases, retrieval settings, and agents a variant uses are written down, not frozen | An old result can be explained |
| Workflows | An ordinary run with the trigger `evaluation`; no worker waits for it | With every worker waiting, the runs they wait for would never start |

**What we measured:** in our test of 40 rows in four languages, `gpt-4o` separated right from wrong answers for all 20 questions, and `gpt-4o-mini` for 14 of 20. A strong judge matters more than the language.

## Where the code is

`api/services/evaluation/`, `api/adapters/evaluation/`, `api/services/workflows/evaluation.py` (workflows as an evaluation asks them), `api/tasks/evaluation.py`, `web/src/features/evaluation/`. User guide: [evaluation](../../guide/15-evaluation.md).

## Before you change it

### Must stay true

| Rule | Where it lives |
|---|---|
| The API never loads Ragas or LangChain | `api/.importlinter`, `test_scoring_library_isolation.py` |
| An evaluation copies its questions, criteria, prompts, models, and workflow graphs when it starts, and runs those copies | `services/evaluation/runs.py`, `evaluation_runs.snapshots` |
| A judge that fails gives "not judged", never a low score | `adapters/evaluation/ragas/orchestration.py` |
| The number of calls is shown before anything is paid for | `evaluation-draft.ts` |
| Workflow tools of an agent never run, and calls that need approval are refused | `services/evaluation/agent_answers.py` |
| A workflow run of an evaluation is a trial: no Reply is sent, no error workflow starts, no item counts as seen, and no schedule skips because of it | `TRIALS` in `enums/workflows.py`, `has_open` in `run_repository.py` |
| Steps that write run only after the admin confirmed them by name; a workflow that waits for a person is refused | `EvaluationRunService.start` |
| An outcome is decided in one order: error, what a person marked, rules, the same meaning, a person | `services/evaluation/outcomes.py` |
| The judge never makes an answer wrong by comparing it with an old one | `_decide` in `services/evaluation/worker.py` |
| What changes in every run, such as ids, is not part of a result, or nothing would ever be recognized | `CHANGES_ALWAYS` in `services/evaluation/parts.py` |
| Changing the question or an input of a case forgets what was marked for it | `replace_question` in `question_set_repository.py` |
| The board loads facts, never the long results | `scores` in `evaluation_repository.py` |
| A tool that is left out of a run leaves a notice | `services/tool_policy/run.py` |
| A warning never blocks a start | `services/evaluation/warnings.py` |
| A check that does not apply to an answer has no result, never a fail | `services/evaluation/checks.py` |
| A search variant is never judged as an answer | `_scoring_of_searches` in `services/evaluation/worker.py` |
| SciPy is imported only in the worker, when an evaluation ends; the result is stored | `adapters/evaluation/statistics.py`, `evaluation_runs.certainty` |
| A handoff package calls no model and makes nothing up: what is not known says "Not given" | `services/evaluation/handoff.py` |
| Settings leave Dawkeep only through `without_secrets`, and the admin reads the files before the download | `services/evaluation/handoff_flow.py`, `handoff-dialog.tsx` |
| A package is made from the snapshot of the evaluation, never from what the workflow or agent is today | `EvaluationStore.snapshot` |
| No worker waits for a workflow run | `Progress.WAITING` in `services/evaluation/worker.py` |
| The id of a workflow run is stored before the run exists, so a dead worker's runs are found, not started twice | `claim` in `evaluation_repository.py` |
| Generated questions cannot be used before a person accepts them | `services/evaluation/question_generation.py` |
| Answers and passages are given to the judge as data, never inside its instructions | `adapters/evaluation/` |

### What changes together

| When you | Also change |
|---|---|
| Add a score | `MetricName`, its description in `services/evaluation/contracts.py`, its fields in `orchestration.py`, its Ragas class in `wrappers.py`, the estimated calls, and the texts |
| Add a check | `CheckKind`, `RULES` and `_setting` in `services/evaluation/checks.py`, `EXPECTED_BY` in `runs.py` when it reads the question, `check-draft.ts`, `checks-fields.tsx`, and the texts |
| Add something a question expects | `Expectations`, `repositories/evaluation/expectations.py`, the columns in `question_files.py`, and `question-fields.tsx` |
| Change something Dawkeep does silently, such as joining searches or splitting documents | Also its entry in `services/evaluation/handoff_behavior.py` |
| Add a workflow step type | Also `STEP_NOTES` in `services/evaluation/handoff_steps.py`; a test fails without it |
| Add an output to a step that differs in every run | `CHANGES_ALWAYS`, or every result of that step looks new |
| Add a sign or a warning | `SignalCode` or `WarningCode`, its rule in `board.py` or `warnings.py`, and the texts |
| Upgrade Ragas | Count the calls per score again, and score a few rows with a real model |
| Change the question file | The template, the reader, the result file, and the guide |
| Add a step type to workflows that answers, finds knowledge, or waits for a person | `_gather` and `_waits` in `services/workflows/evaluation.py` |
| Change how agents answer | Check that evaluations still answer without memory of earlier questions |

### Tests to run

```bash
# in api/
uv run pytest tests/unit/services/evaluation tests/unit/adapters/evaluation tests/unit/services/workflows/test_evaluation.py
uv run pytest tests/integration/controllers/test_evaluation.py tests/integration/controllers/test_evaluation_workflows.py tests/integration/controllers/test_evaluation_board.py tests/integration/controllers/test_question_generation.py   # needs Docker

# in web/
pnpm vitest run src/features/evaluation
```

These tests use fake judges. A check with a real model costs money, so agree on the number of calls first.

### Already considered

| Idea | Decision |
|---|---|
| Generating questions with Ragas | Refused. It makes about four calls per passage before the first question |
| Scales from 1 to 5 for own criteria | Refused. Pass or fail is steadier |
| Regular expressions as checks | Refused for now. A bad one can block a worker for minutes |
| Ragas to compare document names | Not used. It is one set comparison, and its older interface needs an adapter |
| A model that writes the handoff | Not used. It would cost, and could invent what was never measured |
| Generating code for a framework | Not done. The package describes; the builder chooses the stack |
| A separate worker for evaluations | Not needed. Short tasks leave room for chats |
| Naming a cause such as "search" or "answer" for each failure (spec EV-05) | Replaced by the first broken step, which also fits workflows that search nothing |
| Versions of question sets | Not needed. Old results keep their own copy |
| Sending traces to Langfuse | Put off |
| `pydantic-evals`, or the experiments of Ragas, to run evaluations | Not used. They run every case inside one process; an evaluation here outlives its worker |

## Sources

| Source | What we took |
|---|---|
| [Ragas](https://docs.ragas.io/) | The metrics |
| [promptfoo: LLM rubric](https://www.promptfoo.dev/docs/configuration/expected-outputs/model-graded/llm-rubric/) | A criterion written as a sentence |
| [n8n](https://docs.n8n.io/) (behavior only, no code) | Versions of a workflow as variants, tokens and time for every run |
| [Langfuse](https://langfuse.com/docs/evaluation/experiments/compare-experiments), [Braintrust](https://www.braintrust.dev/docs/evaluate/compare-experiments) | A baseline the others are compared with |
| [Hamel Husain: pass or fail](https://hamel.dev/blog/posts/evals-faq/why-do-you-recommend-binary-passfail-evaluations-instead-of-1-5-ratings-likert-scales.html) | Pass or fail instead of a scale |
| [Giskard](https://legacy-docs.giskard.ai/en/stable/open_source/testset_generation/testset_generation/index.html) | Different kinds of generated questions |
| [Langfuse: datasets](https://langfuse.com/docs/evaluation/experiments/datasets) and LangSmith | Adding a question from a real conversation, and reviewing generated ones |
| [LangSmith annotation queues](https://docs.langchain.com/langsmith/annotation-queues), [Braintrust human review](https://www.braintrust.dev/docs/annotate/human-review) | Reviewing one case at a time, and keeping what the reviewer said for the next run |
| [FRAMES](https://arxiv.org/pdf/2409.12941) | Why generated questions need a person's review |

**Our own choices:** writing questions directly from passages, because it takes far fewer model calls.
