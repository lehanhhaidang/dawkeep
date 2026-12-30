"""Translate widget admission errors into HTTP responses with stable error codes."""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from libs.rate_limits import RateLimitedError, TooManyActiveRunsError
from services.chat.contracts import (
    ChatError,
    ConversationNotFoundError,
    DocumentHasNoTextError,
    DocumentNotFoundError,
    DocumentsNotAllowedError,
    DocumentStorageFullError,
    DocumentTooLargeError,
    DocumentTypeNotAllowedError,
    DocumentUnreadableError,
    HistoryDisabledError,
    ImageNotFoundError,
    ImagesNotAllowedError,
    ImageStorageFullError,
    ImageTooLargeError,
    ImageTypeNotAllowedError,
    InvalidQuestionError,
    RunNotFoundError,
    TooManyDocumentsError,
    TooManyImagesError,
)
from services.chat.made_files import MadeFileNotFoundError
from services.widget.contracts import (
    AnonymousAccessDeniedError,
    HostAuthNotConfiguredError,
    InvalidHostTokenError,
    InvalidWidgetTokenError,
    OriginNotAllowedError,
    UnknownAppError,
    WidgetError,
)

_STATUS_AND_CODE: dict[type[Exception], tuple[int, str]] = {
    UnknownAppError: (status.HTTP_404_NOT_FOUND, "unknown_app"),
    AnonymousAccessDeniedError: (status.HTTP_403_FORBIDDEN, "anonymous_access_denied"),
    HostAuthNotConfiguredError: (status.HTTP_403_FORBIDDEN, "host_auth_not_configured"),
    OriginNotAllowedError: (status.HTTP_403_FORBIDDEN, "origin_not_allowed"),
    InvalidHostTokenError: (status.HTTP_401_UNAUTHORIZED, "invalid_host_token"),
    InvalidWidgetTokenError: (status.HTTP_401_UNAUTHORIZED, "invalid_widget_token"),
    ConversationNotFoundError: (status.HTTP_404_NOT_FOUND, "conversation_not_found"),
    RunNotFoundError: (status.HTTP_404_NOT_FOUND, "run_not_found"),
    InvalidQuestionError: (status.HTTP_422_UNPROCESSABLE_CONTENT, "invalid_question"),
    HistoryDisabledError: (status.HTTP_403_FORBIDDEN, "history_disabled"),
    ImagesNotAllowedError: (status.HTTP_403_FORBIDDEN, "images_not_allowed"),
    ImageNotFoundError: (status.HTTP_404_NOT_FOUND, "image_not_found"),
    ImageTooLargeError: (status.HTTP_413_CONTENT_TOO_LARGE, "image_too_large"),
    ImageTypeNotAllowedError: (status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "image_type_not_allowed"),
    TooManyImagesError: (status.HTTP_422_UNPROCESSABLE_CONTENT, "too_many_images"),
    DocumentsNotAllowedError: (status.HTTP_403_FORBIDDEN, "documents_not_allowed"),
    DocumentNotFoundError: (status.HTTP_404_NOT_FOUND, "document_not_found"),
    DocumentTooLargeError: (status.HTTP_413_CONTENT_TOO_LARGE, "document_too_large"),
    DocumentTypeNotAllowedError: (status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "document_type_not_allowed"),
    DocumentUnreadableError: (status.HTTP_422_UNPROCESSABLE_CONTENT, "document_unreadable"),
    DocumentHasNoTextError: (status.HTTP_422_UNPROCESSABLE_CONTENT, "document_has_no_text"),
    TooManyDocumentsError: (status.HTTP_422_UNPROCESSABLE_CONTENT, "too_many_documents"),
    DocumentStorageFullError: (status.HTTP_507_INSUFFICIENT_STORAGE, "document_storage_full"),
    MadeFileNotFoundError: (status.HTTP_404_NOT_FOUND, "file_not_found"),
    ImageStorageFullError: (status.HTTP_507_INSUFFICIENT_STORAGE, "image_storage_full"),
}


async def _handle_widget_error(_: Request, error: Exception) -> JSONResponse:
    if not isinstance(error, WidgetError | ChatError):
        raise error
    status_code, code = _STATUS_AND_CODE.get(type(error), (status.HTTP_400_BAD_REQUEST, "bad_request"))
    return JSONResponse(status_code=status_code, content={"code": code, "message": error.message})


async def _handle_rate_limit(_: Request, error: Exception) -> JSONResponse:
    if not isinstance(error, RateLimitedError | TooManyActiveRunsError):
        raise error
    code = "rate_limited" if isinstance(error, RateLimitedError) else "too_many_active_runs"
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={"code": code, "message": error.message, "retry_after": error.retry_after_seconds},
        headers={"Retry-After": str(error.retry_after_seconds)},
    )


def register_widget_error_handlers(app: FastAPI) -> None:
    for error_type in (WidgetError, ChatError):
        app.add_exception_handler(error_type, _handle_widget_error)
    for error_type in (RateLimitedError, TooManyActiveRunsError):
        app.add_exception_handler(error_type, _handle_rate_limit)
