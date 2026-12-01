import type { components } from './schema';

// Hand-written API shapes for the auth/users/organization endpoints.
// TIME: these mirror backend/schema.yml by hand. Full-fidelity path: derive
// them from the generated schema.d.ts (`npm run api:types`).

export type Role = 'head_dispatcher' | 'dispatcher' | 'technician';

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  organization: { id: number; name: string; timezone: string };
}

export interface SkillRef {
  id: number;
  name: string;
  description?: string | null;
}

/** GET /technicians/ and /technicians/{id}/ (no coordinates, by design). */
export interface Technician {
  id: number;
  user: User;
  skills: SkillRef[];
  shift_start: string; // "HH:MM:SS"
  shift_end: string;
  phone: string | null;
}

export interface TechnicianUpdate {
  skill_ids?: number[];
  shift_start?: string;
  shift_end?: string;
  phone?: string | null;
}

export interface Page<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface Organization {
  id: number;
  name: string;
  email: string;
  phone: string;
  address: string;
  lat: number | null;
  lng: number | null;
  geocode_status: 'pending' | 'manual' | 'ok' | 'failed';
  timezone: string;
  work_start: string | null; // "HH:MM:SS"
  work_end: string | null;
  scoring_strategy: 'balanced' | 'nearest';
  /** Most jobs the planner gives one technician in a day (urgent jobs may go over). 1-10. */
  max_jobs_per_tech_per_day: number;
  is_configured: boolean;
  version: number;
}

export interface RegisterInput {
  organization_name: string;
  full_name: string;
  email: string;
  password: string;
}

export interface CreateUserInput {
  email: string;
  password: string;
  full_name: string;
  role: Role;
  technician?: { shift_start: string; shift_end: string; skill_ids?: number[] };
}

export const ROLE_LABEL: Record<Role, string> = {
  head_dispatcher: 'Head dispatcher',
  dispatcher: 'Dispatcher',
  technician: 'Technician',
};

// --- jobs: derived from the generated schema (`npm run api:types`) ---
export type Dashboard = components['schemas']['Dashboard'];
export type LiveDay = components['schemas']['LiveDay'];
export type LiveTechnician = components['schemas']['LiveTechnician'];
export type LiveStop = components['schemas']['LiveStop'];
export type DayMetrics = components['schemas']['DayMetrics'];
export type PlanMetrics = components['schemas']['PlanMetrics'];
export type ScheduleResult = components['schemas']['ScheduleResult'];
export type PlannedJob = components['schemas']['PlannedJob'];
export type UnplannedJob = components['schemas']['UnplannedJob'];
export type SkippedJob = components['schemas']['SkippedJob'];
export type PlanReason = components['schemas']['PlanReason'];

export type JobRow = components['schemas']['Job'];
export type JobDetail = components['schemas']['JobDetail'];
/** What a technician sees of their own job (GET /technician/me/jobs/). */
export type TechnicianJob = components['schemas']['TechnicianJob'];
export type JobHistoryRow = components['schemas']['JobHistory'];
export type JobPriority = components['schemas']['PriorityEnum'];
export type JobCreateInput = components['schemas']['JobCreate'];
export type JobUpdateInput = components['schemas']['PatchedJobUpdate'] & { version: number };
export type JobCategory = components['schemas']['CategoryEnum'];
export type GeocodeStatus = components['schemas']['GeocodeStatusEnum'];

export type JobComplexity = components['schemas']['ComplexityEnum'];
export type JobCategoryInfo = components['schemas']['JobCategoryInfo'];

// Same wording as the server's JobCategory labels; the order is the order on the form.
export const CATEGORY_LABEL: Record<JobCategory, string> = {
  hvac: 'Heating & Air Conditioning',
  electrical: 'Electricians',
  plumbing: 'Plumbers',
  appliance: 'Appliances and Repair',
  handyman: 'Contractors & Handymen',
  roofing: 'Roofing',
  locksmith: 'Locksmiths',
  painting: 'Painters',
  landscaping: 'Landscaping',
  tree_service: 'Tree Services',
  cleaning: 'Home Cleaning',
  movers: 'Movers',
  other: 'Other work', // a kind of work the organization added; its skill names it
};

export const COMPLEXITY_LABEL: Record<JobComplexity, string> = { minor: 'Minor', major: 'Major' };

// TIME: starting estimate per category until the algorithm learns real durations.
export const CATEGORY_DEFAULT_MINUTES: Record<JobCategory, number> = {
  hvac: 120,
  electrical: 90,
  plumbing: 90,
  appliance: 60,
  handyman: 60,
  roofing: 240,
  locksmith: 45,
  painting: 240,
  landscaping: 180,
  tree_service: 180,
  cleaning: 120,
  movers: 240,
  other: 60,
};

// US only for now. Keep in step with api.models.US_TIMEZONES.
export const US_TIMEZONES: { value: string; label: string }[] = [
  { value: 'America/New_York', label: 'Eastern' },
  { value: 'America/Chicago', label: 'Central' },
  { value: 'America/Denver', label: 'Mountain' },
  { value: 'America/Phoenix', label: 'Arizona (no daylight saving)' },
  { value: 'America/Los_Angeles', label: 'Pacific' },
  { value: 'America/Anchorage', label: 'Alaska' },
  { value: 'Pacific/Honolulu', label: 'Hawaii' },
];
export const timezoneLabel = (tz: string) =>
  US_TIMEZONES.find((z) => z.value === tz)?.label ?? tz;