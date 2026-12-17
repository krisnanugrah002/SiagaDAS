import { createContext, useContext, useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  clearStoredToken,
  fetchMeRequest,
  getStoredToken,
  loginRequest,
  setStoredToken,
} from '../lib/api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const queryClient = useQueryClient();
  const [token, setToken] = useState(() => getStoredToken());

  const meQuery = useQuery({
    queryKey: ['auth', 'me', token],
    queryFn: fetchMeRequest,
    enabled: Boolean(token),
    retry: false,
  });

  useEffect(() => {
    if (meQuery.isError && meQuery.error?.status === 401) {
      clearStoredToken();
      setToken(null);
    }
  }, [meQuery.isError, meQuery.error]);

  const loginMutation = useMutation({
    mutationFn: loginRequest,
    onSuccess: (data) => {
      setStoredToken(data.access_token);
      setToken(data.access_token);
      queryClient.setQueryData(['auth', 'me', data.access_token], data.user);
    },
  });

  const logout = () => {
    clearStoredToken();
    setToken(null);
    queryClient.removeQueries({ queryKey: ['auth'] });
  };

  const value = {
    token,
    user: meQuery.data || null,
    isAuthenticated: Boolean(token && meQuery.data),
    isLoading: Boolean(token && meQuery.isLoading),
    login: loginMutation.mutateAsync,
    isLoggingIn: loginMutation.isPending,
    logout,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth harus digunakan di dalam AuthProvider');
  }
  return ctx;
}
