"""File tool: the model writes Markdown and the person chatting gets a file (spec FI-01)."""

from typing import Protocol
from uuid import UUID

from pydantic import Field

from enums.tools import ToolErrorCode
from libs.caller import WorkspaceId
from providers.tool.base import NativeToolPlugin, ToolArguments, parse_arguments, schema_of
from services.chat.contracts import MadeFile, ToolOutcome
from services.chat.made_files import MadeFileError
from services.files.documents import DocumentFormat, DocumentWriteError
from services.quotas.contracts import StorageQuotaReachedError
from services.tools.contracts import ToolInvocation, ToolPluginManifest, ToolSpec

MAX_CONTENT_CHARS = 200_000


class FileMaker(Protocol):
    def make(self, workspace_id: WorkspaceId, run_id: UUID, name: str, target: DocumentFormat, text: str) -> MadeFile:
        """Raises `MadeFileError`, `DocumentWriteError`, or `StorageQuotaReachedError`."""
        ...


class CreateFileArgs(ToolArguments):
    filename: str = Field(min_length=1, max_length=200, description="Name the person sees, such as `Report Q1`.")
    format: DocumentFormat = Field(
        description="docx for Word, pdf, xlsx for Excel, html for a web page, or md for Markdown."
    )
    content: str = Field(
        min_length=1,
        max_length=MAX_CONTENT_CHARS,
        description="The whole content as Markdown. For xlsx, write Markdown tables: each becomes a sheet named by "
        "the heading above it, and other text is left out. Images and HTML are left out.",
    )


MANIFEST = ToolPluginManifest(
    name="files",
    label="Files",
    description="Lets the model hand the person chatting a Word, PDF, Excel, HTML, or Markdown file.",
    credential_schema=(),
    tools=(
        ToolSpec(
            name="create_file",
            label="Create a file",
            description="Makes a file from what the model writes; the person chatting can download it.",
            model_description="Make a file for the person you are talking to, when they ask for a document or a "
            "spreadsheet. The chat shows it with your answer, so do not write a link and do not repeat its content.",
            parameters=schema_of(CreateFileArgs),
        ),
    ),
)


class FileToolPlugin(NativeToolPlugin):
    def __init__(self, maker: FileMaker) -> None:
        super().__init__(MANIFEST, {"create_file": self._create})
        self._maker = maker

    def _create(self, invocation: ToolInvocation) -> ToolOutcome:
        args = parse_arguments(CreateFileArgs, invocation.call.arguments)
        if isinstance(args, ToolOutcome):
            return args
        context = invocation.context
        try:
            made = self._maker.make(context.workspace_id, context.run_id, args.filename, args.format, args.content)
        except (MadeFileError, DocumentWriteError) as error:
            return ToolOutcome.error(ToolErrorCode.TOOL_ERROR, error.message)
        except StorageQuotaReachedError:
            return ToolOutcome.error(ToolErrorCode.TOOL_ERROR, "There is no storage left, so the file was not made.")
        return ToolOutcome.ok(f"Made {made.name} ({made.size_bytes} bytes). The chat shows it with your answer.")
