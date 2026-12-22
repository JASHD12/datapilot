# ADR 6 · A read-only MCP endpoint on the public API

- **Status:** accepted, 2026-12-21 (owner decision "Live AI model: both", `docs/DECISIONS.md`)

## Context

Visitors who build with AI clients want to call the study tools from their own client. The Model Context Protocol (MCP)
is the usual way to do that. The API already has typed tools, slots and limits for each visitor.

## Decision

- `/mcp` runs in the same process, over streamable HTTP without sessions and with JSON responses. The SDK is `mcp` 2.x, the
  one new runtime dependency; it adds 12 packages to `requirements.lock` and changes none.
- **Tools:** the six study tools, order scoring and, when the SQL sandbox is on, `query_tables`. All are marked read-only.
- **Same rules as the API.** A call builds the same validated `Plan`, takes one of the two analyst slots or waits in the same
  queue, and `query_tables` uses the sandbox's own slot. Each visitor has the question route's rate limit for all messages
  and the SQL rate limit for `query_tables`. The counters are separate from those of the HTTP routes.
- **The client's model chooses the tool.** No model runs here, so the endpoint costs nothing for each call. The question
  blocklist does not apply, because the tools take typed arguments and return only published data.
- **Origin check.** Browsers may call from the site, the Space and localhost. The host name is checked only without a trusted
  proxy in front; the Space's proxy already routes by host name.
- **Privacy.** Arguments are not logged or counted. `datapilot_mcp_calls_total` holds the tool and the outcome.
- **Switch.** `DATAPILOT_MCP` is off in the code and on in the image, so a Space variable can turn it off. Then the page hides
  the demo.

## Consequences

- An answer from a client is written by that client's model. The server sends the limits of the study with its instructions
  and results, but it cannot make a client repeat them.
- A client that opens many sessions gets 429 like any other visitor.
- A new major version of the SDK needs a deliberate change, because the version range excludes it.

## Checks

`tests/test_mcp.py` uses the SDK's own client against a real server, and covers validation, limits, origins and privacy.
The release smoke test lists the tools.
