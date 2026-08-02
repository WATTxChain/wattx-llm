#!/usr/bin/env python3
"""
GH0ST_B0Y Document Ingestion System
====================================
In Memory of GHOST - April 7, 2025

Ingests PDFs, Markdown, and technical documentation to build the
knowledge base that the LLM uses for self-building capabilities.

This system:
1. Reads PDFs, MD, TXT files
2. Chunks them intelligently
3. Creates embeddings for semantic search
4. Stores in the knowledge library
5. Enables RAG (Retrieval-Augmented Generation)
"""

import hashlib
import json
import os
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("GH0ST_B0Y.DocIngestion")

# ═══════════════════════════════════════════════════════════════════════════════
# DATA STRUCTURES
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class DocumentChunk:
    """A chunk of a document"""
    chunk_id: str
    document_id: str
    document_name: str
    content: str
    chunk_index: int
    total_chunks: int
    section_title: Optional[str]
    metadata: Dict[str, Any]
    content_hash: str
    created_at: str

@dataclass
class Document:
    """A full document"""
    document_id: str
    name: str
    path: str
    doc_type: str  # pdf, md, txt
    total_chunks: int
    content_hash: str
    created_at: str
    metadata: Dict[str, Any]

# ═══════════════════════════════════════════════════════════════════════════════
# TEXT EXTRACTION
# ═══════════════════════════════════════════════════════════════════════════════

class TextExtractor:
    """Extract text from various document formats"""

    @staticmethod
    def extract_markdown(file_path: Path) -> str:
        """Extract text from markdown file"""
        return file_path.read_text(encoding='utf-8', errors='ignore')

    @staticmethod
    def extract_text(file_path: Path) -> str:
        """Extract text from plain text file"""
        return file_path.read_text(encoding='utf-8', errors='ignore')

    @staticmethod
    def extract_pdf(file_path: Path) -> str:
        """Extract text from PDF file"""
        try:
            import PyPDF2
            text_parts = []
            with open(file_path, 'rb') as f:
                reader = PyPDF2.PdfReader(f)
                for page in reader.pages:
                    text_parts.append(page.extract_text() or '')
            return '\n\n'.join(text_parts)
        except ImportError:
            logger.warning("PyPDF2 not installed. Attempting pdfminer...")
            try:
                from pdfminer.high_level import extract_text
                return extract_text(str(file_path))
            except ImportError:
                logger.error("No PDF library available. Install PyPDF2 or pdfminer.six")
                return ""
        except Exception as e:
            logger.error(f"PDF extraction failed: {e}")
            return ""

    @staticmethod
    def extract_html(file_path: Path) -> str:
        """Extract text from HTML file"""
        try:
            from bs4 import BeautifulSoup
            html = file_path.read_text(encoding='utf-8', errors='ignore')
            soup = BeautifulSoup(html, 'html.parser')
            # Remove script and style elements
            for script in soup(["script", "style"]):
                script.decompose()
            return soup.get_text(separator='\n')
        except ImportError:
            logger.warning("BeautifulSoup not installed, using regex fallback")
            html = file_path.read_text(encoding='utf-8', errors='ignore')
            # Simple HTML tag removal
            clean = re.sub(r'<[^>]+>', '', html)
            return clean

    def extract(self, file_path: Path) -> str:
        """Extract text from any supported format"""
        suffix = file_path.suffix.lower()

        extractors = {
            '.md': self.extract_markdown,
            '.txt': self.extract_text,
            '.pdf': self.extract_pdf,
            '.html': self.extract_html,
            '.htm': self.extract_html,
        }

        extractor = extractors.get(suffix)
        if extractor:
            return extractor(file_path)

        logger.warning(f"Unsupported file type: {suffix}")
        return ""

# ═══════════════════════════════════════════════════════════════════════════════
# CHUNKING STRATEGIES
# ═══════════════════════════════════════════════════════════════════════════════

