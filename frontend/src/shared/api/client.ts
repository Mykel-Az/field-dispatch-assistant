import { filterQuery, NO_FILTERS, type JobFilterValues } from '../filters';
import type { components } from './schema';
import { get, patch, post } from './http';
import type {
  CreateUserInput,
  JobCreateInput,
  JobDetail,
  JobRow,
  JobUpdateInput,
  Organization,
  Page,
  RegisterInput,
  Dashboard,
  LiveDay,
  DayMetrics,
  JobCategoryInfo,
  ScheduleResult,
  User,
  Technician,
  TechnicianJob,
  TechnicianUpdate,
} from './models';

export type Skill = components['schemas']['Skill'];
export type Health = components['schemas']['Health'];

export const checkHealth = () => get<Health>('/health/');
export const fetchSkills = () => get<Skill[]>('/skills/');
/** Add a skill of this organization's own; a name that exists (any case) returns that skill. */
export const createSkill = (name: string) => post<Skill>('/skills/', { name });
/** Each category with the skills that may do a major job and a minor one (ADR-034). */
export const fetchJobCategories = () => get<JobCategoryInfo[]>('/job-categories/');

// --- auth ---
export const fetchMe = () => get<User>('/auth/me/', { skipUnauthorizedHandler: true });
export const login = (email: string, password: string) =>
  post<User>('/auth/login/', { email, password });
export const register = (input: RegisterInput) => post<User>('/auth/register/', input);
export const logout = () => post<void>('/auth/logout/');
export const changePassword = (current_password: string, new_password: string) =>
  post<void>('/auth/change-password/', { current_password, new_password });

// --- roads on the map (ADR-048) ---
/** The roads between these points as [lat, lng] pairs, or null to keep the straight line. */
export const fetchRoadLine = async (points: [number, number][]) =>
  (await post<{ line: [number, number][] | null }>('/routes/road/', { points })).line;

// --- users (head dispatcher only) ---
/** Sets another user's password; their open sessions end. */
export const setUserPassword = (id: number, new_password: string) =>
  post<void>(`/users/${id}/set-password/`, { new_password });
export interface UserFilters {
  role?: string;
  is_active?: string;
}
export const fetchUsers = (filters: UserFilters = {}) => {
  const params = new URLSearchParams();
  if (filters.role) params.set('role', filters.role);
  if (filters.is_active) params.set('is_active', filters.is_active);
  const qs = params.toString();
  return get<Page<User>>(`/users/${qs ? `?${qs}` : ''}`);
};
export const createUser = (input: CreateUserInput) => post<User>('/users/', input);
export const deactivateUser = (id: number) => post<User>(`/users/${id}/deactivate/`);
export const reactivateUser = (id: number) => post<User>(`/users/${id}/reactivate/`);

// --- organization ---
export const fetchOrganization = () => get<Organization>('/organization/');
export const updateOrganization = (
  input: Partial<Omit<Organization, 'id' | 'geocode_status' | 'is_configured'>> & {
    version: number;
  },
) => patch<Organization>('/organization/', input);

// --- technicians ---
export const fetchTechnicians = () => get<Technician[]>('/technicians/');
export const updateTechnician = (id: number, input: TechnicianUpdate) =>
  patch<Technician>(`/technicians/${id}/`, input);

// --- planning (dispatcher and head dispatcher) ---
/** What the planner last decided for a day, read back (default: today). */
export const fetchSchedule = (date?: string) =>
  get<ScheduleResult>(`/schedule/${date ? `?date=${encodeURIComponent(date)}` : ''}`);

/** The day's plan measured against a naive round-robin on the same jobs (ADR-030). */
/** The day at a glance for the dashboard (default: today on the organization's clock). */
export const fetchDashboard = (date?: string, weekFrom?: string) => {
  const query = new URLSearchParams();
  if (date) query.set('date', date);
  if (weekFrom) query.set('week_from', weekFrom);
  const text = query.toString();
  return get<Dashboard>(`/dashboard/${text ? `?${text}` : ''}`);
};

/** Each technician's day as logged, for the live map (default: today on the organization's clock). */
export const fetchLive = (date?: string) =>
  get<LiveDay>(`/live/${date ? `?date=${encodeURIComponent(date)}` : ''}`);

export const fetchScheduleMetrics = (date?: string) =>
  get<DayMetrics>(`/schedule/metrics/${date ? `?date=${encodeURIComponent(date)}` : ''}`);

/** Plan the unassigned jobs of one day (default: today on the organization's clock). */
export const generateSchedule = (date?: string, replan = false) =>
  post<ScheduleResult>('/schedule/generate/', {
    ...(date ? { date } : {}),
    ...(replan ? { replan: true } : {}),
  });

