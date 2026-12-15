# Data sources and collection policy

| Source | Intended use | Access and caveats |
|---|---|---|
| SIRENE (INSEE/data.gouv.fr) | Legal units and establishments, bulk Parquet | Public data subject to diffusion restrictions; not a career URL registry |
| BODACC | Company events | Official public dataset; hiring signals are not job confirmation |
| Greenhouse, Lever, Ashby, SmartRecruiters, Recruitee | Published jobs | Public posting endpoints where allowed; employer IDs and coverage must be verified |
| TheirStack, Adzuna, Jooble | Job feeds and company enrichment | API keys, terms, quotas and costs require validation |
| Gmail | User-authorized job alert messages | Parse relevant labels only; do not store unrelated mail |
| France Travail, APEC, LinkedIn, HelloWork, Indeed, Free-Work, WTTJ | Job alerts, public search, allowed feeds | No assumption of unrestricted API or scraping; prefer alerts/official access |
| Firecrawl, Exa, Scrapy | Targeted site discovery/extraction | Respect terms, rate limits, robots and privacy; no access circumvention |

References for implementation discovery:
- https://www.data.gouv.fr/datasets/base-sirene-des-entreprises-et-de-leurs-etablissements-siren-siret
- https://developers.greenhouse.io/job-board.html
- https://github.com/lever/postings-api
- https://developers.smartrecruiters.com/docs/posting-api
- https://developer.adzuna.com/
- https://theirstack.com/
- https://docs.firecrawl.dev/

Record provider, policy, license, URL, retrieval time, source status, pagination cursor and freshness. Verify SIRENE schema and NAF classification version at import time. Validate counts and field mapping on a sample before national import. Never present registry entities as active recruiters without supporting evidence.

[Lever fixture contract, limits and pilot gates](LEVER.md). Live access remains disabled.
