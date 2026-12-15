export type Kind = "win" | "opportunity" | "warning" | "info";
export type Conf = "high" | "medium" | "low";

export interface Insight { id: string; kind: Kind; title: string; detail: string; evidence: string; confidence: Conf; action: string; priority: number }
export interface Group { key: string; n: number; median_views: number | null; median_er: number | null; median_save_rate: number | null; lift: number | null; confidence: Conf }
export interface VideoRow {
  video_id: string; handle: string; caption: string; url: string | null; posted_at: string | null; duration_s: number | null;
  views: number; likes: number; comments: number; shares: number; saves: number | null; er: number | null; save_rate: number | null;
  outlier_x: number | null; velocity: number | null; pillar: string; format: string; hook: string; dur_bucket: string;
  hashtags: string[]; music_name: string | null; age_days: number; mature: boolean; avg_watch_s: number | null;
  full_watch_pct: number | null; traffic_for_you: number | null; new_followers: number | null; breakout: boolean;
  reach_ratio: number | null; creator_followers: number | null; origin: string;
}
export interface Peer {
  handle: string; tier: "me" | "local" | "international"; is_me: boolean; nickname: string | null; followers: number | null; growth_pct_per_week: number | null;
  videos_scanned: number; median_views: number | null; median_er: number | null; reach_ratio: number | null;
  posts_per_week: number | null; top_pillar: string | null; best_video_url: string | null; best_video_views: number | null;
}
export interface Pattern { key: string; breakout_share: number; overall_share: number; lift: number; n: number }
export interface GroupProfile { creators: number; videos: number; posts_per_week: number | null; median_duration_s: number | null; share_under_30s: number | null; median_hashtags: number | null;
  median_caption_words: number | null; original_sound_share: number | null; sponsored_share: number | null; median_er: number | null; median_save_rate: number | null;
  pillars: { key: string; share: number }[]; hooks: { key: string; share: number }[]; formats: { key: string; share: number }[] }
export interface Aspiration {
  have_international: boolean; enough?: boolean; caveat: string; groups: { me?: GroupProfile; local?: GroupProfile; international?: GroupProfile };
  rows: { metric: string; me: number | null; local: number | null; international: number | null; fmt: string }[];
  differences: { metric: string; text: string; direction: "more" | "less"; size: number }[];
  brand_radar: { account: string; posts: number; creators: string[]; url: string | null }[];
  creators: { handle: string; followers: number | null; videos: number; posts_per_week: number; sponsored_share: number; brands: string[] }[];
  study_list: { handle: string; url: string | null; caption: string; views: number; duration_s: number | null; pillar: string; format: string; sponsored: boolean; x: number | null }[];
  checklist?: string[];
}
export interface Analytics {
  aspiration: Aspiration; thresholds: { breakout_x: number; reach_x: number; mature_days: number };
  empty?: boolean; demo: boolean; timezone: string; has_saves: boolean; has_studio: boolean; overall_median_views: number | null;
  followers: { series: { day: string; followers: number }[]; current: number | null; delta_7d?: number | null; delta_30d?: number | null; pct_30d?: number | null;
    avg_daily_gain?: number; next_milestone?: number | null; days_to_next_milestone?: number | null; history_days?: number };
  kpis: { median_views_last10: number | null; median_views_prev10: number | null; median_er_last10: number | null; median_er_prev10: number | null;
    median_save_rate_last10: number | null; views_28d_total: number; videos_total: number; videos_mature: number;
    best_30d: { caption: string; url: string; views: number } | null; new_followers_from_studio: number | null };
  cadence: { posts_7d: number; posts_30d: number; per_week_28d: number; days_since_last: number | null; longest_gap_30d: number | null; weekly: { week_start: string; posts: number }[] };
  performance: { video_id: string; day: string; caption: string; views: number; er: number | null; save_rate: number | null; outlier_x: number | null; baseline: number | null; pillar: string }[];
  breakdown: { duration: Group[]; pillar: Group[]; format: Group[]; hook: Group[]; block: Group[] };
  heatmap: { dow: number; day: string; block: string; n: number; median_views: number | null; lift: number | null }[];
  hashtags: { tag: string; n: number; median_views: number | null; median_er: number | null; lift: number | null; generic: boolean }[];
  sounds: { original: { n: number; median_views: number | null; lift: number | null } | null; other: { n: number; median_views: number | null; lift: number | null } | null; top: { sound: string; n: number; median_views: number | null }[] };
  videos: VideoRow[];
  velocity: { video_id: string; caption: string; url: string | null; views: number; velocity: number; age_days: number }[];
  studio: null | { n: number; median_full_watch_pct: number | null; median_avg_watch_s: number | null; median_avg_watch_ratio: number | null; median_for_you_pct: number | null;
    full_watch_vs_views_spearman: number | null;
    best_retention: { caption: string; url: string; full_watch_pct: number | null; avg_watch_s: number | null; duration_s: number | null }[];
    worst_retention: { caption: string; url: string; full_watch_pct: number | null; avg_watch_s: number | null; duration_s: number | null }[] };
  peers: Peer[]; breakouts: VideoRow[]; patterns: { n_breakouts: number; n_pool: number; patterns: Record<string, Pattern[]> };
  niche_hashtags: { tag: string; n: number; median_views: number | null; lift: number | null }[];
  niche_counts: { peer_videos: number; niche_videos: number };
  studio_daily: { day: string; views: number | null; profile_views: number | null; net_followers: number | null }[];
}
export interface Step { name: string; status: "running" | "done" | "failed" | "skipped"; detail: string }
export interface Run { id: number; status: "running" | "success" | "partial" | "failed"; trigger: string; started_at: string; finished_at: string | null; steps: Step[] }
export interface Status {
  running: boolean; last_run: Run | null; hours_since_success: number | null; stale: boolean; next_scheduled: string | null; handle: string; timezone: string;
  sources: { official_api: boolean; apify: boolean; demo_mode: boolean; peers_configured: number; niche_hashtags: string[]; studio_import: boolean };
  discovery_running: boolean; llm: { enabled: boolean; ready: boolean; model: string; detail: string }; daily_run_hour: number;
}
export interface Brief { created_at: string; ai_used: boolean; model: string | null; headline: string; plain_summary: string; whats_working: string[]; whats_not_working: string[];
  priorities: { title: string; why: string; how: string }[]; brand_angle: string }
