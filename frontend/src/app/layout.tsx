import type { Metadata } from "next";
import { Inter } from "next/font/google";
import { AppShell } from "@/components/AppShell";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  weight: ["200", "400", "500", "700", "800"],
  variable: "--font-inter",
  display: "swap",
});

export const metadata: Metadata = {
  title: "TiWA BIOWATER™ : Otomasi Penawaran & BoM RO",
  description:
    "Sistem internal penyusunan BoM 16 kategori, HPP, dan Proposal RO PT Tirtamakmur Wisesa Abadi.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="id" className={inter.variable}>
      <body className="font-sans antialiased bg-white text-tiwa-stage">
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
