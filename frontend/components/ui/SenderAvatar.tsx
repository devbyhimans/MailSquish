import React from "react";

const AVATAR_PALETTES = [
  "bg-[#635BFF]/12 text-[#5147F5] dark:bg-[#7A73FF]/20 dark:text-[#A5B4FC] border-[#635BFF]/20",
  "bg-[#8B5CF6]/12 text-[#7C3AED] dark:bg-[#8B5CF6]/20 dark:text-[#C4B5FD] border-[#8B5CF6]/20",
  "bg-[#F59E0B]/12 text-[#B45309] dark:bg-[#F59E0B]/20 dark:text-[#FCD34D] border-[#F59E0B]/20",
  "bg-[#0D9488]/12 text-[#0F766E] dark:bg-[#14B8A6]/20 dark:text-[#5EEAD4] border-[#0D9488]/20",
  "bg-[#F43F5E]/12 text-[#E11D48] dark:bg-[#F43F5E]/20 dark:text-[#FDA4AF] border-[#F43F5E]/20",
  "bg-[#0EA5E9]/12 text-[#0284C7] dark:bg-[#0EA5E9]/20 dark:text-[#7DD3FC] border-[#0EA5E9]/20",
];

function hashString(input: string): number {
  let hash = 0;
  for (let i = 0; i < input.length; i += 1) {
    hash = (hash * 31 + input.charCodeAt(i)) >>> 0;
  }
  return hash;
}

function getInitials(rawSender: string): string {
  const cleaned = rawSender
    .replace(/<[^>]+>/g, "")
    .replace(/^["'@]+|["']+$/g, "")
    .trim();
  if (!cleaned) return "?";

  // If it's an email or domain, use first character
  if (cleaned.includes("@") || !cleaned.includes(" ")) {
    return cleaned.charAt(0).toUpperCase();
  }

  const words = cleaned.split(/\s+/).filter(Boolean);
  const capitalized = words.filter((w) => /^[A-Z]/.test(w));

  // Match clean display rules: "Priya Nair" -> PN, "Prize Bot" -> PB, "Inngest team" -> I, "Weekly Cloud Digest" -> W
  if (capitalized.length === 2 && words.length === 2) {
    return `${capitalized[0].charAt(0)}${capitalized[1].charAt(0)}`.toUpperCase();
  }
  return words[0].charAt(0).toUpperCase();
}

export interface SenderAvatarProps {
  sender: string;
  size?: "sm" | "md";
  className?: string;
}

export function SenderAvatar({
  sender,
  size = "md",
  className = "",
}: SenderAvatarProps) {
  const key = sender.trim().toLowerCase();
  const colorClass = AVATAR_PALETTES[hashString(key) % AVATAR_PALETTES.length];
  const initials = getInitials(sender);
  const sizeClass =
    size === "sm" ? "h-7 w-7 text-[11px]" : "h-[34px] w-[34px] text-xs";

  return (
    <span
      aria-hidden="true"
      className={`inline-flex shrink-0 items-center justify-center rounded-full border font-semibold tracking-tight select-none ${sizeClass} ${colorClass} ${className}`}
    >
      {initials}
    </span>
  );
}
