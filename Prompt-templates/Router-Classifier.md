Your job is to route the incoming user request to the exact right destination: [OPTION_A, OPTION_B, OPTION_C].
Before choosing a destination, output your analysis inside <thinking> tags:
• User Intent: Summarize what the user actually wants in one sentence.
• Rule Check: Compare the intent against these routing rules:
	• Route to OPTION_A if [condition].
	• Route to OPTION_B if [condition].
	• Route to OPTION_C if [fallback/unclear condition].
• Edge Case Check: Note if the request overlaps two categories and which rule takes priority.
After closing the </thinking> tag, output only the exact destination name and nothing else.