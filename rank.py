#!/usr/bin/env python3
"""
Redrob Hackathon — Senior AI Engineer Candidate Ranker
Author: Sathwick | India Runs Data & AI Challenge
"""

import json
import csv
import sys
import argparse
from datetime import datetime, date

# ──────────────────────────────────────────────────────────────────
# JD CONSTANTS
# ──────────────────────────────────────────────────────────────────
IDEAL_YOE = (5, 9)           # preferred range
SWEET_SPOT_YOE = (6, 8)      # ideal sweet spot per JD
TODAY = date(2026, 6, 7)

# Tier-1 Indian cities (relocated acceptable)
INDIA_TIER1 = {"pune", "noida", "hyderabad", "mumbai", "delhi", "bangalore",
               "bengaluru", "delhi ncr", "gurugram", "gurgaon", "noida"}

# Disqualified company types (pure consulting, IT services)
CONSULTING_FIRMS = {"tcs", "infosys", "wipro", "accenture", "cognizant",
                    "capgemini", "tech mahindra", "hcl", "hcl technologies",
                    "mphasis", "hexaware", "l&t infotech", "ltimindtree"}

# Disqualified title domains
BAD_TITLE_KEYWORDS = ["marketing", "sales", "hr", "human resource", "accountant",
                      "finance", "customer support", "operations manager",
                      "content writer", "graphic design", "supply chain",
                      "recruiter", "qa engineer", "hardware", "embedded",
                      "computer vision only", "robotics", "speech only"]

# Target title signals
GOOD_TITLE_KEYWORDS = ["ai engineer", "ml engineer", "machine learning", "nlp",
                       "data scientist", "search engineer", "recommendation",
                       "ai researcher", "applied scientist", "applied ml",
                       "senior engineer", "staff engineer", "principal engineer"]

# Core required skills from JD (must-have)
CORE_SKILLS = {
    "embeddings", "embedding", "sentence-transformers", "sentence transformer",
    "vector database", "vector db", "pinecone", "weaviate", "qdrant", "milvus",
    "faiss", "opensearch", "elasticsearch", "vector search",
    "retrieval", "information retrieval", "semantic search",
    "ranking", "learning to rank", "ndcg", "mrr", "map",
    "python", "rag", "retrieval augmented", "hybrid search",
    "llm", "large language model", "fine-tuning", "fine-tune",
    "nlp", "natural language processing"
}

# Nice-to-have skills
BONUS_SKILLS = {
    "lora", "qlora", "peft", "xgboost", "lightgbm", "learning to rank",
    "distributed systems", "kafka", "airflow", "spark",
    "open source", "hugging face", "transformers", "bert", "gpt",
    "a/b testing", "ab test", "evaluation framework", "online learning",
    "recommender", "recommendation system", "search", "bm25"
}

# Product company signals (positive)
PRODUCT_COMPANY_INDICATORS = {
    "startup", "product", "saas", "platform", "series a", "series b",
    "series c", "funded", "ai company", "tech company"
}

# Skills that suggest keyword stuffing (high count in wrong context)
CV_ONLY_SKILLS = {"photoshop", "excel", "powerpoint", "accounting",
                  "six sigma", "project management", "marketing", "seo",
                  "content writing", "tailwind", "angular", "redux", "webpack"}


def days_since(date_str: str) -> int:
    """Days since a date string (YYYY-MM-DD)."""
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d").date()
        return (TODAY - d).days
    except Exception:
        return 999


def is_product_company(company: str, industry: str, size: str) -> bool:
    """Heuristic to detect product vs services company."""
    if not company:
        return False
    co = company.lower()
    if any(c in co for c in CONSULTING_FIRMS):
        return False
    ind = (industry or "").lower()
    # positive signals: tech/internet/software product
    positive_industries = {"software", "internet", "saas", "fintech", "ai",
                           "edtech", "healthtech", "e-commerce"}
    if any(p in ind for p in positive_industries):
        return True
    # negative signals
    if any(neg in ind for neg in ["it services", "outsourcing", "consulting", "staffing"]):
        return False
    return True  # neutral default


