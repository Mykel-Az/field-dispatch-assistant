import type { JobDetail } from '../../shared/api/models';

/** Says why the system left a job for a person, and how many times it moved it on. */
export function CarryOverNotice({
  job,
}: {
  job: Pick<JobDetail, 'attention_reason' | 'carried_over_count'>;
}) {
  const { attention_reason: reason, carried_over_count: count } = job;
  if (!reason && count === 0) return null;
  const moved =
    count > 0 && !reason.startsWith('Carried over')
      ? `Carried over ${count} ${count === 1 ? 'time' : 'times'}`
      : '';
  return (
    <p
      role="status"
      className="mb-5 rounded-xl bg-warn-soft px-4 py-3 text-sm font-medium text-warn-ink"
    >
      {[reason, moved].filter(Boolean).join(' · ')}
      {reason && '. Give it a new day or cancel it.'}
    </p>
  );
}
