"""Original file types are a fixed, per-tool choice, independent of export format."""

from core.errors import KnowledgeError

TXT_ONLY = "txt_only"
TXT_MARKDOWN = "txt_markdown"


def original_formats(value: object) -> str:
    if value is None:
        return TXT_ONLY
    if isinstance(value, str) and value in (TXT_ONLY, TXT_MARKDOWN):
        return value
    raise KnowledgeError("invalid_formats")


def accepts(extension: object, mime_type: object, formats: str) -> bool:
    return (extension == "txt" and mime_type == "text/plain") or (
        formats == TXT_MARKDOWN and extension == "md" and mime_type == "text/markdown"
    )


def validate_markdown(body: bytes) -> str:
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        raise KnowledgeError("original_unavailable") from None
    if not text.removeprefix("\ufeff").strip() or "\x00" in text:
        raise KnowledgeError("original_unavailable")
    return text