def is_consulting_heavy(career_history: list) -> bool:
    """True if entire career is consulting/IT services with no product co."""
    if not career_history:
        return False
    product_months = 0
    total_months = 0
    for job in career_history:
        months = job.get("duration_months", 0) or 0
        total_months += months
        co = (job.get("company") or "").lower()
        ind = (job.get("industry") or "").lower()
        if any(c in co for c in CONSULTING_FIRMS):
            continue
        if is_product_company(job.get("company", ""), ind, job.get("company_size", "")):
            product_months += months
    if total_months == 0:
        return False
    return product_months / total_months < 0.1  # 90%+ consulting = disqualify


def honeypot_check(candidate: dict) -> bool:
    """Detect likely honeypot candidates (impossible/inconsistent profiles)."""
    profile = candidate.get("profile", {})
    career = candidate.get("career_history", [])
    skills = candidate.get("skills", [])

    yoe = profile.get("years_of_experience", 0) or 0

    # Check: company founded after yoe would allow
    for job in career:
        dur = (job.get("duration_months") or 0) / 12
        if dur > yoe + 0.5:
            return True  # longer at one job than total experience

    # Check: too many "expert" skills with 0 duration
    expert_zero = sum(1 for s in skills
                      if s.get("proficiency") == "expert" and (s.get("duration_months") or 0) < 2)
    if expert_zero >= 8:
        return True

    # Check: negative experience
    if yoe < 0:
        return True

    # Check: all skills are CV-only with no real tech
    if len(skills) >= 5:
        cv_skill_count = sum(1 for s in skills if s.get("name", "").lower() in CV_ONLY_SKILLS)
        if cv_skill_count / len(skills) > 0.8:
            return True

    return False


