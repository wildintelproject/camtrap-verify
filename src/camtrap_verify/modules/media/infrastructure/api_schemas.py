"""What the media routes are asked and answer."""
from camtrap_verify.shared.answers import Document, ExactAnswer


class ImageCheckAnswer(ExactAnswer):
    total: int
    missing: int
    permission_denied: int
    examples: list[str]
    ambiguous: list[Document]
