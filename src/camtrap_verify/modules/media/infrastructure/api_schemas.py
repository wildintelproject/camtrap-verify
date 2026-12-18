"""What the media routes are asked and answer."""
from camtrap_verify.shared.answers import Answer, Document


class ImageCheckAnswer(Answer):
    total: int
    missing: int
    permission_denied: int
    examples: list[str]
    ambiguous: list[Document]