class DocumentChunker:
    """Intelligent document chunking"""

    def __init__(self, chunk_size: int = 1000, overlap: int = 200):
        self.chunk_size = chunk_size
        self.overlap = overlap

    def chunk_by_sections(self, text: str, doc_name: str) -> List[DocumentChunk]:
        """Chunk document by sections (headers)"""
        # Split by markdown headers
        section_pattern = r'^(#{1,6})\s+(.+)$'
        lines = text.split('\n')

        chunks = []
        current_section = "Introduction"
        current_content = []
        doc_id = hashlib.sha256(doc_name.encode()).hexdigest()[:16]

        for line in lines:
            header_match = re.match(section_pattern, line)
            if header_match:
                # Save previous section if it has content
                if current_content:
                    section_text = '\n'.join(current_content)
                    section_chunks = self._split_long_section(
                        section_text, current_section, doc_id, doc_name
                    )
                    chunks.extend(section_chunks)
                    current_content = []

                current_section = header_match.group(2).strip()
            else:
                current_content.append(line)

        # Don't forget the last section
        if current_content:
            section_text = '\n'.join(current_content)
            section_chunks = self._split_long_section(
                section_text, current_section, doc_id, doc_name
            )
            chunks.extend(section_chunks)

        # Update chunk indices
        for i, chunk in enumerate(chunks):
            chunk.chunk_index = i
            chunk.total_chunks = len(chunks)

        return chunks

    def _split_long_section(self, text: str, section_title: str,
                           doc_id: str, doc_name: str) -> List[DocumentChunk]:
        """Split a long section into smaller chunks with overlap"""
        if len(text) <= self.chunk_size:
            return [self._create_chunk(text, section_title, doc_id, doc_name, 0, 1)]

        chunks = []
        start = 0
        chunk_num = 0

        while start < len(text):
            end = start + self.chunk_size

            # Try to break at sentence boundary
            if end < len(text):
                # Look for sentence end
                for char in ['. ', '.\n', '! ', '? ', '\n\n']:
                    last_break = text[start:end].rfind(char)
                    if last_break > self.chunk_size // 2:
                        end = start + last_break + len(char)
                        break

            chunk_text = text[start:end].strip()
            if chunk_text:
                chunks.append(self._create_chunk(
                    chunk_text, section_title, doc_id, doc_name, chunk_num, 0
                ))
                chunk_num += 1

            start = end - self.overlap

        return chunks

    def _create_chunk(self, content: str, section_title: str,
                     doc_id: str, doc_name: str,
                     chunk_index: int, total_chunks: int) -> DocumentChunk:
        """Create a DocumentChunk object"""
        content_hash = hashlib.sha256(content.encode()).hexdigest()
        chunk_id = f"{doc_id}_{chunk_index}"

        return DocumentChunk(
            chunk_id=chunk_id,
            document_id=doc_id,
            document_name=doc_name,
            content=content,
            chunk_index=chunk_index,
            total_chunks=total_chunks,
            section_title=section_title,
            metadata={"section": section_title},
            content_hash=content_hash,
            created_at=datetime.utcnow().isoformat()
        )

    def chunk_by_size(self, text: str, doc_name: str) -> List[DocumentChunk]:
        """Simple size-based chunking with overlap"""
        doc_id = hashlib.sha256(doc_name.encode()).hexdigest()[:16]
        chunks = self._split_long_section(text, "Document", doc_id, doc_name)

        for i, chunk in enumerate(chunks):
            chunk.chunk_index = i
            chunk.total_chunks = len(chunks)

        return chunks

# ═══════════════════════════════════════════════════════════════════════════════
# KNOWLEDGE STORE
# ═══════════════════════════════════════════════════════════════════════════════

