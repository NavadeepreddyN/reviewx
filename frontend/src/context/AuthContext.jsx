import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, ensureCsrfCookie } from "../services/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [organizations, setOrganizations] = useState([]);
  const [loading, setLoading] = useState(true);

  const loadOrganizations = useCallback(async () => {
    try {
      const data = await api.get("/orgs/");
      const results = data.results || [];
      setOrganizations(results);
      return results;
    } catch {
      setOrganizations([]);
      return [];
    }
  }, []);

  const bootstrap = useCallback(async () => {
    setLoading(true);
    try {
      await ensureCsrfCookie();
      const me = await api.get("/auth/me/");
      setUser(me.user);
      await loadOrganizations();
    } catch {
      setUser(null);
      setOrganizations([]);
    } finally {
      setLoading(false);
    }
  }, [loadOrganizations]);

  useEffect(() => {
    bootstrap();
  }, [bootstrap]);

  const login = async (email, password) => {
    const data = await api.post("/auth/login/", { email, password });
    setUser(data.user);
    const orgs = await loadOrganizations();
    return { user: data.user, organizations: orgs };
  };

  const register = async (payload) => {
    const data = await api.post("/auth/register/", payload);
    setUser(data.user);
    const orgs = await loadOrganizations();
    return { user: data.user, organizations: orgs };
  };

  const logout = async () => {
    try {
      await api.post("/auth/logout/");
    } finally {
      setUser(null);
      setOrganizations([]);
    }
  };

  const updateUser = (nextUser) => setUser(nextUser);

  return (
    <AuthContext.Provider
      value={{
        user,
        organizations,
        loading,
        login,
        register,
        logout,
        updateUser,
        reloadOrganizations: loadOrganizations,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuthContext() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
