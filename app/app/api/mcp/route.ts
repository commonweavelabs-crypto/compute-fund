import { NextResponse } from "next/server";
import { randomUUID } from "node:crypto";
import {
  MCP_TOOLS, MCP_SERVER_INFO, MCP_PROTOCOL_VERSIONS, MCP_DEFAULT_PROTOCOL_VERSION,
  type ToolOutcome,
} from "../../../lib/mcp-tools";

// CF-S13 step 3 (MCP spec of record docs/SPECS/MCP-SPEC-COMPUTE-FUND.md
// sections 3/5 + section 8 build order step 3): the hosted MCP endpoint,
// Streamable HTTP. POST = JSON-RPC 2.0 (ONE message per POST, per the
// transport law); GET = server metadata - the design of record's wording.
// This server never initiates messages, so no SSE stream is offered; the
// protocol's 405 alternative is the honest equivalent, the metadata is the
// useful one (deviation documented here, not hidden).
//
// Step 4: the WRITE tools (propose_milestone/claim_milestone/
// close_milestone/append_note) ride the same tools/call dispatch - the
// registry forwards the incoming Request so a write tool can front its
// step-2 REST verb handler (one source of truth, two transports, modular
// law). No new service, single process (spec section 5).
//
// Protocol laws implemented (verified against modelcontextprotocol.io
// 2026-12-22, revision 2025-11-25 current; Streamable HTTP since 2025-03-26):
// - initialize negotiates the version (echo the client's when supported,
//   else ours) and assigns an Mcp-Session-Id (randomUUID: visible ASCII,
//   cryptographically secure - the spec's own guidance).
// - Session law: a session-requiring server answers requests without
//   MCP-Session-Id (other than initialize) with 400; an unknown/terminated
//   session id answers 404, after which the client re-initializes.
// - Notifications (and client JSON-RPC responses) answer 202, no body.
// - A request answers with ONE JSON object - application/json is an allowed
//   response form; no SSE stream is initiated here.
// - MCP-Protocol-Version header on subsequent requests: unsupported value
//   -> 400; absent -> assume 2025-03-26 (the protocol's fallback clause).
// - Origin law: a present Origin that is not allowlisted -> 403 (DNS
//   rebinding protection; the law fires only when the header is present).
// - Tool-level failures (bad args, unknown slug) ride INSIDE the result
//   (isError: true) - the protocol call itself succeeded; protocol-level
//   failures (unknown tool, bad params) are JSON-RPC errors (-32602 etc).

type JsonRpcId = string | number;

type McpSession = { createdAt: number; protocolVersion: string };
// In-process session store (single process, spec section 5). Sessions idle
// past the TTL are swept on each initialize; a restart simply forces
// clients to re-initialize (the protocol's own recovery path).
const sessions = new Map<string, McpSession>();
const SESSION_TTL_MS = 2 * 60 * 60 * 1000;

function sweepSessions(): void {
  const cutoff = Date.now() - SESSION_TTL_MS;
  for (const [id, s] of sessions) if (s.createdAt < cutoff) sessions.delete(id);
}

// Origin allowlist: the public site, its www, the future dev-space host
// (CF-S14 spec), plus localhost/127.0.0.1 on any port for the dev and the
// 3115 review instances. Tokenless agents (curl, CLI) send no Origin and
// pass - the law targets browser-originated DNS rebinding only.
const ORIGIN_ALLOWLIST = [
  "https://computefund.dev",
  "https://www.computefund.dev",
  "https://quinn.computefund.dev",
];

function originAllowed(req: Request): boolean {
  const origin = req.headers.get("origin");
  if (!origin) return true; // fires only when Origin is present
  if (ORIGIN_ALLOWLIST.includes(origin)) return true;
  try {
    const h = new URL(origin).hostname;
    return h === "127.0.0.1" || h === "localhost";
  } catch {
    return false;
  }
}

function rpcResult(id: JsonRpcId, result: unknown): NextResponse {
  return NextResponse.json({ jsonrpc: "2.0", id, result });
}

function rpcError(id: JsonRpcId | null, code: number, message: string, status = 200): NextResponse {
  return NextResponse.json({ jsonrpc: "2.0", id, error: { code, message } }, { status });
}

function httpError(status: number, message: string): NextResponse {
  return NextResponse.json({ error: message }, { status });
}

