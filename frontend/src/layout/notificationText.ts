import { durationText } from '../shared/duration';

/** One line for what a technician did, e.g. "Sam Tech finished the job". */
export function notificationText(kind: string, technician: string, reason: string): string {
  switch (kind) {
    case 'ongoing':
      return `${technician} arrived`;
    case 'completed':
      return `${technician} finished the job`;
    case 'incomplete':
      return `${technician} could not finish${reason ? `: ${reason}` : ''}`;
    case 'not_viable':
      return `${technician} says it cannot be done${reason ? `: ${reason}` : ''}`;
    default:
      return `${technician} changed the status to ${kind}`;
  }
}

/** "just now", "12 min ago", "2 h ago", or the date for older ones. */
export function agoText(at: string, now: number = Date.now()): string {
  const minutes = Math.max(0, Math.round((now - new Date(at).getTime()) / 60000));
  if (minutes < 1) return 'just now';
  if (minutes < 24 * 60) return `${durationText(minutes)} ago`;
  return new Date(at).toLocaleDateString();
}
