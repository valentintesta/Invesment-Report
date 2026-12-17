import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


def _settings() -> tuple[str, Path, str]:
    provider = os.getenv("VECTOR_STORE_PROVIDER", "chroma").strip().lower()
    if provider not in {"chroma", "none", "disabled"}:
        raise ValueError(f"VECTOR_STORE_PROVIDER no reconocido: {provider}")

    persist_dir = Path(os.getenv("CHROMA_PERSIST_DIR", "./data/chroma"))
    if not persist_dir.is_absolute():
        persist_dir = Path(__file__).resolve().parents[2] / persist_dir
    model_name = os.getenv("SENTENCE_TRANSFORMER_MODEL", "all-MiniLM-L6-v2").strip()
    return provider, persist_dir, model_name


def _store(persist_dir: Path, model_name: str):
    import chromadb

    if model_name != "all-MiniLM-L6-v2":
        raise ValueError(
            "Chroma usa su modelo local integrado all-MiniLM-L6-v2; "
            "configura SENTENCE_TRANSFORMER_MODEL con ese valor."
        )
    persist_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(persist_dir))
    return client.get_or_create_collection(
        name="financial_research",
        metadata={"hnsw:space": "cosine"},
    )


def find_related_research(ticker: str) -> list[str]:
    provider, persist_dir, model_name = _settings()
    if provider in {"none", "disabled"} or not persist_dir.exists():
        return []

    results = _store(persist_dir, model_name).query(
        query_texts=[f"Research reports, risks, valuation and market outlook for {ticker}"],
        n_results=3,
        where={"ticker": ticker},
    )
    matches = results.get("documents", [[]])
    return matches[0] if matches else []


def save_research(ticker: str, report: str) -> None:
    provider, persist_dir, model_name = _settings()
    if provider in {"none", "disabled"}:
        return

    store = _store(persist_dir, model_name)
    store.add(
        documents=[report],
        metadatas=[
            {
                "ticker": ticker,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        ],
        ids=[str(uuid4())],
    )
