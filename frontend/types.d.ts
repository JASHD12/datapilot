/** Payload types for the browser modules. Used by `npm run typecheck`; not shipped. */

export interface SiteConfig {
  version?: string;
  github_url?: string | null;
  live_url?: string;
  analyst_api_url?: string;
  status_summary_url?: string;
  /** Link text and address, shown on the first screen. */
  contact?: Record<string, string>;
  roles_sought?: string;
  /** Only the local app sets this. */
  workspace_api?: boolean;
}

/** What a shared link may carry. */
export interface Share {
  question?: string;
  capacity?: number;
  language?: string;
  role?: string;
  /** Two rankings to compare in the simulator. */
  lists?: string[];
  /** The live demo to open. */
  demo?: string;
  sql?: string;
  /** Which planner was right, in the planner error demo. */
  show?: string;
  /** Question family in the planner error demo. */
  family?: string;
  tour?: boolean;
}

export type Status = 'answered' | 'refused' | 'clarify' | 'unavailable';

export interface Plan {
  intents: string[];
  capacity: number | null;
  metric: 'orders' | 'duration' | 'reviews' | 'volume' | null;
}

export interface Fact {
  label: string;
  value: any;
  unit?: string;
  source?: string;
}

/** One tool call in an answer: arguments, bound parameters and the stored result. */
export interface ToolTrace {
  name: string;
  arguments: Record<string, unknown>;
  parameters?: unknown[];
  sql?: string;
  result?: any;
}

/** The body of `POST /v1/analyst/ask`. */
export interface Answer {
  status: Status;
  answer: string;
  reason?: string;
  facts: Fact[];
  citations: {id?: string; title?: string; source?: string; text?: string}[];
  tools: ToolTrace[];
  plan?: Plan;
  decision?: {stage: string; code: string};
  /** Supported questions close to one that the rules stopped. */
  suggestions?: {question: string; tool: string}[];
  timings?: {total_ms?: number; queue_ms?: number; stages?: Record<string, number>};
  request_id?: string;
  model_version?: string;
  [extra: string]: any;
}

/** What app.js passes to a page that fills its own element. */
export interface PageContext {
  indicator: HTMLElement;
  /** Origin of the analyst API, or null when only saved answers are available. */
  base: string | null;
  config: SiteConfig;
  signal: AbortSignal;
  share?: Share;
}

/** What demos.js passes to a demo. */
export interface DemoContext extends PageContext {
  share: Share;
  /** The committed result, shown until a visitor runs the demo. */
  record?: any;
}

export interface Page {
  mount?(root: HTMLElement, context: PageContext): void;
  views?: Record<string, () => string>;
  opened?(): void;
  actions?: Record<string, (target: HTMLElement) => void>;
  forms?: Record<string, (data: any, form: HTMLFormElement) => void>;
}

export interface RequestOptions {
  signal?: AbortSignal;
  /** Milliseconds. */
  timeout?: number;
  body?: unknown;
}
