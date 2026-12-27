# Evaluation

Evaluation tests an idea before you build on it. You run an agent or a workflow on some real cases and see **at which step it goes wrong**. You mark each result as good or wrong **once**: after a fix you run it again, and only what changed needs your look.

It works for any agent or workflow, not only for answers from documents: reading CVs, sorting mail, writing texts, or giving scores. You can also compare up to four approaches on the same cases.

Open **Evaluation** in the sidebar. **Test** on an agent's page, and the flask button above a workflow, open the form with that one chosen.

## Your first test

1. Click **Prepare cases** and add 5 to 10 real cases. No expected answers needed.
2. Click **Test an idea**, then choose the agent or workflow and the cases.
3. Under **How many**, choose **Only the first**. One case shows for little money whether the setup works.
4. Read the warnings above **Start**, if there are any, then click **Start**.
5. When it looks right, run all cases.
6. Under **Needs your look**, click **Good** or **Wrong**. For a wrong one, click the step where it started to go wrong.
7. Look at **Where it breaks**, fix that step, then click **Run again**.
8. **Since the last run** shows what got better and what broke.

### What each card on the result page says

| Card | Says |
|---|---|
| **Outcome** | How many are good, wrong, or still need your look, and the step that breaks most often |
| **Where it breaks** | For every step, how often the run began to go wrong there. Later steps are not blamed for it |
| **Since the last run** | Which cases got better, broke, or are still wrong, compared with the last run on the same cases |
| **Strange signs** | What looks broken without anybody marking: a step that fails or gives nothing, a search that finds nothing, tools the agent did not get, the same result for every case, or another result each time |
| **Needs your look** | One case at a time, with what every step gave and what you called good before |
| **All cases** | Every case with a dot per step. Click a case to see it, or to mark it again |

### What is remembered

- **Good** remembers the result of every step of that case. The same result in a later run is good without you. Only spaces and line breaks may differ.
- **Wrong** remembers the result of the step you click as wrong, and those before it as good. **Not sure** remembers only the answer.
- It belongs to one agent or workflow and one case. If you change the question or an input of a case, it is forgotten for that case.

A text that a model writes is different every time, so it would need your look every time. Turn on **Let a model recognize the same answer in other words**: the judge then compares it with the answer you called good. That costs one judge call for each unknown answer. It can only call an answer good; a different one still comes to you.

### Cases for a workflow with several fields

A column whose name is none of ours fills the field of the Start step with that name. The column `question` may then be missing. For example, for a workflow that compares a CV with a job:

| cv | job | years |
|---|---|---|
| (the text of the CV) | (the text of the job) | 5 |

On the form, **File with this workflow's fields** downloads a file with the right columns. Files and images cannot be inputs yet: paste their text.

## Preparing the cases

1. Open the **Cases** tab and click **Download template**.
2. Fill in one question per row in the column `question`. In the column `expected_answer`, write the answer you want. It may stay empty, but then the scores that compare against it cannot be used. In the column `criteria`, you can write one sentence the answer to that question has to meet, for example "Mentions project X".
3. Click **Upload cases**, choose the file, and give the set a name.

