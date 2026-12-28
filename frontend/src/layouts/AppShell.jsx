import React, { useEffect, useMemo, useRef, useState } from "react";
import { NavLink, useNavigate, useParams } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Bell,
  Bug,
  ChevronDown,
  ChevronRight,
  FolderGit2,
  GitPullRequest,
  LayoutDashboard,
  LogOut,
  Menu,
  Plug,
  Search,
  Settings,
  ShieldAlert,
  Sliders,
  X,
} from "lucide-react";
import { BrandWordmark } from "../components/BrandMark";
import { useAuth } from "../hooks/useAuth";
import { api } from "../services/api";

function getInitials(name = "") {
  return (
    name
      .split(" ")
      .filter(Boolean)
      .slice(0, 2)
      .map((p) => p[0].toUpperCase())
      .join("") || "RX"
  );
}

export function AppShell({ title, children }) {
  const { orgSlug } = useParams();
  const navigate = useNavigate();
  const { user, organizations, logout } = useAuth();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);
  const [activeRunsCount, setActiveRunsCount] = useState(0);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);

  const searchRef = useRef(null);
  const menuRef = useRef(null);

  const activeOrg = organizations.find((o) => o.slug === orgSlug) || organizations[0];
  const base = `/o/${orgSlug}`;

  const navGroups = useMemo(
    () => [
      {
        label: "Overview",
        items: [{ to: `${base}/dashboard`, label: "Dashboard", icon: LayoutDashboard }],
      },
      {
        label: "Code Review",
        items: [
          { to: `${base}/repositories`, label: "Repositories", icon: FolderGit2 },
          { to: `${base}/pull-requests`, label: "Pull Requests", icon: GitPullRequest },
          { to: `${base}/findings`, label: "Findings", icon: Bug },
        ],
      },
      {
        label: "Intelligence",
        items: [
          { to: `${base}/quality`, label: "Code Quality", icon: Activity },
          { to: `${base}/security`, label: "Security", icon: ShieldAlert },
          { to: `${base}/analytics`, label: "Analytics", icon: BarChart3 },
        ],
      },
      {
        label: "Configure",
        items: [
          { to: `${base}/rules`, label: "Custom Rules", icon: Sliders },
          { to: `${base}/integrations`, label: "Integrations", icon: Plug },
          { to: `${base}/notifications`, label: "Notifications", icon: Bell },
          { to: `${base}/settings`, label: "Settings", icon: Settings },
        ],
      },
    ],
    [base]
  );

  const flatNavItems = useMemo(() => navGroups.flatMap((g) => g.items), [navGroups]);
  const filteredJumpItems = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return flatNavItems.slice(0, 7);
    return flatNavItems.filter((item) => item.label.toLowerCase().includes(q));
  }, [flatNavItems, searchQuery]);

  useEffect(() => {
    let active = true;
    if (!orgSlug || !user) return undefined;
    api
      .get(`/orgs/${orgSlug}/notifications/unread-count/`)
      .then((res) => {
        if (active && typeof res.unread_count === "number") setUnreadCount(res.unread_count);
      })
      .catch(() => {
        if (active) setUnreadCount(0);
      });
    api
      .get(`/orgs/${orgSlug}/analysis-runs/?status=running&page_size=5`)
      .then((res) => {
        if (active) setActiveRunsCount(res.count || 0);
      })
      .catch(() => {
        if (active) setActiveRunsCount(0);
      });
    return () => {
      active = false;
    };
  }, [orgSlug, user]);

  useEffect(() => {
    const handleOutside = (e) => {
      if (searchRef.current && !searchRef.current.contains(e.target)) setSearchOpen(false);
      if (menuRef.current && !menuRef.current.contains(e.target)) setMenuOpen(false);
    };
    const handleKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen(true);
        searchRef.current?.querySelector("input")?.focus();
      } else if (e.key === "Escape") {
        setSearchOpen(false);
        setMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("keydown", handleKey);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("keydown", handleKey);
    };
  }, []);

  const handleLogout = async () => {
    setMenuOpen(false);
    await logout();
    navigate("/login");
  };

  return (
    <div className="rx-shell">
      <aside className={`rx-sidebar ${sidebarOpen ? "is-open" : ""}`} aria-label="Primary navigation">
        <div className="rx-sidebar-brand rx-row-between">
          <BrandWordmark size={28} textSize={15.5} />
          <button
            type="button"
            className="rx-icon-btn rx-mobile-toggle"
            aria-label="Close navigation"
            onClick={() => setSidebarOpen(false)}
          >
            <X size={18} />
          </button>
        </div>

        <div className="rx-sidebar-org">
          <label
            htmlFor="rx-org-switcher"
            className="rx-muted"
            style={{ display: "block", marginBottom: 4, fontSize: 10.5, fontWeight: 700, letterSpacing: "0.05em" }}
          >
            ORGANIZATION
          </label>
          <select
            id="rx-org-switcher"
            className="rx-org-select"
            value={orgSlug || ""}
            onChange={(e) => {
              if (e.target.value) navigate(`/o/${e.target.value}/dashboard`);
            }}
          >
            {organizations.map((org) => (
              <option key={org.id} value={org.slug}>
                {org.name}
              </option>
            ))}
          </select>
        </div>

        <nav className="rx-nav">
          {navGroups.map((group) => (
            <div key={group.label}>
              <div className="rx-nav-group-label">{group.label}</div>
              <ul className="rx-nav-list">
                {group.items.map(({ to, label, icon: Icon }) => (
                  <li key={to}>
                    <NavLink
                      to={to}
                      onClick={() => setSidebarOpen(false)}
                      className={({ isActive }) => `rx-nav-link ${isActive ? "is-active" : ""}`}
                    >
                      <Icon size={16} strokeWidth={1.75} />
                      <span>{label}</span>
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>

        <div style={{ padding: "12px 14px", borderTop: "1px solid var(--rx-border)" }}>
          <div className="rx-row-between">
            <div className="rx-row" style={{ minWidth: 0 }}>
              <div className="rx-avatar">{getInitials(user?.full_name)}</div>
              <div style={{ minWidth: 0 }}>
                <div
                  style={{
                    fontSize: 12.5,
                    fontWeight: 600,
                    color: "var(--rx-text)",
                    whiteSpace: "nowrap",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                  }}
                >
                  {user?.full_name}
                </div>
                <div
                  className="rx-muted"
                  style={{ fontSize: 11, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}
                >
                  {user?.email}
                </div>
              </div>
            </div>
            <button
              type="button"
              className="rx-icon-btn"
              title="Sign out"
              aria-label="Sign out"
              onClick={handleLogout}
            >
              <LogOut size={15} strokeWidth={1.75} />
            </button>
          </div>
        </div>
      </aside>

      <div className="rx-main">
        <header className="rx-topbar">
          <div className="rx-topbar-left">
            <button
              type="button"
              className="rx-icon-btn rx-mobile-toggle"
              aria-label="Open navigation"
              onClick={() => setSidebarOpen(true)}
            >
              <Menu size={18} />
            </button>
            <div className="rx-breadcrumb">
              <span className="rx-header-org-chip">{activeOrg?.name || orgSlug}</span>
              <span style={{ color: "var(--rx-border-strong)", fontSize: 15, fontWeight: 300 }}>/</span>
              <strong style={{ color: "var(--rx-text)", fontSize: 13.5, fontWeight: 600, letterSpacing: "-0.015em" }}>{title}</strong>
            </div>
          </div>

          <div className="rx-topbar-center" ref={searchRef}>
            <Search
              size={14}
              style={{
                position: "absolute",
                left: 10,
                top: "50%",
                transform: "translateY(-50%)",
                color: "var(--rx-text-muted)",
                pointerEvents: "none",
              }}
            />
            <input
              type="text"
              className="rx-quick-search"
              placeholder="Search or jump to…"
              aria-label="Quick navigation search"
              value={searchQuery}
              onFocus={() => setSearchOpen(true)}
              onChange={(e) => {
                setSearchQuery(e.target.value);
                setSearchOpen(true);
              }}
            />
            <kbd className="rx-kbd">Ctrl K</kbd>
            {searchOpen && (
              <div className="rx-header-dropdown rx-header-dropdown-left" role="listbox">
                {filteredJumpItems.length === 0 ? (
                  <div className="rx-muted" style={{ padding: "8px 10px", fontSize: 12 }}>
                    No matching views
                  </div>
                ) : (
                  filteredJumpItems.map(({ to, label, icon: Icon }) => (
                    <button
                      key={to}
                      type="button"
                      className="rx-header-menu-item"
                      onClick={() => {
                        setSearchOpen(false);
                        setSearchQuery("");
                        navigate(to);
                      }}
                    >
                      <Icon size={14} style={{ color: "var(--rx-accent)" }} />
                      <span>{label}</span>
                    </button>
                  ))
                )}
              </div>
            )}
          </div>

          <div className="rx-topbar-right" ref={menuRef}>
            {activeRunsCount > 0 && (
              <button
                type="button"
                className="rx-active-run-pill"
                style={{ cursor: "pointer" }}
                onClick={() => navigate(`${base}/dashboard`)}
              >
                <span className="rx-live-dot" />
                {activeRunsCount} running
              </button>
            )}

            <button
              type="button"
              className="rx-icon-btn rx-notif-btn"
              title={unreadCount > 0 ? `${unreadCount} unread notifications` : "Notifications"}
              aria-label={unreadCount > 0 ? `${unreadCount} unread notifications` : "Notifications"}
              onClick={() => navigate(`${base}/notifications`)}
            >
              <Bell size={17} strokeWidth={1.75} />
              {unreadCount > 0 && (
                <span className="rx-notif-badge">{unreadCount > 99 ? "99+" : unreadCount}</span>
              )}
            </button>

            <button
              type="button"
              className="rx-user-trigger"
              aria-haspopup="menu"
              aria-expanded={menuOpen}
              onClick={() => setMenuOpen((v) => !v)}
            >
              <span className="rx-avatar" style={{ width: 26, height: 26, fontSize: 10.5 }}>
                {getInitials(user?.full_name)}
              </span>
              <span className="rx-user-trigger-meta" style={{ display: "flex", flexDirection: "column", alignItems: "flex-start", lineHeight: 1.15 }}>
                <span style={{ fontSize: 12.5, fontWeight: 600, color: "var(--rx-text)" }}>
                  {user?.full_name?.split(" ")[0] || "Account"}
                </span>
                <span style={{ fontSize: 10.5, color: "var(--rx-text-muted)", textTransform: "capitalize" }}>
                  {activeOrg?.my_role || "member"}
                </span>
              </span>
              <ChevronDown size={13} style={{ color: "var(--rx-text-muted)" }} />
            </button>

            {menuOpen && (
              <div className="rx-header-dropdown" role="menu">
                <div style={{ padding: "8px 10px", borderBottom: "1px solid var(--rx-border)", marginBottom: 4 }}>
                  <div style={{ fontSize: 12.5, fontWeight: 600, color: "var(--rx-text)" }}>{user?.full_name}</div>
                  <div className="rx-muted" style={{ fontSize: 11 }}>{user?.email}</div>
                </div>
                <button
                  type="button"
                  className="rx-header-menu-item"
                  onClick={() => {
                    setMenuOpen(false);
                    navigate(`${base}/integrations`);
                  }}
                >
                  <Plug size={14} />
                  <span>Integrations</span>
                </button>
                <button
                  type="button"
                  className="rx-header-menu-item"
                  onClick={() => {
                    setMenuOpen(false);
                    navigate(`${base}/settings`);
                  }}
                >
                  <Settings size={14} />
                  <span>Organization Settings</span>
                </button>
                <div style={{ height: 1, backgroundColor: "var(--rx-border)", margin: "4px 0" }} />
                <button
                  type="button"
                  className="rx-header-menu-item rx-header-menu-danger"
                  onClick={handleLogout}
                >
                  <LogOut size={14} />
                  <span>Sign Out</span>
                </button>
              </div>
            )}
          </div>
        </header>

        <main className="rx-content">{children}</main>
      </div>
    </div>
  );
}
