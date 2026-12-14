# Stage 2: Specify reproducible calculations

Build a calculation plan using the selected source facts. Return JSON matching the supplied schema, with `calculations` and concise `notes`.

Each calculation has a unique `key`, an `operation`, and `operands`:
- `sum`: add the referenced values; one operand copies a source value.
- `subtract`: first operand minus all remaining operands.
- `max_abs`: return the signed value with the largest absolute magnitude.

Operands must be exact fact IDs from `selected_facts` or keys of earlier calculations. Numeric literals, arbitrary code, unknown IDs, and forward references are forbidden. The application will resolve the references and execute the plan in Python; do not supply invented results.

Include a calculation for each `required_value_key`. Additional intermediate keys are allowed. For a largest-driver question, calculate changes for every relevant individual adjustment before applying `max_abs`; exclude income and cash-flow totals from that comparison. For reconciliation, sum the adjustment rows without also counting their subtotal. Preserve the actual residual, including source rounding differences.

When `required_value_keys` is an empty array, return an empty calculation list. When it is `null`, this is a custom question: determine which numeric quantities the question asks for and give each calculation a descriptive key. All calculation keys in this mode become final numeric output keys. If the question asks for no numeric quantities, return an empty calculation list. Keep the plan within the supplied calculation limit. Return only the public calculation plan and concise notes.
