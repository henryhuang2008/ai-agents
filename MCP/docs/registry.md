# MCP Registry feasibility

Checked against official documentation on 2026-12-13.

## Decision

The demo connects directly using `MCP_SERVER_URL` from `agent/.env` or the process
environment. Registry publication is deferred.

For a future public listing, create a manifest using a namespace you control and
a publicly reachable endpoint or published package.

FastMCP registers the two tools, and the client discovers them through MCP tools/list.
The official Registry is a server metadata catalog; it does not host or execute tools.

## Verified prerequisites for future publication

- Remote-only servers can publish metadata with a `remotes` entry and no package.
- For this project the corresponding remote transport is `streamable-http`, even
  though protocol responses use SSE. It is not the legacy `sse` transport.
- A remote endpoint must be publicly accessible. The current loopback address is
  suitable only for local development and must not be advertised as a public server.
- The publisher must authenticate and demonstrate control of the server namespace.
  GitHub-based naming uses a namespace such as `io.github.<owner>/<server>`.
- Server metadata includes the schema reference, name, description, version, and
  distribution details. Ownership and distribution details must be real, not placeholders.
- Package distribution is another option, but the package must be published to its
  package registry and meet the relevant verification requirements first.
- Publication uses the official mcp-publisher flow, rather than a pull request
  adding a server.json to the Registry repository.

The checked quickstart references the 2025-12-11 server metadata schema. Recheck
the current schema and publishing requirements if publication is pursued later.

## Sources

- [Official Registry repository](https://github.com/modelcontextprotocol/registry)
- [Official publishing quickstart](https://github.com/modelcontextprotocol/registry/blob/main/docs/modelcontextprotocol-io/quickstart.mdx)
- [Registry API and documentation](https://registry.modelcontextprotocol.io/docs)

No server was published, and no public endpoint was created.
