"""Ask an agent one question for an evaluation (spec P7-02, item 3).

The question runs as an ordinary chat run on the agent's hidden `evaluation` channel, in its own conversation, with
the prompt and model of the variant. Nobody chats there, so a tool call that needs approval is refused.
"""

import logging
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import Any

from enums.chat import MessageStatus
from enums.evaluation import PartProblem
from enums.tools import ToolErrorCode
from services.chat.citations import without_citations
from services.chat.contracts import (
    ChatConfig,
    ConversationStore,
    NewRun,
    Owner,
    RunRecord,
    RunToolset,
    RunToolsets,
    ToolNotice,
)
from services.chat.service import ChatRunService
from services.evaluation.parts import ANSWER, TOOLS, Part, part
from services.evaluation.run_contracts import AgentVariant, AnswerResult
from services.retrieval.contracts import Requester

logger = logging.getLogger(__name__)

KNOWLEDGE_TOOLS = frozenset({"search_knowledge", "read_document_context"})
"""Tools that only read the agent's knowledge; they stay when an evaluation runs without tools."""
UNEXPECTED = "internal_error"
REFUSED = frozenset(
    {
        ToolErrorCode.APPROVAL_REJECTED,
        ToolErrorCode.APPROVAL_EXPIRED,
        ToolErrorCode.APPROVAL_NOT_SUPPORTED_IN_APP_TOOL,
        ToolErrorCode.ADMIN_TOOL_NOT_ALLOWED,
    }
)


@dataclass(frozen=True, slots=True)
class VariantConfig:
    """`ChatConfigSource` that always answers with one variant. No prompt version: it may not be a published one."""

    variant: AgentVariant

    def resolve(self, owner: Owner) -> ChatConfig:  # noqa: ARG002 - the port passes the owner
        return ChatConfig(
            prompt_template=self.variant.prompt,
            prompt_version=None,
            provider=self.variant.model.provider,
            model=self.variant.model.model,
        )


@dataclass(frozen=True, slots=True)
class KnowledgeToolsets:
    """`RunToolsets` without the tools that do more than read the agent's knowledge."""

    inner: RunToolsets

    @contextmanager
    def open(self, run: RunRecord, requester: Requester) -> Generator[RunToolset]:
        with self.inner.open(run, requester) as toolset:
            yield replace(toolset, tools=tuple(t for t in toolset.tools if t.name in KNOWLEDGE_TOOLS))


@dataclass(slots=True)
class NoticedToolsets:
    """`RunToolsets` that keeps which tools were left out of the run, and why."""

    inner: RunToolsets
    notices: tuple[ToolNotice, ...] = ()

    @contextmanager
    def open(self, run: RunRecord, requester: Requester) -> Generator[RunToolset]:
        with self.inner.open(run, requester) as toolset:
            self.notices = toolset.notices
            yield toolset


@dataclass(frozen=True, slots=True)
class AgentAnswers:
    chat: ChatRunService
    conversations: ConversationStore

    def ask(self, owner: Owner, scope: str, variant: AgentVariant, question: str, *, use_tools: bool) -> AnswerResult:
        """Never raises for a run that fails: its error code is on the result. `scope` marks the conversation."""
        toolsets = self.chat.toolsets
        if toolsets is not None and not use_tools:
            toolsets = KnowledgeToolsets(toolsets)
        noticed = None if toolsets is None else NoticedToolsets(toolsets)
        chat = replace(self.chat, configs=VariantConfig(variant), toolsets=noticed, pauses=None, memory=None)
        conversation_id = self.conversations.start_conversation(owner, scope=scope)
        run_id = self.conversations.create_run(owner, conversation_id, NewRun(query=question, variables={}))
        try:
            chat.execute(run_id)
        except Exception:
            logger.exception("evaluation run %s failed unexpectedly", run_id)
            chat.fail_unexpectedly(run_id)
        run = chat.runs.load(run_id)
        return AnswerResult(error_code=UNEXPECTED) if run is None else _result(run, noticed.notices if noticed else ())


def _tools_part(run: RunRecord, notices: Sequence[ToolNotice]) -> Part | None:
    """What it called and with which arguments; None for an agent that neither called nor missed a tool."""
    if not run.tool_calls and not notices:
        return None
    problem = PartProblem.TOOLS_LEFT_OUT if notices else None
    if any(call.error_code in REFUSED for call in run.tool_calls):
        problem = PartProblem.TOOL_REFUSED
    called = [{"tool": c.tool, "arguments": dict(c.arguments), "status": c.status.value} for c in run.tool_calls]
    value: Any = {"called": called, "left_out": [f"{n.subject}: {n.code}" for n in notices]} if notices else called
    return part(TOOLS, "", "tools", value, problem)


def _result(run: RunRecord, notices: Sequence[ToolNotice] = ()) -> AnswerResult:
    failed = run.status is not MessageStatus.SUCCEEDED
    answer = without_citations(run.answer, run.sources)
    tools = _tools_part(run, notices)
    return AnswerResult(
        answer=answer,
        parts=(*((tools,) if tools else ()), part(ANSWER, "", "answer", answer)),
        contexts=tuple(source.content for source in run.sources),
        documents=tuple(source.document_name for source in run.sources),
        tools=tuple(call.tool for call in run.tool_calls),
        error_code=(run.error_code or UNEXPECTED) if failed else None,
        input_tokens=run.usage.input_tokens,
        output_tokens=run.usage.output_tokens,
        latency_ms=run.latency_ms,
    )
