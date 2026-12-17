# Machine learning for job search and market analysis

Validate listing, episode, employer, publication date and area across all known records for a vacancy before discarding late values. Conflicts prevent the vacancy contributing a usable counter.

A vacancy known by the target checkpoint counts in the population even if its own counter arrived late. Use only its on-time observations for ranking. Omit rejected target counts and timestamps from the API.

## Observed competition and interest (#35)

Accept at most 10,000 synthetic history records per comparison. Match channel, counter definition and revision, role, seniority, contract, remote eligibility, seat count and repost status. Compare 24, 72 and 168 hours from publication using only observations measured within the preceding hour and available by the checkpoint. A rating expires one hour later. Keep submissions separate from views, starts and clicks. Exclude ambiguous vacancy histories. No applicant identities or personal probabilities.

Try the previous 90 then 180 days in the target area. Montpellier can widen to Occitanie. Keep France separate. Require 30 usable vacancies across five employers. Compute 100 times the count below plus half the ties, divided by usable vacancies. Ranks below 25 are low, above 75 high, otherwise moderate. If bounds, missing counters or removing one employer could change the band, abstain. Usable coverage counts comparable observations, not just disclosed numbers. Thresholds are provisional. No forecast until permitted later-period labels, grouped reposts, held-out employers and false-low, calibration and drift evaluation are available.

The #33 fixture baseline uses euro-v1 clause spans and a frozen comparison sample. See frontend/README.md for scope, minimum counts and scenario arithmetic. A fixed gross annual filter cannot assume payment count, net conversion or client-to-supplier equivalence. Cohort medians describe disclosed synthetic observations only. Inference remains disabled pending independent later-window evaluation.

