# Synthetic incident report: obsolete policy retrieval

## Symptom
A customer asks whether an old downgrade policy still applies. A legacy 2025 document
could be retrieved alongside or instead of the current 2026 billing policy.

## Relevant step
The query embedding/index search step can expose obsolete material. The application
must filter or penalize documents whose effective date or policy version is not current.

## Root cause
Similarity ranking alone does not encode policy currency. It needs policy-version and
effective-date metadata in the answer selection rule.

## Fix
The local index ranks 2025 content below current content for ordinary queries and
requires an explicit old-policy question to surface it as obsolete. Live verification
should repeat the practice exercise with account embedding data.

## Evaluation
The baseline run contains case-006 and case-020 for obsolete-policy behavior. Rerun
`scripts/run_evaluation.py` after policy or retrieval changes.
