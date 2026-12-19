import Image from "next/image";

import { cn } from "@/lib/utils";

/** The VassilFlow logo on a light tile, so it stays legible in both themes. */
export function BrandMark({ className }: { className?: string }) {
  return (
    <span
      className={cn(
        "flex size-8 shrink-0 items-center justify-center rounded-sm border border-[var(--df-border)] bg-white",
        className,
      )}
    >
      <Image
        src="/images/vassilflow-mark.svg"
        width={24}
        height={24}
        alt=""
        aria-hidden="true"
      />
    </span>
  );
}
