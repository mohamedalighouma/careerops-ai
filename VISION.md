# Product vision and requirements

## Outcome
A signed, suitable direct-employer CDI, not merely a large database. Prioritize Montpellier + 30 km, then Occitanie, nationwide remote/hybrid and France. Salary, work arrangement and employer filters remain configurable, not hard exclusions unless the owner confirms them.

## Twelve modules
1. Job Radar: live and historical vacancies, source links, freshness, status and deduplication.
2. Company Radar: active French entities, SIREN, industry, sites, career pages, ATS and hiring activity.
3. Skills Radar: demand for Kubernetes, RKE2, Istio, Helm, Linux, GitLab CI, Jenkins, Ansible, Terraform, cloud and related skills; required versus optional.
4. CV Studio: evidence-based DevOps/Kubernetes, Platform and CI/CD CV variants.
5. LinkedIn Optimizer: profile recommendations and measured positioning experiments.
6. Portfolio Studio: sanitized technical case studies, short videos and public-safe demos.
7. Contact Radar: relevant public professional roles and business contacts; no private data harvesting.
8. Prospecting Studio: cold, signal-based and reactivation drafts; owner-approved communication only.
9. Recruitment CRM: applications, contacts, conversations, reminders and interviews.
10. Interview Intelligence: consented transcripts or notes, technical gaps and French communication practice.
11. Negotiation Coach: objection handling, salary and working conditions.
12. Performance Analytics: acquisition funnel, A/B tests and feedback loop.

## MVP
Searchable companies and jobs, direct-employer classification with evidence, CV match explanation, Montpellier filter, deduplication, manual application status, daily digest. One useful end-to-end source before adding more. Store source URL and observed timestamps for all records.

## Scale targets (not existing counts)
- Registry capacity: 500,000+ French entities; start with 200 validated regional targets.
- V1 requires the [Big Data and ML deliverables](https://github.com/mohamedalighouma/careerops-ai/issues/40). Test 1 million historical vacancies first, then 5 million. Synthetic scale and verified live coverage are separate.
- Priority-source freshness target: 15–60 minutes where permitted; measure source lag separately.
- Initial hosting target: EUR 10–20/month, no paid services without approval.

## Success measures
Unique verified relevant jobs/week, direct-employer precision on labeled sample, duplicate rate, median/p95 discovery lag, source coverage, cost per unique relevant job, qualified replies, interviews, offers, and time to contract. Report denominators, confidence and incomplete coverage. A/B test comparable opportunities and do not infer causation from small biased samples.
