// Configuration templates for connecting external agents (Codex, Claude Desktop, etc.)
// to the Sage MCP Server.
//
// The templates include a literal placeholder token `<PASTE-YOUR-KEY-HERE>`.
// At copy time, the frontend substitutes the real plaintext key (held in memory
// only, in the Pinia store).
//
// The MCP URL is NOT baked into the template — it comes from `GET /sage-mcp/config`
// at render time. This avoids hardcoding production URLs into the bundle and
// keeps the template reusable across local dev / staging / prod.

export const PLACEHOLDER_TOKEN = '<PASTE-YOUR-KEY-HERE>'

export type ClientFormat = 'codex' | 'claude_desktop' | 'json' | 'python'

export interface ConfigTemplate {
  format: ClientFormat
  label: string
  /** Render the snippet given the live MCP URL. The plaintext key is
   *  injected into the template via the second parameter. */
  render: (mcpUrl: string, apiKey: string) => string
}

export const CONFIG_TEMPLATES: ConfigTemplate[] = [
  {
    format: 'codex',
    label: 'Codex',
    render: (mcpUrl, apiKey) => `[mcp_servers.sage]
url = "${mcpUrl}"
http_headers = { Authorization = "Bearer ${apiKey}" }
`,
  },
  {
    format: 'claude_desktop',
    label: 'Claude Desktop',
    render: (mcpUrl, apiKey) => JSON.stringify(
      {
        mcpServers: {
          sage: {
            type: 'http',
            url: mcpUrl,
            headers: {
              Authorization: `Bearer ${apiKey}`,
            },
          },
        },
      },
      null,
      2,
    ) + '\n',
  },
]