// --- jobs (dispatcher and head dispatcher) ---
export const fetchJobs = (filters: JobFilterValues = NO_FILTERS, page = 1) => {
  const params = filterQuery(filters);
  if (page > 1) params.set('page', String(page));
  const qs = params.toString();
  return get<Page<JobRow>>(`/jobs/${qs ? `?${qs}` : ''}`);
};
export const fetchJob = (id: number) => get<JobDetail>(`/jobs/${id}/`);
export const createJob = (input: JobCreateInput) => post<JobDetail>('/jobs/', input);
export const updateJob = (id: number, input: JobUpdateInput) =>
  patch<JobDetail>(`/jobs/${id}/`, input);
export const cancelJob = (id: number, reason: string) =>
  post<JobDetail>(`/jobs/${id}/cancel/`, { reason });
export const assignJob = (id: number, technicianId: number, version: number) =>
  post<JobDetail>(`/jobs/${id}/assign/`, { technician_id: technicianId, version });
export const unassignJob = (id: number, version: number) =>
  post<JobDetail>(`/jobs/${id}/unassign/`, { version });
/** The dispatcher closes a job a technician left Ongoing: done, or not finished with a new day. */
export const closeJob = (
  id: number,
  input: { version: number; outcome: 'completed' | 'incomplete'; reason?: string; follow_up_date?: string },
) => post<JobDetail>(`/jobs/${id}/close/`, input);
/** Change the day an Incomplete job will be done. */
export const setFollowUp = (id: number, version: number, followUpDate: string) =>
  post<JobDetail>(`/jobs/${id}/follow-up/`, { version, follow_up_date: followUpDate });

/** What force-assigning an urgent job did (or, with `dry_run`, would do). */
export type ForceAssignResult = components['schemas']['ForceAssignResult'];
export const forceAssignJob = (id: number, technicianId: number, version: number, dryRun = false) =>
  post<ForceAssignResult>(`/jobs/${id}/force-assign/`, {
    technician_id: technicianId,
    version,
    dry_run: dryRun,
  });

// --- the technician's own day (technician role only) ---
/** My jobs for a day in visiting order (default: today on the organization's clock). */
export const fetchMyJobs = (date?: string) =>
  get<TechnicianJob[]>(`/technician/me/jobs/${date ? `?date=${encodeURIComponent(date)}` : ''}`);
// Each action is safe to repeat: a second tap answers 200 with the job as it is.
export const arriveJob = (id: number) => post<TechnicianJob>(`/technician/me/jobs/${id}/arrive/`);
export const completeJob = (id: number) =>
  post<TechnicianJob>(`/technician/me/jobs/${id}/complete/`);
/** Could not finish: needs a reason. The job becomes Incomplete and the dispatcher is told. */
export const incompleteJob = (id: number, reason: string, followUpDate: string) =>
  post<TechnicianJob>(`/technician/me/jobs/${id}/incomplete/`, {
    reason,
    follow_up_date: followUpDate,
  });
/** The job cannot be done at all (wrong address, refused, not as described). Also Incomplete. */
export const notViableJob = (id: number, reason: string) =>
  post<TechnicianJob>(`/technician/me/jobs/${id}/not-viable/`, { reason });

export interface AddressCheck {
  status: 'ok' | 'approximate' | 'failed' | 'pending' | 'manual';
  lat: number | null;
  lng: number | null;
  label: string;
}
export const lookupAddress = (address: string, postalCode: string) =>
  post<AddressCheck>('/geocode/lookup/', { address, postal_code: postalCode });
export const pinJob = (id: number, lat: number, lng: number, version: number) =>
  post<JobDetail>(`/jobs/${id}/location/`, { lat, lng, version });
export const retryGeocode = (id: number, version: number) =>
  post<JobDetail>(`/jobs/${id}/retry-geocode/`, { version });

export interface MapPin {
  id: number;
  lat: number;
  lng: number;
  status: string;
  technician_id: number | null;
  is_urgent: boolean;
  /** The day the job is planned for, YYYY-MM-DD on the organization's clock. */
  scheduled_date: string;
  /** Stop number on the technician's day; null until the planner has placed the job. */
  sequence_position: number | null;
}
export const fetchMapJobs = (filters: JobFilterValues = NO_FILTERS) => {
  const params = filterQuery(filters);
  const qs = params.toString();
  return get<{ results: MapPin[]; truncated: boolean }>(`/map/jobs/${qs ? `?${qs}` : ''}`);
};

// --- Notifications (ADR-043): what technicians did in the field, for dispatchers ---
export type Notifications = components['schemas']['Notifications'];
export type NotificationGroup = components['schemas']['NotificationGroup'];
export const fetchNotifications = () => get<Notifications>('/notifications/');
export const markNotificationsRead = () => post<void>('/notifications/read/', {});
