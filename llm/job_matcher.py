"""
Score a job listing against a candidate's resume profile.
Returns a 0-100 match score and a short rationale.
"""

from __future__ import annotations

import concurrent.futures
import logging

from llm.groq_client import groq_json_call
from tools.filters import build_job_text
from tools.prescore import prescore

log = logging.getLogger(__name__)

# A missing MUST-HAVE skill caps the score here (enforced in code, not just the prompt).
MUST_HAVE_CAP = 59  # just under the default junior min score (60), so they do not reach the digest

_EMPTY = {"required_min_years": None, "work_location": "", "work_model": "", "must_have_missing": []}

_SYSTEM = """You are an expert technical recruiter scoring how well a job listing matches a candidate's profile.
Respond ONLY with valid JSON — no markdown, no extra text."""

_PROMPT = """
CANDIDATE PROFILE:
Role title: {role_title}
Experience: {experience_years} years ({level}-level)
Skills: {skills}
Industries: {industries}
Summary: {summary}

JOB LISTING:
Title: {job_title}
Company: {company}
Location: {location}
Description (requirements section first, then the rest):
{description}

Score this match from 0 to 100 based on BOTH skill fit AND seniority fit:
- 80-100: Strong match — level-appropriate AND majority of required skills present
- 60-79: Good match — right level, some skill gaps the candidate can grow into
- 40-59: Partial match — adjacent role or partial skill overlap
- 0-39: Poor match — wrong domain, major skill gaps, OR wrong seniority

SENIORITY RULE (critical): This candidate is {level}-level with {experience_years} years.
If the job clearly requires more seniority than the candidate has — e.g. Senior,
Staff, Lead, Principal, Architect, Manager/Director titles, or the description
demands significantly more years of experience than the candidate has — CAP the
score at 30, no matter how well the skills overlap. An over-level role is a poor fit.
{entry_rigor}
MUST-HAVE RULE (critical): list every must-have / required (NOT nice-to-have, preferred or bonus)
skill missing from the candidate's skills in "must_have_missing". If TWO OR MORE are missing, CAP
the score at {must_have_cap}. A single missing must-have is learnable: score it normally. Only judge against the candidate's skills listed above.

COMPANY CHECK: set "reputable" to true ONLY if the employer is a well-known,
established company — an MNC, a listed company, a recognized product/tech
company, or a well-known funded startup (e.g. Visa, PhonePe, Rubrik, GitLab,
Target, ZEISS, American Express, IBM). Set it to false for staffing/recruiting
agencies, job aggregators, or postings "for a client"; small unknown firms;
training institutes; anything asking for fees or deposits, offering only a
stipend, or with vague, generic, too-good-to-be-true text. If unsure, false.

Return exactly this JSON:
{{
  "reputable": <true|false>,
  "score": <integer 0-100>,
  "rationale": "<2-3 sentences explaining the score, mention seniority fit>",
  "key_matches": ["<skill or requirement that aligns>", ...],
  "gaps": ["<important requirement candidate lacks>", ...],
  "required_min_years": <minimum years of experience the job requires, number, or null if not stated>,
  "work_location": "<city/region the job is based in, or \"\" if unknown>",
  "work_model": "<onsite | hybrid | remote, or \"\" if unknown>",
  "must_have_missing": ["<required (must-have) skill the candidate lacks>", ...]
}}
"""


