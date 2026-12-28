import React, { useId } from 'react';

interface BrandLogoProps {
  size?: 'sm' | 'md' | 'lg';
  showSubtitle?: boolean;
  subtitle?: string;
}

export function BrandMark({ className = 'h-9 w-9' }: { className?: string }) {
  const uid = useId().replace(/:/g, '');
  const bgId = `tc-bg-${uid}`;
  const rimId = `tc-rim-${uid}`;
  const linkId = `tc-link-${uid}`;
  const glowId = `tc-glow-${uid}`;

  return (
    <svg
      viewBox="0 0 64 64"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={bgId} x1="6" y1="4" x2="58" y2="60" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#12264A" />
          <stop offset="55%" stopColor="#0C172E" />
          <stop offset="100%" stopColor="#082438" />
        </linearGradient>
        <linearGradient id={rimId} x1="8" y1="6" x2="56" y2="58" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#38BDF8" />
          <stop offset="48%" stopColor="#6366F1" />
          <stop offset="100%" stopColor="#10B981" />
        </linearGradient>
        <linearGradient id={linkId} x1="18" y1="20" x2="46" y2="44" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#22D3EE" />
          <stop offset="100%" stopColor="#818CF8" />
        </linearGradient>
        <radialGradient id={glowId} cx="50%" cy="35%" r="60%">
          <stop offset="0%" stopColor="#22D3EE" stopOpacity="0.28" />
          <stop offset="100%" stopColor="#22D3EE" stopOpacity="0" />
        </radialGradient>
      </defs>

      {/* Rounded squircle emblem container */}
      <rect
        x="3"
        y="3"
        width="58"
        height="58"
        rx="16"
        fill={`url(#${bgId})`}
        stroke={`url(#${rimId})`}
        strokeWidth="2.2"
      />
      <rect x="3" y="3" width="58" height="58" rx="16" fill={`url(#${glowId})`} />

      {/* Inner faceted forensic shield */}
      <path
        d="M32 11.5L48.5 19V32.8C48.5 43.2 41.4 49.9 32 53.2C22.6 49.9 15.5 43.2 15.5 32.8V19L32 11.5Z"
        fill="#081224"
        fillOpacity="0.92"
        stroke={`url(#${rimId})`}
        strokeWidth="1.9"
        strokeLinejoin="round"
      />

      {/* Precision interlocking chain-trace diamonds */}
      <path
        d="M22.8 30.2L29.1 23.9L35.4 30.2L29.1 36.5L22.8 30.2Z"
        stroke={`url(#${linkId})`}
        strokeWidth="2.6"
        strokeLinejoin="round"
      />
      <path
        d="M28.6 33.8L34.9 27.5L41.2 33.8L34.9 40.1L28.6 33.8Z"
        stroke="#22D3EE"
        strokeWidth="2.6"
        strokeLinejoin="round"
      />

      {/* Axis trace nodes */}
      <path d="M32 18.8V22.5M32 41.5V45" stroke="#64748B" strokeWidth="1.5" strokeLinecap="round" strokeOpacity="0.65" />
      <circle cx="32" cy="18.2" r="2.7" fill="#34D399" />
      <circle cx="32" cy="45.6" r="2.2" fill="#F59E0B" />
    </svg>
  );
}

export function BrandLogo({
  size = 'sm',
  showSubtitle = true,
  subtitle = 'Asset Forensics',
}: BrandLogoProps) {
  const dims =
    size === 'lg'
      ? { mark: 'h-11 w-11', title: 'text-lg', sub: 'text-[11px]' }
      : size === 'md'
        ? { mark: 'h-9 w-9', title: 'text-[15px]', sub: 'text-[10px]' }
        : { mark: 'h-8 w-8', title: 'text-sm', sub: 'text-[9.5px]' };

  return (
    <div className="inline-flex items-center gap-2.5 select-none">
      <div className="relative shrink-0">
        <div className="pointer-events-none absolute -inset-1 rounded-2xl bg-gradient-to-br from-cyan-400/20 via-indigo-500/15 to-emerald-400/15 blur-md" />
        <BrandMark className={`relative ${dims.mark}`} />
      </div>
      <div className="min-w-0 leading-none">
        <div className={`font-display font-extrabold tracking-[0.06em] ${dims.title}`}>
          <span className="text-white">Trace</span>
          <span className="bg-gradient-to-r from-cyan-300 via-sky-300 to-indigo-300 bg-clip-text text-transparent">
            Chain
          </span>
        </div>
        {showSubtitle && (
          <div className={`mt-1 font-medium tracking-[0.14em] text-slate-400 uppercase ${dims.sub}`}>
            {subtitle}
          </div>
        )}
      </div>
    </div>
  );
}