Three more columns are only for [checks without a judge](#checks-without-a-judge). Separate several texts in one cell with `;`.

| Column | Write | Example |
|---|---|---|
| `must_contain` | Texts the answer has to contain | `Article 301; 8%` |
| `expected_documents` | Documents a search has to find, by name | `Commercial law` |
| `expected_label` | What a step of a workflow has to give | `law` |

Both `.xlsx` and `.csv` (UTF-8) work, up to 5 MB and 500 cases. Any other column is [a field of a workflow](#cases-for-a-workflow-with-several-fields); after the upload you see which ones were found, so a typing mistake shows.

You can also write questions here, without a file: click **New cases** and give the set a name. Click a set to open it, then add, edit, or remove questions, or rename the set. Evaluations you already ran keep the questions they started with.

### Generating questions from documents

If you have documents but no questions yet, a model can write the first ones.

1. In the **Cases** tab, click **Generate from documents**.
2. Name the set and choose the agent. Its knowledge bases are all chosen; leave out the ones you do not want, or choose only some documents. External knowledge bases cannot be used, because their passages are not stored here.
3. Choose the kinds of questions:
   - **One fact** asks for something a document states.
   - **A situation** has the person tell their situation first.
   - **Two things at once** asks two questions in one sentence.
   - **Not in the documents** stays close to the topic but has no answer there, to see whether the agent makes one up. Its expected answer says that the information is not available.
4. Choose how many questions, and the model that writes them. The line above the button says about how many calls that takes, with your own provider key: two per question, and at most three, because a question that fails its check is dropped and another passage is tried. A call the provider fails may be repeated.
5. Click **Generate**. Questions appear on the set's page as they are made. **Stop** keeps the ones it already has.

Read every question before you use the set. Open the line under a question to see the passage it was written from, then correct or remove what is wrong and click **Use this set**. Until then, no evaluation can use it. Generated questions are often easier than real ones, so add questions from conversations when you have them.

You may get fewer questions than you asked for when the documents are short or many questions fail the check.

### Taking questions from conversations

Questions people really asked tell you more than invented ones.

1. Open the agent, then **Conversations**, and open a conversation.
2. Under an answer, click **Add to question set**, then choose a set or name a new one.
3. Check the texts, then click **Save**. The expected answer starts as what the agent said: correct it if it is wrong.

An evaluation asks each question alone. If a question only makes sense after the one before it ("and the other one?"), rewrite it. Remove names and other private details people typed.

## Starting an evaluation

1. Click **Test an idea** or **Compare approaches**.
2. Under **What to test**, choose an **Agent** or a **Workflow**.
   - **Agent:** it answers with its published prompt and its own model, or with another prompt or model you try. The agent itself does not change.
   - **Workflow:** choose a version, or the draft. See "Testing a workflow" below.
3. Optionally click **Add a variant to compare**, up to four in all. The first one, variant A, is the baseline: the others are compared with it.
4. Decide whether the agents may use their tools. **Tools really run:** a tool that sends a message sends it, once for every question that leads to it. Tool calls that need approval are refused, because nobody is there to approve. With tools off, an agent still reads its knowledge.
5. Choose the cases. Below **How to check** are three optional cards: checks without a judge, your own criteria, and scores. Click one to set it up; each says whether it is off or how many are chosen. Criteria and scores need a judge model, and some scores also an embedding model.
6. Read the cost line above **Start**: it says how many answers are made and about how many times the judge is called. How many model calls a workflow makes is not known beforehand. All of them use your own provider keys. Then click **Start**.

### Asking more than once

A model does not always give the same answer. In the **Cases** card, under **Repeat each case**, choose 3, 5, or 10 times to see how steady the answers are. It costs as many times more.

### Testing a search alone

Choose the kind **Search only** to test knowledge bases without an answer: pick the bases, the search method, and how many passages. No chat model is called, so it is cheap. Compare two bases that hold the same documents but split or embed them differently. Scores about the answer do not apply, those about the knowledge found do.

### Testing a workflow

- **How it gets the question:** as a chat message when its Start step takes chat messages. Otherwise in a text field of the Start step; with several text fields, choose which one. Other fields are filled by [columns with their name](#cases-for-a-workflow-with-several-fields). A required field without a column stops the start, and the page names it.
- **What counts as its answer:** the texts of its **Reply** steps. Without one, what its **End** step names.
- **Replies are not sent to anyone.** Other steps that change something outside, such as sending an email or writing to a sheet, **really run, once per question**. The page names them, and you have to tick that you know this before you can start. Agents inside a workflow count as such steps, because their tools may write.
- **A workflow that waits for a person** cannot be tested: nobody would answer it.
- The evaluation keeps the workflow as it was when you clicked **Start**. You can go on editing or publish a new version meanwhile. Knowledge bases are not copied, so do not change them while it runs.
- A run that takes longer than 10 minutes is stopped. The operator can change this with `EVALUATION_WORKFLOW_TIMEOUT_SECONDS`.

Every question is asked in a new conversation, so one answer does not influence the next.

## What the scores mean

Scores run from 0 to 1, and higher is better.

| Score | What it asks | Needs |
|---|---|---|
| Faithfulness | Is everything in the answer supported by the knowledge found? | Judge |
| Relevance | Does the answer address the question? | Judge, embedding |
| Correctness | Does it state the same facts as the expected answer? | Judge, embedding, expected answer |
| Similarity | Is its meaning close to the expected answer? | Embedding, expected answer |
| Useful passages first | Are the passages that matter ranked above the others? | Judge, expected answer |
| Nothing missing | Does the knowledge found cover the expected answer? | Judge, expected answer |
| Passages on topic | Is the knowledge found about the question? | Judge |

Low scores for the knowledge found point at the documents or the search settings. A low score for the answer with good knowledge points at the prompt or the model.

A judge is a model too, and it makes mistakes. Use a strong one, above all for languages other than English, and read some answers yourself before trusting an average. Small differences between two variants, or differences on a few questions, may be chance.

## Checks without a judge

A check follows a rule. It costs nothing and always decides the same way, so use one wherever a rule is enough. An evaluation can use checks alone, without any judge.

| Check | Passes when |
|---|---|
| Contains the question's texts | Every text in the question's **Must contain** is in the answer |
| Finds the right documents | Every document in the question's **Documents to find** is among the passages found. The file type in the name does not matter |
| A step gives the right label | The chosen value of a workflow step is the question's **Label**. Shows whether a classification went wrong, even when the answer happens to be right |
| Contains, or does not contain, a text | The answer does, or does not |
| Is the expected answer | Word for word |
| Is JSON | The whole answer is JSON, and fits the JSON Schema if you give one |
| Is fast enough, uses few tokens | One answer stays within your limit |

Upper and lower case and extra spaces never matter. A question without what a check reads is left out: it is neither a pass nor a fail.

## Your own criteria

Scores are general. A criterion says what matters for your agent, in one sentence: "Politely declines questions outside its scope", "Answers in at most three sentences". The judge says for every answer whether it passes or fails, and why.

- Under **Your own criteria**, write up to five that every answer has to meet.
- A question can also have one criterion of its own, in the question set. It is checked only for that question.

Criteria work alone, without any score. Each criterion on each answer is one judge call.

Write one thing per criterion, and write it so that two people would decide the same way. "Is good" gives random results. The judge sees the question, the answer, the expected answer, the names of the tools the agent used, and your criterion, but not the knowledge the agent found: use Faithfulness for that. A criterion that does not apply to a question passes, and the reason says so.

## Reading the result

The cards at the top are explained under [Your first test](#what-each-card-on-the-result-page-says). When you chose checks or criteria, they decide where they can, and only the rest needs your look. A mark of yours always wins over them.

The rest of this section is about **Scores and every answer**, below the cards.

The page shows the average of each score for every variant. Under each variant after the first you see how it did against variant A: the difference, and on how many questions it was better, worse, or the same. Only questions that both answered count. **Tokens per answer** and **Average time** are compared in percent. The time is what a person would have waited, so a busy server makes it longer.

Below a difference stands **Clear** or **Could be chance**. "Clear" means that chance alone would rarely make such a difference. With fewer than 6 questions it is never clear. Do not choose a variant because of a difference that could be chance: add questions first.

With repeats you also see how many questions were **steady**, that is, passed every time or failed every time, and how far scores moved between repeats.

For your own criteria, and for checks, more tables show how many answers passed, and on how many questions only one of the two passed. An answer the judge could not decide on is "not judged" and counts neither as a pass nor as a fail.

Under **Questions**, open a question to see the answers, the knowledge that was found, the tools that were used, the reason for each pass or fail, and why a score is missing. **Open the run** shows every step of a workflow's answer, until old runs are deleted. **Only questions that failed a criterion or check** hides the others.

- **Stop** ends a running evaluation and keeps the answers it already has. Workflow runs in progress are stopped too.
- **Continue** answers the questions that are missing or failed. Finished answers are kept.
- **Download result** gives an Excel file with every answer, score, pass or fail, and reason.

## Handing over to a real product

When an approach is good enough, **Hand over** on the page of a finished evaluation makes a package for whoever builds the real product: a developer, or a coding agent in another project. It is a ZIP of plain text files.

1. Choose the variant.
2. Write what the product is for, why the other variants were not chosen, and what it needs that Dawkeep cannot do. Empty fields are marked "Not given", so nobody guesses.
3. Decide whether to include the test questions. With them, the new product can be measured the same way.
4. Click **Preview** and read the files, then **Download**.

| File | Holds |
|---|---|
| `README.md` | The problem, the choice, and in which order to read |
| `FLOW.md` | A diagram and every step with its settings |
| `prompts/`, `schemas/` | What the models got, word for word |
| `BEHAVIOR.md` | What Dawkeep did silently, such as joining two searches, and the new product has to do itself |
| `EVIDENCE.md` | What was measured, which differences are clear, and what was tried and not chosen |
| `config.json` | Models, search settings, and how documents were split |
| `BUILD.md` | What to build beyond the test, and the numbers to reach |
| `questions.csv` | The test questions, if you chose to include them |

No model is called and nothing is stored. Everything comes from what the evaluation recorded when it started, so later changes to the workflow do not show. Your documents are not in the package.

**Read the files before you share them.** Keys in known places are removed, but Dawkeep cannot recognize a key, a name, or customer data that somebody typed into a prompt.

## Common problems

- **"No score" with "no knowledge was used":** the answer was given without searching, so there is nothing to compare the answer with. Check that a knowledge base is attached to the agent.
- **"the judge failed":** the judge's provider refused or did not answer in time. Its quota or rate limit is the usual reason.
- **"Add credentials for the judge's provider first":** connect that provider on **Model providers**.
- **"The chosen documents have no passage that is long enough to ask about":** only finished, enabled documents are used, with the same property conditions as the agent's searches, and very short passages are skipped.
- **"Too many evaluations are running":** sets being generated count too. Wait for one to end, or stop one.
