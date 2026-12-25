import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { api, setToken } from './api';

export type Role = 'viewer' | 'operator' | 'supervisor' | 'admin';
export type Tenant = 'north-utility' | 'south-utility';

export const SUBJECTS: Record<Role, string> = {
  viewer: 'vic.viewer@demo.local',
  operator: 'ana.operator@demo.local',
  supervisor: 'sam.supervisor@demo.local',
  admin: 'root.admin@demo.local',
};

interface AuthState {
  role: Role;
  tenant: Tenant;
  ready: boolean;
  error: string | null;
  setRole: (role: Role) => void;
  setTenant: (tenant: Tenant) => void;
  subject: string;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [role, setRole] = useState<Role>('operator');
  const [tenant, setTenant] = useState<Tenant>('north-utility');
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (r: Role, t: Tenant) => {
    setReady(false);
    try {
      const body = await api<{ access_token: string }>('/v1/auth/dev-token', {
        method: 'POST',
        body: { subject: SUBJECTS[r], tenant: t, roles: [r] },
      });
      setToken(body.access_token);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Token request failed');
    } finally {
      setReady(true);
    }
  }, []);

  useEffect(() => {
    void load(role, tenant);
  }, [role, tenant, load]);

  const value = useMemo<AuthState>(
    () => ({ role, tenant, ready, error, setRole, setTenant, subject: SUBJECTS[role] }),
    [role, tenant, ready, error],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
