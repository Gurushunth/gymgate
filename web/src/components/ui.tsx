import * as Dialog from "@radix-ui/react-dialog";
import { clsx, type ClassValue } from "clsx";
import { Loader2, X } from "lucide-react";
import { forwardRef, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";
import { twMerge } from "tailwind-merge";
import type { MembershipStatusName } from "@/lib/types";
import { initials } from "@/lib/format";

export const cn = (...c: ClassValue[]) => twMerge(clsx(c));

type Variant = "primary" | "secondary" | "ghost" | "danger";
const variants: Record<Variant, string> = {
  primary: "bg-plate-blue text-white hover:brightness-110 active:brightness-95",
  secondary: "bg-paper text-rubber border border-line hover:border-steel",
  ghost: "text-rubber hover:bg-rubber/5",
  danger: "bg-plate-red text-white hover:brightness-110",
};

export const Button = forwardRef<
  HTMLButtonElement,
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: "sm" | "md" | "lg"; busy?: boolean }
>(({ className, variant = "primary", size = "md", busy, disabled, children, ...props }, ref) => (
  <button
    ref={ref}
    disabled={disabled || busy}
    className={cn(
      "inline-flex items-center justify-center gap-2 rounded-xl font-semibold transition disabled:opacity-50 disabled:pointer-events-none select-none",
      size === "sm" && "h-9 px-3 text-sm",
      size === "md" && "h-11 px-4",
      size === "lg" && "h-13 px-5 text-lg",
      variants[variant],
      className,
    )}
    {...props}
  >
    {busy && <Loader2 className="size-4 animate-spin" aria-hidden />}
    {children}
  </button>
));
Button.displayName = "Button";

export function Field({ label, hint, error, children, className }: { label: string; hint?: ReactNode; error?: string | null; children: ReactNode; className?: string }) {
  return (
    <label className={cn("block", className)}>
      <span className="mb-1.5 block text-sm font-semibold">{label}</span>
      {children}
      {hint && !error && <span className="mt-1 block text-sm text-steel">{hint}</span>}
      {error && <span className="mt-1 block text-sm text-plate-red">{error}</span>}
    </label>
  );
}

const inputCls =
  "w-full rounded-xl border border-line bg-paper px-3.5 h-11 text-base outline-none placeholder:text-steel/70 focus:border-plate-blue focus:ring-2 focus:ring-plate-blue/20";

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(({ className, ...p }, ref) => (
  <input ref={ref} className={cn(inputCls, className)} {...p} />
));
Input.displayName = "Input";

export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(({ className, ...p }, ref) => (
  <select ref={ref} className={cn(inputCls, "appearance-none bg-[length:14px] bg-[right_12px_center] bg-no-repeat pr-9", className)}
    style={{ backgroundImage: "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%235b6570' stroke-width='2.5'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E\")" }}
    {...p} />
));
Select.displayName = "Select";

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaHTMLAttributes<HTMLTextAreaElement>>(({ className, ...p }, ref) => (
  <textarea ref={ref} className={cn(inputCls, "h-auto min-h-20 py-2.5", className)} {...p} />
));
Textarea.displayName = "Textarea";

/** Plate colours carry membership status everywhere in the app. */
export const STATUS: Record<MembershipStatusName, { label: string; dot: string; ring: string; text: string }> = {
  active: { label: "Paid", dot: "bg-plate-green", ring: "ring-plate-green", text: "text-plate-green" },
  expiring_soon: { label: "Expiring", dot: "bg-plate-yellow", ring: "ring-plate-yellow", text: "text-[#9a7300] dark:text-plate-yellow" },
  in_grace: { label: "Grace period", dot: "bg-plate-yellow", ring: "ring-plate-yellow", text: "text-[#9a7300] dark:text-plate-yellow" },
  expired: { label: "Unpaid", dot: "bg-plate-red", ring: "ring-plate-red", text: "text-plate-red" },
  none: { label: "No plan", dot: "bg-plate-red", ring: "ring-plate-red", text: "text-plate-red" },
  paused: { label: "Paused", dot: "bg-plate-white", ring: "ring-plate-white", text: "text-steel" },
  upcoming: { label: "Starts soon", dot: "bg-plate-blue", ring: "ring-plate-blue", text: "text-plate-blue" },
  archived: { label: "Archived", dot: "bg-plate-white", ring: "ring-plate-white", text: "text-steel" },
};

export function StatusPill({ status, className }: { status: MembershipStatusName; className?: string }) {
  const s = STATUS[status];
  return (
    <span className={cn("inline-flex items-center gap-1.5 text-sm font-semibold whitespace-nowrap", s.text, className)}>
      <span className={cn("size-2.5 rounded-full", s.dot)} aria-hidden />
      {s.label}
    </span>
  );
}

