export type PeriodStatus = "pending" | "success_normal" | "success_delayed" | "missed" | "exempt";
export type IntroStatus = "pending" | "running" | "succeeded" | "failed" | "cancelled" | "interrupted";
export type FetchStatus = "pending" | "running" | "succeeded" | "failed" | "inaccessible" | "not_found" | "rate_limited" | "interrupted";
export interface Envelope<T> {
  data: T;
  data_epoch: string | null;
}
export interface Page<T> {
  items: Array<T>;
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}
export interface Period {
  id: string;
  period_key: string;
  period_start_date: string;
  scheduled_at: number;
  deadline_at: number;
  status: PeriodStatus;
  is_first_period: boolean;
  initial_auto_used: boolean;
  retry_used: number;
  next_retry_at: number | null;
  finalized_at: number | null;
  snapshot_id: string | null;
  project_count: number | null;
}
export interface Snapshot {
  id: string;
  period_id: string;
  captured_at: number;
  committed_at: number;
  collection_type: "normal" | "delayed";
  project_count: number;
}
export interface Metrics {
  rank: number | null;
  stars_total: number | null;
  forks_total: number | null;
  stars_period: number | null;
  period_date: string | null;
}
export interface Introduction {
  content: string | null;
  content_version: number;
  generation_status: IntroStatus;
  active_task_id: string | null;
  stale: boolean;
  generated_at: number | null;
  error_code: string | null;
}
export interface Repository {
  id: string;
  github_repository_id: number | null;
  owner: string;
  name: string;
  full_name: string;
  url: string;
  avatar_url: string | null;
  description: string | null;
  language: string | null;
  license: string | null;
  topics: string[];
  availability: "unknown" | "available" | "inaccessible" | "deleted";
  metadata_updated_at: number | null;
  introduction: Introduction;
  metrics: Metrics;
  favorite: boolean;
  favorited_at: number | null;
  note_count: number;
  appearance_count: number;
  consecutive_count: number;
  appearance_status: "first" | "continuous" | "again" | null;
  last_seen_date: string | null;
}
export interface Weekly {
  current_period: Period | null;
  display_period: Period | null;
  snapshot: Snapshot | null;
  items: Array<Repository>;
  languages: Array<LanguageCount>;
  counts: AppearanceCounts;
  previous_date: string | null;
  next_date: string | null;
  manual_collection: ActionGate;
}
export interface LanguageCount {
  language: string | null;
  count: number;
}
export interface AppearanceCounts {
  all: number;
  first: number;
  continuous: number;
  again: number;
}
export interface ActionGate {
  allowed: boolean;
  reason_code: string | null;
  message: string | null;
  confirmation_required: boolean;
}
export interface Archive {
  periods: Array<Period>;
}
export interface SearchItem {
  repository: Repository;
  matches: Array<Match>;
}
export interface Match {
  keyword: string;
  field: string;
  text: string;
  start: number;
  end: number;
}
export interface FavoriteState {
  repository_id: string;
  favorite: boolean;
  favorited_at: number | null;
}
export interface Detail {
  repository: Repository;
  source_period: Period | null;
  aliases: Array<string>;
  readme: Readme;
  metadata_refresh_active: boolean;
  metadata_fields: Array<MetadataField>;
  chat_gate: ActionGate;
}
export interface Readme {
  repository_id: string;
  markdown: string | null;
  translation: Record<string, string> | null;
  translation_revision: number;
  content_version: number;
  content_hash: string | null;
  source_url: string | null;
  file_path: string | null;
  branch: string | null;
  fetch_status: FetchStatus;
  fetched_at: number | null;
  checked_at: number | null;
  usable_for_chat: boolean;
  error_code: string | null;
  active_task_id: string | null;
  manual_refresh_active: boolean;
}
export interface MetadataField {
  field_name: string;
  fetch_status: FetchStatus;
  value_observed_at: number | null;
  last_checked_at: number | null;
  error_code: string | null;
}
export interface History {
  repository_id: string;
  appearance_count: number;
  consecutive_count: number;
  best_rank: number | null;
  first_seen_date: string | null;
  last_seen_date: string | null;
  points: Array<HistoryPoint>;
}
export interface HistoryPoint {
  period: Period;
  metrics: Metrics | null;
  appearance_status: "first" | "continuous" | "again" | null;
}

export type Provider = "deepseek" | "ollama" | "openai_compatible";
export type MessageStatus = "pending" | "streaming" | "succeeded" | "failed" | "stopped" | "interrupted";
export type GenerationStatus = "queued" | "running" | "succeeded" | "failed" | "stopped" | "interrupted";
export interface CursorPage<T> {
  items: Array<T>;
  next_cursor: number | null;
  has_more: boolean;
}
export interface Session {
  id: string;
  repository_id: string;
  title: string;
  selected_model_id: string | null;
  selected_model_name: string | null;
  last_message_at: number | null;
  created_at: number;
  updated_at: number;
  active_generation_id: string | null;
  requires_model_selection: boolean;
}
export interface Message {
  id: string;
  session_id: string;
  sequence_no: number;
  role: "user" | "assistant";
  content: string;
  status: MessageStatus;
  reply_to_message_id: string | null;
  active_generation_id: string | null;
  created_at: number;
  updated_at: number;
  sources: Array<ContextSource>;
  model_name: string | null;
}
export interface ContextSource {
  source_type: "repository" | "readme" | "description" | "introduction" | "message" | "system_prompt";
  source_identifier: string;
  source_version: string | null;
  content_hash: string | null;
  source_url: string | null;
  included: boolean;
  truncated: boolean;
}
export interface Generation {
  id: string;
  task_id: string;
  session_id: string;
  user_message_id: string;
  assistant_message_id: string;
  generation_type: "initial" | "regenerate";
  status: GenerationStatus;
  partial_content: string;
  model_name: string;
  context_truncated: boolean;
  limited_context: boolean;
  sources: Array<ContextSource>;
  error_code: string | null;
  started_at: number | null;
  finished_at: number | null;
}
export interface ModelConfig {
  id: string;
  name: string;
  provider: Provider;
  base_url: string;
  model_name: string;
  enabled: boolean;
  key_configured: boolean;
  key_mask: string | null;
  parameters: Record<string, unknown>;
  revision: number;
  connection_status: "untested" | "succeeded" | "failed";
  tested_at: number | null;
  in_use: boolean;
}
export interface Deleted {
  id: string;
  deleted: boolean;
}
export interface EventData {
  event_id: string;
  data_epoch: string;
  generation_id: string | null;
  task_id: string | null;
  status: string | null;
  delta: string | null;
  partial_content: string | null;
  error_code: string | null;
  message: string | null;
  generation: Generation | null;
}

