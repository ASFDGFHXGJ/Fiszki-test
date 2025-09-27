#!/usr/bin/env python3
"""Command-line spaced repetition system for neurology flashcards."""

import json
import os
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from typing import List

SOURCE_TEXT_FILE = "neurologia_material.txt"
DECK_JSON_FILE = "neurologia_fiszki.json"
DEFAULT_EASE_FACTOR = 2.5
MIN_EASE_FACTOR = 1.3
DEFAULT_INTERVAL = 1


@dataclass
class Flashcard:
    """Represents a single flashcard with SRS metadata."""

    front: str
    back: str
    interval: int = DEFAULT_INTERVAL
    ease_factor: float = DEFAULT_EASE_FACTOR
    next_review_date: str = date.today().isoformat()

    def schedule_next_review(self) -> None:
        """Recalculate the next review date based on the current interval."""
        next_date = date.today() + timedelta(days=self.interval)
        self.next_review_date = next_date.isoformat()

    def to_dict(self) -> dict:
        """Serialize the flashcard to a dictionary for JSON storage."""
        payload = asdict(self)
        payload["interval"] = int(self.interval)
        payload["ease_factor"] = float(self.ease_factor)
        return payload

    @classmethod
    def from_dict(cls, payload: dict) -> "Flashcard":
        """Create a Flashcard instance from JSON data."""
        return cls(
            front=payload.get("front", "").strip(),
            back=payload.get("back", "").strip(),
            interval=int(payload.get("interval", DEFAULT_INTERVAL)),
            ease_factor=float(payload.get("ease_factor", DEFAULT_EASE_FACTOR)),
            next_review_date=payload.get("next_review_date", date.today().isoformat()),
        )


def clear_screen() -> None:
    """Clear the terminal window for better readability."""
    os.system("cls" if os.name == "nt" else "clear")


def parse_flashcards_from_text(raw_text: str) -> List[Flashcard]:
    """Parse the raw neurology text into Flashcard objects.

    The parser splits the text into logical blocks separated by blank lines or
    lines containing only dashes (---). Within each block the first logical line
    becomes the card front, while the remaining text forms the back.
    """

    cards: List[Flashcard] = []
    current_lines: List[str] = []

    for line in raw_text.splitlines():
        stripped = line.strip()
        if not stripped:
            # Blank line indicates a boundary between cards.
            if current_lines:
                cards.extend(_build_cards_from_block(current_lines))
                current_lines = []
            continue
        if set(stripped) == {"-"}:
            # Separator line composed solely of dashes.
            if current_lines:
                cards.extend(_build_cards_from_block(current_lines))
                current_lines = []
            continue
        current_lines.append(line.rstrip())

    if current_lines:
        cards.extend(_build_cards_from_block(current_lines))

    return cards


def _build_cards_from_block(block_lines: List[str]) -> List[Flashcard]:
    """Create a Flashcard from the collected block lines."""
    block_text = "\n".join(line.strip() for line in block_lines).strip()
    if not block_text:
        return []

    # Try splitting front and back by the first explicit answer marker or
    # fallback heuristics.
    front, back = _split_front_back(block_text)

    if not front or not back:
        # Skip malformed entries to avoid empty cards.
        return []

    return [Flashcard(front=front, back=back)]


def _split_front_back(block_text: str) -> tuple[str, str]:
    """Split the block into front and back sections using heuristics."""

    # Preferred split: explicit "Odpowiedź:" marker.
    marker = "Odpowiedź:"
    if marker in block_text:
        front, back = block_text.split(marker, 1)
        return front.strip(), f"{marker} {back.strip()}".strip()

    # Next, try tab separation.
    if "\t" in block_text:
        front, back = block_text.split("\t", 1)
        return front.strip(), back.strip()

    # Try splitting on two or more spaces.
    import re

    match = re.split(r"\s{2,}", block_text, maxsplit=1)
    if len(match) == 2:
        front, back = match
        return front.strip(), back.strip()

    # Fallback: split on first newline.
    if "\n" in block_text:
        front, back = block_text.split("\n", 1)
        return front.strip(), back.strip()

    return block_text.strip(), ""


def load_deck(json_path: str) -> List[Flashcard]:
    """Load flashcards from a JSON file if it exists."""
    if not os.path.exists(json_path):
        return []

    with open(json_path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    cards = [Flashcard.from_dict(entry) for entry in data]
    return cards


def save_deck(json_path: str, cards: List[Flashcard]) -> None:
    """Persist flashcards with their SRS metadata to a JSON file."""
    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump([card.to_dict() for card in cards], handle, ensure_ascii=False, indent=2)


def initialize_deck() -> List[Flashcard]:
    """Create a new deck by parsing the source text file."""
    if not os.path.exists(SOURCE_TEXT_FILE):
        raise FileNotFoundError(
            f"Nie znaleziono pliku z materiałem źródłowym: {SOURCE_TEXT_FILE}"
        )

    with open(SOURCE_TEXT_FILE, "r", encoding="utf-8") as handle:
        raw_text = handle.read()

    cards = parse_flashcards_from_text(raw_text)
    today = date.today().isoformat()
    for card in cards:
        card.interval = DEFAULT_INTERVAL
        card.ease_factor = DEFAULT_EASE_FACTOR
        card.next_review_date = today

    return cards


def get_due_cards(cards: List[Flashcard]) -> List[Flashcard]:
    """Return cards whose review date is today or earlier."""
    today = date.today().isoformat()
    return [card for card in cards if card.next_review_date <= today]


def update_srs(card: Flashcard, quality: int) -> None:
    """Apply a simplified SM-2 style update based on user feedback."""
    if quality == 1:  # Trudne
        card.interval = DEFAULT_INTERVAL
        card.ease_factor = max(MIN_EASE_FACTOR, card.ease_factor - 0.2)
    elif quality == 2:  # Dobrze
        new_interval = max(1, round(card.interval * card.ease_factor))
        card.interval = int(new_interval)
    elif quality == 3:  # Łatwe
        card.ease_factor += 0.15
        new_interval = max(1, round(card.interval * card.ease_factor))
        card.interval = int(new_interval)

    # Ensure the ease factor does not fall below the minimum value.
    card.ease_factor = max(card.ease_factor, MIN_EASE_FACTOR)

    card.schedule_next_review()


def review_session(cards: List[Flashcard]) -> int:
    """Run the interactive review session and return the number of reviewed cards."""
    due_cards = get_due_cards(cards)
    reviewed = 0

    for card in due_cards:
        clear_screen()
        print("==== Fiszki z neurologii ====")
        print()
        print("Pytanie:")
        print(card.front)
        input("\nNaciśnij Enter, aby zobaczyć odpowiedź...")
        print("\nOdpowiedź:")
        print(card.back)

        while True:
            rating = input("\nJak Ci poszło? (1: Trudne, 2: Dobrze, 3: Łatwe): ").strip()
            if rating in {"1", "2", "3"}:
                update_srs(card, int(rating))
                reviewed += 1
                break
            print("Proszę wybrać 1, 2 lub 3.")

    return reviewed


def main() -> None:
    """Entry point for the CLI application."""
    cards = load_deck(DECK_JSON_FILE)
    if not cards:
        cards = initialize_deck()

    reviewed_count = review_session(cards)
    save_deck(DECK_JSON_FILE, cards)

    print()
    if reviewed_count:
        print(f"Powtórzyłeś {reviewed_count} fiszek. Wróć jutro po więcej!")
    else:
        print("Brak fiszek do powtórki. Wróć jutro po więcej!")


if __name__ == "__main__":
    main()
