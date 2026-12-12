import type { Metadata } from "next";
import { Roboto, JetBrains_Mono } from "next/font/google";
import { AppShell } from "@/components/AppShell";
import "./globals.css";

const roboto = Roboto({
  subsets: ["latin"],
  weight: ["400", "500", "700"],
  variable: "--font-roboto",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "500"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "TiWA BIOWATER™ : Otomasi Penawaran & BoM RO",
  description:
    "Sistem internal penyusunan BoM 16 kategori, HPP, dan Proposal RO PT Tirtamakmur Wisesa Abadi.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="id" className={`${roboto.variable} ${jetbrainsMono.variable}`}>
      <body className="font-sans antialiased bg-[#F4F6FA] text-[#0F172A]">
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
