import type {
  EvaluationDataset,
  EvaluationExecutionListItem,
  EvaluationExecutionListResponse,
} from "@/types/domain";

type UnknownRecord = Record<string, unknown>;

function asRecord(value: unknown): UnknownRecord | null {
  return typeof value === "object" && value !== null
    ? (value as UnknownRecord)
    : null;
}

function asString(value: unknown): string | null {
  return typeof value === "string" && value.trim() !== ""
    ? value
    : null;
}

export function asFiniteNumber(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) {
    return value;
  }
  if (typeof value === "string" && value.trim() !== "") {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
}

export function normalizeEvaluationDatasets(
  response: unknown,
): EvaluationDataset[] {
  if (Array.isArray(response)) {
    return response as EvaluationDataset[];
  }

  const record = asRecord(response);
  if (record === null) {
    return [];
  }

  if (Array.isArray(record.items)) {
    return record.items as EvaluationDataset[];
  }

  if (Array.isArray(record.datasets)) {
    return record.datasets as EvaluationDataset[];
  }

  return [];
}

export function normalizeEvaluationExecutionList(
  response: unknown,
): EvaluationExecutionListResponse {
  const record = asRecord(response);
  const rawItems = record?.items;
  const items = Array.isArray(rawItems)
    ? rawItems.map(normalizeExecutionItem)
    : [];

  return {
    items,
    page: asFiniteNumber(record?.page) ?? 1,
    page_size: asFiniteNumber(record?.page_size) ?? (items.length || 25),
    total: asFiniteNumber(record?.total) ?? items.length,
    total_pages: asFiniteNumber(record?.total_pages) ?? (items.length > 0 ? 1 : 0),
  };
}

function normalizeExecutionItem(
  item: unknown,
): EvaluationExecutionListItem {
  const record = asRecord(item) ?? {};

  return {
    id: asString(record.id) ?? "unknown-execution",
    dataset_id: asString(record.dataset_id) ?? "unknown-dataset",
    dataset_name: asString(record.dataset_name) ?? "Unknown dataset",
    dataset_version: asString(record.dataset_version) ?? "Not available",
    dataset_status: asString(record.dataset_status) ?? "unknown",
    triggered_by_user_id:
      asString(record.triggered_by_user_id) ?? "unknown-user",
    triggered_by_name: asString(record.triggered_by_name),
    status: asString(record.status) ?? "unknown",
    started_at: asString(record.started_at),
    completed_at: asString(record.completed_at),
    created_at:
      asString(record.created_at) ?? new Date(0).toISOString(),
    duration_ms: asFiniteNumber(record.duration_ms),
    total_cases: asFiniteNumber(record.total_cases) ?? 0,
    passed_cases: asFiniteNumber(record.passed_cases) ?? 0,
    failed_cases: asFiniteNumber(record.failed_cases) ?? 0,
    error_cases: asFiniteNumber(record.error_cases) ?? 0,
    pass_rate: asFiniteNumber(record.pass_rate),
    failure_rate: asFiniteNumber(record.failure_rate),
    error_rate: asFiniteNumber(record.error_rate),
    average_latency_ms: asFiniteNumber(record.average_latency_ms),
    safety_violation_count: asFiniteNumber(record.safety_violation_count),
    has_errors: Boolean(record.has_errors),
    configuration_summary: asRecord(record.configuration_summary) ?? {},
  };
}