export function Avatar({ name, status, size = 40, inside }: { name: string; status?: MembershipStatusName; size?: number; inside?: boolean }) {
  const ring = status ? STATUS[status].ring : "ring-line";
  return (
    <span
      className={cn("relative inline-flex shrink-0 items-center justify-center rounded-full bg-rubber/8 font-display font-semibold ring-[3px]", ring)}
      style={{ width: size, height: size, fontSize: size * 0.4 }}
      aria-hidden
    >
      {initials(name)}
      {inside && <span className="absolute -right-0.5 -bottom-0.5 size-3 rounded-full border-2 border-paper bg-plate-green" />}
    </span>
  );
}

export function Section({ title, action, children, className }: { title: ReactNode; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cn("mt-8", className)}>
      <div className="mb-3 flex items-end justify-between gap-3">
        <h2 className="text-2xl font-semibold">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

export function Panel({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("rounded-2xl border border-line bg-paper", className)}>{children}</div>;
}

export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="rounded-2xl border border-dashed border-line px-5 py-8 text-center">
      <p className="font-semibold">{title}</p>
      {children && <p className="mx-auto mt-1 max-w-sm text-sm text-steel">{children}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 py-12 text-steel" role="status">
      <Loader2 className="size-5 animate-spin" aria-hidden />
      <span className="text-sm">{label}</span>
    </div>
  );
}

export function ErrorNote({ error }: { error: unknown }) {
  if (!error) return null;
  return <p className="rounded-xl bg-plate-red/10 px-3.5 py-2.5 text-sm text-plate-red">{(error as Error).message}</p>;
}

export function Chips<T extends string>({ value, options, onChange }: { value: T; options: { value: T; label: string; count?: number }[]; onChange: (v: T) => void }) {
  return (
    <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 sm:mx-0 sm:px-0" role="tablist">
      {options.map((o) => (
        <button
          key={o.value}
          role="tab"
          aria-selected={value === o.value}
          onClick={() => onChange(o.value)}
          className={cn(
            "h-9 shrink-0 rounded-full border px-3.5 text-sm font-semibold transition",
            value === o.value ? "border-rubber bg-rubber text-chalk" : "border-line bg-paper text-rubber hover:border-steel",
          )}
        >
          {o.label}
          {o.count !== undefined && <span className="ml-1.5 tabular opacity-60">{o.count}</span>}
        </button>
      ))}
    </div>
  );
}

/** Bottom sheet on phones, centred dialog on larger screens. */
export function Sheet({ open, onOpenChange, title, description, children }: { open: boolean; onOpenChange: (o: boolean) => void; title: string; description?: string; children: ReactNode }) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-rubber/40 backdrop-blur-[2px] dark:bg-black/60" />
        <Dialog.Content
          className="fixed inset-x-0 bottom-0 z-50 max-h-[92dvh] overflow-y-auto rounded-t-3xl bg-paper px-5 pt-5 pb-safe shadow-2xl outline-none sm:inset-auto sm:top-1/2 sm:left-1/2 sm:w-full sm:max-w-lg sm:-translate-x-1/2 sm:-translate-y-1/2 sm:rounded-3xl sm:pb-5"
        >
          <div className="mb-4 flex items-start justify-between gap-4">
            <div>
              <Dialog.Title className="font-display text-2xl font-semibold">{title}</Dialog.Title>
              {description ? (
                <Dialog.Description className="mt-1 text-sm text-steel">{description}</Dialog.Description>
              ) : (
                <Dialog.Description className="sr-only">{title}</Dialog.Description>
              )}
            </div>
            <Dialog.Close className="-mr-2 rounded-full p-2 text-steel hover:bg-rubber/5" aria-label="Close">
              <X className="size-5" />
            </Dialog.Close>
          </div>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export function PageTitle({ title, sub, action }: { title: string; sub?: ReactNode; action?: ReactNode }) {
  return (
    <header className="flex items-end justify-between gap-4 pt-2">
      <div>
        <h1 className="text-4xl font-bold sm:text-5xl">{title}</h1>
        {sub && <p className="mt-1 text-steel">{sub}</p>}
      </div>
      {action}
    </header>
  );
}

export function Stat({ label, value, tone }: { label: string; value: ReactNode; tone?: string }) {
  return (
    <div>
      <div className={cn("font-display text-3xl font-semibold tabular", tone)}>{value}</div>
      <div className="text-sm text-steel">{label}</div>
    </div>
  );
}
