import json
import logging
import os
import sys
from functools import lru_cache
from backend.app.core.llm.models import model_for
from pathlib import Path
from dotenv import load_dotenv
from backend.app.module.improvement.src.data_loader import load_session
from backend.app.module.improvement.src.embedding import EmbeddingPipeline
from backend.app.module.improvement.src.vector_store import ChromaDBPipeline
from backend.app.module.improvement.src.reranker import RerankingPipeline
from backend.app.module.improvement.src.gap_analysis import EvidenceAssessor, GapAnalysisPipeline
from backend.app.module.improvement.src.cv_improvement import CVImprovementPipeline, CVRecommendationEngine

# Run from the repo root: python -m backend.app.module.improvement.main SESSION_ID USER_ID
OUTPUT_DIR = Path(__file__).resolve().parent / "output"


@lru_cache(maxsize=1)
def load_models():
    """Embedding model, reranker and Chroma client, created once per process; the API warms them at startup."""
    return EmbeddingPipeline(), RerankingPipeline(), ChromaDBPipeline()


def run_improvement(session_id: str, user_id: int, *, model_name: str | None = None, top_k: int = 10, top_n: int = 5):
    """Runs the RAG pipeline for one scoring session and returns every stage; writes no files, so concurrent users don't collide."""

    # 1. Load the scoring session's CV and JD from Postgres
    docs = load_session(session_id, user_id)

    emb_pipe, reranker, vector_db = load_models()

    # 2. Chunk and generate embeddings
    cv_chunks, jd_chunks = emb_pipe.chunk_documents(docs)
    cv_embeddings, jd_embeddings = emb_pipe.embed_chunks(cv_chunks, jd_chunks)

    # 3. ChromaDB ingestion and retrieval
    vector_db.ingest(cv_chunks, cv_embeddings)  # upsert, safe to re-run
    # The collection is shared across users; a session must only retrieve its own CV.
    where = {"document_id": docs[0].metadata["document_id"]}
    retrieved = vector_db.retrieve(jd_chunks, jd_embeddings, top_k=top_k, where=where)

    # 4. Cross-encoder reranking
    reranked_results = [
        {
            "jd_chunk_id": result["jd_chunk_id"],
            "jd_text": result["jd_text"],
            "cv_evidence": reranker.rerank(jd_text=result["jd_text"], retrieved_chunks=result["cv_evidence"], top_n=top_n),
        }
        for result in retrieved
    ]

    # 5. LLM gap analysis
    assessor = EvidenceAssessor(model_name=model_name or model_for("gap_analysis"))
    gap_results = GapAnalysisPipeline(assessor=assessor).analyze(reranked_results)

    # 6. CV improvement recommendations
    engine = CVRecommendationEngine(model_name=model_name or model_for("cv_improvement"))
    cv_results = CVImprovementPipeline(engine).generate(gap_results, cv_chunks)

    return {"reranked": reranked_results, "gaps": gap_results, "improvements": cv_results}


def _write(name: str, data) -> None:
    path = OUTPUT_DIR / name
    # default=float: reranker scores are numpy floats
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=float), encoding="utf-8")
    print(f"[INFO] Saved {len(data)} items to {path}")


if __name__ == "__main__":
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(name)s: %(message)s")
    if len(sys.argv) != 3:
        sys.exit("usage: python -m backend.app.module.improvement.main SESSION_ID USER_ID")
    # optional override for both LLM stages; else models.yaml
    stages = run_improvement(sys.argv[1], int(sys.argv[2]), model_name=os.getenv("LLM_MODEL"))
    OUTPUT_DIR.mkdir(exist_ok=True)
    _write("reranked_results.json", stages["reranked"])
    _write("gap_analysis.json", stages["gaps"])
    _write("cv_improvements.json", stages["improvements"])
