import { type ReactNode } from "react";

import { cn } from "@/lib/utils";

export const LANDING_CONTAINER =
  "mx-auto w-full max-w-[1280px] min-w-0 px-4 sm:px-8 lg:px-12";

export function Section({
  id,
  className,
  title,
  subtitle,
  children,
}: {
  id?: string;
  className?: string;
  title: ReactNode;
  subtitle?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section
      id={id}
      className={cn(
        "mx-auto flex w-full min-w-0 scroll-mt-16 flex-col py-16",
        className,
      )}
    >
      <header className="flex flex-col items-center justify-between px-4">
        <h2 className="mb-4 max-w-full text-center text-3xl font-semibold break-words text-white sm:text-4xl md:text-5xl">
          {title}
        </h2>
        {subtitle && (
          <div className="text-muted-foreground max-w-3xl text-center text-base leading-7 break-words sm:text-lg sm:leading-8">
            {subtitle}
          </div>
        )}
      </header>
      <div className="mt-4 w-full min-w-0 px-4">{children}</div>
    </section>
  );
}
