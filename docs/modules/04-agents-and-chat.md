# 4. Agents and chat

## What it does

An **agent** is one prompt, one model, its knowledge, and its tools. The same agent can answer on a website, in Telegram, in a workflow, or for another agent.

**One message:** the API stores the question and queues a run → a worker loads the conversation, searches knowledge, calls the model and its tools → the answer streams back while it is written.

**Main features**

- Prompt with draft, publish, and history, and a playground to try the draft.
- Streaming answers with stop and reconnect.
- Conversation memory with a token budget and automatic summaries.
- Images in a message, when the admin turns them on for the agent: from the widget, chat pages, the playground, and `/v1`.
- Files in a message, when the admin turns them on for the agent: PDF with text, Word, Excel, CSV, HTML, Markdown, and text. The agent reads their text, so any model works.
- Files the agent makes for the person: Word, PDF, Excel, HTML, and Markdown, with the **Create a file** tool. Shown as a download in the chat, sent as a file on Telegram and Discord, and given to the next steps by an Agent step of a workflow.
- A readiness checklist that names what still blocks a working chat, with a link to fix it.
- A read-only view of real conversations for admins, and token usage per day. Conversations shares the Usage page width. Wide screens show the thread beside the list, while smaller screens show one at a time.
- Deleting an agent is refused while something uses it, and the places are listed.

**Not supported yet:** scans and a PDF as the model sees it, a file or an image from Telegram and Discord, a message with only an image, detecting which models can see, memory across conversations, and permissions per end user.

## Technology and techniques

| Need | What we use | Why |
|---|---|---|
| Agent loop | Pydantic AI, run inside a Celery worker | The model can call tools several times before answering |
| Streaming | Server-Sent Events, relayed from Redis Streams | Works through ordinary HTTP |
| Reconnect | `Last-Event-ID` and a stored event stream | Nothing is lost or shown twice |
| Stop | A flag in Redis that the worker checks | The browser does not need to reach the worker |
| Prompt variables | Simple `{{name}}`, without conditions or loops | A missing value becomes empty text, never a placeholder |
| Memory budget | 32,000 tokens suggested, never above half of the model's window | Long chats keep working and cost stays bounded |
| Long chats | A summary written after the answer, at 80% of the budget | Nobody waits for it |
| Earlier tool results | Kept, each cut to 4,000 characters | Follow-up questions work without calling again |
| Earlier search results | Not kept; knowledge is searched again | Current settings always apply |
| Prompt too long | One retry with a quarter of the budget | Recovers when the estimate was wrong |
| Images | Uploaded first, then sent by id; the format is read from the bytes (JPEG, PNG, GIF, WebP) | The name and type a browser sends prove nothing |
| Earlier images | The newest 4 are shown again, each counted as 1,500 tokens; the model is told about the others | Follow-up questions about an image work, and cost stays bounded |
| A model that cannot see | Asked once more without the images of earlier turns; new images end with `images_refused` | No reliable list says which models can see, and an old image must not block a conversation |
| Images nobody uses | Deleted a day after the upload by an hourly task | One rule covers unsent images and deleted conversations, agents, and workflows |
| Files people send | Read once at the upload by the built-in reader; the text is stored in `chat_files.text`, cut to `CHAT_DOCUMENT_MAX_CHARS`, and marked as data in the question | A file nobody can read is refused before the question is asked, and later turns do not read it again |
| Files in a long conversation | A turn loses its files before it is left out; the model is told their names | The newest messages matter most |
| Files an agent makes | The model writes Markdown and `DocumentWriter` makes the file; it is an attachment of the message, marked `made_by_agent` | A model is not asked to write a file format |
| Runaway tool use | At most 10 tool calls per run, then the model must answer | Prevents endless searching |
| Untrusted text | Documents and tool results are wrapped in marked blocks | They are data, not instructions |

The agent index searches names and model identifiers and offers grid and list views. Both the badge and filter use the same count of missing or blocked checks. While readiness is loading or unavailable, the agent remains under All.

## Where the code is

`api/services/apps/`, `api/services/chat/`, `api/adapters/agent_runtime/`, `api/domain/prompts/`, `api/services/readiness/`, `web/src/features/{apps,prompt,conversations,usage}/`. Stream contract: [chat streaming](../../docs/CHAT_STREAMING.md). User guide: [agents and prompts](../../guide/03-agents-and-prompts.md).

## Before you change it

### Must stay true

