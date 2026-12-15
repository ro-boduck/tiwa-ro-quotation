import type { Metadata } from "next";
import { AppShell } from "@/components/AppShell";
import "./globals.css";

export const metadata: Metadata = {
  title: "TiWA BIOWATER™ : Otomasi Penawaran & BoM RO",
  description:
    "Sistem internal penyusunan BoM 16 kategori, HPP, dan Proposal RO PT Tirtamakmur Wisesa Abadi.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="id">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=Space+Grotesk:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap"
          rel="stylesheet"
        />
      </head>
      <body className="font-sans antialiased bg-[#F4F6FA] text-[#0F172A]">
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
