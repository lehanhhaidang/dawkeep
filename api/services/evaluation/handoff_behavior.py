"""What Dawkeep does without saying so, which a new product has to do itself (spec EX-01).

Entries are written here by hand, next to a test for each number they name. Numbers come from the code, so a changed
default cannot leave an old one in a package.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from domain.retrieval.scoring import RRF_K
from enums.knowledge import FusionMode
from enums.workflows import NodeType


@dataclass(frozen=True, slots=True)
class Used:
    """What the chosen approach has."""

    agent: bool
    steps: frozenset[NodeType]
    chat: bool
    retrieval: Mapping[str, Any]
    bases: Sequence[Mapping[str, Any]]
    hybrid: bool
    tools: bool

    @property
    def searches(self) -> bool:
        return bool(self.bases)

    @property
    def models(self) -> bool:
        return self.agent or bool(self.steps & {NodeType.LLM, NodeType.AGENT})


@dataclass(frozen=True, slots=True)
class Behavior:
    title: str
    applies: Callable[[Used], bool]
    text: Callable[[Used], str]


def _joined(used: Used) -> str:
    weight = used.retrieval.get("vector_weight", 0.7)
    if used.retrieval.get("fusion_mode") == FusionMode.WEIGHTED:
        return (
            "Hybrid search asks twice: once by meaning (vectors), once by words. The candidates of both are scored "
            "again on one scale: the similarity of the vectors, and the cosine of TF-IDF weights counted over the "
            f"candidates. The two are added, the vector score weighing {weight} and the word score the rest."
        )
    return (
        "Hybrid search asks twice: once by meaning (vectors), once by words. Each list holds more candidates than are "
        f"needed. The lists are joined by position, not by score: Reciprocal Rank Fusion with k = {RRF_K}, the vector "
        f"list weighing {weight}. Without the word search, questions that name a number, an article, or a code are "
        "easily missed."
    )


def _split(used: Used) -> str:
    lines = [
        f"- **{base['name']}**: {base['chunk_mode']}, `{base['chunk_settings']}`, embedded with "
        f"{base['embedding_model'] or 'nothing: words only'}"
        for base in used.bases
    ]
    return (
        "Documents are cut at their headings first, then by length, so a passage never mixes two sections. Each "
        "passage keeps the path of its headings. In parent-child mode small pieces are searched and the larger text "
        "around them is given to the model.\n\n" + "\n".join(lines)
    )


BEHAVIORS: tuple[Behavior, ...] = (
    Behavior("Joining two searches", lambda used: used.searches and used.hybrid, _joined),
    Behavior("Splitting documents", lambda used: used.searches, _split),
    Behavior(
        "The same text in two forms",
        lambda used: used.searches,
        lambda _: (
            "Documents and questions pass through the same steps before the word search: Unicode NFC, lower case, and "
            "one tokenizer (words for Vietnamese and English, pairs of characters for Chinese and Japanese). If only "
            "one side is normalized, words that look the same are not found."
        ),
    ),
    Behavior(
        "Found text is data",
        lambda used: used.searches or used.tools,
        lambda _: (
            "Passages and tool results are put between marked tags, tags of the same name inside them are neutralized, "
            "and the model is told that they are data. A document can contain instructions; without this the model may "
            "follow them. In a workflow the prompts do this themselves: keep those sentences."
        ),
    ),
    Behavior(
        "Citations",
        lambda used: used.agent and used.searches,
        lambda _: (
            "The model marks each statement with the id of its source. The program turns ids into numbers, and drops "
            "ids that were not among the passages, so a made-up source never shows."
        ),
    ),
    Behavior(
        "Follow-up questions",
        lambda used: used.agent and used.searches and used.retrieval.get("query_rewrite_enabled", True),
        lambda _: (
            "Before searching, a model rewrites a follow-up into a question that stands alone, from the last turns of "
            "the chat. An evaluation asks each question alone, so its numbers say nothing about this."
        ),
    ),
    Behavior(
        "An end to tool calls",
        lambda used: used.tools,
        lambda _: (
            "A run may call tools only a limited number of times; then the model has to answer with what it has. A "
            "failed tool is reported to the model and does not end the run. Calls that need approval wait for a person."
        ),
    ),
    Behavior(
        "History of a chat",
        lambda used: used.chat or used.agent,
        lambda _: (
            "Only what fits a budget is sent to the model: newest turns first, older ones as a summary. In a workflow "
            "the Start step gives a fixed number of earlier messages, and a step has to use them."
        ),
    ),
    Behavior(
        "Runs that survive a crash",
        lambda used: bool(used.steps),
        lambda _: (
            "Every step's result is stored before the next one starts. When a process dies, another goes on. "
            "A step that changes something outside is not repeated when it is unknown whether it happened."
        ),
    ),
    Behavior(
        "Which step runs next",
        lambda used: bool(used.steps & {NodeType.SWITCH, NodeType.CONDITION}),
        lambda _: (
            "A step after several branches runs once, as soon as one of them reached it and none can any more. Reading "
            "a value of a branch that did not run is an error, so each branch needs its own answer step."
        ),
    ),
    Behavior(
        "Results with a fixed shape",
        lambda used: NodeType.LLM in used.steps,
        lambda _: (
            "The schema is added to the prompt and the answer is checked against it. A wrong answer fails the step; "
            "nothing is repaired silently. Your model provider may offer a stricter mode."
        ),
    ),
    Behavior(
        "Retries",
        lambda used: used.models,
        lambda _: (
            "Rate limits and outages of a model provider are tried again after a growing pause. Wrong keys and prompts "
            "that are too long are not: they would fail again."
        ),
    ),
)
