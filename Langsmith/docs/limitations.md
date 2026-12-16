# Remaining external limitations

The implementation supports live DeepSeek, Bailian, and LangSmith calls, but live account
verification, workspace endpoints, exact model names, regional embedding settings, trace
delivery, usage pricing, and feedback UI operations require user-supplied credentials and
account access.

The deterministic local index is suitable for code-level and ranking checks. Live embedding
dimensions and compatibility must be verified against the account-supported Bailian model.
