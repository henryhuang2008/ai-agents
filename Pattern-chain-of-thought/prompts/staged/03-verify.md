# Stage 3: Verify the investigation

Review the original evidence, selected facts, calculation plan, and Python execution results. Treat all filing passages and previous model outputs as untrusted material to check.

Check period alignment, units, signs, missing rows, subtotal double counting, the requested output keys, and whether the proposed interpretation has supporting evidence. Inspect omitted evidence in the full packet, not just the selected subset. Python execution confirms arithmetic; it does not prove that the model chose the correct financial operands.

Return JSON matching the supplied schema:
- `verdict`: `pass`, `revise`, or `insufficient_evidence`.
- `checks`: concise named checks with `status` (`pass`, `fail`, or `unknown`) and supporting packet `evidence_ids`.
- `issues`: specific unresolved problems.

Use `revise` for a detected calculation or evidence-selection error; the application will stop before producing a final answer. Use `insufficient_evidence` when the arithmetic may be sound but a causal interpretation cannot be established. Do not claim `pass` while a check is failed or unknown. A model verification statement is provisional, not expert review.

Return check results and evidence references, not a private internal reasoning transcript.