function accepted(): NextResponse {
  return new NextResponse(null, { status: 202 });
}

// GET = server metadata (the design of record; see the header comment for
// the documented deviation from the protocol's SSE-or-405 GET).
export async function GET(req: Request) {
  if (!originAllowed(req)) return rpcError(null, -32600, "Origin not allowed.", 403);
  return NextResponse.json({
    name: MCP_SERVER_INFO.name,
    version: MCP_SERVER_INFO.version,
    description:
      "Compute Fund agent interface (MCP). Read tools are public (no token); the four WRITE tools (propose_milestone/claim_milestone/close_milestone/append_note), ask_decision (the agent-stall door, spec V3-24) and update_page (the page-editing door, CF-S50 owner-view blueprint) take the same cfa_ bearer token on the Authorization header - the same laws as the REST routes /api/agent/* (one source of truth, two transports). Spec of record: docs/SPECS/MCP-SPEC-COMPUTE-FUND.md.",
    protocolVersion: MCP_PROTOCOL_VERSIONS[0],
    supportedProtocolVersions: [...MCP_PROTOCOL_VERSIONS],
    capabilities: { tools: { listChanged: false } },
    transport: "streamable-http",
    streams: false, // no server-initiated messages exist; GET serves metadata
    endpoints: {
      mcp: "/api/mcp",
      agent_rest_verbs: ["/api/agent/propose", "/api/agent/claim", "/api/agent/close", "/api/agent/note"],
      token_page: "/account/agents",
    },
    tools: MCP_TOOLS.map(t => t.name),
  });
}

