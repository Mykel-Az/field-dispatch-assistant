import { useEffect, useState } from 'react';
import { fetchAiStatus } from '../../shared/api/client';

/** True only when the server says AI assist is on. Any failure means off: the page works without it. */
export function useAiEnabled(): boolean {
  const [enabled, setEnabled] = useState(false);
  useEffect(() => {
    let live = true;
    fetchAiStatus()
      .then((s) => live && setEnabled(s.enabled))
      .catch(() => live && setEnabled(false));
    return () => {
      live = false;
    };
  }, []);
  return enabled;
}
