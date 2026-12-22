import pytest

from app.services.document_text_processing import clean_text, split_text


def test_clean_text_removes_controls_and_normalizes_whitespace():
    text = "  Check-in\tstarts at 3 PM.\r\n\r\n\r\nNo\x00smoking.\x07  "

    assert clean_text(text) == "Check-in starts at 3 PM.\n\nNosmoking."


def test_clean_text_keeps_unicode_and_paragraph_boundaries():
    text = "  स्वागत   है।  \n\n होटल नियम। "

    assert clean_text(text) == "स्वागत है।\n\nहोटल नियम।"


def test_split_text_uses_recursive_boundaries_and_respects_chunk_size():
    text = "First paragraph has a policy. It explains check-in time.\n\nSecond paragraph covers refunds."

    chunks = split_text(text, chunk_size=42, chunk_overlap=8)

    assert len(chunks) > 1
    assert all(len(chunk) <= 42 for chunk in chunks)
    assert all(chunk.strip() == chunk for chunk in chunks)
    assert "First paragraph" in chunks[0]
    assert "refunds." in chunks[-1]


def test_split_text_returns_empty_list_for_empty_cleaned_text():
    assert split_text(" \n\t\x00") == []


@pytest.mark.parametrize(
    ("chunk_size", "chunk_overlap", "message"),
    [
        (0, 0, "chunk_size must be greater than zero"),
        (-1, 0, "chunk_size must be greater than zero"),
        (10, -1, "chunk_overlap cannot be negative"),
        (10, 10, "chunk_overlap must be smaller than chunk_size"),
    ],
)
def test_split_text_rejects_invalid_chunk_settings(chunk_size, chunk_overlap, message):
    with pytest.raises(ValueError, match=message):
        split_text("Hotel policy text", chunk_size=chunk_size, chunk_overlap=chunk_overlap)
