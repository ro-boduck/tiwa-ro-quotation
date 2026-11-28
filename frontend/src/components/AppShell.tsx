"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { KeyRound, LogOut, Menu, ShieldCheck, X } from "lucide-react";
import { api, getAuthToken, setAuthToken } from "@/lib/api";
import { AuthUser } from "@/lib/types";
import { TiwaEmblem } from "./YugaGraphics";

const NAV_ITEMS = [
  { href: "/", label: "Daftar Proyek" },
  { href: "/projects/new", label: "Buat Penawaran" },
  { href: "/catalog", label: "Katalog Komponen" },
  { href: "/settings", label: "API & Konfigurasi" },
];

const DIRECTORY_GROUPS = [
  {
    category: "Proyek RO",
    links: [
      { href: "/", label: "Daftar Penawaran" },
      { href: "/projects/1", label: "Finns 96 CMD (2000 ppm)" },
      { href: "/projects/new", label: "Wizard WAVE & Uji Lab" },
    ],
  },
  {
    category: "Rekayasa BoM",
    links: [
      { href: "/projects/1", label: "Editor 16 Kategori HPP" },
      { href: "/projects/1", label: "Kalkulator Lump-Sum" },
      { href: "/projects/1", label: "Skematik PFD & Export" },
    ],
  },
  {
    category: "Pricelist Master",
    links: [
      { href: "/catalog", label: "Katalog Komponen" },
      { href: "/catalog", label: "Pompa CNP & Membran" },
      { href: "/catalog", label: "FRP Tank & Valve 2026" },
    ],
  },
  {
    category: "Konfigurasi",
    links: [
      { href: "/settings", label: "Kunci API & Provider" },
      { href: "/settings", label: "Markup & Masa Berlaku" },
      { href: "/settings", label: "Gerbang Approval" },
    ],
  },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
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

  return (
    <div className="min-h-screen flex flex-col bg-white text-tiwa-stage">
      {loginOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="tiwa-login-title"
          className="fixed inset-0 z-50 bg-tiwa-stage/85 flex items-center justify-center p-4"
        >
          <form
            onSubmit={handleLogin}
            className="bg-white border-2 border-tiwa-brand rounded-[24px] max-w-md w-full p-6 space-y-4 text-tiwa-stage"
          >
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-tiwa-brand font-bold text-base">
                <KeyRound className="w-5 h-5" strokeWidth={1.75} aria-hidden="true" />
                <h2 id="tiwa-login-title">Masuk TiWA BIOWATER™</h2>
              </div>
              {user && (
                <button
                  type="button"
                  onClick={() => setLoginOpen(false)}
                  aria-label="Tutup dialog login"
                  className="p-1.5 rounded-full border border-tiwa-brand text-tiwa-brand"
                >
                  <X className="w-4 h-4" aria-hidden="true" />
                </button>
              )}
            </div>
            <p className="text-xs text-tiwa-mutedLight leading-relaxed">
              Akses API dilindungi kontrol peran RBAC (ENGINEER, SALES, DIRECTOR, ADMIN).
            </p>
            <div className="flex flex-wrap gap-1.5 text-[11px]">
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
                  className={`px-2.5 py-1 rounded-[90px] border text-xs ${
                    username === preset.u
                      ? "bg-tiwa-brand text-white border-tiwa-brand font-bold"
                      : "bg-tiwa-surface text-tiwa-brand border-tiwa-brand/40"
                  }`}
                >
                  {preset.lbl}
                </button>
              ))}
            </div>
            <div className="space-y-3 text-xs">
              <div>
                <label htmlFor="login-user" className="block font-bold mb-1">Username</label>
                <input
                  id="login-user"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full px-3 min-h-[42px] border border-slate-300 rounded-lg text-sm"
                  required
                />
              </div>
              <div>
                <label htmlFor="login-pass" className="block font-bold mb-1">Password</label>
                <input
                  id="login-pass"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full px-3 min-h-[42px] border border-slate-300 rounded-lg text-sm"
                  required
                />
              </div>
            </div>
            {loginError && (
              <div role="alert" className="p-2.5 bg-red-50 border border-red-700 text-red-900 text-xs">
                {loginError}
              </div>
            )}
            <div className="flex justify-end gap-2 pt-1">
              <button type="submit" disabled={loggingIn} className="yuga-pill w-full justify-center">
                {loggingIn ? "Memverifikasi..." : "Masuk Sistem"}
              </button>
            </div>
          </form>
        </div>
      )}
      <main className="flex-1 w-full">{children}</main>

      {/* Ruled Functional Ending Footer */}
      <footer className="bg-white text-tiwa-stage pt-16 sm:pt-20 pb-[120px] sm:pb-[245px]">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-[30px]">
          <h2 className="text-[28px] sm:text-[32px] leading-[30px] font-bold text-tiwa-brand mb-5">
            Direktori Sistem
          </h2>

          {/* Compact 4-group left-clustered ruled directory */}
          <div className="border-t border-tiwa-brand pt-[25px] pb-14 flex flex-wrap gap-x-8 gap-y-6">
            {DIRECTORY_GROUPS.map((grp) => (
              <div key={grp.category} className="w-[175px] p-[12px] pl-0 space-y-2.5">
                <h3 className="text-[22px] sm:text-[24px] leading-[22px] font-bold text-tiwa-stage">
                  {grp.category}
                </h3>
                <ul className="space-y-1.5">
                  {grp.links.map((lk) => (
                    <li key={`${grp.category}-${lk.label}`}>
                      <Link
                        href={lk.href}
                        className="inline-block text-[14px] leading-[1.2] font-light text-tiwa-stage yuga-link-fade py-0.5"
                      >
                        {lk.label}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>

          {/* 12-col Footer Grid */}
          <div className="border-t border-tiwa-brand pt-6 grid grid-cols-1 md:grid-cols-12 gap-8 items-start">
            <div className="md:col-span-5 flex flex-col items-start gap-2.5">
              {NAV_ITEMS.map((item) => (
                <Link
                  key={`foot-${item.href}`}
                  href={item.href}
                  className="text-[26px] sm:text-[32px] leading-[0.95] font-bold text-tiwa-stage hover:text-tiwa-brand yuga-link-fade"
                >
                  {item.label}
                </Link>
              ))}
            </div>

            <div className="md:col-span-5 space-y-2 text-sm text-tiwa-stage">
              <div className="font-bold text-tiwa-brand">
                PT. Tirtamakmur Wisesa Abadi (TiWA BIOWATER™)
              </div>
              <p className="text-tiwa-mutedLight leading-relaxed">
                Jl. Patih Jelantik, Central Park Kuta, Blok Techno no 3, Badung, Bali
              </p>
            </div>

            <div className="md:col-span-2 flex md:justify-end">
              <TiwaEmblem className="w-20 h-20 sm:w-24 sm:h-24 text-tiwa-brand" />
            </div>
          </div>
        </div>
      </footer>

      {/* Fixed Bottom Navigation Rail */}
      <header className="fixed bottom-0 inset-x-0 z-40 bg-tiwa-stage text-white border-t border-white/25">
        {mobileMenuOpen && (
          <nav
            id="mobile-nav-drawer"
            aria-label="Navigasi seluler"
            className="md:hidden px-4 py-3 border-b border-white/25 bg-tiwa-stage space-y-1"
          >
            {NAV_ITEMS.map((item) => {
              const active =
                item.href === "/" ? pathname === "/" : Boolean(pathname?.startsWith(item.href));
              return (
                <Link
                  key={`mob-${item.href}`}
                  href={item.href}
                  onClick={() => setMobileMenuOpen(false)}
                  aria-current={active ? "page" : undefined}
                  className={`flex items-center justify-between px-3 min-h-11 text-sm font-normal ${
                    active ? "bg-tiwa-brand text-white font-bold" : "text-white hover:opacity-75"
                  }`}
                >
                  <span>{item.label}</span>
                  {active && <span className="font-mono text-xs text-tiwa-tint">AKTIF</span>}
                </Link>
              );
            })}
          </nav>
        )}

        <div className="max-w-[1440px] mx-auto px-4 sm:px-8 h-12 flex items-center justify-between gap-4">
          <Link
            href="/"
            className="inline-flex items-center gap-2.5 text-[14px] font-bold leading-none text-white min-h-[44px] yuga-link-fade tracking-tight"
          >
            <TiwaEmblem className="w-5 h-5 text-white shrink-0" />
            <span>TiWA BIOWATER™</span>
          </Link>

          <nav aria-label="Navigasi utama" className="hidden md:flex items-center gap-6 lg:gap-8">
            {NAV_ITEMS.map((item) => {
              const active =
                item.href === "/" ? pathname === "/" : Boolean(pathname?.startsWith(item.href));
              return (
                <Link
                  key={`rail-${item.href}`}
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={`text-[14px] leading-none min-h-[44px] inline-flex items-center transition-opacity ${
                    active
                      ? "text-tiwa-tint font-bold border-b-2 border-tiwa-tint"
                      : "text-white font-normal hover:opacity-65"
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>

          <div className="flex items-center gap-3">
            {user ? (
              <div className="hidden sm:inline-flex items-center gap-2 text-xs">
                <button
                  type="button"
                  onClick={() => setLoginOpen(true)}
                  className="inline-flex items-center gap-1.5 px-3 py-1 rounded-[90px] bg-tiwa-brand text-white border border-white/30 hover:border-white"
                  title="Ganti pengguna / role"
                >
                  <ShieldCheck className="w-3.5 h-3.5 text-tiwa-tint" aria-hidden="true" />
                  <span className="font-bold">{user.username}</span>
                  <span className="text-tiwa-tint uppercase">({user.role})</span>
                </button>
                <button
                  type="button"
                  onClick={handleLogout}
                  aria-label="Keluar dari akun"
                  className="p-1.5 text-white/80 hover:text-white"
                  title="Logout"
                >
                  <LogOut className="w-3.5 h-3.5" aria-hidden="true" />
                </button>
              </div>
            ) : !loginOpen ? (
              <button
                type="button"
                onClick={() => setLoginOpen(true)}
                className="inline-flex items-center gap-1.5 px-3 py-1 rounded-[90px] border border-white/40 text-xs text-white hover:bg-tiwa-brand"
              >
                <KeyRound className="w-3.5 h-3.5" aria-hidden="true" />
                <span>Masuk Sistem</span>
              </button>
            ) : null}

            <button
              type="button"
              onClick={() => setMobileMenuOpen((prev) => !prev)}
              aria-expanded={mobileMenuOpen}
              aria-controls="mobile-nav-drawer"
              aria-label={mobileMenuOpen ? "Tutup menu navigasi" : "Buka menu navigasi"}
              className="md:hidden inline-flex items-center gap-1.5 px-3.5 min-h-[44px] text-[14px] text-white border border-white/40 rounded-[90px]"
            >
              {mobileMenuOpen ? (
                <X className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
              ) : (
                <Menu className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
              )}
              <span>Menu</span>
            </button>
          </div>
        </div>
      </header>
    </div>
  );
}
