"""Earlier turns and their summary as Pydantic AI messages (spec P4-15), and the images in them (spec VI-01)."""

from collections.abc import Callable, Sequence
from dataclasses import replace

from pydantic_ai.messages import (
    BinaryContent,
    CompactionPart,
    ModelMessage,
    ModelRequest,
    ModelRequestPart,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserContent,
    UserPromptPart,
)

from domain.prompts.tool_results import tool_result_block
from domain.prompts.user_files import with_files
from services.chat.contracts import ModelImage, Turn

IMAGE_GONE = "[An image that can no longer be shown]"


def _content(data: bytes, media_type: str, image_id: str) -> BinaryContent:
    """Always built like this: `dataclasses.replace` drops the identifier and makes one up from the bytes."""
    return BinaryContent(data=data, media_type=media_type, identifier=image_id)


def prompt_of(text: str, images: Sequence[ModelImage]) -> str | list[UserContent]:
    if not images:
        return text
    return [text, *(_content(i.data, i.media_type, i.id) for i in images)]


def _asked(turn: Turn) -> str | list[UserContent]:
    """The model is told about images it does not see again, or an answer about one would make no sense."""
    hidden = len(turn.image_ids) - len(turn.images)
    note = f"\n\n[{hidden} image(s) sent with this message are not shown again]" if hidden > 0 else ""
    files = [(d.name, d.text) for d in turn.documents]
    return prompt_of(with_files(turn.query, files, turn.hidden_documents) + note, turn.images)


def without_image_data(messages: Sequence[ModelMessage]) -> list[ModelMessage]:
    """For storing a paused run: images keep their id and lose their bytes."""
    return _with_images(messages, lambda image: _content(b"", image.media_type, image.identifier))


def with_image_data(
    messages: Sequence[ModelMessage], load: Callable[[str], ModelImage | None] | None
) -> list[ModelMessage]:
    """Undoes `without_image_data`. An image that is gone becomes a note."""

    def found(image: BinaryContent) -> UserContent:
        loaded = load(image.identifier) if load is not None else None
        return _content(loaded.data, loaded.media_type, loaded.id) if loaded is not None else IMAGE_GONE

    return _with_images(messages, found)


def _with_images(
    messages: Sequence[ModelMessage], change: Callable[[BinaryContent], UserContent]
) -> list[ModelMessage]:
    def changed(part: ModelRequestPart) -> ModelRequestPart:
        if not isinstance(part, UserPromptPart) or isinstance(part.content, str):
            return part
        return replace(part, content=[change(c) if isinstance(c, BinaryContent) else c for c in part.content])

    return [
        replace(message, parts=[changed(part) for part in message.parts])
        if isinstance(message, ModelRequest)
        else message
        for message in messages
    ]


def history_messages(turns: Sequence[Turn], *, with_tools: bool, summary: str = "") -> list[ModelMessage]:
    """Earlier turns in no provider's own form. Call ids are new ones: each provider has its own format, and the
    app's model may have changed since. The summary is sent as conversation content, never as instructions."""
    messages: list[ModelMessage] = [ModelRequest(parts=[CompactionPart(content=summary)])] if summary else []
    for number, turn in enumerate(turns):
        messages.append(ModelRequest(parts=[UserPromptPart(content=_asked(turn))]))
        calls = [(f"h{number}_{index}", call) for index, call in enumerate(turn.tool_calls)] if with_tools else []
        if calls:
            asked = [ToolCallPart(call.tool, dict(call.arguments), tool_call_id=call_id) for call_id, call in calls]
            results = [
                ToolReturnPart(call.tool, tool_result_block(call.tool, call.result), tool_call_id=call_id)
                for call_id, call in calls
            ]
            messages.extend([ModelResponse(parts=asked), ModelRequest(parts=results)])
        if turn.answer:  # a message that answered a workflow's question has none, and models refuse an empty one
            messages.append(ModelResponse(parts=[TextPart(content=turn.answer)]))
    return messages
