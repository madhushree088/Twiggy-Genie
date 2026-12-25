import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api, ApiError } from './api';
import { mergeOrderHistory } from './orderHistory';

const SessionContext = createContext(null);
const TOKEN_KEY = 'twiggy.auth.token';
const LEGACY_TOKEN_KEY = 'twiggy.session.token';
const THREAD_KEY = 'twiggy.session.thread';
const ORDERS_KEY = 'twiggy.session.orders';

sessionStorage.removeItem(LEGACY_TOKEN_KEY);

function createThreadId() {
  const fresh = globalThis.crypto?.randomUUID?.() || `thread-${Date.now()}-${Math.random().toString(16).slice(2)}`;
  sessionStorage.setItem(THREAD_KEY, fresh);
  return fresh;
}

export function SessionProvider({ children }) {
  const [token, setToken] = useState(() => sessionStorage.getItem(TOKEN_KEY));
  const [profile, setProfile] = useState(null);
  const [user, setUser] = useState(null);
  const [orders, setOrders] = useState(() => {
    try { return JSON.parse(sessionStorage.getItem(ORDERS_KEY) || '[]'); } catch { return []; }
  });
  const [loading, setLoading] = useState(Boolean(sessionStorage.getItem(TOKEN_KEY)));
  const [sessionError, setSessionError] = useState('');
  const [authNotice, setAuthNotice] = useState('');
  const [threadId, setThreadId] = useState(() => sessionStorage.getItem(THREAD_KEY) || createThreadId());

  useEffect(() => {
    if (!token) {
      setLoading(false);
      setUser(null);
      setProfile(null);
      return;
    }
    let live = true;
    setLoading(true);
    setSessionError('');
    api.account(token).then((account) => {
      if (live) {
        setUser(account);
        setProfile(account.profile);
      }
    }).catch((error) => {
      if (!live) return;
      if (error.status === 401) {
        sessionStorage.removeItem(TOKEN_KEY);
        setToken(null);
        setUser(null);
        setProfile(null);
      } else setSessionError(error.message);
    }).finally(() => live && setLoading(false));
    return () => { live = false; };
  }, [token]);

  const startSession = useCallback(async (details) => {
    setLoading(true);
    setSessionError('');
    setAuthNotice('');
    try {
      const result = details.mode === 'register'
        ? await api.register({
          full_name: details.full_name,
          email: details.email,
          password: details.password,
        })
        : await api.login({ email: details.email, password: details.password });
      const account = await api.account(result.token);
      sessionStorage.setItem(TOKEN_KEY, result.token);
      sessionStorage.removeItem(ORDERS_KEY);
      setThreadId(createThreadId());
      setToken(result.token);
      setUser(account);
      setProfile(account.profile);
      setOrders([]);
      return account;
    } catch (error) {
      setSessionError(error.message);
      throw error;
    } finally {
      setLoading(false);
    }
  }, []);

  const completeProfile = useCallback(async (details) => {
    if (!token) throw new Error('Sign in before saving your food profile.');
    const savedProfile = await api.saveProfile(token, details);
    setProfile(savedProfile);
    return savedProfile;
  }, [token]);

  const savePreferences = useCallback(async (preferences) => {
    if (!token) throw new Error('Sign in before saving food preferences.');
    const savedProfile = await api.savePreferences(token, preferences);
    setProfile(savedProfile);
    return savedProfile;
  }, [token]);

  const syncPreferenceMemory = useCallback((preferences) => {
    if (!preferences) return;
    setProfile((current) => current ? { ...current, ...preferences } : current);
  }, []);

  const logout = useCallback(async () => {
    const activeToken = token;
    sessionStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(THREAD_KEY);
    sessionStorage.removeItem(ORDERS_KEY);
    setToken(null);
    setUser(null);
    setProfile(null);
    setOrders([]);
    setThreadId(createThreadId());
    setSessionError('');
    setAuthNotice('');
    if (!activeToken) return;
    try {
      await api.logout(activeToken);
    } catch (error) {
      if (!(error instanceof ApiError)) throw error;
      setAuthNotice(`Your browser session was cleared, but the server could not confirm token revocation: ${error.message}`);
    }
  }, [token]);

  const rememberOrder = useCallback((order) => {
    setOrders((current) => {
      const next = [order, ...current.filter((item) => item.order_id !== order.order_id)];
      sessionStorage.setItem(ORDERS_KEY, JSON.stringify(next));
      return next;
    });
  }, []);

  const refreshOrders = useCallback(async () => {
    const history = await api.orders(token);
    setOrders((current) => {
      const next = mergeOrderHistory(history, current);
      sessionStorage.setItem(ORDERS_KEY, JSON.stringify(next));
      return next;
    });
    return history;
  }, [token]);

  const value = useMemo(() => ({ token, user, profile, loading, sessionError, authNotice, threadId, orders,
    startSession, completeProfile, savePreferences, syncPreferenceMemory, logout, rememberOrder, refreshOrders }),
  [token, user, profile, loading, sessionError, authNotice, threadId, orders, startSession, completeProfile,
    savePreferences, syncPreferenceMemory, logout, rememberOrder, refreshOrders]);
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession() {
  const value = useContext(SessionContext);
  if (!value) throw new Error('useSession must be used inside SessionProvider');
  return value;
}
