from pathlib import Path
from typing import Literal

from pydantic import Field
from backend.app.schema.schema import StrictModel
from backend.app.core.llm.client import create_openai_client
from backend.app.core.llm.models import model_for
from backend.app.schema.schema import JDSectionName, JobDescription
from .prompts import JD_EXTRACTION_PROMPT

# Technical Skills being extracted from JD
class ExtractedSkill(StrictModel):
    name: str = Field(min_length=1)
    importance: Literal['required', 'preferred', 'unspecified']
    source_quote: str = Field(min_length=1)


class ExtractedJDSection(StrictModel):
    section_name: JDSectionName
    content: str = Field(min_length=1)

# JD being broken down into sections
class ExtractedJD(StrictModel):
    job_title: str | None
    company: str | None
    location: str | None
    employment_type: str | None
    sections: list[ExtractedJDSection]
    skills: list[ExtractedSkill]
    parsing_warnings: list[str]

def _build_jd(extracted: ExtractedJD, source_text: str, job_id: str):

    if not extracted.skills and not extracted.parsing_warnings:
        raise ValueError('No skills extracted and no explanation supplied')

    # Sections only feed the improvement RAG, so a non-verbatim one is dropped with a warning instead of failing scoring.
    warnings, sections = list(extracted.parsing_warnings), []
    for i, section in enumerate(extracted.sections, 1):
        if section.content in source_text:
            sections.append({'section_id': f'{job_id}:section:{i:03d}', **section.model_dump()})
        else:
            warnings.append(f'Dropped {section.section_name} section: content is not an exact excerpt of the JD')

    return JobDescription.model_validate({
        'job_id': job_id, 'source_text': source_text,
        'review_status': 'needs_review' if warnings or not extracted.skills else 'pending',
        'parsing_warnings': warnings,
        'metadata': {k: getattr(extracted, k) for k in ('job_title', 'company', 'location', 'employment_type')},
        'sections': sections,
        'skills': [{'requirement_id': f'{job_id}:skill:{i:03d}', **skill.model_dump()}
                   for i, skill in enumerate(extracted.skills, 1)],
    })


def extract_jd(text: str, job_id: str, *, client=None):
    print("Extracting JD...")

    if not text.strip() or not job_id.strip():
        raise ValueError('JD text and job ID must be nonempty')
    if len(text) > 100000:
        raise ValueError('JD exceeds the 100,000 character limit')
    
    if client is None:
        client = create_openai_client()
    response = client.responses.parse(
        model=model_for('scoring_jd'), store=False,
        input=[{'role': 'system', 'content': JD_EXTRACTION_PROMPT},
               {'role': 'user', 'content': text}],
        text_format=ExtractedJD, max_output_tokens=10000,
    )
    if response.status != 'completed' or response.output_parsed is None:
        raise ValueError('JD extraction was refused, incomplete or unparseable; no output saved')
    # Raises ValueError (pydantic ValidationError) if a quote is not an exact JD excerpt.
    return _build_jd(response.output_parsed, text, job_id)
