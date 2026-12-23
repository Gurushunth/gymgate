import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { date, rupees } from "@/lib/format";
import type { MemberSummary, MembershipStatus, Plan } from "@/lib/types";
import { MemberPicker } from "./MemberPicker";
import { Button, ErrorNote, Field, Input, Select, Sheet, cn } from "./ui";

const METHODS = [
  { value: "upi", label: "UPI" },
  { value: "cash", label: "Cash" },
  { value: "other", label: "Other" },
] as const;

export function usePlans() {
  return useQuery({ queryKey: ["plans"], queryFn: () => api<Plan[]>("/plans"), staleTime: 60_000 });
}

export function PaymentSheet({
  open,
  onOpenChange,
  member,
  onDone,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  member?: { id: string; name: string; membership?: MembershipStatus } | null;
  onDone?: () => void;
}) {
  const qc = useQueryClient();
  const plans = usePlans().data?.filter((p) => p.active) ?? [];
  const [picked, setPicked] = useState<MemberSummary | null>(null);
  const who = member ?? picked;
  const [planId, setPlanId] = useState("");
  const [amount, setAmount] = useState("");
  const [method, setMethod] = useState<"upi" | "cash" | "other">("upi");
  const [reference, setReference] = useState("");

  useEffect(() => {
    if (!open) return;
    const preferred = who?.membership?.plan_id ?? plans[0]?.id ?? "";
    setPlanId(preferred);
    const p = plans.find((x) => x.id === preferred);
    setAmount(p ? String(p.price) : "");
    setReference("");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, who?.id, plans.length]);

  const m = useMutation({
    mutationFn: () =>
      api<{ membership: { end_date: string } | null }>("/payments", {
        method: "POST",
        json: { member_id: who!.id, plan_id: planId || null, amount: Number(amount), method, reference: reference || null },
      }),
    onSuccess: (res) => {
      toast.success(`Payment recorded for ${who!.name}`, {
        description: res.membership ? `Membership now runs until ${date(res.membership.end_date)}.` : undefined,
      });
      void qc.invalidateQueries();
      setPicked(null);
      onOpenChange(false);
      onDone?.();
    },
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    m.mutate();
  }

  return (
    <Sheet open={open} onOpenChange={onOpenChange} title="Record payment" description={who ? who.name : "Choose who paid"}>
      {!who ? (
        <MemberPicker onPick={setPicked} />
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <Field label="Plan" hint="The membership is extended from its current end date, or from today if it has lapsed.">
            <Select
              value={planId}
              onChange={(e) => {
                setPlanId(e.target.value);
                const p = plans.find((x) => x.id === e.target.value);
                if (p) setAmount(String(p.price));
              }}
            >
              {plans.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}, {p.duration_days} days, {rupees(p.price)}
                </option>
              ))}
              <option value="">No plan (just record money)</option>
            </Select>
          </Field>
          <Field label="Amount received (₹)">
            <Input inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value.replace(/[^\d.]/g, ""))} required />
          </Field>
          <fieldset>
            <legend className="mb-1.5 text-sm font-semibold">Paid by</legend>
            <div className="grid grid-cols-3 gap-2">
              {METHODS.map((x) => (
                <button
                  type="button"
                  key={x.value}
                  onClick={() => setMethod(x.value)}
                  aria-pressed={method === x.value}
                  className={cn(
                    "h-11 rounded-xl border font-semibold",
                    method === x.value ? "border-plate-blue bg-plate-blue/10 text-plate-blue" : "border-line bg-paper",
                  )}
                >
                  {x.label}
                </button>
              ))}
            </div>
          </fieldset>
          {method !== "cash" && (
            <Field label="UPI reference (optional)" hint="The 12-digit UTR from the payment screenshot helps match it later.">
              <Input value={reference} onChange={(e) => setReference(e.target.value)} />
            </Field>
          )}
          <ErrorNote error={m.error} />
          <div className="flex gap-2 pt-1">
            {!member && (
              <Button type="button" variant="secondary" onClick={() => setPicked(null)}>
                Change member
              </Button>
            )}
            <Button type="submit" className="flex-1" busy={m.isPending} disabled={!amount}>
              Record {amount ? rupees(Number(amount)) : "payment"}
            </Button>
          </div>
        </form>
      )}
    </Sheet>
  );
}
