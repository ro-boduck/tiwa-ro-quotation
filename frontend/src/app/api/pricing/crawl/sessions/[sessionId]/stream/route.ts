import { NextRequest } from "next/server";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET(
  req: NextRequest,
  context: { params: Promise<{ sessionId: string }> }
) {
  const { sessionId } = await context.params;
  const backendInternalUrl = (
    process.env.BACKEND_INTERNAL_URL || "http://127.0.0.1:8000"
  ).replace(/\/$/, "");

  const auth = req.headers.get("authorization");
  const upstream = await fetch(
    `${backendInternalUrl}/api/pricing/crawl/sessions/${encodeURIComponent(sessionId)}/stream`,
    {
      headers: {
        Accept: "text/event-stream",
        ...(auth ? { Authorization: auth } : {}),
      },
      cache: "no-store",
      signal: req.signal,
    }
  );

  if (!upstream.ok || !upstream.body) {
    return new Response(upstream.body, {
      status: upstream.status,
      headers: { "Content-Type": upstream.headers.get("content-type") || "application/json" },
    });
  }

  return new Response(upstream.body, {
    status: 200,
    headers: {
      "Content-Type": "text/event-stream; charset=utf-8",
      "Cache-Control": "no-cache, no-transform",
      Connection: "keep-alive",
      "X-Accel-Buffering": "no",
    },
  });
}
