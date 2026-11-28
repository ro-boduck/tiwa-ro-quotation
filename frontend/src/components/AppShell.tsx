"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import {
  BookOpen,
  FilePlus2,
  Folder,
  KeyRound,
  LogOut,
  Menu,
  Package,
  Settings,
  X,
} from "lucide-react";
import { api, getAuthToken, setAuthToken } from "@/lib/api";
import { AuthUser } from "@/lib/types";
import { TiwaEmblem } from "./YugaGraphics";

const NAV_ITEMS = [
  { href: "/", label: "Daftar Proyek", icon: Folder },
  { href: "/projects/new", label: "Buat Penawaran", icon: FilePlus2 },
  { href: "/catalog", label: "Katalog Komponen", icon: Package },
  { href: "/knowledge", label: "Manual FilmTec™ (RAG)", icon: BookOpen },
  { href: "/settings", label: "API & Konfigurasi", icon: Settings },
];

type SidebarContextValue = {
  openMobileSidebar: () => void;
  user: AuthUser | null;
  openLoginModal: () => void;
};

const SidebarContext = createContext<SidebarContextValue>({
  openMobileSidebar: () => undefined,
  user: null,
  openLoginModal: () => undefined,
});

export function useWorkspaceShell() {
  return useContext(SidebarContext);
}

