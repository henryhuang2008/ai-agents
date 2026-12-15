# Shared infrastructure

| Folder | Function |
| --- | --- |
| `deepseek/` | Provider configuration and model client creation for LLM-dependent workflows. |
| `persistence/` | Storage access, transaction boundaries, durable continuation records, and framework checkpoint setup. |

Keep business decisions in the feature folders. Keep common persistence access independent of provider setup and load framework checkpoint integrations only for the framework workflow.

Backend composition and configuration wiring belong in `app/`; browser pages and assets belong in `web/`.

See the [project structure](../../../docs/project-structure.md) for the complete layout. This folder currently contains documentation and placeholders only.
