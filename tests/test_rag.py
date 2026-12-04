"""Unit tests for RAG chunking and retrieval helpers."""

import pytest

from app.rag import _chunk_text


def test_chunk_text_basic():
    text = (
        "First paragraph with several sentences. It has more than one sentence. "
        "This ensures splitting logic is exercised.\n\n"
        "Second paragraph about exclusions. Screening is excluded from coverage."
    )
    chunks = _chunk_text(text, chunk_size=500)
    assert len(chunks) >= 2
    for c in chunks:
        assert "content" in c
        assert "section" in c
        assert "index" in c
        assert c["content"].strip()


def test_chunk_text_indices_are_sequential():
    text = "Para one.\n\nPara two.\n\nPara three."
    chunks = _chunk_text(text, chunk_size=500)
    indices = [c["index"] for c in chunks]
    assert indices == sorted(indices)
    assert len(set(indices)) == len(indices)


def test_chunk_text_empty():
    assert _chunk_text("") == []
    assert _chunk_text("   \n\n  ") == []


def test_chunk_text_long_sentence_split():
    long_sentence = "word " * 200  # ~1000 chars, exceeds chunk_size
    text = f"Intro. {long_sentence}\n\nNext paragraph."
    chunks = _chunk_text(text, chunk_size=200)
    assert len(chunks) >= 2
    assert all(len(c["content"]) <= 400 for c in chunks)
