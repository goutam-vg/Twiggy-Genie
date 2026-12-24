import type { AgentEventType, SSEEnvelope } from "../types/api";
import { API_BASE_URL, ApiError } from "./api";

export interface StreamGenieOptions {
  token: string;
  message: string;
  conversationId?: string | null;
  signal?: AbortSignal;
  onUnauthorized?: () => void;
  onEvent: (envelope: SSEEnvelope) => void;
}

function parseSSEBlock(block: string): SSEEnvelope | null {
  const lines = block.split(/\r?\n/);
  let eventName = "";
  const dataLines: string[] = [];

  for (const rawLine of lines) {
    if (!rawLine || rawLine.startsWith(":")) continue;
    if (rawLine.startsWith("event:")) {
      eventName = rawLine.slice(6).trim();
    } else if (rawLine.startsWith("data:")) {
      dataLines.push(rawLine.slice(5).trimStart());
    }
  }

  if (dataLines.length === 0) return null;
  const rawPayload = dataLines.join("\n");
  try {
    const parsed = JSON.parse(rawPayload) as Partial<SSEEnvelope>;
    const resolvedType = (parsed.type || eventName || "message_delta") as AgentEventType;
    return {
      type: resolvedType,
      conversation_id: parsed.conversation_id || "",
      timestamp: parsed.timestamp || new Date().toISOString(),
      data: (parsed.data || {}) as Record<string, unknown>,
    };
  } catch {
    return null;
  }
}

/**
 * Consume `POST /api/genie/chat` SSE stream incrementally across arbitrary TCP/chunk boundaries.
 */
export async function streamGenieChat(options: StreamGenieOptions): Promise<void> {
  const { token, message, conversationId, signal, onUnauthorized, onEvent } = options;

  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}/api/genie/chat`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      body: JSON.stringify({
        message,
        ...(conversationId ? { conversation_id: conversationId } : {}),
      }),
      signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw err;
    }
    throw new ApiError(0, "Network error while connecting to Genie stream.");
  }

  if (res.status === 401) {
    onUnauthorized?.();
    throw new ApiError(401, "Session expired. Please sign in again.");
  }

  if (!res.ok) {
    let detail = `Genie request failed (${res.status})`;
    try {
      const json = (await res.json()) as { detail?: string };
      if (json?.detail) detail = json.detail;
    } catch {
      // ignore non-json body
    }
    throw new ApiError(res.status, detail);
  }

  if (!res.body) {
    throw new ApiError(500, "Genie response stream unavailable.");
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const parts = buffer.split(/\r?\n\r?\n/);
      buffer = parts.pop() ?? "";

      for (const block of parts) {
        if (!block.trim()) continue;
        const parsed = parseSSEBlock(block);
        if (parsed) {
          onEvent(parsed);
        }
      }
    }

    buffer += decoder.decode();
    if (buffer.trim()) {
      for (const trailing of buffer.split(/\r?\n\r?\n/)) {
        const parsed = parseSSEBlock(trailing);
        if (parsed) {
          onEvent(parsed);
        }
      }
    }
  } finally {
    reader.releaseLock();
  }
}
