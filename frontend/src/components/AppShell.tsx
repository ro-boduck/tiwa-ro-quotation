"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { Menu, X } from "lucide-react";
import type { KubaiIconComponent } from "kubai-icons-react";
import KubaiBookOpen from "kubai-icons-react/icons/book-open";
import KubaiFolder from "kubai-icons-react/icons/folder";
import KubaiKeyRound from "kubai-icons-react/icons/key-round";
import KubaiLogOut from "kubai-icons-react/icons/log-out";
import KubaiNotebookPen from "kubai-icons-react/icons/notebook-pen";
import KubaiPackage from "kubai-icons-react/icons/package";
import KubaiSettings from "kubai-icons-react/icons/settings";
import { api, getAuthToken, setAuthToken } from "@/lib/api";
import { AuthUser } from "@/lib/types";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { RaisedButton } from "@/components/ui/raised-button";
import { Separator } from "@/components/ui/separator";
import { TiwaEmblem } from "./YugaGraphics";

type NavItem = {
  href: string;
  label: string;
  icon: KubaiIconComponent;
  developerOnly?: boolean;
};

const NAV_ITEMS: NavItem[] = [
  { href: "/", label: "Daftar Proyek", icon: KubaiFolder },
  { href: "/projects/new", label: "Buat Penawaran", icon: KubaiNotebookPen },
  { href: "/catalog", label: "Katalog Komponen", icon: KubaiPackage },
  { href: "/knowledge", label: "Manual FilmTec™", icon: KubaiBookOpen },
  { href: "/settings", label: "API & Konfigurasi", icon: KubaiSettings, developerOnly: true },
];

type SidebarContextValue = {
  openMobileSidebar: () => void;
  user: AuthUser | null;
  authReady: boolean;
  openLoginModal: () => void;
};