export type TaskStatus = "queued" | "running" | "succeeded" | "failed" | "cancelled" | "interrupted";
export type TaskType = "collection" | "metadata_refresh" | "readme_refresh" | "introduction_generate" | "chat_generate" | "backup" | "restore";
export interface Task {
  id: string;
  task_type: TaskType;
  status: TaskStatus;
  trigger_type: string;
  period_id: string | null;
  repository_id: string | null;
  repository_full_name?: string | null;
  parent_task_id: string | null;
  scheduled_at: number | null;
  available_at: number;
  started_at: number | null;
  finished_at: number | null;
  error_code: string | null;
  error_message: string | null;
  retry: ActionGate;
}
export interface TaskAttempt {
  id: string;
  attempt_no: number;
  status: TaskStatus;
  budget_kind: "none" | "initial" | "retry";
  started_at: number;
  fetched_at: number | null;
  committed_at: number | null;
  finished_at: number | null;
  duration_ms: number | null;
  error_code: string | null;
}
export interface TaskDetail {
  task: Task;
  attempts: Array<TaskAttempt>;
  raw_data_ids: Array<string>;
  snapshot_id: string | null;
  raw_item_count: number | null;
  parsed_item_count: number | null;
  unique_item_count: number | null;
  validation_status: "pending" | "passed" | "failed";
  recovery_message: string | null;
}
export interface TaskEvent {
  id: number;
  attempt_id: string | null;
  event_type: string;
  level: string;
  message: string;
  created_at: number;
  details: Record<string, unknown>;
}
export interface RawData {
  id: string;
  source_url: string;
  http_status: number;
  content_type: string | null;
  content_hash: string;
  content_size: number;
  fetched_at: number;
  text: string;
}
export type IntroductionWaitingReason =
  | 'MODEL_NOT_CONFIGURED'
  | 'MODEL_UNAVAILABLE'
  | 'METADATA_PENDING'
  | 'CHAT_IN_PROGRESS'
  | 'SYSTEM_PAUSED'
  | 'QUEUED';

export type IntroductionWaitingCounts = Partial<
  Record<IntroductionWaitingReason, number>
>;

export interface CollectionOverview {
  current_period: Period | null;
  next_scheduled_at: number | null;
  last_collection: Task | null;
  active_collection: Task | null;
  manual_collection: ActionGate;
  retry_remaining: number;
  metadata: WorkCounts;
  introductions: WorkCounts;
  introduction_revision: number;
  introduction_waiting_reasons: IntroductionWaitingCounts;
}
export interface WorkCounts {
  queued: number;
  running: number;
  succeeded: number;
  failed: number;
  partial: number;
}
export interface TaskAccepted {
  task_id: string;
  status: TaskStatus;
}
export interface BatchAccepted {
  task_ids: Array<string>;
}

export interface GeneralSettings {theme:'light'|'dark'|'system';sidebar_width:number|null;ai_panel_width:number|null;revision:number}
export interface GithubSettings {token_configured:boolean;token_mask:string|null;revision:number}
export interface GithubUpdate {revision:number;token_action:'keep'|'replace'|'clear';token?:string}
export interface GithubTest {token?:string;use_saved_token:boolean;draft_id:string}
export interface ConnectionResult {draft_id:string;success:boolean;message:string;latency_ms:number|null;error_code:string|null;rate_limit_remaining:number|null;rate_limit_reset_at:number|null}
export interface CollectionSettings {timezone:'Asia/Shanghai';scheduled_weekday:'Monday';scheduled_time:'09:00';deadline_weekday:'Saturday';effective_deadline_weekday:'Saturday'|'Sunday';deadline_time:'00:00';retry_minutes:number[];next_scheduled_at:number|null}
export interface ModelDraft {name:string;provider:Provider;base_url:string;model_name:string;enabled:boolean;parameters:Record<string,unknown>;key_action:'keep'|'replace'|'clear';api_key?:string;tested_draft_id?:string}
export interface ModelSelection {default_chat_model_id:string|null;introduction_model_id:string|null;revision:number}
export interface ModelDelete {revision:number;replacement_default_id?:string|null;replacement_introduction_id?:string|null}

export interface RepositoryNote {
  title: string;
  id: string;
  repository_id: string;
  content: string;
  revision: number;
  created_at: number;
  updated_at: number;
}

export interface RepositoryNotePage {
  items: RepositoryNote[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface RepositoryNoteDeleted {
  deleted: boolean;
  id: string;
}
