import { useQuery } from "@tanstack/react-query";
import { Copy } from "lucide-react";
import QRCode from "qrcode";
import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { toast } from "sonner";
import { Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { date, phone, rupees } from "@/lib/format";

interface PayInfo {
  gym_name: string;
  gym_phone: string | null;
  member_name: string;
  amount: number;
  plan_name: string | null;
  membership_status: string;
  end_date: string | null;
  upi_id: string | null;
  payee_name: string;
  upi_uri: string | null;
  note: string;
}

export function PublicFrame({ gym, children }: { gym?: string; children: React.ReactNode }) {
  return (
    <div className="min-h-dvh bg-chalk">
      <div className="mx-auto max-w-md px-5 py-8">
        {gym && <p className="font-display text-xl font-semibold text-steel">{gym}</p>}
        {children}
        <p className="mt-10 text-center text-xs text-steel">Sent by your gym using GymGate</p>
      </div>
    </div>
  );
}

export function LinkProblem({ message }: { message: string }) {
  return (
    <PublicFrame>
      <h1 className="text-4xl font-bold">This link doesn't work</h1>
      <p className="mt-2 text-steel">{message}</p>
    </PublicFrame>
  );
}

export default function PayPage() {
  const { token = "" } = useParams();
  const { data, error, isLoading } = useQuery({
    queryKey: ["pay", token],
    queryFn: () => api<PayInfo>(`/public/pay/${token}`, { auth: false }),
    retry: false,
  });
  const [qr, setQr] = useState<string | null>(null);
  useEffect(() => {
    if (data?.upi_uri) void QRCode.toDataURL(data.upi_uri, { margin: 1, width: 560, color: { dark: "#1C2127", light: "#FFFFFF" } }).then(setQr);
  }, [data?.upi_uri]);

  if (isLoading) return <Spinner />;
  if (error || !data) return <LinkProblem message={(error as Error)?.message ?? ""} />;
  const ended = data.end_date && new Date(data.end_date) < new Date(new Date().toDateString());

  return (
    <PublicFrame gym={data.gym_name}>
      <h1 className="mt-2 text-4xl font-bold">Hi {data.member_name}</h1>
      <p className="mt-1 text-lg">
        {data.end_date
          ? ended
            ? `Your membership ended on ${date(data.end_date)}.`
            : `Your membership runs until ${date(data.end_date)}.`
          : "Renew your membership."}
      </p>

      <div className="mt-6 rounded-3xl bg-paper p-6 text-center ring-1 ring-line">
        <div className="text-steel">{data.plan_name ?? "Membership"} renewal</div>
        <div className="font-display text-6xl font-bold tabular">{rupees(data.amount)}</div>
        {data.upi_uri ? (
          <>
            <a href={data.upi_uri} className="mt-5 flex h-14 items-center justify-center rounded-2xl bg-plate-blue text-lg font-semibold text-white">
              Pay with a UPI app
            </a>
            <p className="mt-2 text-sm text-steel">Opens Google Pay, PhonePe, Paytm or your bank app.</p>
            {qr && (
              <div className="mt-6">
                <img src={qr} alt="UPI QR code" className="mx-auto w-56 rounded-xl" />
                <p className="mt-2 text-sm text-steel">On a computer? Scan this with your phone.</p>
              </div>
            )}
            <button
              className="mt-4 inline-flex items-center gap-2 rounded-xl px-3 py-2 text-sm font-semibold hover:bg-rubber/5"
              onClick={() => { void navigator.clipboard?.writeText(data.upi_id ?? ""); toast.success("UPI ID copied"); }}
            >
              <Copy className="size-4" aria-hidden /> {data.upi_id}
            </button>
          </>
        ) : (
          <p className="mt-4 text-steel">Please pay at the front desk.</p>
        )}
      </div>
      <p className="mt-5 text-sm text-steel">
        After paying, show the payment screen to your coach. They'll confirm it and your membership will be extended.
        {data.gym_phone ? ` Questions? Call ${phone(data.gym_phone)}.` : ""}
      </p>
    </PublicFrame>
  );
}
