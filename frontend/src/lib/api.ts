/** Typed client for the DocuAgent FastAPI backend (proxied on /api by Vite). No secret ever lives here. */

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(method: string, url: string, body?: unknown, isForm = false): Promise<T> {
  const init: RequestInit = { method, headers: {} };
  if (body !== undefined) {
    if (isForm) init.body = body as FormData;
    else {
      init.body = JSON.stringify(body);
      (init.headers as Record<string, string>)["Content-Type"] = "application/json";
    }
  }
  let res: Response;
  try {
    res = await fetch(url, init);
  } catch {
    throw new ApiError(0, "Backend inaccessible — le serveur API tourne-t-il sur le port 8000 ?");
  }
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let data: unknown = text;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    /* plain text */
  }
  if (!res.ok) {
    const detail = (data as { detail?: unknown })?.detail;
    const msg = typeof detail === "string" ? detail : Array.isArray(detail) ? detail.map((d) => d.msg).join("; ") : `HTTP ${res.status}`;
    throw new ApiError(res.status, msg);
  }
  return data as T;
}

export async function downloadFile(url: string): Promise<{ blob: Blob; filename: string }> {
  const res = await fetch(url);
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      msg = (await res.json()).detail ?? msg;
    } catch {
      /* ignore */
    }
    throw new ApiError(res.status, msg);
  }
  const cd = res.headers.get("Content-Disposition") ?? "";
  const filename = /filename="?([^"]+)"?/.exec(cd)?.[1] ?? "download";
  return { blob: await res.blob(), filename };
}

export const api = {
  get: <T>(url: string) => request<T>("GET", url),
  post: <T>(url: string, body?: unknown) => request<T>("POST", url, body ?? {}),
  put: <T>(url: string, body?: unknown) => request<T>("PUT", url, body ?? {}),
  del: <T>(url: string) => request<T>("DELETE", url),
  upload: <T>(url: string, form: FormData) => request<T>("POST", url, form, true),
  uploadWithProgress: <T>(url: string, form: FormData, onProgress?: (pct: number) => void): Promise<T> =>
    new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", url);
      xhr.upload.onprogress = (ev) => {
        if (ev.lengthComputable && onProgress) {
          onProgress(Math.round((ev.loaded / ev.total) * 100));
        }
      };
      xhr.onload = () => {
        const text = xhr.responseText || "";
        let data: unknown = text;
        try {
          data = text ? JSON.parse(text) : null;
        } catch {
          /* plain text */
        }
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(data as T);
        } else {
          const detail = (data as { detail?: unknown })?.detail;
          const msg =
            typeof detail === "string"
              ? detail
              : Array.isArray(detail)
                ? detail.map((d) => d.msg).join("; ")
                : `HTTP ${xhr.status}`;
          reject(new ApiError(xhr.status, msg));
        }
      };
      xhr.onerror = () => reject(new ApiError(0, "Backend inaccessible — le serveur API tourne-t-il sur le port 8000 ?"));
      xhr.send(form);
    }),
};

/* ---------------------------------------------------------------- types */

export interface Summary {
  files: number;
  source_files: number;
  modules: number;
  functions: number;
  classes: number;
  endpoints: number;
  external_packages: number;
  doc_score: number;
  languages: Record<string, number>;
}

export interface Project {
  id: string;
  name: string;
  source_type: string;
  status: string;
  created_at: string;
  updated_at: string;
  file_count: number;
  languages: Record<string, number>;
  watching: boolean;
  summary: Summary | null;
}

export interface Param {
  name: string;
  type: string | null;
  default: string | null;
  kind: string;
  description?: string | null;
}

export interface FunctionInfo {
  name: string;
  qualname: string;
  signature: string;
  params: Param[];
  returns: string | null;
  docstring: string | null;
  decorators: string[];
  raises: string[];
  is_async: boolean;
  is_method: boolean;
  start_line: number;
  end_line: number;
  visibility: string;
}

export interface ClassInfo {
  name: string;
  bases: string[];
  docstring: string | null;
  methods: FunctionInfo[];
  attributes: { name: string; type: string | null; default: string | null }[];
  kind: string;
  start_line: number;
  end_line: number;
}

export interface ModuleInfo {
  path: string;
  module_name: string;
  language: string;
  lines: number;
  docstring: string | null;
  functions: FunctionInfo[];
  classes: ClassInfo[];
  imports: { module: string; names: string[]; is_relative: boolean; line: number }[];
  endpoints: Endpoint[];
  parse_error: string | null;
}

export interface Endpoint {
  method: string;
  path: string;
  handler: string;
  framework: string;
  file: string;
  line: number;
  summary: string | null;
  path_params: Param[];
  query_params: Param[];
  body: string | null;
  responses: { status: string; description: string; schema?: string | null }[];
  tags: string[];
}

export interface TreeNode {
  name: string;
  type: "dir" | "file";
  path: string;
  children?: TreeNode[];
  language?: string;
  size?: number;
}

