import React from "react";

interface LogoMarkProps {
  className?: string;
}

export function LogoMark({ className = "h-6 w-6" }: LogoMarkProps) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 32 32"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <rect width="32" height="32" rx="8" className="fill-cta-bg" />
      <rect
        x="7.5"
        y="10"
        width="17"
        height="12"
        rx="2.5"
        className="stroke-cta-fg"
        strokeWidth="1.75"
      />
      <path
        d="M8.5 12.25L16 17.25L23.5 12.25"
        className="stroke-cta-fg"
        strokeWidth="1.75"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="22.5" cy="9.5" r="3" fill="#6366F1" />
    </svg>
  );
}
