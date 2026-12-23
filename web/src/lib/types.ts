export type MembershipStatusName =
  | "active"
  | "expiring_soon"
  | "in_grace"
  | "expired"
  | "paused"
  | "none"
  | "upcoming"
  | "archived";

export interface MembershipStatus {
  status: MembershipStatusName;
  end_date: string | null;
  days_left: number | null;
  membership_id: string | null;
  plan_id: string | null;
  plan_name: string | null;
  plan_price: number | null;
  allowed: boolean;
}

export interface Gym {
  id: string;
  name: string;
  address: string | null;
  phone: string | null;
  timezone: string;
  opening_time: string;
  closing_time: string;
  working_days: number[];
  upi_id: string | null;
  upi_payee_name: string | null;
  reminder_days_before: number;
  grace_days: number;
  match_threshold: number;
  cooldown_minutes: number;
  max_visit_minutes: number;
  snapshot_retention_days: number;
}

export interface Staff {
  id: string;
  name: string;
  email: string;
  role: string;
}

export interface MemberSummary {
  id: string;
  name: string;
  phone: string;
  gender: string | null;
  status: "active" | "paused" | "archived";
  joined_on: string;
  membership: MembershipStatus;
  faces: number;
  has_consent: boolean;
  last_visit_at: string | null;
  inside: boolean;
}

export interface Payment {
  id: string;
  member_id: string;
  member_name: string | null;
  amount: number;
  method: "cash" | "upi" | "other";
  reference: string | null;
  paid_at: string;
}

export interface Membership {
  id: string;
  plan_id: string | null;
  plan_name: string | null;
  start_date: string;
  end_date: string;
  amount: number;
}

export interface Exercise {
  name: string;
  sets?: number | null;
  reps?: string | null;
  rest_sec?: number | null;
  notes?: string | null;
}
export interface WorkoutTemplate {
  id: string;
  name: string;
  split_type: string;
  level: string | null;
  days: { day: string; exercises: Exercise[] }[];
  assigned?: number;
}
export interface Meal {
  meal: string;
  time?: string | null;
  items: string[];
  notes?: string | null;
}
export interface DietTemplate {
  id: string;
  name: string;
  diet_type: "veg" | "non-veg" | "eggetarian" | "vegan";
  calorie_target: number | null;
  meals: Meal[];
  assigned?: number;
}

export interface MemberStats {
  total_visits: number;
  visits_this_month: number;
  missed_working_days_this_month: number;
  current_streak: number;
  best_streak: number;
  avg_visits_per_week: number;
  avg_session_minutes: number | null;
  last_visit_at: string | null;
}

export interface MemberDetail extends MemberSummary {
  dob: string | null;
  notes: string | null;
  consent_given_at: string | null;
  consent_version: string | null;
  photo_url: string | null;
  memberships: Membership[];
  payments: Payment[];
  visits: { id: string; check_in_at: string; check_out_at: string | null; closed_by: string | null }[];
  face_records: { id: string; model_name: string; quality: number; created_at: string }[];
  stats: MemberStats;
  workout: WorkoutTemplate | null;
  diet: DietTemplate | null;
}

export interface Plan {
  id: string;
  name: string;
  duration_days: number;
  price: number;
  active: boolean;
}

export interface AttendanceEvent {
  id: string;
  event_type: "entry" | "exit" | "unknown_entry" | "line_in" | "line_out";
  member_id: string | null;
  member_name: string | null;
  camera_name: string | null;
  occurred_at: string;
  confidence: number | null;
  outcome: string | null;
  source: string;
}

export interface Alert {
  id: string;
  type: "unknown_face" | "expired_member" | "camera_offline";
  status: "open" | "acknowledged" | "resolved";
  resolution: string | null;
  member_id: string | null;
  member_name: string | null;
  camera_name: string | null;
  detail: Record<string, unknown>;
  snapshot_url: string | null;
  created_at: string;
  resolved_at: string | null;
}

export interface Camera {
  id: string;
  name: string;
  role: "entry" | "exit" | "both";
  line: number[][] | null;
  key_prefix: string;
  online: boolean;
  last_heartbeat_at: string | null;
  last_heartbeat: { fps?: number; queue_depth?: number; embeddings?: number; version?: string };
}

export interface Dashboard {
  gym: { name: string; opening_time: string; closing_time: string };
  server_time: string;
  headcount: {
    count: number;
    method: "line_counts" | "open_visits";
    open_visits: number;
    line_in: number;
    line_out: number;
    unknown_entries_today: number;
  };
  inside: { member_id: string; name: string; check_in_at: string; membership: MembershipStatus }[];
  today: { check_ins: number; collections: number; open_alerts: number };
  recent_events: AttendanceEvent[];
  alerts: Alert[];
  cameras: Camera[];
}

export interface Notification {
  id: string;
  member_id: string | null;
  member_name: string | null;
  template_name: string;
  to_phone: string;
  status: "queued" | "sent" | "delivered" | "read" | "failed";
  preview: string;
  attempts: number;
  error: string | null;
  scheduled_for: string;
  sent_at: string | null;
  created_at: string;
}

export interface Dues {
  today_total: number;
  month_total: number;
  dues: ({ member_id: string; name: string; phone: string } & MembershipStatus)[];
}
