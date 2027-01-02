import hashlib
import logging
import math
import re
import sqlite3
from collections import Counter
from pathlib import Path
from uuid import uuid4

from sqlalchemy.orm import Session

from app.config import settings
from app.database.models import KnowledgeDocument
from app.utils.document_loader import chunk_text, extract_text


logger = logging.getLogger(__name__)


def _chroma_exception_types() -> tuple[type[Exception], ...]:
    try:
        from chromadb.errors import ChromaError
    except ImportError:
        return (OSError, sqlite3.Error, ValueError, RuntimeError)
    return (ChromaError, OSError, sqlite3.Error, ValueError, RuntimeError)


class RagService:
    def __init__(self) -> None:
        self.collection = None
        try:
            import chromadb
        except ImportError:
            logger.warning("Knowledge retrieval unavailable: category=dependency_error")
            return
        try:
            persist_directory = settings.project_root / settings.chroma_persist_directory
            persist_directory.mkdir(parents=True, exist_ok=True)
            client = chromadb.PersistentClient(path=str(persist_directory))
            self.collection = client.get_or_create_collection("support_knowledge")
        except _chroma_exception_types() as exc:
            logger.warning(
                "Knowledge retrieval unavailable: category=initialization_error error_type=%s",
                type(exc).__name__,
            )
            self.collection = None

    @staticmethod
    def embed(text: str) -> list[float]:
        words = re.findall(r"[a-z0-9]+", text.lower())
        counts = Counter(words)
        vector = [0.0] * 384
        for word, count in counts.items():
            digest = hashlib.sha256(word.encode("utf-8")).digest()
            index = int.from_bytes(digest[:2], "big") % 384
            sign = 1.0 if digest[2] % 2 else -1.0
            vector[index] += sign * count
        norm = math.sqrt(sum(value * value for value in vector))
        return [value / norm for value in vector] if norm else vector

    def index_file(self, db: Session, source_path: Path) -> KnowledgeDocument:
        return self.index_content(
            db,
            filename=source_path.name,
            content=source_path.read_bytes(),
        )

    def index_content(
        self,
        db: Session,
        filename: str,
        content: bytes,
    ) -> KnowledgeDocument:
        data = content
        checksum = hashlib.sha256(data).hexdigest()
        existing = db.query(KnowledgeDocument).filter(KnowledgeDocument.checksum == checksum).first()
        if existing:
            return existing

        clean_filename = Path(filename.replace("\\", "/")).name
        suffix = Path(clean_filename).suffix
        safe_name = f"{uuid4().hex}_{clean_filename}"
        storage_dir = settings.project_root / settings.knowledge_base_directory
        storage_dir.mkdir(parents=True, exist_ok=True)
        storage_path = storage_dir / safe_name
        storage_path.write_bytes(data)

        document = KnowledgeDocument(
            id=f"doc-{uuid4().hex[:12]}",
            filename=clean_filename,
            file_type=suffix.lower().lstrip("."),
            storage_path=str(storage_path),
            checksum=checksum,
            status="Processing",
        )
        db.add(document)
        db.commit()
        db.refresh(document)

        try:
            text = extract_text(storage_path)
            chunks = chunk_text(text)
            if not chunks:
                raise ValueError("The document contains no readable text")
            if self.collection is not None:
                ids = [f"{document.id}-{index}" for index in range(len(chunks))]
                self.collection.upsert(
                    ids=ids,
                    embeddings=[self.embed(chunk) for chunk in chunks],
                    documents=chunks,
                    metadatas=[{"document_id": document.id, "filename": document.filename} for _ in chunks],
                )
            document.chunk_count = len(chunks)
            document.status = "Indexed"
            document.error = None
        except Exception as exc:
            document.status = "Error"
            document.error = str(exc)
        db.commit()
        db.refresh(document)
        return document

    def retrieve(self, query: str, limit: int = 3) -> list[dict]:
        if self.collection is None:
            return []
        try:
            result = self.collection.query(
                query_embeddings=[self.embed(query)],
                n_results=max(1, limit),
                include=["documents", "metadatas", "distances"],
            )
        except _chroma_exception_types() as exc:
            logger.warning(
                "Knowledge retrieval failed: category=query_error error_type=%s",
                type(exc).__name__,
            )
            return []
        documents = result.get("documents", [[]])[0]
        metadatas = result.get("metadatas", [[]])[0]
        distances = result.get("distances", [[]])[0]
        output = []
        for text, metadata, distance in zip(documents, metadatas, distances):
            if distance <= 1.7:
                output.append({
                    "document_name": metadata.get("filename", "Knowledge document"),
                    "excerpt": text,
                })
        return output

    def remove_document(self, db: Session, document_id: str) -> bool:
        document = db.get(KnowledgeDocument, document_id)
        if not document:
            return False
        if self.collection is not None:
            ids = [f"{document_id}-{index}" for index in range(document.chunk_count)]
            if ids:
                self.collection.delete(ids=ids)
        if document.storage_path:
            path = Path(document.storage_path)
            if path.exists():
                path.unlink()
        db.delete(document)
        db.commit()
        return True
