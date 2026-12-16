"""Per-user document storage and FAISS retrieval.

FAISS local indexes use pickle-backed metadata. Only load indexes created by this
application under its private, non-user-writable index directory.
"""
from pathlib import Path
import os
import shutil
import uuid
import hashlib
import hmac
import threading
from contextlib import contextmanager
from filelock import FileLock
from .config import (
    AI_PROVIDER,
    GEMINI_API_KEY,
    GEMINI_EMBEDDING_MODEL,
    OPENAI_API_KEY,
    ROOT,
    JWT_SECRET,
)

DOC_ROOT = ROOT / 'user_documents'
INDEX_ROOT = ROOT / 'user_indexes'
ALLOWED = {'.pdf', '.txt', '.md'}
_user_thread_locks: dict[int, threading.RLock] = {}
_user_thread_locks_guard = threading.Lock()

@contextmanager
def user_document_lock(user_id: int):
    with _user_thread_locks_guard:
        lock = _user_thread_locks.setdefault(user_id, threading.RLock())
    folder = user_document_dir(user_id)
    with lock, FileLock(str(folder / '.documents.lock'), timeout=60):
        yield folder


def _private_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.is_symlink():
        raise ValueError('Document storage path must not be a symbolic link.')
    try:
        path.chmod(0o700)
    except OSError:
        pass  # Windows ACLs are managed by the operating system/user account.
    return path.resolve(strict=True)


def _user_dir(root: Path, user_id: int) -> Path:
    if user_id <= 0:
        raise ValueError('Invalid user identifier.')
    base = _private_dir(root)
    folder = base / str(user_id)
    if folder.exists() and folder.is_symlink():
        raise ValueError('User storage path must not be a symbolic link.')
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    resolved = folder.resolve(strict=True)
    if resolved.parent != base:
        raise ValueError('Invalid user storage path.')
    return resolved


def _index_signature(folder: Path) -> str:
    digest = hashlib.sha256()
    filenames = ['index.faiss', 'index.pkl']
    embedding_metadata = folder / 'embedding.provider'
    if embedding_metadata.exists() or embedding_metadata.is_symlink():
        if embedding_metadata.is_symlink() or not embedding_metadata.is_file():
            raise ValueError('Unsafe document embedding metadata detected. Re-index your documents.')
        filenames.append('embedding.provider')
    for filename in filenames:
        path = folder / filename
        if path.is_symlink() or not path.is_file():
            raise ValueError('Unsafe document index detected. Re-index your documents.')
        digest.update(filename.encode('utf-8'))
        digest.update(path.read_bytes())
    return hmac.new(JWT_SECRET.encode('utf-8'), digest.digest(), hashlib.sha256).hexdigest()


def _components():
    from langchain_community.vectorstores import FAISS
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    return FAISS, RecursiveCharacterTextSplitter


def _embedding_identity() -> str:
    if AI_PROVIDER == 'gemini':
        return f'gemini:{GEMINI_EMBEDDING_MODEL}'
    return 'openai:text-embedding-3-small'


def _embedding_client():
    if AI_PROVIDER == 'gemini':
        if not GEMINI_API_KEY:
            raise ValueError('GEMINI_API_KEY is required for Gemini document indexing and retrieval.')
        from langchain_google_genai import GoogleGenerativeAIEmbeddings
        return GoogleGenerativeAIEmbeddings(
            model=GEMINI_EMBEDDING_MODEL,
            google_api_key=GEMINI_API_KEY,
        )
    if not OPENAI_API_KEY:
        raise ValueError('OPENAI_API_KEY is required when AI_PROVIDER=openai.')
    from langchain_openai import OpenAIEmbeddings
    return OpenAIEmbeddings(api_key=OPENAI_API_KEY)


def _embedding_error(exc: Exception):
    from .agent import _provider_error
    return _provider_error(exc)


def user_document_dir(user_id: int) -> Path:
    return _user_dir(DOC_ROOT, user_id)

def invalidate_user_index(user_id: int) -> None:
    index = _user_dir(INDEX_ROOT, user_id)
    if index.is_symlink() or index.resolve().parent != INDEX_ROOT.resolve():
        raise ValueError('Unsafe document index path detected.')
    if index.exists():
        shutil.rmtree(index)

def list_user_documents(user_id: int) -> list[dict]:
    folder = _user_dir(DOC_ROOT, user_id)
    return [
        {'filename': p.name, 'bytes': p.stat().st_size}
        for p in sorted(folder.iterdir())
        if p.is_file() and not p.is_symlink() and p.suffix.lower() in ALLOWED
    ]


