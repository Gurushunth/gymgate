import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Check } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { FaceCapture } from "@/components/FaceCapture";
import { usePlans } from "@/components/PaymentSheet";
import { Button, ErrorNote, Field, Input, Panel, Select } from "@/components/ui";
import { api } from "@/lib/api";
import { rupees, todayIso } from "@/lib/format";
import type { MemberSummary } from "@/lib/types";

export default function MemberNewPage() {
  const nav = useNavigate();
  const qc = useQueryClient();
  const [params] = useSearchParams();
  const alertId = params.get("alert");
  const plans = usePlans().data?.filter((p) => p.active) ?? [];
  const consentText = useQuery({ queryKey: ["consent"], queryFn: () => api<{ version: string; text: string }>("/members/consent-text") });

  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [gender, setGender] = useState("");
  const [planId, setPlanId] = useState("");
  const [amount, setAmount] = useState("");
  const [method, setMethod] = useState("upi");
  const [startDate, setStartDate] = useState(todayIso());
  const [consent, setConsent] = useState(false);
  const [created, setCreated] = useState<MemberSummary | null>(null);

  const create = useMutation({
    mutationFn: () =>
      api<MemberSummary>("/members", {
        method: "POST",
        json: {
          name,
          phone,
          gender: gender || null,
          consent,
          plan_id: planId || null,
          start_date: planId ? startDate : null,
          payment: planId ? { amount: Number(amount), method } : null,
        },
      }),
    onSuccess: async (m) => {
      void qc.invalidateQueries({ queryKey: ["members"] });
      setCreated(m);
      if (alertId && consent) {
        try {
          await api(`/alerts/${alertId}/enroll`, { method: "POST", json: { member_id: m.id, check_in: true } });
          toast.success(`${m.name} added and checked in`, { description: "The camera photo was used as their first face photo." });
          void qc.invalidateQueries({ queryKey: ["alerts"] });
        } catch (e) {
          toast.error((e as Error).message);
        }
      } else {
        toast.success(`${m.name} added`);
      }
    },
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    create.mutate();
  }

  if (created) {
    return (
      <div>
        <Link to="/members" className="inline-flex items-center gap-1 text-sm font-semibold text-steel">
          <ArrowLeft className="size-4" aria-hidden /> Members
        </Link>
        <h1 className="mt-3 text-4xl font-bold">{created.name}</h1>
        <p className="mt-1 inline-flex items-center gap-1.5 text-plate-green">
          <Check className="size-4" aria-hidden /> Member added
        </p>
        <Panel className="mt-6 p-5">
          <h2 className="text-2xl font-semibold">Face photos</h2>
          {created.has_consent ? (
            <div className="mt-2">
              <FaceCapture memberId={created.id} onSaved={() => void qc.invalidateQueries({ queryKey: ["members"] })} />
            </div>
          ) : (
            <p className="mt-2 text-steel">Consent wasn't recorded, so the camera won't recognise this member. You can record it later from their profile.</p>
          )}
        </Panel>
        <div className="mt-6 flex gap-2">
          <Button variant="secondary" onClick={() => nav(`/members/${created.id}`)}>Open profile</Button>
          <Button variant="ghost" onClick={() => { setCreated(null); setName(""); setPhone(""); setConsent(false); }}>Add another</Button>
        </div>
      </div>
    );
  }

  return (
    <div>
      <Link to="/members" className="inline-flex items-center gap-1 text-sm font-semibold text-steel">
        <ArrowLeft className="size-4" aria-hidden /> Members
      </Link>
      <h1 className="mt-3 text-4xl font-bold">Add member</h1>
      {alertId && <p className="mt-1 text-steel">The photo from the camera alert will be used to recognise them.</p>}
      <form onSubmit={submit} className="mt-6 space-y-5">
        <Field label="Full name">
          <Input value={name} onChange={(e) => setName(e.target.value)} required autoComplete="off" />
        </Field>
        <div className="grid gap-5 sm:grid-cols-2">
          <Field label="WhatsApp number" hint="Reminders and reports go here.">
            <Input type="tel" inputMode="tel" placeholder="98765 43210" value={phone} onChange={(e) => setPhone(e.target.value)} required />
          </Field>
          <Field label="Gender (optional)">
            <Select value={gender} onChange={(e) => setGender(e.target.value)}>
              <option value="">Prefer not to say</option>
              <option value="female">Female</option>
              <option value="male">Male</option>
              <option value="other">Other</option>
            </Select>
          </Field>
        </div>

        <fieldset className="space-y-5 rounded-2xl border border-line bg-paper p-4">
          <legend className="px-1 text-sm font-semibold">Membership</legend>
          <Field label="Plan">
            <Select
              value={planId}
              onChange={(e) => {
                setPlanId(e.target.value);
                const p = plans.find((x) => x.id === e.target.value);
                setAmount(p ? String(p.price) : "");
              }}
            >
              <option value="">Add the plan later</option>
              {plans.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}, {p.duration_days} days, {rupees(p.price)}
                </option>
              ))}
            </Select>
          </Field>
          {planId && (
            <div className="grid gap-5 sm:grid-cols-3">
              <Field label="Starts on">
                <Input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
              </Field>
              <Field label="Amount paid (₹)">
                <Input inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value.replace(/[^\d.]/g, ""))} />
              </Field>
              <Field label="Paid by">
                <Select value={method} onChange={(e) => setMethod(e.target.value)}>
                  <option value="upi">UPI</option>
                  <option value="cash">Cash</option>
                  <option value="other">Other</option>
                </Select>
              </Field>
            </div>
          )}
        </fieldset>

        <label className="flex gap-3 rounded-2xl border border-line bg-paper p-4">
          <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="mt-1 size-5 shrink-0 accent-plate-blue" />
          <span>
            <span className="block font-semibold">The member agrees to face recognition</span>
            <span className="mt-1 block text-sm text-steel">{consentText.data?.text ?? "Loading consent text"}</span>
            <span className="mt-1 block text-xs text-steel">Read this to the member. Required before taking face photos (India's DPDP Act).</span>
          </span>
        </label>

        <ErrorNote error={create.error} />
        <Button type="submit" size="lg" className="w-full" busy={create.isPending}>
          Add member
        </Button>
      </form>
    </div>
  );
}