export interface Analysis {
  root: string;
  project_name: string;
  files: { path: string; language: string | null; size: number }[];
  skipped: string[];
  languages: Record<string, number>;
  modules: ModuleInfo[];
  endpoints: Endpoint[];
  dependencies: {
    internal_edges: { source: string; target: string }[];
    external_packages: { name: string; import_count: number }[];
    manifests: Record<string, unknown>;
  };
  coverage: { documented: number; total: number; score: number; undocumented: string[] };
  existing_docs: string[];
  errors: string[];
  summary: Summary;
  duration_sec: number;
}

export interface DocMeta {
  id: number;
  kind: string;
  filename: string;
  mode: string;
  model: string | null;
  valid: boolean;
  validation_errors: string[];
  created_at: string;
  size: number;
}

export interface Preview {
  kind: string;
  target: string;
  exists: boolean;
  valid: boolean;
  errors: string[];
  diff: string;
}

export interface HistoryEvent {
  id: number;
  kind: string;
  message: string;
  details: Record<string, unknown>;
  project_id: string | null;
  project_name: string | null;
  created_at: string;
}

export interface RuntimeSettings {
  ollama_base_url: string;
  ollama_model: string;
  ollama_finetuned_model: string;
  generation_mode: "static" | "ollama" | "local_base" | "finetuned";
  ollama_timeout_sec: number;
  max_llm_items: number;
}

export interface OllamaModel {
  name: string;
  size_bytes: number;
  modified_at: string;
  family: string | null;
  parameter_size: string | null;
  quantization: string | null;
}

export interface LlmStatus {
  reachable: boolean;
  url: string;
  server_version?: string;
  latency_ms?: number;
  error?: string;
  cli: { installed: boolean; path: string | null; version: string | null };
  selected_model: string;
  finetuned_model: string;
  generation_mode: string;
  model_count: number;
  selected_model_installed: boolean;
  finetuned_model_installed: boolean;
}

export interface DatasetStatistics {
  total_examples: number;
  train_examples: number;
  validation_examples: number;
  test_examples: number;
  invalid_samples: number;
  invalid_by_reason: Record<string, number>;
  duplicates_removed: number;
  processed_size_bytes: number;
  columns?: string[];
}

export interface DatasetStatus {
  name: string;
  url: string;
  downloaded: boolean;
  raw_rows: number | null;
  raw_size_bytes: number | null;
  downloaded_at: string | null;
  raw_columns?: string[];
  processed: boolean;
  valid: boolean;
  counts: { train: number; validation: number; test: number } | null;
  columns?: string[];
  processed_at: string | null;
  errors?: string[];
  statistics: DatasetStatistics | null;
  job: { running: boolean; step?: string; log?: string[]; returncode?: number | null; error?: string | null };
}

export interface DatasetSample {
  id: string;
  repo: string;
  func_name: string;
  code: string;
  summary: string;
  target?: string;
}

export interface DatasetVerifyReport {
  dataset: string;
  checked_at: string;
  valid: boolean;
  errors: string[];
  total_examples: number;
  processed_rows: number;
  valid_examples: number;
  removed_examples: number;
  invalid_samples: number;
  duplicates_removed: number;
  empty_processed_rows: number;
  train_examples: number;
  validation_examples: number;
  test_examples: number;
  columns: string[];
  raw: { available: boolean; files: number; rows: number; columns: string[]; problems: string[] };
  splits: Record<string, { exists: boolean; rows: number; valid_rows: number; empty_rows: number; columns: string[]; error?: string | null }>;
  samples: DatasetSample[];
}

export interface TrainingStatus {
  state: string;
  process_running: boolean;
  device?: string;
  run_id?: string;
  step?: number;
  max_steps?: number;
  epoch?: number;
  progress?: number;
  train_loss?: number;
  eval_loss?: number;
  base_eval_loss?: number;
  max_train_samples?: number | null;
  planned?: { train_examples: number; full_training: boolean; optimizer_steps: number };
  blockers?: string[];
  error?: string;
  promoted?: boolean;
  output?: string[];
}

export interface LossPoint {
  step: number;
  epoch: number;
  train_loss: number | null;
  eval_loss: number | null;
}

export interface ModelCard {
  run_id: string;
  train_examples: number;
  epochs: number;
  full_training: boolean;
  base_eval_loss: number;
  finetuned_eval_loss: number;
}

export interface ModelsStatus {
  base: { name: string; path: string; available: boolean };
  finetuned: { path: string; available: boolean; model_card: ModelCard | null };
}

export interface EvaluationResult {
  status: string;
  n?: number;
  rouge_l_f1?: number;
  bleu4_sentence_avg?: number;
  bleu4_corpus?: number;
  exact_match?: number;
  validation_loss?: number;
  mean_inference_sec?: number;
  reason?: string;
}

export interface EvaluationSummary {
  created_at: string;
  num_samples: number;
  results: Record<string, EvaluationResult>;
}