def ingest_user(user_id: int) -> int:
    from langchain_community.document_loaders import PyPDFLoader, TextLoader
    FAISS, Splitter = _components()
    folder = _user_dir(DOC_ROOT, user_id)
    docs = []
    for path in sorted(folder.iterdir()):
        if path.is_symlink() or not path.is_file() or path.suffix.lower() not in ALLOWED:
            continue
        loaded = PyPDFLoader(str(path)).load() if path.suffix.lower() == '.pdf' else TextLoader(str(path), encoding='utf-8').load()
        for doc in loaded:
            doc.metadata['source_name'] = path.name
            doc.metadata['owner_id'] = user_id
        docs.extend(loaded)
    index = _user_dir(INDEX_ROOT, user_id)
    if not docs:
        shutil.rmtree(index, ignore_errors=True)
        raise ValueError('Upload a PDF, TXT or MD document first.')
    chunks = Splitter(chunk_size=900, chunk_overlap=150).split_documents(docs)
    for chunk in chunks:
        chunk.metadata['owner_id'] = user_id
    embeddings = _embedding_client()
    texts = [chunk.page_content for chunk in chunks]
    try:
        vectors = embeddings.embed_documents(texts)
    except Exception as exc:
        raise _embedding_error(exc) from exc
    temp = index.parent / f'.{user_id}-{uuid.uuid4().hex}.tmp'
    temp.mkdir(mode=0o700)
    try:
        store = FAISS.from_embeddings(
            list(zip(texts, vectors)),
            embeddings,
            metadatas=[chunk.metadata for chunk in chunks],
        )
        store.save_local(str(temp))
        (temp / 'embedding.provider').write_text(_embedding_identity(), encoding='utf-8')
        (temp / 'index.signature').write_text(_index_signature(temp), encoding='ascii')
        # Keep the active index out of the write path until the new one is complete.
        backup = index.parent / f'.{user_id}-{uuid.uuid4().hex}.old'
        if index.exists():
            index.rename(backup)
        temp.rename(index)
        shutil.rmtree(backup, ignore_errors=True) if backup.exists() else None
    except Exception:
        shutil.rmtree(temp, ignore_errors=True)
        if 'backup' in locals() and backup.exists() and not index.exists():
            backup.rename(index)
        raise
    return len(chunks)


def _retrieve_user_locked(user_id: int, question: str, k: int = 4) -> str:
    index = _user_dir(INDEX_ROOT, user_id)
    if not index.exists() or not (index / 'index.faiss').is_file() or not (index / 'index.pkl').is_file():
        return ''
    # Symlinks are rejected; index files are created only by ingest_user under this
    # application's private directory. Never accept user-supplied FAISS index files.
    if (index / 'index.faiss').is_symlink() or (index / 'index.pkl').is_symlink():
        raise ValueError('Unsafe document index detected. Re-index your documents.')
    signature_file = index / 'index.signature'
    if signature_file.is_symlink() or not signature_file.is_file():
        raise ValueError('Document index has no integrity signature. Re-index your documents.')
    expected = _index_signature(index)
    supplied = signature_file.read_text(encoding='ascii').strip()
    if not hmac.compare_digest(expected, supplied):
        raise ValueError('Document index integrity check failed. Re-index your documents.')
    marker = index / 'embedding.provider'
    stored_embedding = marker.read_text(encoding='utf-8').strip() if marker.is_file() else 'openai:text-embedding-3-small'
    if stored_embedding != _embedding_identity():
        raise ValueError(
            f'This document index uses {stored_embedding} embeddings. Re-index the documents with the selected AI provider.'
        )
    FAISS, _ = _components()
    embeddings = _embedding_client()
    store = FAISS.load_local(
        str(index), embeddings,
        allow_dangerous_deserialization=True,
    )
    try:
        query_vector = embeddings.embed_query(question)
    except Exception as exc:
        raise _embedding_error(exc) from exc
    docs = store.similarity_search_by_vector(query_vector, k=max(1, min(k, 8)))
    return '\n\n'.join(
        f"[Source document: {d.metadata.get('source_name', 'Travel document')}]\n{d.page_content}"
        for d in docs if d.metadata.get('owner_id') == user_id
    )


def retrieve_user(user_id: int, question: str, k: int = 4) -> str:
    """Retrieve while holding the cross-process per-user document lock."""
    with user_document_lock(user_id):
        return _retrieve_user_locked(user_id, question, k)
