// Modified for the standalone source preview; see CHANGES.md.
export interface ChatRequestBody {
  model?: string;
  stream?: boolean;
  messages?: Array<{
    role?: string;
    content?: unknown;
    [k: string]: unknown;
  }>;
  tools?: unknown;
  tool_choice?: unknown;
  reasoning_effort?: unknown;
  reasoning?: unknown;
  [k: string]: unknown;
}

/** Request capabilities extracted by the classifier. */
export interface RequestCapabilities {
  needsVision: boolean;
  needsTools: boolean;
  estimatedTokens: number;
}

/** Pluggable classifier interface. */
export interface AutoClassifier {
  classify(req: {
    body: ChatRequestBody;
    tierOverride?: string;
    longctxTokenThreshold: number;
    capabilities?: RequestCapabilities;
  }): Promise<string> | string;
}
