import React, { createContext, useContext, useEffect, useState } from 'react';
import { api } from '../api';

export interface UserProfile {
  id: number;
  email: string;
  display_name: string;
  badge_id?: string;
  department?: string;
  role: string;
  role_label: string;
  mfa_enabled: boolean;
  permissions: string[];
}

interface AuthCtx {
  user: UserProfile | null;
  demoMode: boolean;
  loading: boolean;
  login: (email: string, password: string, totpCode?: string) => Promise<{ mfaRequired?: boolean }>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthCtx>({} as AuthCtx);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [demoMode, setDemoMode] = useState(true);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const token = sessionStorage.getItem('tc_access_token');
    if (!token) {
      setLoading(false);
      return;
    }
    api
      .get('/auth/me')
      .then((r) => {
        setUser(r.data.user);
        setDemoMode(r.data.demo_mode);
      })
      .catch(() => {
        sessionStorage.removeItem('tc_access_token');
        sessionStorage.removeItem('tc_refresh_token');
      })
      .finally(() => setLoading(false));
  }, []);

  const login = async (email: string, password: string, totpCode?: string) => {
    const { data } = await api.post('/auth/login', {
      email,
      password,
      totp_code: totpCode || undefined,
    });
    if (data.mfa_required) return { mfaRequired: true };
    sessionStorage.setItem('tc_access_token', data.access_token);
    sessionStorage.setItem('tc_refresh_token', data.refresh_token);
    setUser(data.user);
    return {};
  };

  const logout = async () => {
    const refresh = sessionStorage.getItem('tc_refresh_token');
    try {
      if (refresh) await api.post('/auth/logout', { refresh_token: refresh });
    } catch {
      // ignore
    }
    sessionStorage.removeItem('tc_access_token');
    sessionStorage.removeItem('tc_refresh_token');
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, demoMode, loading, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