export function WorkspaceTopbar({
  title,
  leftExtra,
  right,
}: {
  title: string;
  leftExtra?: React.ReactNode;
  right?: React.ReactNode;
}) {
  const { openMobileSidebar } = useWorkspaceShell();
  return (
    <header className="h-16 px-5 md:px-8 bg-white border-b border-[#E2E8F0] flex items-center justify-between gap-4 sticky top-0 z-20">
      <div className="flex items-center gap-3 min-w-0">
        <button
          type="button"
          onClick={openMobileSidebar}
          aria-label="Buka navigasi"
          className="lg:hidden w-[38px] h-[38px] rounded-[8px] border border-[#E2E8F0] bg-white text-[#0F172A] inline-flex items-center justify-center shrink-0 hover:bg-[#F1F5F9]"
        >
          <Menu className="w-[18px] h-[18px]" strokeWidth={1.75} aria-hidden="true" />
        </button>
        {leftExtra}
        <h1 className="text-[17px] font-semibold tracking-[-0.015em] text-[#0F172A] truncate">
          {title}
        </h1>
      </div>
      {right && <div className="flex items-center gap-2.5 shrink-0">{right}</div>}
    </header>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loginOpen, setLoginOpen] = useState(false);
  const [username, setUsername] = useState("engineer");
  const [password, setPassword] = useState("tiwa2026");
  const [loginError, setLoginError] = useState<string | null>(null);
  const [loggingIn, setLoggingIn] = useState(false);

  const loadSession = useCallback(async () => {
    const token = getAuthToken();
    if (!token) {
      setUser(null);
      return;
    }
    try {
      const me = await api.me();
      setUser(me);
    } catch {
      setAuthToken(null);
      setUser(null);
      setLoginOpen(true);
    }
  }, []);

  useEffect(() => {
    loadSession();
    const onAuthReq = () => setLoginOpen(true);
    window.addEventListener("tiwa-auth-required", onAuthReq);
    return () => window.removeEventListener("tiwa-auth-required", onAuthReq);
  }, [loadSession]);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoggingIn(true);
    setLoginError(null);
    try {
      const res = await api.login(username, password);
      setAuthToken(res.access_token);
      setUser(res.user);
      setLoginOpen(false);
      window.dispatchEvent(new Event("tiwa-auth-changed"));
      router.refresh();
    } catch (err: unknown) {
      setLoginError(err instanceof Error ? err.message : "Login gagal");
    } finally {
      setLoggingIn(false);
    }
  };

  const handleLogout = () => {
    setAuthToken(null);
    setUser(null);
    setLoginOpen(true);
  };

  const initials = (user?.username || "TW").slice(0, 2).toUpperCase();
  const roleLabel = user?.role
    ? user.role.charAt(0).toUpperCase() + user.role.slice(1).toLowerCase()
    : "Tamu";

  return (
    <SidebarContext.Provider
      value={{
        openMobileSidebar: () => setSidebarOpen(true),
        user,
        openLoginModal: () => setLoginOpen(true),
      }}
    >
      <div className="min-h-screen flex w-full bg-[#F4F6FA] text-[#0F172A]">
        {/* Mobile Backdrop */}
        {sidebarOpen && (
          <div
            onClick={() => setSidebarOpen(false)}
            className="lg:hidden fixed inset-0 bg-[#0F172A]/30 z-40"
            aria-hidden="true"
          />
        )}

        {/* Sticky Left Sidebar (224px) */}
        <aside
          id="app-sidebar"
          aria-label="Navigasi utama"
          className={`w-[224px] shrink-0 fixed lg:sticky top-0 left-0 h-screen bg-white border-r border-[#E2E8F0] flex flex-col justify-between z-50 transition-transform duration-150 ${
            sidebarOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
          }`}
        >
          <div>
            <div className="h-16 px-5 border-b border-[#E2E8F0] flex items-center justify-between gap-2 shrink-0">
              <Link
                href="/"
                onClick={() => setSidebarOpen(false)}
                className="inline-flex items-center gap-2.5 text-[14px] font-semibold tracking-[-0.015em] text-[#0F172A]"
              >
                <span className="w-7 h-7 rounded-[8px] bg-[#3B3E95] text-white inline-flex items-center justify-center shrink-0">
                  <TiwaEmblem className="w-4 h-4 text-white" />
                </span>
                <span>TiWA BIOWATER™</span>
              </Link>

              <button
                type="button"
                onClick={() => setSidebarOpen(false)}
                aria-label="Tutup navigasi"
                className="lg:hidden w-[34px] h-[34px] rounded-[6px] border border-[#E2E8F0] bg-white text-[#475569] inline-flex items-center justify-center"
              >
                <X className="w-4 h-4" aria-hidden="true" />
              </button>
            </div>

            <nav aria-label="Menu utama" className="px-3 py-4 flex flex-col gap-1">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                const active =
                  item.href === "/"
                    ? pathname === "/" || Boolean(pathname?.startsWith("/projects/") && pathname !== "/projects/new")
                    : Boolean(pathname?.startsWith(item.href));
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={() => setSidebarOpen(false)}
                    aria-current={active ? "page" : undefined}
                    className={`flex items-center gap-2.5 min-h-[40px] px-3 rounded-[8px] text-[13.5px] transition-colors ${
                      active
                        ? "bg-[#EEF2FF] text-[#3B3E95] font-semibold"
                        : "text-[#475569] font-medium hover:bg-[#F1F5F9] hover:text-[#0F172A]"
                    }`}
                  >
                    <Icon
                      className={`w-4 h-4 shrink-0 ${active ? "text-[#3B3E95]" : "text-[#64748B]"}`}
                      strokeWidth={1.75}
                      aria-hidden="true"
                    />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </nav>
          </div>

          <div className="border-t border-[#E2E8F0] px-4 py-3 flex items-center justify-between gap-2">
            {user ? (
              <>
                <button
                  type="button"
                  onClick={() => setLoginOpen(true)}
                  className="flex items-center gap-2.5 min-w-0 text-left hover:opacity-80"
                  title="Ganti pengguna / role"
                >
                  <span className="w-8 h-8 rounded-full bg-[#EEF2FF] text-[#3B3E95] text-xs font-semibold inline-flex items-center justify-center shrink-0">
                    {initials}
                  </span>
                  <span className="min-w-0">
                    <span className="block text-[13px] font-semibold text-[#0F172A] leading-tight truncate">
                      {user.username}
                    </span>
                    <span className="block text-[12px] text-[#64748B] leading-tight truncate">
                      {roleLabel}
                    </span>
                  </span>
                </button>
                <button
                  type="button"
                  onClick={handleLogout}
                  aria-label="Keluar dari akun"
                  title="Keluar"
                  className="w-[34px] h-[34px] rounded-[8px] border border-[#E2E8F0] bg-white text-[#475569] hover:bg-[#F1F5F9] hover:text-[#0F172A] inline-flex items-center justify-center shrink-0"
                >
                  <LogOut className="w-[15px] h-[15px]" strokeWidth={1.75} aria-hidden="true" />
                </button>
              </>
            ) : !loginOpen ? (
              <button
                type="button"
                onClick={() => setLoginOpen(true)}
                className="tiwa-secondary-btn w-full"
              >
                <KeyRound className="w-4 h-4 text-[#3B3E95]" strokeWidth={1.75} aria-hidden="true" />
                <span>Masuk Sistem</span>
              </button>
            ) : (
              <div className="text-xs text-[#64748B]">Menunggu login...</div>
            )}
          </div>
        </aside>

        {/* Main Workspace */}
        <div className="flex-1 min-w-0 flex flex-col">
          <main className="flex-1 min-w-0">{children}</main>

          <footer className="max-w-[1320px] w-full mx-auto px-5 md:px-8 pb-8 pt-2 text-[12.5px] text-[#64748B] flex flex-wrap justify-between gap-3">
            <span>PT. Tirtamakmur Wisesa Abadi (TiWA BIOWATER™)</span>
            <span>Jl. Patih Jelantik, Central Park Kuta, Blok Techno no 3, Badung, Bali</span>
          </footer>
        </div>

        {/* Auth Modal */}
        {loginOpen && (
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="tiwa-login-title"
            className="fixed inset-0 z-[70] bg-[#0F172A]/40 flex items-center justify-center p-5"
          >
            <form
              onSubmit={handleLogin}
              className="w-full max-w-[460px] bg-white border border-[#E2E8F0] rounded-[12px] p-6 space-y-4 text-[#0F172A]"
            >
              <div className="flex items-center justify-between gap-2 pb-3 border-b border-[#E2E8F0]">
                <div className="flex items-center gap-2 text-[15px] font-semibold text-[#0F172A]">
                  <KeyRound className="w-[18px] h-[18px] text-[#3B3E95]" strokeWidth={1.75} aria-hidden="true" />
                  <h2 id="tiwa-login-title">Masuk TiWA BIOWATER™</h2>
                </div>
                {user && (
                  <button
                    type="button"
                    onClick={() => setLoginOpen(false)}
                    aria-label="Tutup dialog login"
                    className="w-8 h-8 rounded-[8px] border border-[#E2E8F0] text-[#475569] hover:bg-[#F1F5F9] inline-flex items-center justify-center"
                  >
                    <X className="w-4 h-4" aria-hidden="true" />
                  </button>
                )}
              </div>

              <p className="text-[12.5px] text-[#475569] leading-relaxed">
                Akses API dilindungi kontrol peran RBAC (Engineer, Sales, Director, Admin).
              </p>

              <div className="flex flex-wrap gap-1.5">
                {[
                  { u: "engineer", p: "tiwa2026", lbl: "Engineer" },
                  { u: "director", p: "tiwa-dir-2026", lbl: "Director" },
                  { u: "sales", p: "tiwa2026", lbl: "Sales" },
                  { u: "admin", p: "tiwa-admin-2026", lbl: "Admin" },
                ].map((preset) => (
                  <button
                    type="button"
                    key={preset.u}
                    onClick={() => {
                      setUsername(preset.u);
                      setPassword(preset.p);
                    }}
                    className={`px-3 py-1.5 rounded-full text-xs font-medium border transition-colors ${
                      username === preset.u
                        ? "bg-[#EEF2FF] text-[#3B3E95] border-[#3B3E95]/30 font-semibold"
                        : "bg-[#F1F5F9] text-[#475569] border-transparent hover:text-[#0F172A]"
                    }`}
                  >
                    {preset.lbl}
                  </button>
                ))}
              </div>

              <div className="space-y-3">
                <div>
                  <label htmlFor="login-user" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                    Username
                  </label>
                  <input
                    id="login-user"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    className="tiwa-input"
                    required
                  />
                </div>
                <div>
                  <label htmlFor="login-pass" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                    Password
                  </label>
                  <input
                    id="login-pass"
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="tiwa-input"
                    required
                  />
                </div>
              </div>

              {loginError && (
                <div role="alert" className="p-3 rounded-[8px] bg-[#FEE2E2] text-[#B91C1C] text-xs font-medium">
                  {loginError}
                </div>
              )}

              <button type="submit" disabled={loggingIn} className="tiwa-primary-btn w-full">
                {loggingIn ? "Memverifikasi..." : "Masuk Sistem"}
              </button>
            </form>
          </div>
        )}
      </div>
    </SidebarContext.Provider>
  );
}
