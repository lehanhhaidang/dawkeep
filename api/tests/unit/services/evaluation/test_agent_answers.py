"""Which tools an evaluated agent gets (spec P7-02, item 3)."""

from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace
from types import SimpleNamespace
from typing import Any, cast

from enums.chat import ToolCallStatus
from enums.evaluation import PartProblem
from services.chat.contracts import RunTool, RunToolset, ToolCallRecord, ToolNotice, ToolOutcome
from services.evaluation.agent_answers import KnowledgeToolsets, _tools_part


class _Toolsets:
    @contextmanager
    def open(self, *_: object) -> Generator[RunToolset]:
        names = ("search_knowledge", "send_message", "read_document_context")
        yield RunToolset(tuple(RunTool(n, "", {}, lambda _: ToolOutcome.ok("")) for n in names), max_tool_calls=7)


def test_without_tools_the_agent_only_reads_its_knowledge() -> None:
    with KnowledgeToolsets(cast(Any, _Toolsets())).open(cast(Any, None), cast(Any, None)) as toolset:
        assert [tool.name for tool in toolset.tools] == ["search_knowledge", "read_document_context"]
        assert toolset.max_tool_calls == 7


def test_the_calls_of_an_agent_are_a_result_of_their_own() -> None:
    call = ToolCallRecord("1", "send_mail", {"to": "an@example.com"}, ToolCallStatus.SUCCEEDED, "sent", None, 5)
    refused = replace(call, status=ToolCallStatus.FAILED, error_code="approval_rejected")

    def given(*calls: ToolCallRecord, notices: tuple[ToolNotice, ...] = ()) -> Any:
        return _tools_part(cast(Any, SimpleNamespace(tool_calls=calls)), notices)

    assert given() is None
    assert '"to": "an@example.com"' in given(call).value
    # The id and the time of a call differ every time, the call itself does not.
    assert given(call).digest == given(replace(call, call_id="2", latency_ms=9, result="ok")).digest
    assert given(refused).problem is PartProblem.TOOL_REFUSED
    left_out = given(notices=(ToolNotice("nobody_to_ask", "ask_user"),))
    assert (left_out.problem, "ask_user: nobody_to_ask" in left_out.value) == (PartProblem.TOOLS_LEFT_OUT, True)
