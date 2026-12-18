# JobRadar

A personal job-search cockpit and application tracker.

Resume matching stays disabled until the user supplies their final CV.

## Deploy
This site is published from the repository root with GitHub Pages using the workflow in `.github/workflows/pages.yml`.

## Current features
- Search and filter jobs by keyword, role family, employment type, location and recency.
- Track jobs through Shortlisted, Applied, Interview, Rejected and Selected.
- Manually save opportunities with the rule that full-time roles must have fixed base above ₹15 LPA; internships have no stipend floor.
- Store job entries in the browser's local storage.

## Not yet connected
This is a static frontend. It does not fetch live jobs, crawl company career pages, calculate CV match percentages, or sync records across devices. Those capabilities need a backend, a data source and secure user authentication.

## Privacy
Do not place your CV or personal information in this public repository. Job entries are stored in each visitor's own browser and are not uploaded to GitHub.