def score_candidate(candidate: dict) -> tuple[float, str]:
    """
    Score a candidate for Senior AI Engineer role.
    Returns (score, reasoning).
    """
    profile = candidate.get("profile", {})
    career = candidate.get("career_history", [])
    skills = candidate.get("skills", [])
    sigs = candidate.get("redrob_signals", {})
    certs = candidate.get("certifications", [])

    # ── Honeypot early exit ──────────────────────────────────────
    if honeypot_check(candidate):
        return 0.0, "Profile contains inconsistencies consistent with honeypot — skipped."

    score = 0.0
    notes = []

    yoe = float(profile.get("years_of_experience", 0) or 0)
    title = (profile.get("current_title") or "").lower()
    location = (profile.get("location") or "").lower()
    country = (profile.get("country") or "").lower()
    headline = (profile.get("headline") or "").lower()
    summary = (profile.get("summary") or "").lower()
    company = (profile.get("current_company") or "").lower()
    industry = (profile.get("current_industry") or "").lower()

    skill_names = [s.get("name", "").lower() for s in skills]
    skill_set = set(skill_names)

    # ── 1. EXPERIENCE YEARS (max 15pts) ─────────────────────────
    if SWEET_SPOT_YOE[0] <= yoe <= SWEET_SPOT_YOE[1]:
        exp_score = 15.0
    elif IDEAL_YOE[0] <= yoe <= IDEAL_YOE[1]:
        exp_score = 12.0
    elif 4 <= yoe < IDEAL_YOE[0]:
        exp_score = 10.0
    elif yoe > IDEAL_YOE[1]:
        exp_score = max(8.0, 15.0 - (yoe - 9) * 1.5)
    elif yoe >= 3:
        exp_score = 6.0
    else:
        exp_score = 2.0
    score += exp_score

    # ── 2. TITLE / ROLE RELEVANCE (max 20pts) ───────────────────
    title_score = 0.0
    # Hard disqualifiers at title level
    bad_title = any(k in title for k in BAD_TITLE_KEYWORDS)
    if bad_title:
        title_score = -5.0
        notes.append(f"Title '{profile.get('current_title')}' is in a disqualified domain")
    else:
        good_title = any(k in title for k in GOOD_TITLE_KEYWORDS)
        if good_title:
            title_score = 20.0
            notes.append(f"Title '{profile.get('current_title')}' matches target AI/ML engineering roles")
        elif any(k in title for k in ["engineer", "scientist", "developer", "researcher", "architect"]):
            title_score = 10.0
        elif any(k in title for k in ["data", "ai", "ml", "nlp"]):
            title_score = 8.0
        else:
            title_score = 2.0
    score += title_score

    # ── 3. CORE SKILLS MATCH (max 25pts) ────────────────────────
    # Weight by proficiency + duration + endorsements
    core_hits = 0
    core_weighted = 0.0
    for s in skills:
        sname = s.get("name", "").lower()
        if any(c in sname for c in CORE_SKILLS) or sname in CORE_SKILLS:
            prof = s.get("proficiency", "")
            dur = s.get("duration_months", 0) or 0
            end = s.get("endorsements", 0) or 0
            # proficiency weight
            p_w = {"expert": 1.0, "advanced": 0.85, "intermediate": 0.6, "beginner": 0.3}.get(prof, 0.5)
            # duration weight (diminishing returns after 36m)
            d_w = min(dur / 36.0, 1.0)
            # endorsement bonus
            e_w = min(end / 30.0, 0.3)
            core_weighted += p_w * (0.7 + 0.3 * d_w) + e_w
            core_hits += 1

    # Bonus: core skills in summary/headline (reading between the lines per JD)
    for ck in ["retrieval", "ranking", "embedding", "vector", "search", "rag",
               "llm", "nlp", "recommendation"]:
        if ck in summary or ck in headline:
            core_weighted += 0.3

    core_score = min(core_weighted * 2.5, 25.0)
    score += core_score
    if core_hits > 0:
        notes.append(f"{core_hits} core AI/IR skills (embeddings, vector DB, retrieval, ranking)")

    # ── 4. CAREER HISTORY QUALITY (max 15pts) ───────────────────
    career_score = 0.0
    has_product_exp = False
    ai_product_months = 0
    production_keywords = ["production", "deployed", "shipped", "scale", "real users",
                           "million", "billion", "latency", "inference", "serving"]
    for job in career:
        co = (job.get("company") or "").lower()
        ind = (job.get("industry") or "").lower()
        desc = (job.get("description") or "").lower()
        dur = job.get("duration_months", 0) or 0

        is_prod = is_product_company(co, ind, job.get("company_size", ""))
        in_consulting = any(c in co for c in CONSULTING_FIRMS)

        if is_prod and not in_consulting:
            has_product_exp = True
            ai_related = any(k in desc for k in ["retrieval", "ranking", "embedding",
                                                  "recommendation", "search", "nlp",
                                                  "llm", "ml", "machine learning",
                                                  "vector", "rag"])
            if ai_related:
                ai_product_months += dur
                # production deployment is a strong signal
                if any(p in desc for p in production_keywords):
                    career_score += 3.0
                else:
                    career_score += 2.0

    if has_product_exp:
        career_score += 5.0

    if is_consulting_heavy(career):
        career_score -= 8.0
        notes.append("Career mostly in IT services/consulting — negative signal")

    career_score = max(0.0, min(career_score, 15.0))
    score += career_score
    if ai_product_months > 0:
        notes.append(f"~{ai_product_months//12}y of AI/ML work at product companies")

    # ── 5. LOCATION (max 8pts) ───────────────────────────────────
    loc_score = 0.0
    loc_lower = location.lower()
    if country == "india":
        if any(city in loc_lower for city in INDIA_TIER1):
            loc_score = 8.0
        else:
            if sigs.get("willing_to_relocate", False):
                loc_score = 5.0
            else:
                loc_score = 3.0
    else:
        # Outside India
        if sigs.get("willing_to_relocate", False):
            loc_score = 2.0
        else:
            loc_score = 0.0
    score += loc_score

    # ── 6. BEHAVIORAL SIGNALS (max 12pts) ───────────────────────
    sig_score = 0.0

    # Recency — last active
    last_active_days = days_since(sigs.get("last_active_date", "2024-01-01"))
    if last_active_days <= 7:
        sig_score += 3.5
    elif last_active_days <= 30:
        sig_score += 2.5
    elif last_active_days <= 90:
        sig_score += 1.0
    else:
        sig_score -= 2.0  # stale candidate

    # Open to work
    if sigs.get("open_to_work_flag"):
        sig_score += 1.5

    # Response rate
    rr = sigs.get("recruiter_response_rate", 0.5) or 0.5
    sig_score += rr * 2.0

    # Notice period (prefer <30 days, penalty for >90)
    np_days = sigs.get("notice_period_days", 60) or 60
    if np_days <= 30:
        sig_score += 1.5
    elif np_days <= 60:
        sig_score += 0.5
    elif np_days > 90:
        sig_score -= 1.0

    # GitHub activity
    gh = sigs.get("github_activity_score", -1)
    if gh >= 70:
        sig_score += 2.0
    elif gh >= 40:
        sig_score += 1.0
    elif gh >= 10:
        sig_score += 0.3

    # Interview / offer reliability
    icr = sigs.get("interview_completion_rate", 0.5) or 0.5
    oar = sigs.get("offer_acceptance_rate", -1)
    sig_score += icr * 0.5
    if oar >= 0:
        sig_score += oar * 0.5

    sig_score = max(-3.0, min(sig_score, 12.0))
    score += sig_score

    # ── 7. BONUS SKILLS (max 5pts) ───────────────────────────────
    bonus_hits = sum(1 for s in skills if any(b in s.get("name", "").lower() for b in BONUS_SKILLS))
    bonus_score = min(bonus_hits * 1.0, 5.0)
    score += bonus_score

    # ── Build reasoning string ───────────────────────────────────
    total_possible = 15 + 20 + 25 + 15 + 8 + 12 + 5  # 100
    raw_score = score
    normalized = max(0.0, min(score / total_possible, 1.0))

    # Build specific reasoning
    reason_parts = []

    if notes:
        reason_parts.append(notes[0])

    # Core pitch
    core_detail = []
    for s in skills[:12]:
        sname = s.get("name", "")
        if any(c in sname.lower() for c in CORE_SKILLS):
            core_detail.append(sname)
    if core_detail:
        reason_parts.append(f"Core IR/ML skills: {', '.join(core_detail[:4])}")

    # YOE and location
    reason_parts.append(
        f"{yoe:.1f}y exp; "
        + (f"based in {profile.get('location')}, {profile.get('country')}" if profile.get('location') else "location unknown")
        + (f"; notice {np_days}d" if np_days <= 60 else f"; notice {np_days}d (concern)")
    )

    # Behavioral note
    if last_active_days <= 30:
        reason_parts.append(f"Active recently ({last_active_days}d ago), resp rate {rr:.0%}")
    else:
        reason_parts.append(f"Last active {last_active_days}d ago — engagement risk")

    # Cap at 2 sentences
    reasoning = ". ".join(reason_parts[:2]) + "."
    if len(reasoning) > 250:
        reasoning = reasoning[:247] + "..."

    return round(normalized, 4), reasoning


