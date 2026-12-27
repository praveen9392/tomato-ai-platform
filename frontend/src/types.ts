export type Tab = "home" | "gateway" | "observability" | "prompts" | "evals" | "refund" | "keys";

export interface APIKeyItem {
  id: string;
  key_prefix: string;
  is_active: boolean;
  expires_at: string | null;
  created_at: string;
}

export interface ToastMessage {
  id: string;
  type: "success" | "error" | "info";
  text: string;
}

export interface ChatResponse {
  id: string;
  model: string;
  choices: Array<{
    index: number;
    message: { role: string; content: string };
    finish_reason: string;
  }>;
  usage: {
    prompt_tokens: number;
    completion_tokens: number;
    total_tokens: number;
  };
}

export interface Metrics {
  total_requests: number;
  p50_latency_ms: number;
  p95_latency_ms: number;
  error_rate: number;
  cache_hit_rate: number;
  real_calls_used: number;
  real_calls_remaining: number;
  spend_by_team: Record<string, number>;
  token_usage_by_team: Record<string, number>;
  provider_distribution: Record<string, number>;
}

export interface TraceItem {
  id: number;
  request_id: string;
  team_id: string;
  route: string;
  provider: string;
  model: string;
  input_tokens: number;
  output_tokens: number;
  estimated_cost_inr: number;
  latency_ms: number;
  cache_hit: boolean;
  fallback_used: boolean;
  retry_count: number;
  status: string;
  error_category: string | null;
  redacted_prompt_preview: string | null;
  created_at: string;
}

export interface PromptTemplate {
  id: number;
  team_id: string;
  name: string;
  description: string | null;
  created_at: string;
  active_version: number | null;
}

export interface PromptVersion {
  id: number;
  version: number;
  content: string;
  variables: string[];
  metadata: Record<string, unknown>;
  is_active: boolean;
  created_by: string | null;
  promoted_by: string | null;
  promoted_at: string | null;
  created_at: string;
}

export interface EvalDataset {
  id: number;
  name: string;
  items: Array<{ input: string; expected: string }>;
  created_at: string;
}

export interface EvalRun {
  id: number;
  dataset_id: number;
  prompt_name: string;
  version_a: number;
  version_b: number;
  model_a: string;
  model_b: string;
  status: string;
  results: {
    mode: string;
    accuracy_delta: number;
    config_a: {
      version: number;
      model: string;
      accuracy: number;
      avg_latency_ms: number;
      estimated_cost_inr: number;
      passed: number;
      total: number;
    };
    config_b: {
      version: number;
      model: string;
      accuracy: number;
      avg_latency_ms: number;
      estimated_cost_inr: number;
      passed: number;
      total: number;
    };
  };
  created_at: string;
}

export interface MockOrder {
  order_id: string;
  customer_name: string;
  item_name: string;
  amount_inr: number;
  status: string;
  days_since_delivery: number;
  is_perishable: boolean;
}

export interface RefundResolveResponse {
  refund_request_id: number;
  order_id: string;
  status: string;
  refund_amount_inr: number;
  resolution_note: string;
  agent_message: string;
  gateway_provider: string;
  gateway_model: string;
}
