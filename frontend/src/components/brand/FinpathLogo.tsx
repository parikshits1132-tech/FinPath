/* ── Shared logo path data (from finpath_brand_logo_suite.html) ── */
const LOGO_PATH_1 = (
  <path
    d="M12 37 C12 24, 21 24, 24 24 C28 24, 35 21, 35 11"
    stroke="url(#fpLogoGradient)"
    strokeWidth={6}
    strokeLinecap="round"
    strokeLinejoin="round"
  />
);
const LOGO_PATH_2 = (
  <path
    d="M19 16 C22 12, 27 11, 35 11 L28 11 M35 11 L35 18"
    stroke="url(#fpLogoGradient)"
    strokeWidth={6}
    strokeLinecap="round"
    strokeLinejoin="round"
  />
);
const LOGO_GRADIENT = (
  <defs>
    <linearGradient
      id="fpLogoGradient"
      x1="8"
      y1="40"
      x2="40"
      y2="8"
      gradientUnits="userSpaceOnUse"
    >
      <stop offset="0%" stopColor="#2F6BFF" />
      <stop offset="52%" stopColor="#27D3E6" />
      <stop offset="100%" stopColor="#7BE35A" />
    </linearGradient>
  </defs>
);

type LogoVariant =
  | "symbol"
  | "lockup"
  | "app-icon"
  | "monochrome-black"
  | "monochrome-white";

export interface FinpathLogoProps {
  variant?: LogoVariant;
  size?: number;
  wordmark?: string;
  wordmarkClassName?: string;
  color?: string;
  className?: string;
}

const SYMBOL_VIEWBOX = "0 0 48 48";

function SymbolLogo({ size, color, className }: { size?: number; color?: string; className?: string }) {
  const strokeColor = color ?? "#2F6BFF";
  const gradientId = "fpLogoGradientSymbol";
  return (
    <svg
      width={size ?? 32}
      height={size ?? 32}
      viewBox={SYMBOL_VIEWBOX}
      fill="none"
      className={className}
      aria-label="Finpath symbol"
    >
      <defs>
        <linearGradient
          id={gradientId}
          x1="8"
          y1="40"
          x2="40"
          y2="8"
          gradientUnits="userSpaceOnUse"
        >
          <stop offset="0%" stopColor={strokeColor} />
          <stop offset="52%" stopColor="#27D3E6" />
          <stop offset="100%" stopColor="#7BE35A" />
        </linearGradient>
      </defs>
      <circle cx={12} cy={37} r={3.4} fill={strokeColor} />
      <path
        d="M12 37 C12 24, 21 24, 24 24 C28 24, 35 21, 35 11"
        stroke={`url(#${gradientId})`}
        strokeWidth={6}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M19 16 C22 12, 27 11, 35 11 L28 11 M35 11 L35 18"
        stroke={`url(#${gradientId})`}
        strokeWidth={6}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function MonochromeSymbol({ color }: { color: string }) {
  return (
    <svg width={36} height={36} viewBox={SYMBOL_VIEWBOX} fill="none" aria-label="Finpath symbol">
      <circle cx={12} cy={37} r={3.4} fill={color} />
      <path
        d="M12 37 C12 24, 21 24, 24 24 C28 24, 35 21, 35 11"
        stroke={color}
        strokeWidth={6}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M19 16 C22 12, 27 11, 35 11 L28 11 M35 11 L35 18"
        stroke={color}
        strokeWidth={6}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function FinpathLogo({
  variant = "lockup",
  size = 32,
  wordmark = "finpath",
  wordmarkClassName,
  color,
  className,
}: FinpathLogoProps) {
  if (variant === "symbol") {
    return <SymbolLogo size={size} color={color} className={className} />;
  }

  if (variant === "app-icon") {
    return (
      <div
        className={`inline-flex items-center justify-center w-[88px] h-[88px] rounded-xl app-icon-bg ${className ?? ""}`}
      >
        <SymbolLogo size={52} color="#FFFFFF" />
      </div>
    );
  }

  if (variant === "monochrome-black") {
    return (
      <div className="flex items-center gap-3">
        <MonochromeSymbol color="#0B0F1A" />
        <span className="font-headline text-headline-md font-semibold tracking-tight text-primary">
          {wordmark}
        </span>
      </div>
    );
  }

  if (variant === "monochrome-white") {
    return (
      <div className="flex items-center gap-3">
        <MonochromeSymbol color="#F5F7FA" />
        <span className="font-headline text-headline-md font-semibold tracking-tight text-primary">
          {wordmark}
        </span>
      </div>
    );
  }

  // Default: color lockup (symbol + wordmark)
  return (
    <div className={`inline-flex items-center gap-3 min-h-[44px] ${className ?? ""}`}>
      <svg width={size} height={size} viewBox={SYMBOL_VIEWBOX} fill="none" aria-label="Finpath symbol">
        {LOGO_GRADIENT}
        <circle cx={12} cy={37} r={3.4} fill="#2F6BFF" />
        {LOGO_PATH_1}
        {LOGO_PATH_2}
      </svg>
      <span className={`font-headline text-headline-md font-semibold tracking-tight text-primary ${wordmarkClassName ?? ""}`}>
        {wordmark}
      </span>
    </div>
  );
}