export interface PlanItem {
  id: number; plan_date: string; status: "planned" | "filmed" | "posted" | "skipped"; has_script: boolean; post_time: string; pillar: string; format: string;
  duration_target_s: number; hook: string; concept: string; shot_list: string[]; on_screen_text: string; caption: string; hashtags: string[]; sound_note: string;
  brand_angle: string; why_this_works: string; filming_minutes: number; difficulty: string; experiment?: boolean;
}
export interface Readiness { score: number | null; caveat: string;
  components: { name: string; score: number; max: number; detail: string }[];
  gates: { name: string; needs: string; met: boolean | null; kind?: "info"; current: number; target: number | null }[]; gates_source: string }
export interface MediaKit { handle?: string; followers?: number; median_views?: number; median_er?: number; posts_per_week?: number; views_28d?: number; top_pillar?: string; city?: string;
  full_watch_pct?: number; studio_for_you_pct?: number }
export interface Lead { id: number; brand: string; status: string; vertical: string | null; contact: string | null; notes: string | null; pitch: Pitch | null; updated_at: string }
export interface Pitch { subject_line: string; email_body: string; creative_concept: string; deliverables: string[]; follow_up: string; _ai?: boolean }
export interface Script { title: string; total_seconds: number; beats: { t_start: number; t_end: number; visual: string; voiceover: string; on_screen_text: string }[];
  caption: string; hashtags: string[]; cta: string; lighting_and_framing: string[]; mistakes_to_avoid: string[]; _ai?: boolean }
export interface Candidate { handle: string; nickname: string | null; bio: string; followers: number | null; videos_seen: number; median_views: number | null;
  reach_ratio: number | null; top_pillar: string | null; band: string | null; score: number; best_views: number | null; verified: boolean; url: string }
export interface Discovery { candidates: Candidate[]; tracked: { handle: string; followers: number | null; env: boolean; tier: "local" | "international" }[]; can_search: boolean; default_queries: string[]; international_queries: string[];
  state: { running: boolean; last: { queries: string[]; profiles_found: number } | null; error: string | null } }
export interface DoctorResult { level: "pass" | "warn" | "fail" | "skip"; label: string; detail: string; fix: string }
export interface Doctor { results: DoctorResult[]; ok: boolean; fails: number; warns: number }
export interface Dashboard { status: Status; analytics: Analytics; insights: Insight[]; readiness: Readiness; media_kit: MediaKit; brief: Brief | null; plan: PlanItem[]; leads: Lead[]; discovery: Discovery }
export interface ImportResult { filename: string; tables: { sheet: string; kind: string; rows: number; columns: string[]; notes: string[]; matched?: number; unmatched?: number; metrics_found?: string[]; days?: number }[] }
export interface ImportRow { id: number; filename: string; kind: string; imported_at: string; summary: Record<string, unknown>; preview: Record<string, unknown>[] }