const SidebarContext = createContext<SidebarContextValue>({
  openMobileSidebar: () => undefined,
  user: null,
  authReady: false,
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
    <header className="h-16 px-5 md:px-8 bg-gradient-to-b from-white to-[#F9FBFE] border-b border-[#D8E1EC] shadow-[0_1px_3px_rgba(15,23,42,0.04),inset_0_1px_0_rgba(255,255,255,0.95)] flex items-center justify-between gap-4 sticky top-0 z-20 shrink-0">
      <div className="flex items-center gap-3 min-w-0">
        <Button
          type="button"
          variant="outline"
          size="icon"
          onClick={openMobileSidebar}
          aria-label="Buka navigasi"
          className="lg:hidden rounded-[9px]"
        >
          <Menu className="w-[18px] h-[18px]" strokeWidth={1.75} aria-hidden="true" />
        </Button>
        {leftExtra}
        <h1 className="text-[17px] font-semibold tracking-[-0.015em] text-[#0F172A] truncate">
          {title}
        </h1>
      </div>
      {right ? <div className="flex items-center gap-2.5 shrink-0">{right}</div> : null}
    </header>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [authReady, setAuthReady] = useState(false);
  const [loginOpen, setLoginOpen] = useState(false);
  const [username, setUsername] = useState("engineer");
  const [password, setPassword] = useState("tiwa2026");
  const [loginError, setLoginError] = useState<string | null>(null);
  const [loggingIn, setLoggingIn] = useState(false);

  const loadSession = useCallback(async () => {
    const token = getAuthToken();
    if (!token) {
      setUser(null);
      setAuthReady(true);
      return;
    }
    try {
      const me = await api.me();
      setUser(me);
    } catch {
      setAuthToken(null);
      setUser(null);
      setLoginOpen(true);
    } finally {
      setAuthReady(true);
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
        authReady,
        openLoginModal: () => setLoginOpen(true),
      }}
    >
      <div className="min-h-screen flex w-full bg-[#EEF2F7] text-[#0F172A]">
        {/* Mobile Backdrop */}
        {sidebarOpen ? (
          <div
            onClick={() => setSidebarOpen(false)}
            className="lg:hidden fixed inset-0 bg-[#0F172A]/35 backdrop-blur-[2px] z-40"
            aria-hidden="true"
          />
        ) : null}

        {/* Sticky Left Sidebar (224px) */}
        <aside
          id="app-sidebar"
          aria-label="Navigasi utama"
          className={`w-[228px] shrink-0 fixed lg:sticky top-0 left-0 h-screen bg-gradient-to-b from-white to-[#F7F9FC] border-r border-[#D8E1EC] shadow-[1px_0_4px_rgba(15,23,42,0.04)] flex flex-col justify-between z-50 transition-transform duration-150 ${
            sidebarOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
          }`}
        >
          <div>
            <div className="h-16 px-4 border-b border-[#E2E8F0] flex items-center justify-between gap-2 shrink-0">
              <Link
                href="/"
                onClick={() => setSidebarOpen(false)}
                className="inline-flex items-center gap-2.5 text-[14px] font-semibold tracking-[-0.015em] text-[#0F172A]"
              >
                <span className="w-8 h-8 rounded-[9px] bg-gradient-to-b from-[#4649AC] to-[#343787] border border-[#2A2D71] shadow-[0_2px_4px_rgba(30,34,100,0.28),inset_0_1px_0_rgba(255,255,255,0.3)] text-white inline-flex items-center justify-center shrink-0">
                  <TiwaEmblem className="w-4 h-4 text-white" />
                </span>
                <span>TiWA BIOWATER™</span>
              </Link>

              <Button
                type="button"
                variant="outline"
                size="icon-sm"
                onClick={() => setSidebarOpen(false)}
                aria-label="Tutup navigasi"
                className="lg:hidden rounded-[8px]"
              >
                <X className="w-4 h-4" aria-hidden="true" />
              </Button>
            </div>

            <nav aria-label="Menu utama" className="px-2.5 py-4 flex flex-col gap-1.5">
              {NAV_ITEMS.filter((item) => !item.developerOnly || user?.role === "DEVELOPER").map((item) => {
                const Icon = item.icon;
                const active =
                  item.href === "/"
                    ? pathname === "/" || Boolean(pathname?.startsWith("/projects/") && pathname !== "/projects/new")
                    : Boolean(pathname?.startsWith(item.href));
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    data-kubai-trigger
                    onClick={() => setSidebarOpen(false)}
                    aria-current={active ? "page" : undefined}
                    className={`flex items-center gap-2.5 min-h-[42px] px-3 rounded-[9px] text-[13.5px] transition-all border ${
                      active
                        ? "bg-gradient-to-b from-white to-[#EEF2FF] text-[#3B3E95] border-[#C7D2FE] font-semibold shadow-[0_1.5px_3px_rgba(59,62,149,0.12),inset_0_1px_0_rgba(255,255,255,0.95)]"
                        : "border-transparent text-[#475569] font-medium hover:bg-white/75 hover:border-[#E2E8F0] hover:text-[#0F172A]"
                    }`}
                  >
                    <Icon
                      size={20}
                      color={active ? "#3B3E95" : "#64748B"}
                      trigger="parent"
                      className="shrink-0"
                    />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </nav>
          </div>

          <div className="border-t border-[#E2E8F0] px-3.5 py-3 flex items-center justify-between gap-2 bg-[#F8FAFC]/80">
            {user ? (
              <>
                <button
                  type="button"
                  onClick={() => setLoginOpen(true)}
                  className="flex items-center gap-2.5 min-w-0 text-left hover:opacity-85"
                  title="Ganti pengguna / role"
                >
                  <span className="w-8 h-8 rounded-full bg-gradient-to-b from-[#EEF2FF] to-[#E0E7FF] border border-[#C7D2FE] shadow-[inset_0_1px_0_#FFFFFF,0_1px_2px_rgba(59,62,149,0.1)] text-[#3B3E95] text-xs font-semibold inline-flex items-center justify-center shrink-0">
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
                <Button
                  type="button"
                  variant="outline"
                  size="icon-sm"
                  data-kubai-trigger
                  onClick={handleLogout}
                  aria-label="Keluar dari akun"
                  title="Keluar"
                  className="rounded-[8px]"
                >
                  <KubaiLogOut size={18} color="#475569" trigger="parent" />
                </Button>
              </>
            ) : (
              <RaisedButton
                type="button"
                variant="surface"
                size="sm"
                onClick={() => setLoginOpen(true)}
                disabled={loginOpen}
                className="w-full"
              >
                Masuk Sistem
              </RaisedButton>
            )}
          </div>
        </aside>

        {/* Main Workspace */}
        <div className="flex-1 min-w-0 flex flex-col">
          <main className="flex-1 min-w-0">{children}</main>
        </div>

        {/* Auth Modal (ObsidianUI Card + RaisedButton + Input) */}
        {loginOpen ? (
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="tiwa-login-title"
            className="fixed inset-0 z-[70] bg-[#0F172A]/45 backdrop-blur-[2px] flex items-center justify-center p-5"
          >
            <Card className="w-full max-w-[460px] py-5 shadow-[0_20px_48px_-12px_rgba(15,23,42,0.28),inset_0_1px_0_rgba(255,255,255,0.95)]">
              <form onSubmit={handleLogin} className="space-y-4">
                <CardHeader className="px-6 pb-0">
                  <div className="flex items-center justify-between gap-2">
                    <CardTitle data-kubai-trigger className="flex items-center gap-2.5 text-[15.5px] text-[#0F172A]">
                      <span className="w-8 h-8 rounded-[9px] bg-gradient-to-b from-[#EEF2FF] to-[#E0E7FF] border border-[#C7D2FE] shadow-[inset_0_1px_0_#FFFFFF] inline-flex items-center justify-center">
                        <KubaiKeyRound size={20} color="#3B3E95" trigger="parent" />
                      </span>
                      <h2 id="tiwa-login-title">Masuk TiWA BIOWATER™</h2>
                    </CardTitle>
                    {user ? (
                      <Button
                        type="button"
                        variant="outline"
                        size="icon-sm"
                        onClick={() => setLoginOpen(false)}
                        aria-label="Tutup dialog login"
                        className="rounded-[8px]"
                      >
                        <X className="w-4 h-4" aria-hidden="true" />
                      </Button>
                    ) : null}
                  </div>
                  <CardDescription className="text-[13px] pt-1">
                    Masuk untuk mengakses proyek dan katalog.
                  </CardDescription>
                </CardHeader>

                <div className="px-6">
                  <Separator />
                </div>

                <CardContent className="px-6 space-y-4">
                  <div className="flex flex-wrap gap-1.5">
                    {[
                      { u: "engineer", p: "tiwa2026", lbl: "Engineer" },
                      { u: "director", p: "tiwa-dir-2026", lbl: "Director" },
                      { u: "sales", p: "tiwa2026", lbl: "Sales" },
                      { u: "admin", p: "tiwa-admin-2026", lbl: "Admin" },
                    ].map((preset) => (
                      <Button
                        type="button"
                        key={preset.u}
                        variant={username === preset.u ? "default" : "outline"}
                        size="sm"
                        onClick={() => {
                          setUsername(preset.u);
                          setPassword(preset.p);
                        }}
                        className="rounded-full h-8 px-3 text-xs"
                      >
                        {preset.lbl}
                      </Button>
                    ))}
                  </div>

                  <div className="space-y-3">
                    <div className="space-y-1.5">
                      <Label htmlFor="login-user">Username</Label>
                      <Input
                        id="login-user"
                        value={username}
                        onChange={(e) => setUsername(e.target.value)}
                        required
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="login-pass">Password</Label>
                      <Input
                        id="login-pass"
                        type="password"
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        required
                      />
                    </div>
                  </div>

                  {loginError ? (
                    <Alert variant="destructive">
                      <AlertDescription>{loginError}</AlertDescription>
                    </Alert>
                  ) : null}
                </CardContent>

                <CardFooter className="px-6 pt-1">
                  <RaisedButton type="submit" disabled={loggingIn} className="w-full">
                    {loggingIn ? "Memverifikasi..." : "Masuk Sistem"}
                  </RaisedButton>
                </CardFooter>
              </form>
            </Card>
          </div>
        ) : null}
      </div>
    </SidebarContext.Provider>
  );
}