def main():
    parser = argparse.ArgumentParser(description="Redrob Hackathon Ranker")
    parser.add_argument("--candidates", default="candidates.jsonl")
    parser.add_argument("--out", default="submission.csv")
    parser.add_argument("--top-n", type=int, default=100)
    args = parser.parse_args()

    print(f"Loading candidates from {args.candidates}...")
    candidates = []
    with open(args.candidates, "r", encoding="utf-8") as f:
        for i, line in enumerate(f):
            line = line.strip()
            if line:
                candidates.append(json.loads(line))
            if (i + 1) % 10000 == 0:
                print(f"  Loaded {i+1:,} candidates...")

    print(f"Loaded {len(candidates):,} candidates. Scoring...")

    scored = []
    for cand in candidates:
        s, reason = score_candidate(cand)
        scored.append((cand["candidate_id"], s, reason))

    # Sort by score descending; tie-break by candidate_id ascending
    scored.sort(key=lambda x: (-x[1], x[0]))

    top100 = scored[:args.top_n]

    print(f"Top {args.top_n} selected. Writing to {args.out}...")

    with open(args.out, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["candidate_id", "rank", "score", "reasoning"])
        for rank, (cid, sc, reason) in enumerate(top100, start=1):
            writer.writerow([cid, rank, f"{sc:.4f}", reason])

    print(f"Done. Top scores: {[round(x[1],4) for x in top100[:5]]}")
    print(f"Bottom score of top-100: {top100[-1][1]:.4f}")


if __name__ == "__main__":
    main()