class KnowledgeStore:
    """SQLite-based storage for document chunks with embeddings"""

    def __init__(self, db_path: Path = None):
        self.db_path = db_path or Path.home() / ".genesis" / "knowledge" / "documents.db"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    def init_db(self):
        """Initialize database schema"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # Documents table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS documents (
                document_id TEXT PRIMARY KEY,
                name TEXT,
                path TEXT,
                doc_type TEXT,
                total_chunks INTEGER,
                content_hash TEXT,
                created_at TEXT,
                metadata TEXT
            )
        ''')

        # Chunks table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS chunks (
                chunk_id TEXT PRIMARY KEY,
                document_id TEXT,
                document_name TEXT,
                content TEXT,
                chunk_index INTEGER,
                total_chunks INTEGER,
                section_title TEXT,
                metadata TEXT,
                content_hash TEXT,
                created_at TEXT,
                embeddings BLOB,
                FOREIGN KEY (document_id) REFERENCES documents(document_id)
            )
        ''')

        # Full-text search virtual table
        cursor.execute('''
            CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                chunk_id,
                content,
                section_title,
                document_name,
                content='chunks',
                content_rowid='rowid'
            )
        ''')

        # Triggers to keep FTS in sync
        cursor.execute('''
            CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
                INSERT INTO chunks_fts(rowid, chunk_id, content, section_title, document_name)
                VALUES (new.rowid, new.chunk_id, new.content, new.section_title, new.document_name);
            END
        ''')

        # Indexes
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_chunks_doc ON chunks(document_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_chunks_hash ON chunks(content_hash)")

        conn.commit()
        conn.close()

    def store_document(self, doc: Document):
        """Store a document record"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            INSERT OR REPLACE INTO documents
            (document_id, name, path, doc_type, total_chunks, content_hash, created_at, metadata)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            doc.document_id, doc.name, doc.path, doc.doc_type,
            doc.total_chunks, doc.content_hash, doc.created_at,
            json.dumps(doc.metadata)
        ))

        conn.commit()
        conn.close()

    def store_chunk(self, chunk: DocumentChunk, embeddings: bytes = None):
        """Store a document chunk"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            INSERT OR REPLACE INTO chunks
            (chunk_id, document_id, document_name, content, chunk_index, total_chunks,
             section_title, metadata, content_hash, created_at, embeddings)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            chunk.chunk_id, chunk.document_id, chunk.document_name,
            chunk.content, chunk.chunk_index, chunk.total_chunks,
            chunk.section_title, json.dumps(chunk.metadata),
            chunk.content_hash, chunk.created_at, embeddings
        ))

        conn.commit()
        conn.close()

    def search(self, query: str, limit: int = 10) -> List[DocumentChunk]:
        """Full-text search across chunks"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            SELECT c.* FROM chunks c
            JOIN chunks_fts fts ON c.rowid = fts.rowid
            WHERE chunks_fts MATCH ?
            ORDER BY rank
            LIMIT ?
        ''', (query, limit))

        results = []
        for row in cursor.fetchall():
            results.append(DocumentChunk(
                chunk_id=row[0],
                document_id=row[1],
                document_name=row[2],
                content=row[3],
                chunk_index=row[4],
                total_chunks=row[5],
                section_title=row[6],
                metadata=json.loads(row[7]) if row[7] else {},
                content_hash=row[8],
                created_at=row[9]
            ))

        conn.close()
        return results

    def search_by_section(self, section_pattern: str, limit: int = 20) -> List[DocumentChunk]:
        """Search chunks by section title pattern"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            SELECT * FROM chunks
            WHERE section_title LIKE ?
            ORDER BY document_name, chunk_index
            LIMIT ?
        ''', (f"%{section_pattern}%", limit))

        results = []
        for row in cursor.fetchall():
            results.append(DocumentChunk(
                chunk_id=row[0],
                document_id=row[1],
                document_name=row[2],
                content=row[3],
                chunk_index=row[4],
                total_chunks=row[5],
                section_title=row[6],
                metadata=json.loads(row[7]) if row[7] else {},
                content_hash=row[8],
                created_at=row[9]
            ))

        conn.close()
        return results

    def get_document_chunks(self, document_id: str) -> List[DocumentChunk]:
        """Get all chunks for a document"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            SELECT * FROM chunks
            WHERE document_id = ?
            ORDER BY chunk_index
        ''', (document_id,))

        results = []
        for row in cursor.fetchall():
            results.append(DocumentChunk(
                chunk_id=row[0],
                document_id=row[1],
                document_name=row[2],
                content=row[3],
                chunk_index=row[4],
                total_chunks=row[5],
                section_title=row[6],
                metadata=json.loads(row[7]) if row[7] else {},
                content_hash=row[8],
                created_at=row[9]
            ))

        conn.close()
        return results

    def get_stats(self) -> Dict:
        """Get knowledge store statistics"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("SELECT COUNT(*) FROM documents")
        doc_count = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM chunks")
        chunk_count = cursor.fetchone()[0]

        cursor.execute("SELECT SUM(LENGTH(content)) FROM chunks")
        total_chars = cursor.fetchone()[0] or 0

        cursor.execute("SELECT DISTINCT document_name FROM chunks")
        doc_names = [row[0] for row in cursor.fetchall()]

        conn.close()

        return {
            "documents": doc_count,
            "chunks": chunk_count,
            "total_characters": total_chars,
            "document_names": doc_names
        }

