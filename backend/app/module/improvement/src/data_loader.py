from langchain_core.documents import Document

from backend.app.core.postgre.ingest import load_scoring_session
from backend.app.schema.schema import to_improvement_doc


def to_documents(data: dict):
    """One Document per section/entry of a CV or JD dict (ResumeDocument dump or schema.to_improvement_doc)."""
    documents = []
    doc_meta = {
        "document_id": data.get("document_id"),
        "document_type": data.get("document_type"),
        **data.get("metadata", {}),  # candidate_id, job_title, company, ...
    }

    for section in data.get("sections", []):
        section_meta = {"section_id": section.get("section_id"), "section_name": section.get("section_name")}

        # a section has either its own "content" or a list of "entries" (jobs, projects), each with "content"
        for item in section.get("entries", [section]):
            extra = {k: v for k, v in item.items() if k not in ("content", "section_id", "section_name")}
            documents.append(Document(
                page_content=item["content"],
                metadata={**doc_meta, **section_meta, **extra},
            ))
    return documents


def load_session(session_id: str, user_id: int):
    """CV + JD documents of one scoring session from Postgres; CV first so its chunk IDs stay stable across runs."""
    session = load_scoring_session(session_id, user_id)
    if session is None:
        raise LookupError(f"Scoring session {session_id} not found for this user")
    cv, jd = session
    if not jd.sections:
        raise ValueError(f"Scoring session {session_id} has no JD sections to retrieve against")
    return to_documents(cv.model_dump()) + to_documents(to_improvement_doc(jd))

