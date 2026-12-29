from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.models import Base
from app.services.rag_service import RagService
from app.utils.document_loader import chunk_text, extract_text


class StubCollection:
    def __init__(self, distance: float):
        self.distance = distance

    def query(self, **kwargs):
        return {
            "documents": [[
                "The demo store accepts return requests within 30 days of delivery."
            ]],
            "metadatas": [[{"filename": "sample_faq.txt"}]],
            "distances": [[self.distance]],
        }


def test_txt_extraction(tmp_path: Path):
    source = tmp_path / "faq.txt"
    source.write_text("Demo return policy: returns are accepted within 30 days.", encoding="utf-8")
    assert "30 days" in extract_text(source)


@pytest.mark.parametrize(
    ("distance", "expected_count"),
    [
        (1.641431450843811, 1),
        (1.7001, 0),
    ],
)
def test_retrieve_includes_relevant_faq_distance_and_filters_above_cutoff(
    distance: float,
    expected_count: int,
):
    service = RagService.__new__(RagService)
    service.collection = StubCollection(distance)

    results = service.retrieve(
        "How many days do I have to request a return after delivery?"
    )

    assert len(results) == expected_count
    if expected_count:
        assert results[0]["document_name"] == "sample_faq.txt"
        assert "within 30 days of delivery" in results[0]["excerpt"]


def test_text_chunking():
    chunks = chunk_text("word " * 1000, chunk_size=500, overlap=50)
    assert len(chunks) > 1
    assert all(chunk for chunk in chunks)


def test_unreadable_document_raises(tmp_path: Path):
    source = tmp_path / "unsupported.bin"
    source.write_bytes(b"data")
    with pytest.raises(ValueError, match="Unsupported"):
        extract_text(source)
