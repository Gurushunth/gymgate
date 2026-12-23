import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { LinkProblem, PublicFrame } from "./Pay";

export default function ReportPage() {
  const { token = "" } = useParams();
  const { data, error, isLoading } = useQuery({
    queryKey: ["report", token],
    queryFn: () =>
      api<{ gym_name: string; member_name: string; month: string; download_url: string }>(`/public/report/${token}`, { auth: false }),
    retry: false,
  });
  if (isLoading) return <Spinner />;
  if (error || !data) return <LinkProblem message={(error as Error)?.message ?? ""} />;
  const [y, m] = (data.month ?? "").split("-").map(Number);
  const label = y ? new Date(y, (m ?? 1) - 1, 1).toLocaleDateString("en-IN", { month: "long", year: "numeric" }) : "this month";
  return (
    <PublicFrame gym={data.gym_name}>
      <h1 className="mt-2 text-4xl font-bold">Well done, {data.member_name}</h1>
      <p className="mt-2 text-lg">Your progress report for {label} is ready: visits, streak and the days you trained.</p>
      <a href={data.download_url} className="mt-6 flex h-14 items-center justify-center rounded-2xl bg-plate-blue text-lg font-semibold text-white">
        Open the report (PDF)
      </a>
    </PublicFrame>
  );
}
