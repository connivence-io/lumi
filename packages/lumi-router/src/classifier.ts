// Modified for the standalone source preview; see CHANGES.md.
// Offline routing classifier.
import type {
  AutoClassifier,
  ChatRequestBody,
  RequestCapabilities,
} from "./types.ts";

const CODE_RE =
  /```|function\s+\w+\s*\(|class\s+\w+|def\s+\w+\s*\(|import\s+[\w.]+|from\s+[\w.]+\s+import|npm\s+(run|install|test)|git\s+(commit|push|merge|rebase)|curl\s+https?|SELECT\s+.+\s+FROM|<\/?[a-z][\w-]*(\s[^>]*)?>/i;

export function estimateTokens(body: ChatRequestBody): number {
  let chars = 0;
  for (const m of body.messages ?? []) {
    const c = m?.content;
    if (typeof c === "string") chars += c.length;
    else if (Array.isArray(c)) {
      for (const part of c) {
        if (typeof part === "string") chars += part.length;
        else if (part && typeof part === "object" && "text" in part) {
          chars += String((part as { text?: unknown }).text ?? "").length;
        }
      }
    }
  }
  return Math.ceil(chars / 4);
}

export function messageText(body: ChatRequestBody): string {
  const parts: string[] = [];
  for (const m of body.messages ?? []) {
    const c = m?.content;
    if (typeof c === "string") parts.push(c);
    else if (Array.isArray(c)) {
      for (const part of c) {
        if (typeof part === "string") parts.push(part);
        else if (part && typeof part === "object" && "text" in part) {
          parts.push(String((part as { text?: unknown }).text ?? ""));
        }
      }
    }
  }
  return parts.join("\n");
}

function partIsImage(part: unknown): boolean {
  if (!part || typeof part !== "object") return false;
  const p = part as Record<string, unknown>;
  return (
    "image_url" in p ||
    "input_image" in p ||
    "image" in p ||
    p.type === "image_url" ||
    p.type === "image" ||
    p.type === "input_image"
  );
}

/** Extract request capabilities: vision blocks, tool use, and token estimate. */
export function extractCapabilities(
  body: ChatRequestBody,
): RequestCapabilities {
  let needsVision = false;
  for (const m of body.messages ?? []) {
    const c = m?.content;
    if (Array.isArray(c)) {
      for (const part of c) if (partIsImage(part)) needsVision = true;
    } else if (c && typeof c === "object") {
      if (partIsImage(c)) needsVision = true;
    }
  }
  const needsTools = Array.isArray(body.tools) && body.tools.length > 0;
  return { needsVision, needsTools, estimatedTokens: estimateTokens(body) };
}

export class DeterministicClassifier implements AutoClassifier {
  classify(req: {
    body: ChatRequestBody;
    tierOverride?: string;
    longctxTokenThreshold: number;
    capabilities?: RequestCapabilities;
  }): string {
    if (req.tierOverride) return req.tierOverride;
    const caps =
      req.capabilities ?? extractCapabilities(req.body);
    if (caps.needsTools || CODE_RE.test(messageText(req.body))) {
      return "lumi/builder";
    }
    if (caps.estimatedTokens > req.longctxTokenThreshold && !caps.needsVision) {
      return "lumi/longctx";
    }
    return "lumi/ops";
  }
}

/** Normalize an X-Lumi-Tier header value to a virtual model id, or undefined. */
export function normalizeTierOverride(
  raw: string | undefined,
  validTiers: Set<string>,
): string | undefined {
  if (!raw) return undefined;
  const v = raw.trim().toLowerCase();
  if (!v) return undefined;
  const candidates = [
    v,
    v.startsWith("lumi/") ? v : `lumi/${v}`,
    v.startsWith("lumi/") ? v.slice("lumi/".length) : v,
  ];
  for (const c of candidates) {
    if (validTiers.has(c)) return c;
  }
  return undefined;
}
