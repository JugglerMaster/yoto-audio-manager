# MCP auth: static bearer token (not OAuth)

## Why

The MCP server lives on the NAS behind a static bearer token:
`Authorization: Bearer <MCP_BEARER_TOKEN>` on every request.

OAuth would look like this in OpenCode: discover the authorization server,
sign in with PKCE, run the flow in the browser, and then keep the token
valid through re-prompts and refreshes. Token lifetimes in those flows are
short — typically around an hour — so the ongoing failure mode is "the
token went stale and now a browser URL pops up to approve it." That renewal
churn is exactly the thing an owner-only tailnet deployment does not want:
this app has no third parties, so nothing should ever re-prompt on the
renewal path.

Contenders:

1. **Full OAuth (self-hosted FastMCP OAuth server, subclassing
   `OAuthProvider`)** — most machinery, but the FastMCP docs flag this as
   "an extremely advanced pattern that most users should avoid" and call it
   unsuitable for typical users. Built into it are PKCE, Dynamic Client
   Registration (DCR), client storage, consent screens, user management —
   each of which has its own security surface. A bearer token on a
   tailnet-only owner-only app cannot account for that machinery.
2. **Delegate to an external identity provider (OAuth proxy /
   `RemoteAuthProvider`, e.g. GitHub/Google/Auth0)** — brings in an app
   registration, outbound callbacks, and a third-party service that doesn't
   exist for this deployment. Also dismissed.
3. **Static bearer token** — chosen. No lifecycle: the token stays valid
   until it is deliberately rotated. No re-approval screens, no expiry, no
   external dependency.

The static bearer form fits this repo because it is a private, tailnet-only
service with no third parties. The reason the current design is
deliberately built around a static token is the renewal/re-prompt churn of
the expiring-token flow — not a lack of appetite to secure it.

### What OpenCode does with the static bearer form

- Global config (`~/.config/opencode/opencode.jsonc`) sets
  `oauth: false` for the `yoto` server and sends the dynamic
  `Authorization: Bearer {file:~/.config/opencode/yoto-mcp-token}` header.
- OpenCode has no sign-in flow for non-OAuth servers; the token file is
  simply read at config load and sent on each request.

## Rotation practice

Rotate deliberately, not continuously, and only on demand:

1. Regenerate `MCP_BEARER_TOKEN` on the NAS — overwrite the `.env` entry
   (and restart the app service).
2. Update `~/.config/opencode/yoto-mcp-token` locally with the new value
   (plain token, no prefix).
3. Confirm the connection still works (`opencode mcp list`).

Re-prompting, renewal, and expiry are all deliberately out of scope for a
private, owner-only tailnet app — the bearer token is the design.

## Consequences

- Tokens are not re-issued automatically; they stay valid until rotated.
- Any rotation event requires editing both sides (NAS `.env` + local token
  file) — this is intentional and deliberate, not something you rely on
  every day.
- If an expiring/prompting flow becomes the requirement (e.g. a shared
  library or a third party should be allowed), move to OAuth
  deliberately — FastMCP 4.x documents it, so it can be revisited with the
  same MCP server, but it is a deliberately considered, deliberate shift, not a
  default.
