"""Search on its own, as a variant of an evaluation: which passages a question finds, without an answer (spec EV-03)."""

import logging
import time
from dataclasses import dataclass

from enums.evaluation import PartProblem
from libs.caller import WorkspaceId
from services.evaluation.parts import ANSWER, part
from services.evaluation.run_contracts import AnswerResult, KnowledgeVariant
from services.workflows.run_contracts import KnowledgeSearch, NodeFailedError, WorkflowKnowledge

logger = logging.getLogger(__name__)

UNEXPECTED = "internal_error"


@dataclass(frozen=True, slots=True)
class KnowledgeAnswers:
    """Searches as the Knowledge step of a workflow does, so a setting found here can be used there."""

    knowledge: WorkflowKnowledge

    def ask(self, workspace_id: WorkspaceId, variant: KnowledgeVariant, question: str) -> AnswerResult:
        """Never raises: a search that fails is a failed answer."""
        started = time.monotonic()
        wanted = KnowledgeSearch(
            knowledge_base_ids=[str(key) for key in variant.knowledge_base_ids],
            query=question,
            top_k=variant.top_k,
            method=variant.method,
            score_threshold=variant.score_threshold,
        )
        try:
            found = self.knowledge.search(workspace_id, wanted)
        except NodeFailedError as error:
            return AnswerResult(error_code=error.code)
        except Exception:
            logger.exception("a search of an evaluation failed unexpectedly")
            return AnswerResult(error_code=UNEXPECTED)
        passages = [{"document": passage.document, "text": passage.text} for passage in found]
        problem = None if passages else PartProblem.NOTHING_FOUND
        return AnswerResult(
            parts=(part(ANSWER, "", "knowledge", passages, problem),),
            contexts=tuple(passage.text for passage in found),
            documents=tuple(passage.document for passage in found),
            latency_ms=int((time.monotonic() - started) * 1000),
        )