# ═══════════════════════════════════════════════════════════════════════════════
# DOCUMENT INGESTION ENGINE
# ═══════════════════════════════════════════════════════════════════════════════

class DocumentIngestionEngine:
    """
    Main engine for ingesting documents into the knowledge base.
    This enables the LLM to learn from the technical documentation.
    """

    def __init__(self, knowledge_store: KnowledgeStore = None):
        self.extractor = TextExtractor()
        self.chunker = DocumentChunker(chunk_size=1500, overlap=200)
        self.store = knowledge_store or KnowledgeStore()

    def ingest_file(self, file_path: Path) -> Tuple[int, str]:
        """
        Ingest a single file.
        Returns (number_of_chunks, document_id)
        """
        if not file_path.exists():
            logger.error(f"File not found: {file_path}")
            return 0, ""

        logger.info(f"Ingesting: {file_path.name}")

        # Extract text
        text = self.extractor.extract(file_path)
        if not text:
            logger.warning(f"No text extracted from {file_path}")
            return 0, ""

        # Create document record
        content_hash = hashlib.sha256(text.encode()).hexdigest()
        doc_id = hashlib.sha256(file_path.name.encode()).hexdigest()[:16]

        # Check if already ingested (same hash)
        existing = self._check_existing(doc_id, content_hash)
        if existing:
            logger.info(f"Document already ingested: {file_path.name}")
            return existing, doc_id

        # Chunk the document
        suffix = file_path.suffix.lower()
        if suffix == '.md':
            chunks = self.chunker.chunk_by_sections(text, file_path.name)
        else:
            chunks = self.chunker.chunk_by_size(text, file_path.name)

        # Store document
        doc = Document(
            document_id=doc_id,
            name=file_path.name,
            path=str(file_path),
            doc_type=suffix.lstrip('.'),
            total_chunks=len(chunks),
            content_hash=content_hash,
            created_at=datetime.utcnow().isoformat(),
            metadata={"size_bytes": file_path.stat().st_size}
        )
        self.store.store_document(doc)

        # Store chunks
        for chunk in chunks:
            self.store.store_chunk(chunk)

        logger.info(f"Ingested {len(chunks)} chunks from {file_path.name}")
        return len(chunks), doc_id

    def _check_existing(self, doc_id: str, content_hash: str) -> int:
        """Check if document already exists with same hash"""
        conn = sqlite3.connect(self.store.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            SELECT total_chunks FROM documents
            WHERE document_id = ? AND content_hash = ?
        ''', (doc_id, content_hash))

        row = cursor.fetchone()
        conn.close()

        return row[0] if row else 0

    def ingest_directory(self, directory: Path, recursive: bool = True) -> Dict:
        """
        Ingest all supported files from a directory.
        Returns summary statistics.
        """
        supported_extensions = {'.md', '.txt', '.pdf', '.html', '.htm'}
        results = {
            "total_files": 0,
            "total_chunks": 0,
            "files_processed": [],
            "errors": []
        }

        if recursive:
            files = list(directory.rglob("*"))
        else:
            files = list(directory.glob("*"))

        for file_path in files:
            if file_path.is_file() and file_path.suffix.lower() in supported_extensions:
                try:
                    chunk_count, doc_id = self.ingest_file(file_path)
                    if chunk_count > 0:
                        results["total_files"] += 1
                        results["total_chunks"] += chunk_count
                        results["files_processed"].append({
                            "name": file_path.name,
                            "chunks": chunk_count,
                            "doc_id": doc_id
                        })
                except Exception as e:
                    results["errors"].append({
                        "file": str(file_path),
                        "error": str(e)
                    })
                    logger.error(f"Error ingesting {file_path}: {e}")

        return results

    def build_context(self, query: str, max_chunks: int = 5, max_chars: int = 4000) -> str:
        """
        Build context string from relevant chunks for RAG.
        This is what gets prepended to prompts for informed responses.
        """
        chunks = self.store.search(query, limit=max_chunks * 2)

        context_parts = []
        total_chars = 0

        for chunk in chunks:
            if total_chars + len(chunk.content) > max_chars:
                break
            context_parts.append(
                f"[From: {chunk.document_name} - {chunk.section_title}]\n{chunk.content}"
            )
            total_chars += len(chunk.content)

            if len(context_parts) >= max_chunks:
                break

        return "\n\n---\n\n".join(context_parts)

# ═══════════════════════════════════════════════════════════════════════════════
# SELF-LEARNING COORDINATOR
# ═══════════════════════════════════════════════════════════════════════════════

class SelfLearningCoordinator:
    """
    Coordinates the self-learning process.
    Watches for new documentation and re-ingests when changed.
    Provides context for LLM queries based on documentation.
    """

    def __init__(self, doc_directories: List[Path] = None):
        self.ingestion_engine = DocumentIngestionEngine()
        self.doc_directories = doc_directories or [
            Path.home() / "Documents" / "wattx-llm"
        ]
        self.last_scan = {}

    def initial_ingest(self) -> Dict:
        """Perform initial ingestion of all documents"""
        total_results = {
            "total_files": 0,
            "total_chunks": 0,
            "directories_scanned": []
        }

        for directory in self.doc_directories:
            if directory.exists():
                logger.info(f"Scanning directory: {directory}")
                results = self.ingestion_engine.ingest_directory(directory)
                total_results["total_files"] += results["total_files"]
                total_results["total_chunks"] += results["total_chunks"]
                total_results["directories_scanned"].append({
                    "path": str(directory),
                    "files": results["total_files"],
                    "chunks": results["total_chunks"]
                })
            else:
                logger.warning(f"Directory not found: {directory}")

        return total_results

    def get_context_for_query(self, query: str) -> str:
        """Get relevant context for a query from ingested documents"""
        return self.ingestion_engine.build_context(query)

    def get_knowledge_stats(self) -> Dict:
        """Get statistics about ingested knowledge"""
        return self.ingestion_engine.store.get_stats()

    def search_knowledge(self, query: str, limit: int = 10) -> List[Dict]:
        """Search the knowledge base"""
        chunks = self.ingestion_engine.store.search(query, limit)
        return [
            {
                "document": c.document_name,
                "section": c.section_title,
                "content": c.content[:500] + "..." if len(c.content) > 500 else c.content,
                "chunk_id": c.chunk_id
            }
            for c in chunks
        ]


# ═══════════════════════════════════════════════════════════════════════════════
# CLI INTERFACE
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="GH0ST_B0Y Document Ingestion")
    parser.add_argument("--ingest", type=str, help="Path to file or directory to ingest")
    parser.add_argument("--search", type=str, help="Search query")
    parser.add_argument("--stats", action="store_true", help="Show knowledge store stats")
    parser.add_argument("--init", action="store_true", help="Initial ingestion of wattx-llm docs")
    args = parser.parse_args()

    if args.init:
        print("Performing initial document ingestion...")
        coordinator = SelfLearningCoordinator()
        results = coordinator.initial_ingest()
        print(f"\nIngestion complete:")
        print(f"  Files: {results['total_files']}")
        print(f"  Chunks: {results['total_chunks']}")
        for dir_info in results['directories_scanned']:
            print(f"  {dir_info['path']}: {dir_info['files']} files, {dir_info['chunks']} chunks")

    elif args.ingest:
        engine = DocumentIngestionEngine()
        path = Path(args.ingest)
        if path.is_file():
            chunks, doc_id = engine.ingest_file(path)
            print(f"Ingested {chunks} chunks (doc_id: {doc_id})")
        elif path.is_dir():
            results = engine.ingest_directory(path)
            print(f"Ingested {results['total_files']} files, {results['total_chunks']} chunks")
        else:
            print(f"Path not found: {path}")

    elif args.search:
        coordinator = SelfLearningCoordinator()
        results = coordinator.search_knowledge(args.search)
        print(f"\nFound {len(results)} results for '{args.search}':\n")
        for i, r in enumerate(results, 1):
            print(f"{i}. [{r['document']} - {r['section']}]")
            print(f"   {r['content'][:200]}...")
            print()

    elif args.stats:
        coordinator = SelfLearningCoordinator()
        stats = coordinator.get_knowledge_stats()
        print("\nKnowledge Store Statistics:")
        print(f"  Documents: {stats['documents']}")
        print(f"  Chunks: {stats['chunks']}")
        print(f"  Total characters: {stats['total_characters']:,}")
        print(f"\n  Documents ingested:")
        for name in stats['document_names']:
            print(f"    - {name}")

    else:
        parser.print_help()