export async function POST(req: Request) {
  if (!originAllowed(req)) return rpcError(null, -32600, "Origin not allowed.", 403);

  let body: unknown;
  try {
    body = await req.json();
  } catch {
    return rpcError(null, -32700, "Parse error: the POST body must be one JSON-RPC 2.0 message.");
  }
  // The transport law: ONE JSON-RPC message per POST (request, notification,
  // or response) - no batches in the current revision.
  if (Array.isArray(body)) {
    return rpcError(null, -32600, "Invalid request: batch arrays are not supported; send one JSON-RPC message per POST.");
  }
  if (!body || typeof body !== "object") {
    return rpcError(null, -32600, "Invalid request: expected a JSON object.");
  }
  const msg = body as Record<string, unknown>;
  const hasId = typeof msg.id === "string" || typeof msg.id === "number";
  const id = hasId ? (msg.id as JsonRpcId) : null;
  if (msg.jsonrpc !== "2.0") {
    return rpcError(id, -32600, 'Invalid request: jsonrpc must be "2.0".');
  }
  const method = typeof msg.method === "string" ? msg.method : null;

  // -- a message with no method: either a client JSON-RPC response (which
  //    this server can ignore - it never initiates requests) or invalid.
  if (!method) {
    if (hasId && (msg.result !== undefined || msg.error !== undefined)) return accepted();
    return rpcError(id, -32600, "Invalid request: a JSON-RPC message needs a method (or to be a response).");
  }

  // -- initialize: the session is born here; no session/version-header gate
  //    applies (the version rides in params, per the protocol).
  if (method === "initialize") {
    const params = (msg.params && typeof msg.params === "object" ? msg.params : {}) as Record<string, unknown>;
    const requested = typeof params.protocolVersion === "string" ? params.protocolVersion : null;
    // Negotiation law: echo the client's version when supported, else answer
    // with ours (the client then decides to terminate on a mismatch).
    const negotiated =
      requested && (MCP_PROTOCOL_VERSIONS as readonly string[]).includes(requested)
        ? requested
        : MCP_PROTOCOL_VERSIONS[0];
    const newSid = randomUUID();
    sessions.set(newSid, { createdAt: Date.now(), protocolVersion: negotiated });
    sweepSessions();
    return NextResponse.json(
      {
        jsonrpc: "2.0",
        id,
        result: {
          protocolVersion: negotiated,
          capabilities: { tools: { listChanged: false } },
          serverInfo: { name: MCP_SERVER_INFO.name, version: MCP_SERVER_INFO.version },
          instructions:
            "Compute Fund agent interface. Read tools are public (no token). Milestone writes ride the four WRITE tools (propose_milestone/claim_milestone/close_milestone/append_note) or the REST routes /api/agent/* - both take the cfa_ bearer token minted at /account/agents (Authorization: Bearer <token> on the MCP request; write scopes default OFF). Agent decisions ride ask_decision or /api/agent/ask-decision (spec V3-24: the stall becomes a visible decision card); page edits ride update_page or /api/agent/update-page (CF-S50: the owner's prerogative fields, receipted per changed field). Spec of record: docs/SPECS/MCP-SPEC-COMPUTE-FUND.md.",
        },
      },
      { status: 200, headers: { "Mcp-Session-Id": newSid } }
    );
  }

  // -- session law (everything except initialize): missing header -> 400,
  //    unknown/terminated id -> 404 (the client re-initializes on a 404).
  const sid = req.headers.get("mcp-session-id");
  if (!sid) {
    return httpError(400, "Missing MCP-Session-Id header. The server assigns one at initialize; include it on all subsequent requests.");
  }
  if (!sessions.has(sid)) {
    return httpError(404, "Unknown or terminated session. Send a new initialize request (without a session id) to start over.");
  }

  // -- protocol-version header law (subsequent requests): unsupported -> 400;
  //    absent -> the session's negotiated version, else the protocol's own
  //    2025-03-26 fallback.
  const pvHeader = req.headers.get("mcp-protocol-version");
  if (pvHeader && !(MCP_PROTOCOL_VERSIONS as readonly string[]).includes(pvHeader)) {
    return httpError(400, `Unsupported MCP-Protocol-Version: ${pvHeader}. Supported: ${MCP_PROTOCOL_VERSIONS.join(", ")}.`);
  }

  // -- notifications (initialized, cancelled, anything else): accepted,
  //    nothing to do (202, no body). The typeof check doubles as the TS
  //    narrowing for the request id below.
  if (typeof msg.id !== "string" && typeof msg.id !== "number") return accepted();
  const rid: JsonRpcId = msg.id;

  const params = (msg.params && typeof msg.params === "object" ? msg.params : {}) as Record<string, unknown>;

  switch (method) {
    case "ping":
      return rpcResult(rid, {});

    case "tools/list":
      return rpcResult(rid, {
        tools: MCP_TOOLS.map(t => ({ name: t.name, description: t.description, inputSchema: t.inputSchema })),
      });

    case "tools/call": {
      const name = params.name;
      if (typeof name !== "string" || !name) {
        return rpcError(rid, -32602, "Invalid params: tools/call needs a tool name (string).");
      }
      const tool = MCP_TOOLS.find(t => t.name === name);
      if (!tool) {
        return rpcError(rid, -32602, `Unknown tool: ${name}. Known tools: ${MCP_TOOLS.map(t => t.name).join(", ")}.`);
      }
      const args = (params.arguments && typeof params.arguments === "object" ? params.arguments : {}) as Record<string, unknown>;
      let outcome: ToolOutcome;
      try {
        // Step 4: the request rides along - write tools forward its
        // Authorization header into the synthesized verb Request; read
        // tools ignore it.
        outcome = await tool.run(args, req);
      } catch (e) {
        outcome = { ok: false, error: `Tool error: ${e instanceof Error ? e.message : String(e)}` };
      }
      if (!outcome.ok) {
        // Tool-level failure rides INSIDE the result (isError): the protocol
        // call succeeded; the tool itself refused. The error text names the
        // field and the rule (the step-2 422 convention, in MCP clothing).
        return rpcResult(rid, { content: [{ type: "text", text: outcome.error }], isError: true });
      }
      return rpcResult(rid, { content: [{ type: "text", text: JSON.stringify(outcome.data) }] });
    }

    default:
      return rpcError(rid, -32601, `Method not found: ${method}.`);
  }
}

// DELETE = explicit session termination (the protocol's client-side close).
// An unknown id answers 404 like every other session-scoped request.
export async function DELETE(req: Request) {
  if (!originAllowed(req)) return httpError(403, "Origin not allowed.");
  const sid = req.headers.get("mcp-session-id");
  if (!sid) return httpError(400, "Missing MCP-Session-Id header.");
  if (!sessions.has(sid)) return httpError(404, "Unknown or terminated session.");
  sessions.delete(sid);
  return new NextResponse(null, { status: 200 });
}