| Rule | Where it lives |
|---|---|
| Every run ends with exactly one closing event, also when the worker fails | `services/chat/service.py` |
| The API never calls a model for a chat; the run happens in a worker | `controllers/widget/chat.py`, `tasks/chat.py` |
| Clients ignore event types they do not know | `docs/CHAT_STREAMING.md` |
| Who asks comes from the stored run, never from the chat text | `_requester` in `services/chat/service.py` |
| Results of knowledge tools are never carried into later turns | `KNOWLEDGE_TOOLS` in `services/chat/memory.py` |
| Stored messages never change when a conversation is summarized | `services/chat/compaction.py` |
| Untrusted text cannot open or close its marking tags | `domain/prompts/` |
| An image is read, sent, and removed only by the end user who uploaded it, and sent once | `services/chat/images.py`, `claim_images` in `repositories/chat/image_repository.py` |
| The stored state of a waiting run holds image ids, never their bytes | `without_image_data` in `adapters/agent_runtime/history.py` |
| `chat_files` has no foreign key to the agent, deployment, or end user, so the clean-up still finds the file when they are gone | `models/chat.py` |
| A file an agent made is read only by the end user of its run, always as a download of plain bytes | `services/chat/made_files.py`, `controllers/widget/files.py` |
| What another agent makes as a tool belongs to the run the person started | `_started_by_a_person` in `repositories/chat/made_file_repository.py` |
| A row of `chat_files` with text is a file to read, without text an image or a file the agent made | `kind` in `repositories/chat/image_repository.py`, `_is_document` in `repositories/chat/chat_repository.py` |
| `made_by_agent` attachments never go to the model as images | `_load_attachments` and `_sent_images` in `repositories/chat/chat_repository.py` |
| Conversations of hidden deployments never show in the admin's list | `HIDDEN_DEPLOYMENT_KINDS` |

### What changes together

| When you | Also change |
|---|---|
| Add or change a stream event | `services/chat/events.py`, `docs/CHAT_STREAMING.md`, and `chat-reducer.ts`; also `/v1` and channels if they need it |
| Add something that can use an agent | The deletion check in `services/apps/deletion.py`, or deleting the agent leaves a broken link |
| Add a readiness check | `services/readiness/`, `GROUP_OF` in `app-readiness.tsx`, and the texts |
| Add a hidden deployment kind | `HIDDEN_DEPLOYMENT_KINDS`, or admins will see it |
| Change how history is sent | Test it in the format of every provider: `test_history_formats.py` |
| Accept another image format | `domain/images.py`, `IMAGE_TYPES` in `use-image-drafts.ts`, and check that every provider reads it |
| Change the summary | Keep the shares in `memory.py` in balance, or every answer starts a new summary |

### Tests to run

```bash
# in api/
uv run pytest tests/unit/services/chat tests/unit/services/apps tests/unit/domain/prompts tests/unit/adapters/test_pydantic_ai_runner.py tests/unit/adapters/test_history_formats.py
uv run pytest tests/integration/controllers/test_widget_chat.py tests/integration/controllers/test_chat_images.py   # needs Docker

# in web/
pnpm vitest run src/features/chat-widget src/features/apps src/features/conversations src/features/prompt
```

### Already considered

| Idea | Decision |
|---|---|
| Roles for end users inside an agent | Removed. Different audiences get different agents; permissions may return as their own module |
| Keeping a fixed number of turns | Replaced by a token budget |
| Summarizing before the answer | Refused. The person would wait for it |
| Conditions and loops in prompts | Put off |
| One prompt shared by a whole group chat | Put off until there is a real use |

## Sources

| Source | What we took |
|---|---|
| [Pydantic AI](https://pydantic.dev/docs/ai/models/overview/) and `pydantic-ai-harness` | The agent loop, and summarizing older turns |
| [Server-sent events](https://html.spec.whatwg.org/multipage/server-sent-events.html) | Streaming and `Last-Event-ID` |
| [LangBot](https://github.com/langbot-app/LangBot) | A token budget, a stored summary per conversation, one retry when a prompt is too long |
| An established open-source LLM app platform (read in its source) | Draft and publish for prompts, clearing tool results, the conversation log, uploading an image before sending it, 3 images of 10 MB, showing earlier images again |
| [Spotlighting](https://arxiv.org/abs/2403.14720) | Marking untrusted text as data |

**Our own choices:** a budget in tokens instead of a share of the window, summarizing after the answer instead of before it, 1,500 tokens for an image, and the number of earlier images.
