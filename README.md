# JobRadar

A personal job-discovery dashboard and application tracker.

## Automatic job collection

JobRadar fetches public job postings from official applicant-tracking-system (ATS) feeds used by employers. Current provider adapters:
- Ashby public job-posting API
- Lever public postings API
- Greenhouse public Job Board API (add board tokens to `sources.json`)

The source registry is `sources.json`. It currently includes a starter set of company boards on Ashby and Lever. Unsupported career platforms (for example, some Workday-based sites) are not automatically crawled by this first version.

A GitHub Actions workflow runs every six hours and can also be started manually:
- Workflow: `.github/workflows/scrape-jobs.yml`
- Scraper: `scripts/scrape_jobs.py`
- Generated feed: `jobs.json`

The website reads `jobs.json` and refreshes its feed when opened and every five minutes while open. A newly generated `jobs.json` triggers a GitHub Pages redeployment.

## Matching rules

- Job families: Data Analyst, Data Scientist, AI/ML Engineer, GenAI/LLM/RAG, Applied AI Engineer and Applied Scientist.
- Includes full-time roles and internships.
- India roles and worldwide remote roles.
- Looks back over the most recent 48 hours.
- Filters explicit experience requirements above one year and senior/lead titles. Roles with unclear experience are retained but labelled for manual checking.
- No salary filter.
- Resume matching remains disabled until the user provides their final CV.

These are heuristic filters, not a guarantee that every listing meets a candidate's exact eligibility. Check each original employer posting before applying.

## Application tracking and privacy

Shortlisted / Applied / Interview / Rejected / Selected statuses and manually added entries are stored in the visitor's browser using local storage. They are not synced across devices. The public repository contains no resume or personal applicant information.

## Public links

- Website: https://neeraj40225.github.io/JobRadar/
- Repository: https://github.com/neeraj40225/JobRadar
