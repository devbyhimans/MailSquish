import React from "react";

interface LogoMarkProps {
  className?: string;
}

export function LogoMark({ className = "h-6 w-6" }: LogoMarkProps) {
  return (
    <div
      className={`relative inline-flex shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#635BFF] to-[#8B5CF6] p-[3px] shadow-[0_6px_18px_-4px_rgba(99,91,255,0.45)] ${className}`}
      aria-hidden="true"
    >
      <svg
        xmlns="http://www.w3.org/2000/svg"
        viewBox="0 0 24 24"
        fill="none"
        className="h-full w-full"
      >
        <rect
          x="3.5"
          y="6"
          width="17"
          height="12"
          rx="2.5"
          stroke="#FFFFFF"
          strokeWidth="1.9"
        />
        <path
          d="M4.5 8.25L12 13.25L19.5 8.25"
          stroke="#FFFFFF"
          strokeWidth="1.9"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <circle cx="19" cy="6" r="2.6" fill="#FFFFFF" />
      </svg>
    </div>
  );
}
