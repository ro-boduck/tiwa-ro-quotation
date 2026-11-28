import React from "react";

interface PixelSquare {
  x: number;
  y: number;
  size: number;
}

const PIXEL_SQUARES: PixelSquare[] = (() => {
  const squares: PixelSquare[] = [];
  const step = 25;
  const cols = 58;
  const rows = 34;
  for (let r = 0; r < rows; r += 1) {
    for (let c = 0; c < cols; c += 1) {
      const cx = c * step + step * 0.5;
      const cy = r * step + step * 0.5;

      const waveA = 0.5 + 0.5 * Math.sin((c * 0.16 + r * 0.12) * 1.15);
      const waveB = 0.5 + 0.5 * Math.cos((c * 0.09 - r * 0.15) * 1.25);
      const rawEnvelope = 0.62 * waveA + 0.38 * waveB;

      // Deep quiet basin behind center emblem
      const dx = (cx - 720) / 300;
      const dy = (cy - 415) / 260;
      const distSq = dx * dx + dy * dy;
      const basinMask = Math.min(1, Math.max(0, (distSq - 0.58) / 0.72));

      const rowOffset = Math.round(Math.sin(r * 0.25) * 30) / 10;
      const size = Math.round((1.5 + 20.5 * rawEnvelope * basinMask) * 10) / 10;
      if (size < 2.1) continue;

      const x = Math.round((cx + rowOffset - size * 0.5) * 10) / 10;
      const y = Math.round((cy - size * 0.5) * 10) / 10;
      squares.push({ x, y, size });
    }
  }
  return squares;
})();

export function TiwaEmblem({
  className = "w-24 h-24",
  ariaLabel,
}: {
  className?: string;
  ariaLabel?: string;
}) {
  return (
    <svg
      viewBox="0 0 120 120"
      fill="currentColor"
      className={className}
      role={ariaLabel ? "img" : undefined}
      aria-label={ariaLabel}
      aria-hidden={ariaLabel ? undefined : true}
    >
      <path d="M 8.9 42.4 L 14.1 39.7 L 19.4 37.5 L 24.6 36.1 L 29.8 35.5 L 35.0 35.8 L 40.2 37.0 L 45.4 38.9 L 50.6 41.5 L 55.8 44.5 L 61.0 47.6 L 66.2 50.8 L 71.5 53.6 L 76.7 56.0 L 81.9 57.6 L 87.1 58.4 L 92.3 58.4 L 97.5 57.4 L 102.7 55.7 L 107.9 53.3 L 113.1 50.4 A 54.0 54.0 0 0 0 8.9 42.4 Z" />
      <path d="M 6.5 52.3 L 11.9 49.3 L 17.3 46.8 L 22.7 45.0 L 28.0 44.1 L 33.4 44.1 L 38.8 45.1 L 44.1 46.9 L 49.5 49.4 L 54.9 52.4 L 60.3 55.7 L 65.6 58.9 L 71.0 61.9 L 76.4 64.3 L 81.7 66.1 L 87.1 66.9 L 92.5 66.8 L 97.9 65.8 L 103.2 64.0 L 108.6 61.4 L 114.0 58.4 A 54.0 54.0 0 0 1 113.3 68.8 L 107.9 71.8 L 102.6 74.2 L 97.2 76.0 L 91.8 76.9 L 86.5 76.9 L 81.1 75.9 L 75.8 74.1 L 70.4 71.6 L 65.0 68.6 L 59.7 65.3 L 54.3 62.1 L 48.9 59.1 L 43.6 56.6 L 38.2 54.9 L 32.9 54.1 L 27.5 54.2 L 22.1 55.2 L 16.8 57.0 L 11.4 59.6 L 6.1 62.6 A 54.0 54.0 0 0 1 6.5 52.3 Z" />
      <path d="M 7.0 70.5 A 54.0 54.0 0 0 0 110.6 78.8 L 105.4 81.5 L 100.3 83.6 L 95.1 85.0 L 89.9 85.5 L 84.7 85.1 L 79.5 84.0 L 74.4 82.0 L 69.2 79.4 L 64.0 76.4 L 58.8 73.3 L 53.6 70.2 L 48.5 67.3 L 43.3 65.0 L 38.1 63.4 L 32.9 62.6 L 27.8 62.6 L 22.6 63.6 L 17.4 65.3 L 12.2 67.7 L 7.0 70.5 Z" />
    </svg>
  );
}

export function ScrollDownArrow({ className = "w-6 h-16" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 28 72"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      className={className}
      aria-hidden="true"
    >
      <line x1="14" y1="2" x2="14" y2="68" />
      <polyline points="4,57 14,68 24,57" />
    </svg>
  );
}

export function PixelFieldHero() {
  return (
    <section
      aria-label="Pembuka visual TiWA BIOWATER"
      className="relative w-full min-h-[76vh] lg:min-h-[88vh] bg-tiwa-brand text-white overflow-hidden flex items-center justify-center"
    >
      <svg
        viewBox="0 0 1440 850"
        preserveAspectRatio="xMidYMid slice"
        className="absolute inset-0 w-full h-full text-white pointer-events-none"
        aria-hidden="true"
      >
        {PIXEL_SQUARES.map((sq, idx) => (
          <rect
            key={idx}
            x={sq.x}
            y={sq.y}
            width={sq.size}
            height={sq.size}
            rx={Math.min(2, sq.size * 0.25)}
            fill="currentColor"
          />
        ))}
      </svg>

      {/* Centered white TiWA wave-sphere emblem on cobalt pixel field */}
      <div className="relative z-10 flex items-center justify-center px-6">
        <TiwaEmblem
          className="w-[210px] sm:w-[290px] lg:w-[345px] h-auto text-white"
          ariaLabel="Logo Bola Gelombang TiWA BIOWATER"
        />
      </div>

      {/* Subtle scroll arrow anchored lower-left above fixed bottom rail */}
      <a
        href="#manifesto"
        aria-label="Gulir ke ringkasan sistem dan proyek RO"
        className="absolute left-4 sm:left-[30px] bottom-[72px] z-10 inline-flex items-center justify-center min-w-[44px] min-h-[44px] text-white yuga-link-fade"
      >
        <ScrollDownArrow className="w-6 h-14" />
      </a>
    </section>
  );
}