Proposed engineering design · 2026-12-15 · [Backlog](../../BACKLOG.md) · [Acquisition and capacity](JOB_ACQUISITION_ENGINE.md) · [AI provider boundary](ARCHITECTURE_V1.md#ai-provider-boundary)

## What the user should get

Start with ten distinct, recent, explainable opportunities. Prioritize direct employers around Montpellier and provide a separate France-wide view. Support French and English titles, including ingénieur de production, ingénieur plateforme, cloud infrastructure, DevOps and SRE. A related title alone is weak evidence. Check actual duties and constraints.

For each result show the original link, last verification, employer evidence, required skills covered, genuine gaps, missing information and one useful next step. Keep an option to inspect uncertain results and correct labels. Optimize for worthwhile opportunities found per review session. Measure interviews separately over longer periods.

**Illustrative result using invented data**

> Ingénieur plateforme · Montpellier · hybrid, required office days unknown  
> The advert requires Kubernetes, Helm, Linux and Terraform. The synthetic profile documents the first three. Terraform is unverified. Argo CD is optional. The employer's own verified board links to the application. Salary is undisclosed.  
> Next action — check office attendance and confirm whether Terraform is mandatory before prioritizing the application.

A skill absent from the profile is unknown. A score of 80/100 means ranking points under a named rubric. Do not display it as an 80% interview chance.

## First delivery — salary and TJM intelligence

[CO-019](https://github.com/mohamedalighouma/careerops-ai/issues/33) answers three questions for each vacancy. What did the employer publish? What do comparable postings disclose? What should I ask the recruiter? Keep these answers visually separate. Offer pay analysis without uploading a CV.

### The offer card

| Line | Example using invented amounts |
| --- | --- |
| Advertised CDI | €48,000–54,000 gross fixed per year. Bonus up to 5% shown separately |
| User's private target | €55,000 fixed, €1,000 above the published ceiling. Ask about flexibility |
| Freelance alternative | €475–525/day, VAT basis and recipient unconfirmed. Verify both before comparison |
| Market estimate | Withheld until each cohort passes the evidence checks |
| Negotiation prompt | « Le montant annoncé correspond-il au fixe brut annuel hors variable, ou au package global ? » |
| Rate prompt | « Le TJM indiqué est-il le montant HT que je facture, hors marge intermédiaire et frais de déplacement ? » |

Include source link, last verification, terms quoted where allowed, role scope, seniority, office days, on-call expectations, contract length, payment terms and comparable vacancies. Support sorting by disclosed minimum, target overlap and reliability. Keep unknown compensation searchable. Never claim a hidden employer budget.

### Normalize compensation evidence

Each observation references vacancy version, source, extracted span or permitted reference, observed and published timestamps, language, currency, unit, lower and upper amounts, bound type, gross/net, VAT basis, payer, recipient, fixed/variable basis, payment count, full-time fraction, contract type, evidence class and parser version. Store amounts in integer minor units with currency, original units and conversion provenance. A vacancy may have multiple offers. Never overwrite employer terms with a prediction.

| Example text | Expected handling |
| --- | --- |
| 48–55 k€ brut annuel fixe + 10 % variable | €48k–55k gross fixed. Keep conditional variable separate |
| 4 000 € brut mensuel sur 13 mois | €52k annual if 13 equal guaranteed payments are explicit |
| 52 k€ annuels sur 13 mois | €52k annual. Do not add a thirteenth payment again |
| Dès 45 k€ or jusqu’à 55 k€ | Lower or upper bound only. Never fill the missing end |
| 450 à 520 € HT/j freelance | €450–520 daily excluding VAT. Verify whether supplier rate or client budget |
| CDI 50–55 k€ ou mission 500 €/j | Two alternatives, linked to one vacancy, each in its own cohort |
| 450 €/j confirmé, 550 €/j senior | Two seniority-specific points. Never pool into a single range |
| 60 k€ package, 5 k€ prime possible | Fixed amount unknown until the package breakdown is explicit |
| Selon profil, estimation de la plateforme, frais, budget projet | Unknown, third-party estimate or excluded monetary context as applicable |

Handle narrow spaces, decimal commas, shared suffixes, French and English dates and currencies. Exclude expenses, referral bonuses, turnover and training budgets. Flag inconsistent amounts across sources. Do not interpret contractor turnover, client billing, portage gross salary or net take-home as interchangeable. Preserve unknown VAT or gross status. Do not assume a workday length or number of paid months.

### Comparable market baseline

1. Select the most recent eligible version per canonical vacancy as of the query date. Deduplicate cross-postings and avoid overweighting long-running listings. Count unique hiring entities separately from recruiters. Group repeated anonymous client campaigns conservatively.
2. Keep separate populations for advertised CDI gross fixed annual pay, total package, freelance supplier TJM excluding VAT, client budget and voluntarily reported actual rates. Exclude third-party predictions from labels. Do not train on the system's own estimates.
3. Match role family, experience band, responsibility, contract, location and remote eligibility. Start with Montpellier +30 km over 90 days. If sparse, try 180 days, then Occitanie. Offer a separately labeled France-wide remote comparison. Show every relaxation and never silently substitute Paris for Montpellier.
4. Proposed initial display rule per cohort: at least 20 eligible disclosed vacancies and five independent employers. Below that, show examples and counts without a personalized estimate. These thresholds are product safeguards, not statistical guarantees. Report top-employer concentration and compare employer-balanced estimates.
5. Show sample period, total eligible vacancies, disclosed count, disclosure share, usable count, median advertised low and high, and P25/P50/P75 of two-sided band midpoints. Single amounts are point bands. Count open bounds separately. Midpoints describe adverts and cannot demonstrate accepted pay. Suppress stale or highly unstable estimates. Explain that undisclosed roles may have a different pay distribution.
6. Compare like terms. A target below the stated minimum, inside the range or above the maximum gets a factual label. A one-sided bound may only resolve one direction. Provide negotiable levers such as remote days, review date, on-call compensation, travel, duration and guaranteed volume. Do not invent a private minimum or send an offer.

### Private calculator

For a fixed salary show annual gross and payment cadence. Show variable at zero, target and maximum only where documented. For freelance show turnover = supplier rate × billable days. Make unpaid gaps, expenses, holidays, intermediary fees and portage fees editable and carry their bases explicitly. Never deduct a fee already reflected in the supplier rate. Avoid comparing turnover directly to salary. Do not estimate take-home without verified status-specific assumptions and current authorized calculation rules.

| Illustrative supplier TJM excluding VAT | 160 days | 180 days | 200 days |
| --- | ---: | ---: | ---: |
| €450 | €72,000 | €81,000 | €90,000 |
| €500 | €80,000 | €90,000 | €100,000 |
| €550 | €88,000 | €99,000 | €110,000 |

If the user enters a target annual turnover, divide by positive billable days to show the required supplier TJM. Reject missing or zero denominators. If an intermediary quotes a 10% margin on a €550 client price, the implied supplier price is €495. A 10% markup on supplier cost instead gives €550 / 1.10 = €500. Apply neither interpretation without explicit terms.

### Prediction and validation

- Train separate salary and TJM models. Predict disclosed band midpoints or endpoints, with the target named. Begin with comparable medians and regularized regression. Evaluate gradient-boosted quantile regressors for P10, P50 and P90 only when data permits. Validate monotonic bounds. Exclude censored labels from midpoint training and track their frequency.
- Use only pre-decision role features such as region, role scope, seniority, contract duration, technology requirements, on-call and office attendance. Mask monetary text, derived estimates, salary filters and later outcomes from predictors. Exclude personal identity, prior pay, protected attributes and private negotiation thresholds.
- Test on a later period with duplicate families confined to one partition. Also hold out entire employers. Compare median absolute error in €/year or €/day, signed bias, quantile loss, width and empirical coverage of the proposed 80% interval. Evaluate Montpellier, wider France, remote, direct and intermediary segments separately.
- Promote a model only after it beats the same-cohort baseline on held-out data with stable uncertainty and no material local regression. Publish test counts and employer-clustered uncertainty. If evidence is weak, retain the baseline or withhold the estimate. Never describe a predicted range as a guaranteed offer.
- Show a dated chart of weekly disclosed pay and counts with consistent cohort filters. Alert on newly published rates meeting private preferences. Treat apparent skill premiums as associations subject to seniority and regional differences. Never promise that a certificate causes a raise.

## Decision boundaries and data flow

```mermaid
flowchart TD
    A["Committed version and outbox event"] --> B["Eligibility and permitted fields"]
    B --> C["Skill and employer evidence"]
    B --> D["Versioned job embeddings"]
    C --> E["Active vacancy search"]
    D --> E
    P["Private verified profile and preferences"] --> E
    E --> F["Rank, diversify and explain"]
    F --> G["Review shortlist"]
    G --> H["Explicit feedback and outcomes"]
    H --> I["Offline evaluation"]
    I --> J["Reviewed model release"]
    J --> F
    C --> K["Aggregated skills and pay trends"]
```

Acquisition owns source permissions, budgets and successful scan accounting. Jobs owns identifiers, status, timestamps and closure. ML proposes evidence, associations and rankings. It cannot change source access, reopen jobs, merge uncertain identities, claim credentials, send messages or apply. Recheck active status and permissions when serving results.

### Preserve the 5,000 observations/hour target

- Consume committed outbox events asynchronously. Never wait for a model inside the collection transaction. Keep a bounded, retryable queue, dead-letter failed records with sanitized reasons and expose oldest pending age.
- Compute an input hash from permitted normalized fields. Key a job feature by job version, input hash, language, pipeline and model revision. Skip unchanged inputs. Cache reusable job features separately from private profile scores. Recompute affected rankings on profile or preference edits.
- Give new and changed active jobs priority over historical backfills. Remove closed jobs from retrieval immediately. Under pressure fall back to lexical search and existing evidence. Report stale features visibly.
- At 5,000 observations/hour, a hypothetical 10% changed input rate gives 500 candidate feature updates/hour before deduplication. A cold start can require all 5,000. Three chunks per changed listing would produce 1,500 or 15,000 encodings/hour respectively. Benchmark both cases and report actual tokens, chunks, hardware and throughput.
- Test collection with ML off, on, slow and unavailable under the same seed. Each run must preserve the [hourly gate](JOB_ACQUISITION_ENGINE.md#acceptance-and-evidence). Time from commit to searchable result and time to enriched result are separate metrics.

## Model roadmap

| Decision | Start with | Candidate improvement | Evaluation and failure behavior |
| --- | --- | --- | --- |
| Is this the same vacancy? | Source ID, verified requisition and canonical URL | Text similarity plus employer, location and date features | Pair precision, recall and false merges. Send ambiguous pairs for review |
| Who is recruiting? | Verified company, board ownership and wording | Character/word TF-IDF with logistic regression | Per-class precision and recall, confusion matrix, abstention. Preserve unknown |
| Which skills are required? | Bilingual phrases, section headings and negation | Span classifier with context | Strict span F1 and requirement classification by language. Preserve evidence |
| Which opportunities fit? | Hard preferences, text search and weighted rubric | Multilingual retrieval followed by reranking | Recall@50, Precision@10 and nDCG@10. Keep rule fallback |
| Which skill would unlock more roles? | Count distinct near-miss vacancies | Scenario analysis over skill combinations | Incremental eligible jobs by region, employer and time window |
| What pay is typical? | Published pay bands by comparable cohort | Quantile regression with uncertainty bands | Median absolute error, interval coverage and disclosure rate |
| Which companies may publish soon? | Recency and historical posting rate | Time-to-event model or regularized classifier | Forward validation, precision among top alerts, calibration and source coverage |
| Which source deserves an earlier check? | Current weighted scheduler | Estimate useful changes per permitted request in shadow mode | Freshness per request, missed changes and starvation by tier. Scheduler retains full control |
| Which applications led to interviews? | Counts by comparable cohort and outcome window | Calibrated classifier only after adequate independent outcomes | Reliability, Brier score and baseline comparison. Withhold scores when uncertain |

### Employer identity and duplicate handling

Keep employer type separate from posting channel. A consulting company can advertise directly for its own team. A recruiter may advertise for an unnamed client. Record direct employer, ESN, intermediary or unknown alongside channel, named client if disclosed, confidence and supporting text. Do not infer direct-client status from a company domain alone.

Generate duplicate candidates within plausible blocks such as employer, geography and role family. Include a separate pass for remote jobs and bilingual titles. A common job description may represent multiple headcounts. Distinct requisitions, conflicting locations and reposts are hard negatives. Preserve every source alias and count a verified cross-post only once in the shortlist and market statistics.

### Skill extraction and normalization

1. Detect language by section and sanitize markup. Segment responsibilities, requirements, benefits and company boilerplate.
2. Maintain a versioned bilingual alias dictionary. Map K8s to Kubernetes and CI/CD variants together. Keep RKE2 as a Kubernetes distribution and EKS as a specific service. Related experience is partial evidence. Never silently infer service-specific expertise.
3. Extract skill, requirement level, explicit years where present, negation, evidence offsets and extractor revision. Handle “indispensable”, “serait un plus”, “ou équivalent”, “non requis”, “must have” and “nice to have”. Keep alternative skill groups together.
4. Use [ESCO](https://esco.ec.europa.eu/en/use-esco) as a candidate multilingual occupation and skill vocabulary. Preserve local technical aliases and record taxonomy version, provenance and reuse conditions.
5. Link a skill to verified profile evidence only. Keep planned certifications, practice labs, professional use and achieved certifications distinct. Allow the user to correct, remove and export evidence.

## Ranking design

### Baseline with no training data

Apply explicit hard constraints first. A known conflict excludes the posting from the primary list and explains why. Missing information gets a visible verification flag. Never silently treat an undisclosed salary as zero or a missing remote policy as on-site.

| Preference | Starting weight | Evidence |
| --- | ---: | --- |
| Required skill coverage | 40 | Matched required groups divided by explicit required groups |
| Duties and role family | 20 | Rubric for responsibilities and verified relevant work |
| Location and working arrangement | 15 | Confirmed commute or remote compatibility |
| Employer preference | 10 | Verified recruiting relationship |
| Optional skill coverage | 5 | Matched preferred groups divided by explicit preferred groups |
| Seniority and contract | 5 | Stated level and contract against preferences |
| Freshness | 5 | Reliable publication date, with first sighting labeled separately |

Proposed weights are tunable. Each known component has value 0–1. Use 0.5 for an entirely unknown component and show the total weight of known components as evidence coverage. For an explicit requirement, award points only for verified matches and label the remainder unknown or contradicted. If a must-have is unresolved, require verification even for a high score. Route records with less than 60 known weight points to a separate review lane pending evaluation.

Example with four required skills, three verified, duties 1, location unknown, employer 1, optional coverage 0, seniority 1 and freshness 1 gives 30 + 20 + 7.5 + 10 + 0 + 5 + 5 = **77.5/100**, with **85/100** evidence coverage. The user can see exactly which evidence would change that score.

### Semantic search and reranking

1. Search active jobs with PostgreSQL full-text search and normalized synonyms. Keep a lexical baseline for exact technical terms such as CKS, RKE2 and Istio.
2. Evaluate [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) locally after artifact and license review. Use query and passage prefixes, split long text by meaningful sections within the 512-token limit, and store the chunk boundaries. Test French queries against English postings and vice versa.
3. Retrieve the top 100 lexical and top 100 semantic matches. Union by canonical vacancy. Try reciprocal rank fusion with sum of 1/(60 + rank), starting at rank 1 and giving absent items zero contribution. Compare to lexical-only and semantic-only retrieval.
4. Apply the evidence rubric to retrieved candidates. Optionally compare a [cross-encoder reranker](https://www.sbert.net/examples/sentence_transformer/applications/retrieve_rerank/README.html) on the top 30. Measure latency and ranking gains before adoption. Keep exact technology, mandatory conditions and source evidence visible.
5. Limit repeated companies in the first ten by default, allow expanding them and reserve a discovery lane for adjacent roles. Evaluate quality before and after diversification. Show fewer than ten when evidence is insufficient.

Start with exact vector search on a small eligible corpus. Evaluate [pgvector](https://github.com/pgvector/pgvector) indexing only after measuring latency and recall under actual filters. At 384 float32 dimensions one vector uses 1,536 raw bytes. Five million single vectors would use 7.68 GB decimal before IDs, indexes, replicas and chunking. Index active jobs first and keep permitted historical features offline.

## Learning from feedback and market history

- Capture explicit ratings such as relevant, wrong location, wrong employer type, wrong salary or duplicate. Keep views, applications, replies, interviews and offers as separate dated events. A listing never displayed is unlabeled. A pending application is not a rejection.
- For skills analysis, recompute how many previously ineligible vacancies would satisfy all other known constraints if one skill were verified. Count each vacancy once, display the supporting listings and separate skills that must be learned together.
- For company alerts, predict a precisely defined event such as a new verified platform vacancy observed within 30 days. Exclude source outages from negative labels. Compare to a recent-posting baseline. A public posting does not prove a hire.
- For response analytics, define the outcome window before training. Only include applications that reached that window. Compare counts and uncertainty by channel, role and application version. Selection bias limits causal claims. A large jobs database cannot replace a person's labeled application outcomes.

## Implementation and release checklist

1. **CO-019** — deliver the salary and TJM parser, comparison card, source evidence and scenario tests first. Test reported, estimated and unknown amounts together. Use synthetic data with no external calls.
2. **CO-007 and CO-008** — add employer and bilingual skill evidence and a deterministic rubric. For CO-009 show the top ten with filters, evidence, salary and corrections. Create a blinded, independently labeled relevance set covering both languages, geography, employer type, sparse data and hard negatives.
3. **Offline experiment** — compare lexical, embedding and hybrid rankings on the same held-out queries. Report relevant items retrieved out of all judged relevant items, useful results among ten, rank quality, no-result rate and p95 latency. Use later dates and separate duplicate families. Keep the final test set untouched during tuning.
4. **CO-012 and CO-013** — add private outcomes and skill-gap recommendations after consent. Store feedback separately from public market data. Require confirmation for all outbound actions.
5. **Controlled release** — record dataset snapshot, rights, code and model revisions, seed, preprocessing, thresholds, resource use and subgroup metrics. Validate artifacts and pin dependencies before loading. Run challengers in shadow mode. Roll back via feature flag to the last approved model or deterministic baseline. No automatic retraining or promotion.
6. **Monitor** — track input drift, missing pay, unusually wide ranges, duplicate leakage, model failures, queue age, ranking quality and corrections by region and language. Suppress stale predictions after policy or schema changes. Delete affected features, vectors and caches when source records or profile consent are withdrawn. Assess whether affected models require retirement or retraining.

No private profiles, salaries, CVs, real messages or model artifacts belong in Git. Keep private data local by default. Use synthetic examples in CI. Treat descriptions as untrusted text. External APIs, model downloads, deployment and live pilots remain subject to project controls.

### Technical references

- [Scikit-learn validation strategies](https://scikit-learn.org/stable/modules/cross_validation.html) for grouped and temporal evaluation.
- [Probability calibration](https://scikit-learn.org/stable/modules/calibration.html) for reliability checks before showing outcome probabilities.
- [Operational controls](OPERATIONS.md) and [testing requirements](QUALITY_AND_CI.md).
