import { useEffect, useState } from 'react';
import { fetchAiStatus, type AiStatus } from '../../shared/api/client';

/** What the server and the organization allow. Any failure means off: pages work without AI. */
export function useAiStatus(): AiStatus | null {
  const [status, setStatus] = useState<AiStatus | null>(null);
  useEffect(() => {
    let live = true;
    fetchAiStatus()
      .then((s) => live && setStatus(s))
      .catch(() => live && setStatus(null));
    return () => {
      live = false;
    };
  }, []);
  return status;
}

/** True only when AI is on for the server and this organization allows this kind of use. */
export function useAiEnabled(kind: 'intake' | 'explain'): boolean {
  return useAiStatus()?.[kind] ?? false;
}