def score_job(
    job_title: str,
    company: str,
    location: str,
    description: str,
    candidate_profile: dict,
) -> dict:
    """
    Score a single job against the candidate profile.
    Returns {"score": int, "rationale": str, "key_matches": list, "gaps": list}
    or a safe default on failure.
    """
    level = candidate_profile.get("level", "entry")
    entry_rigor = ""
    if level in ("entry", "junior"):
        entry_rigor = (
            "\nENTRY-LEVEL RIGOR (this candidate is fresher/1-2yr level): entry-level "
            "job-board listings are high-volume and noisy — many pad requirements, "
            "mislabel effectively mid-level work as \"junior\", or list skills only "
            "tangential to the real day-to-day. Score strictly on CONCRETE, "
            "verifiable overlap between the candidate's actual skills/projects and "
            "the listing's stated requirements. Do not award 70+ for a generic "
            "domain match alone (e.g. \"both are software engineering\") without "
            "real skill/tooling overlap. When genuinely torn between two adjacent "
            "bands, choose the lower one.\n"
        )

    prompt = _PROMPT.format(
        role_title       = candidate_profile.get("role_title", "Software Engineer"),
        experience_years = candidate_profile.get("experience_years", "0-1"),
        level            = level,
        skills           = ", ".join(candidate_profile.get("skills", [])),
        industries       = ", ".join(candidate_profile.get("industries", [])[:5]),
        summary          = (candidate_profile.get("summary", "") or "")[:400],
        job_title        = job_title,
        company          = company,
        location         = location,
        description      = build_job_text(description),
        entry_rigor      = entry_rigor,
        must_have_cap    = MUST_HAVE_CAP,
    )
    try:
        import json as _json
        # Scoring output is small (a score + a short rationale + a few tags) —
        # a tight max_tokens keeps each call's declared token demand low, which
        # matters a lot here since a single search can fire up to max_to_score
        # of these back to back against Groq's per-minute token budget.
        raw = groq_json_call(system=_SYSTEM, user=prompt, label="job_matcher", max_tokens=600,
                              temperature=0)  # same job → same score every run
        result = _json.loads(raw) if isinstance(raw, str) else raw
        score = max(0, min(100, int(result.get("score", 0))))
        missing = [str(x) for x in (result.get("must_have_missing") or [])][:6]
        if len(missing) >= 2:  # one missing must-have is learnable
            score = min(score, MUST_HAVE_CAP)
        try:
            min_years = float(result["required_min_years"])
        except (KeyError, TypeError, ValueError):
            min_years = None
        model = str(result.get("work_model") or "").strip().lower()
        return {
            "reputable":   result.get("reputable") is True,
            "score":       score,
            "required_min_years": min_years,
            "work_location":      str(result.get("work_location") or "")[:100],
            "work_model":         model if model in ("onsite", "hybrid", "remote") else "",
            "must_have_missing":  missing,
            "rationale":   str(result.get("rationale", ""))[:500],
            "key_matches": result.get("key_matches", [])[:6],
            "gaps":        result.get("gaps", [])[:4],
        }
    except Exception as e:
        log.warning("Job scoring failed for '%s' at '%s': %s", job_title, company, e)
        return {"score": 0, "rationale": "Scoring failed.", "key_matches": [], "gaps": [], **_EMPTY}


def score_jobs_parallel(
    jobs: list[dict],
    candidate_profile: dict,
    max_workers: int = 1,  # Groq free tier is 8000 tokens/min: parallel calls starved each other into 429s
    max_to_score: int = 30,
) -> list[dict]:
    """
    Score job dicts against the candidate profile.

    Rate limiting is handled globally in groq_client (30 RPM throttle), so
    workers here just overlap network latency — the throttle serializes starts.

    - Jobs with no usable description are skipped (LinkedIn omits many): score 0.
    - Only the top `max_to_score` jobs by deterministic pre-score hit the LLM; the
      rest are returned unscored so a single search doesn't burn minutes or daily quota.
    """
    scoreable = [j for j in jobs if len((j.get("description") or "").strip()) > 100]
    no_desc   = [j for j in jobs if len((j.get("description") or "").strip()) <= 100]

    # Deterministic pre-score only orders jobs: the cap keeps the best pre-scored
    # ones (stable sort, so ties stay newest-first as LinkedIn returned them).
    # It never drops a job on its own; literal skill matching is too brittle for that.
    for j in scoreable:
        j["prescore"] = prescore(j, candidate_profile)["score"]
    scoreable.sort(key=lambda j: j["prescore"] or 0, reverse=True)

    to_score = scoreable[:max_to_score]
    overflow = scoreable[max_to_score:]

    if no_desc:
        log.info("Skipping %d jobs with missing/short descriptions", len(no_desc))
    if overflow:
        log.info("Capping scoring at %d jobs; %d left unscored this run",
                 max_to_score, len(overflow))

    for j in no_desc:
        j.update({"score": 0, "rationale": "No job description available.",
                  "key_matches": [], "gaps": [], **_EMPTY})
    for j in overflow:
        j.update({"score": 0, "rationale": "Not scored (search cap reached).",
                  "key_matches": [], "gaps": [], **_EMPTY})

    def _score_one(job: dict) -> dict:
        result = score_job(
            job_title         = job.get("title", ""),
            company           = job.get("company", ""),
            location          = job.get("location", ""),
            description       = job.get("description", ""),
            candidate_profile = candidate_profile,
        )
        return {**job, **result}

    scored: list[dict] = []
    if to_score:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
            scored = list(pool.map(_score_one, to_score))

    all_jobs = scored + overflow + no_desc
    return sorted(all_jobs, key=lambda j: j.get("score", 0), reverse=True)
