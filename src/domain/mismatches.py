from domain.numbers import merge_split_numbers
from domain.text import norm
from models.word import Word


def caption_mismatches(words: list[Word], narration: str, fixes: dict[str, str]) -> list[str]:
    """Transcribed words that are not in the script (after fixes): likely misheard names to add to fixes.json."""
    script = {norm(w) for w in narration.split()}
    return [w.text for w in merge_split_numbers(words) if norm(fixes.get(w.text, w.text)) not in script]
