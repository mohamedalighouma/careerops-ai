# Offline vacancy retrieval

Local notes are masked at their original width during outer clause analysis and parsed separately. Mention offsets refer to the unmodified text.

A named preference in parentheses is local. A comma before an explicit new section heading ends the previous list. Ambiguous multi-skill preferences under mandatory headings require verification.

Separately marked comma clauses preserve individual requirements. Ambiguous mandatory wording and experience ranges require review.

Fractional durations and durations with ambiguous skill scope require manual verification. Professional experience alone cannot satisfy them.

Use match_profile for the bounded synthetic comparison. Supply trusted reviewer
decisions with SHA-256 of the UTF-8 CV revision, exact character offsets,
skill, evidence kind and approval. The reviewer owns experience type and
duration. Text matching alone cannot establish professional experience.
Changing the document invalidates approved spans. Keep references local.
The lower-level shortlist function expects validated claims.

Pass ConceptEncoder explicitly for offline bilingual cosine search. It
represents skill aliases and a small set of French and English terms as
binary indicators. Unknown terms contribute no concept match. This baseline
does not learn context. No model or network access is required.

Use synthetic plain-text vacancies and reviewed fixture claims only. Call `retrieve(query, jobs)` for exact token overlap. A caller may explicitly pass a trusted local encoder for cosine search. No model is bundled. The encoder must count special tokens, preserve the query and passage prefixes, and reject truncation. Never send text to a remote service.

The harness accepts at most 5,000 vacancies and a 4,096-character query. It skips withdrawn, inactive, unlinked or malformed postings before encoding. It splits lines into passages of at most 512 tokens, retaining the best positive cosine hit and original character offsets. A search exceeding 20,000 passage checks fails without returning a partial ranking. Each channel returns at most 100 unique IDs.

Pass the lexical IDs and semantic hit keys to `shortlist` with the current authorized vacancies and synthetic profile. Reciprocal ranks break rubric ties. Use reviewed_claims before passing any profile to this low-level API. Unknown mandatory conditions go to review. Inspect decision components, conflicts, skill references and remaining checks. Keep at most ten primary results and two per known employer by default.

## Reproducible checks

Run `python -m pytest -s -q tests/test_retrieval.py`. Each bilingual direction has 120 authored postings with 12 positives. Six use the literal query and six use translated equivalents. The encoder uses hand-coded concepts. Both directions produced the same scores.

| Channel | Recall@50 | Precision@10 | nDCG@10 |
| --- | ---: | ---: | ---: |
| Literal terms | 0.50 | 0.60 | 0.862 |
| Concept vectors | 1.00 | 1.00 | 1.000 |
| Reciprocal rank fusion | 1.00 | 1.00 | 1.000 |

With a deliberately incomplete test encoder in the separate three-posting RKE2 and Istio example, each channel finds one of two relevant jobs. Fusion retrieves both but puts a sales role first, lowering nDCG relative to literal search. Agreement is insufficient evidence of fit. A permission withdrawal after retrieval also removes the sales role at shortlist time.

These are deterministic wiring checks. Real ranking quality remains unknown. Compare PostgreSQL lexical retrieval and a reviewed multilingual model on independently judged bilingual queries before adoption. Keep model artifact, license, privacy and cost checks separate.

## PostgreSQL candidate search

Migration 0016 after gh17 adds public.normalize_title_v1 and a GIN expression index on job titles. Back up first and pause writers for the blocking index build. To roll back, stop readers and writers, downgrade to gh17 with the migration present, then revert the code and restore guard together.

The isolated Compose test adds 50,000 synthetic titles alongside five Lever fixtures. The RKE2 plan used the index and returned one row in 3.123 ms locally. This measures a single candidate query. Evidence filtering can require multiple batches, as verified with 501 ineligible candidates ahead of a valid Argo CD match. These timings do not measure end-to-end shortlist latency.
