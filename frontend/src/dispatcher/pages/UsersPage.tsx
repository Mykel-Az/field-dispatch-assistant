import { useCallback, useEffect, useState } from 'react';
import { useAuth } from '../../auth/useAuth';
import {
  deactivateUser,
  fetchUsers,
  reactivateUser,
} from '../../shared/api/client';
import { ApiError } from '../../shared/api/http';
import {
  HeadCell,
  StackedBody,
  StackedCell,
  StackedHead,
  StackedRow,
  StackedTable,
} from '../../shared/components/StackedTable';
import Dialog from '../../shared/components/Dialog';
import { ui } from '../../shared/ui';
import { ROLE_LABEL, type Role, type User } from '../../shared/api/models';
import ResetPasswordDialog from '../components/ResetPasswordDialog';
import TeamMemberForm from '../components/TeamMemberForm';

export default function UsersPage() {
  const { user: me } = useAuth();
  const [users, setUsers] = useState<User[]>([]);
  const [count, setCount] = useState(0);
  const [roleFilter, setRoleFilter] = useState('');
  const [activeFilter, setActiveFilter] = useState('');
  const [loadError, setLoadError] = useState('');
  const [actionError, setActionError] = useState('');
  const [adding, setAdding] = useState(false);
  const [resetting, setResetting] = useState<User | null>(null);

  const load = useCallback(async () => {
    try {
      const page = await fetchUsers({ role: roleFilter, is_active: activeFilter });
      setUsers(page.results);
      setCount(page.count);
      setLoadError('');
    } catch (err) {
      setLoadError(err instanceof ApiError ? err.message : 'Could not load users.');
    }
  }, [roleFilter, activeFilter]);


  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- data fetch on mount/filter change
    void load();
  }, [load]);
  

  async function toggle(u: User) {
    setActionError('');
    try {
      await (u.is_active ? deactivateUser(u.id) : reactivateUser(u.id));
      await load();
    } catch (err) {
      // 409 last_head arrives as a readable message from the API.
      setActionError(err instanceof ApiError ? err.message : 'Action failed.');
    }
  }

  return (
    <section className={ui.card}>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">Team</h1>
        <button className={ui.btn} onClick={() => setAdding(true)}>
          Add team member
        </button>
      </div>

      {adding && (
        <Dialog title="Add a team member" onClose={() => setAdding(false)}>
          <TeamMemberForm
            onCancel={() => setAdding(false)}
            onDone={() => {
              setAdding(false);
              void load();
            }}
          />
        </Dialog>
      )}

      {resetting && <ResetPasswordDialog target={resetting} onClose={() => setResetting(null)} />}

      <div className={ui.row}>
        <label className={ui.label}>
          Role
          <select className={ui.input} value={roleFilter} onChange={(e) => setRoleFilter(e.target.value)}>
            <option value="">All</option>
            {(Object.keys(ROLE_LABEL) as Role[]).map((r) => (
              <option key={r} value={r}>{ROLE_LABEL[r]}</option>
            ))}
          </select>
        </label>
        <label className={ui.label}>
          Status
          <select className={ui.input} value={activeFilter} onChange={(e) => setActiveFilter(e.target.value)}>
            <option value="">All</option>
            <option value="true">Active</option>
            <option value="false">Deactivated</option>
          </select>
        </label>
      </div>

      {loadError && <p role="alert" className={`${ui.error} mt-3`}>{loadError}</p>}
      {actionError && <p role="alert" className={`${ui.error} mt-3`}>{actionError}</p>}

      <div className="my-4">
        <StackedTable label="Team">
          <StackedHead>
            <HeadCell>Name</HeadCell>
            <HeadCell>Email</HeadCell>
            <HeadCell>Role</HeadCell>
            <HeadCell>Status</HeadCell>
            <HeadCell />
          </StackedHead>
          <StackedBody>
            {users.map((u) => (
              <StackedRow key={u.id} muted={!u.is_active}>
                <StackedCell label="Name">{u.full_name}</StackedCell>
                <StackedCell label="Email"><span className="break-all">{u.email}</span></StackedCell>
                <StackedCell label="Role">{ROLE_LABEL[u.role]}</StackedCell>
                <StackedCell label="Status">{u.is_active ? 'Active' : 'Deactivated'}</StackedCell>
                <StackedCell actions>
                  {u.id !== me?.id && u.is_active && (
                    <button className={ui.btnSmall} onClick={() => setResetting(u)}>Reset password</button>
                  )}
                  {u.id !== me?.id && (
                    <button className={ui.btnSmall} onClick={() => toggle(u)}>{u.is_active ? 'Deactivate' : 'Reactivate'}</button>
                  )}
                </StackedCell>
              </StackedRow>
            ))}
          </StackedBody>
        </StackedTable>
      </div>
      {/* TIME: first page only (50). Full-fidelity: next/previous paging. */}
      {count > users.length && <p className={ui.muted}>Showing {users.length} of {count}.</p>}
    </section>
  );
}