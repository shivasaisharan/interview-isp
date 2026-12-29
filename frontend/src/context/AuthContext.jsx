import React, { useState, useEffect, useCallback } from 'react';
import api, { hasValidStoredToken } from '../services/api';
import supabase, { isSupabaseConfigured } from '../lib/supabaseClient';
import authService from '../services/authService';
import { AuthContext } from './contexts';

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  // Sync session with FastAPI /auth/me
  const syncBackendUser = useCallback(async (token) => {
    try {
      if (token) {
        localStorage.setItem('smart_recruit_token', token);
      }
      if (!hasValidStoredToken()) {
        localStorage.removeItem('smart_recruit_token');
        setUser(null);
        return null;
      }
      const res = await api.get('/auth/me');
      setUser(res.data);
      return res.data;
    } catch (err) {
      console.error("Auth sync error:", err);
      localStorage.removeItem('smart_recruit_token');
      setUser(null);
      return null;
    }
  }, []);

  useEffect(() => {
    let subscription = null;

    const handleSessionExpired = () => {
      localStorage.removeItem('smart_recruit_token');
      localStorage.removeItem('smart_recruit_user');
      setUser(null);
    };

    const handleStorageChange = (e) => {
      if (e.key === 'smart_recruit_token' && !e.newValue) {
        setUser(null);
      }
    };

    window.addEventListener('auth:session-expired', handleSessionExpired);
    window.addEventListener('storage', handleStorageChange);

    const initAuth = async () => {
      if (isSupabaseConfigured) {
        const { data } = supabase.auth.onAuthStateChange(async (event, session) => {
          if (session?.access_token) {
            localStorage.setItem('smart_recruit_token', session.access_token);
            await syncBackendUser(session.access_token);
          } else if (event === 'SIGNED_OUT') {
            localStorage.removeItem('smart_recruit_token');
            setUser(null);
          }
          setLoading(false);
        });
        subscription = data?.subscription;

        const { data: sessionData } = await supabase.auth.getSession();
        if (sessionData?.session?.access_token) {
          await syncBackendUser(sessionData.session.access_token);
        } else {
          setLoading(false);
        }
      } else {
        if (hasValidStoredToken()) {
          await syncBackendUser(localStorage.getItem('smart_recruit_token'));
        } else {
          localStorage.removeItem('smart_recruit_token');
        }
        setLoading(false);
      }
    };

    void initAuth();

    return () => {
      window.removeEventListener('auth:session-expired', handleSessionExpired);
      window.removeEventListener('storage', handleStorageChange);
      if (subscription?.unsubscribe) {
        subscription.unsubscribe();
      }
    };
  }, [syncBackendUser]);

  const loginCandidate = async (email, password) => {
    const cleanEmail = (email || '').trim().toLowerCase();
    if (isSupabaseConfigured) {
      const data = await authService.signIn(cleanEmail, password);
      if (data?.session?.access_token) {
        return await syncBackendUser(data.session.access_token);
      }
    }
    // Fallback directly to FastAPI
    const res = await api.post('/auth/candidate/login', { email: cleanEmail, password });
    localStorage.setItem('smart_recruit_token', res.data.access_token);
    return await syncBackendUser(res.data.access_token);
  };

  const registerCandidate = async (formData) => {
    const cleanPayload = { ...formData, email: (formData?.email || '').trim().toLowerCase() };
    if (isSupabaseConfigured) {
      const data = await authService.signUpCandidate(cleanPayload);
      if (data?.session?.access_token) {
        return await syncBackendUser(data.session.access_token);
      }
    }
    // Fallback directly to FastAPI
    const res = await api.post('/auth/candidate/register', cleanPayload);
    localStorage.setItem('smart_recruit_token', res.data.access_token);
    return await syncBackendUser(res.data.access_token);
  };

  const loginHR = async (email, password) => {
    const cleanEmail = (email || '').trim().toLowerCase();
    if (isSupabaseConfigured) {
      const data = await authService.signIn(cleanEmail, password);
      if (data?.session?.access_token) {
        return await syncBackendUser(data.session.access_token);
      }
    }
    // Fallback directly to FastAPI
    const res = await api.post('/auth/hr/login', { email: cleanEmail, password });
    localStorage.setItem('smart_recruit_token', res.data.access_token);
    return await syncBackendUser(res.data.access_token);
  };

  const registerHR = async (formData) => {
    const cleanPayload = { ...formData, email: (formData?.email || '').trim().toLowerCase() };
    if (isSupabaseConfigured) {
      const data = await authService.signUpHR(cleanPayload);
      if (data?.session?.access_token) {
        return await syncBackendUser(data.session.access_token);
      }
    }
    // Fallback directly to FastAPI
    const res = await api.post('/auth/hr/register', cleanPayload);
    localStorage.setItem('smart_recruit_token', res.data.access_token);
    return await syncBackendUser(res.data.access_token);
  };

  const acceptHrInvite = async (formData) => {
    const cleanPayload = { ...formData, email: (formData?.email || '').trim().toLowerCase() };
    const res = await api.post('/auth/hr/accept-invite', cleanPayload);
    localStorage.setItem('smart_recruit_token', res.data.access_token);
    return await syncBackendUser(res.data.access_token);
  };

  const logout = async () => {
    try {
      if (isSupabaseConfigured) {
        await authService.signOut();
      }
      if (hasValidStoredToken()) {
        await api.post('/auth/logout');
      }
    } catch {
      // Ignore logout network errors while clearing local state
    }
    localStorage.removeItem('smart_recruit_token');
    localStorage.removeItem('smart_recruit_user');
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{
      user,
      loading,
      loginCandidate,
      registerCandidate,
      loginHR,
      registerHR,
      acceptHrInvite,
      logout,
      isCandidate: user?.role === 'candidate',
      isHR: user?.role === 'hr',
      isOrgAdmin: user?.organization?.membership_role === 'admin' || user?.role === 'org_admin',
      isSuperAdmin: user?.role === 'super_admin'
    }}>
      {children}
    </AuthContext.Provider>
  );
};
