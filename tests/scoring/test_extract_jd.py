import json
from pathlib import Path

import pytest

from backend.app.module.scoring_v2.extract_jd import ExtractedJD, _build_jd
from backend.app.schema.schema import JobDescription, ResumeDocument, to_improvement_doc

JD = "Data Engineer at Example Tech\n\nRequirements:\n- Python and SQL\n\nBenefits: free lunch"


def extracted(sections):
    return ExtractedJD.model_validate({
        "job_title": "Data Engineer", "company": "Example Tech", "location": None, "employment_type": None,
        "sections": sections, "parsing_warnings": [],
        "skills": [{"name": "Python", "importance": "required", "source_quote": "- Python and SQL"}],
    })


def test_build_jd_keeps_verbatim_sections_and_drops_paraphrased():
    jd = _build_jd(extracted([
        {"section_name": "required_qualifications", "content": "- Python and SQL"},
        {"section_name": "other", "content": "Benefits include lunch"},  # paraphrase
    ]), JD, "JD_X")

    assert [s.section_id for s in jd.sections] == ["JD_X:section:001"]
    assert jd.review_status == "needs_review"
    assert "Dropped other section" in jd.parsing_warnings[0]


def to_documents(data):
    pytest.importorskip("langchain_core")  # improvement deps are not in pyproject yet
    from backend.app.module.improvement.src.data_loader import to_documents
    return to_documents(data)


def test_improvement_doc_loads_as_rag_chunks():
    jd = _build_jd(extracted([{"section_name": "required_qualifications", "content": "- Python and SQL"}]), JD, "JD_X")
    docs = to_documents(to_improvement_doc(jd))

    assert len(docs) == 1 and docs[0].page_content == "- Python and SQL"
    assert docs[0].metadata["document_type"] == "job_description"
    assert docs[0].metadata["job_title"] == "Data Engineer" and "location" not in docs[0].metadata


def test_sample_json_feeds_both_phases():
    data = json.loads((Path(__file__).parents[2] / "sample_extracted.json").read_text())
    cv = ResumeDocument.model_validate_json(json.dumps(data["cv"]))
    jd = JobDescription.model_validate_json(json.dumps(data["jd"]))
    assert len(jd.sections) == 2
    docs = to_documents(cv.model_dump()) + to_documents(to_improvement_doc(jd))
    assert {d.metadata["document_type"] for d in docs} == {"resume", "job_description"}
