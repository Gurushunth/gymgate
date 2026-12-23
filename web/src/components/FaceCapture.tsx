import { Camera, ImagePlus, RefreshCw, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { Button, ErrorNote, cn } from "./ui";

interface Shot {
  blob: Blob;
  url: string;
  name: string;
}

export interface EnrollResponse {
  added: { filename: string; quality: number }[];
  rejected: { filename: string; reasons: string[] }[];
  warnings: string[];
  total_faces: number;
}

const TIPS = "Good light on the face, no cap or sunglasses. Take one straight on, then turn slightly left and right.";

/** Take 3-5 photos with the phone camera (or upload them) and turn them into face data. Photos are not stored. */
export function FaceCapture({ memberId, onSaved }: { memberId: string; onSaved: (r: EnrollResponse) => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const [facing, setFacing] = useState<"environment" | "user">("environment");
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [cameraOn, setCameraOn] = useState(false);
  const [shots, setShots] = useState<Shot[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [result, setResult] = useState<EnrollResponse | null>(null);

  function stop() {
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
    setCameraOn(false);
  }

  async function start(mode = facing) {
    stop();
    setCameraError(null);
    try {
      const s = await navigator.mediaDevices.getUserMedia({ video: { facingMode: mode, width: { ideal: 1280 } }, audio: false });
      stream.current = s;
      if (video.current) {
        video.current.srcObject = s;
        await video.current.play();
      }
      setCameraOn(true);
    } catch {
      setCameraError("The camera couldn't be opened. Allow camera access in the browser, or upload photos instead.");
    }
  }

  useEffect(() => () => stop(), []);

  function capture() {
    const v = video.current;
    if (!v || !v.videoWidth) return;
    const c = document.createElement("canvas");
    c.width = v.videoWidth;
    c.height = v.videoHeight;
    c.getContext("2d")!.drawImage(v, 0, 0);
    c.toBlob((b) => b && setShots((s) => [...s, { blob: b, url: URL.createObjectURL(b), name: `photo-${s.length + 1}.jpg` }].slice(-5)), "image/jpeg", 0.9);
  }

  function addFiles(files: FileList | null) {
    if (!files) return;
    const added = Array.from(files).slice(0, 5).map((f) => ({ blob: f, url: URL.createObjectURL(f), name: f.name }));
    setShots((s) => [...s, ...added].slice(-5));
  }

  async function save() {
    setBusy(true);
    setError(null);
    try {
      const form = new FormData();
      shots.forEach((s) => form.append("files", s.blob, s.name));
      const r = await api<EnrollResponse>(`/members/${memberId}/faces`, { method: "POST", body: form });
      setResult(r);
      setShots([]);
      if (r.added.length) {
        stop();
        onSaved(r);
      }
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <p className="text-sm text-steel">{TIPS}</p>
      <div className={cn("relative mt-3 overflow-hidden rounded-2xl bg-rubber", !cameraOn && "hidden")}>
        <video ref={video} playsInline muted className="aspect-[4/3] w-full object-cover" style={{ transform: facing === "user" ? "scaleX(-1)" : undefined }} />
        {/* Oval guide: where the face should be */}
        <div className="pointer-events-none absolute inset-0 grid place-items-center">
          <div className="h-[70%] aspect-[3/4] rounded-[50%] border-[3px] border-white/70" />
        </div>
        <div className="absolute inset-x-0 bottom-0 flex items-center justify-center gap-3 p-3">
          <Button type="button" variant="secondary" size="sm" onClick={() => { const n = facing === "user" ? "environment" : "user"; setFacing(n); void start(n); }} aria-label="Switch camera">
            <RefreshCw className="size-4" aria-hidden />
          </Button>
          <Button type="button" size="lg" onClick={capture} disabled={shots.length >= 5} className="rounded-full px-6">
            <Camera className="size-5" aria-hidden /> Take photo ({shots.length}/5)
          </Button>
        </div>
      </div>
      {!cameraOn && (
        <div className="mt-3 grid grid-cols-2 gap-2">
          <Button type="button" variant="secondary" onClick={() => void start()}>
            <Camera className="size-5" aria-hidden /> Use camera
          </Button>
          <label className="inline-flex h-11 cursor-pointer items-center justify-center gap-2 rounded-xl border border-line bg-paper font-semibold">
            <ImagePlus className="size-5" aria-hidden /> Upload photos
            <input type="file" accept="image/*" multiple className="sr-only" onChange={(e) => addFiles(e.target.files)} />
          </label>
        </div>
      )}
      {cameraError && <p className="mt-2 text-sm text-plate-red">{cameraError}</p>}
      {shots.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-2">
          {shots.map((s, i) => (
            <div key={s.url} className="relative">
              <img src={s.url} alt={`Photo ${i + 1}`} className="size-20 rounded-xl object-cover" />
              <button type="button" onClick={() => setShots((x) => x.filter((y) => y !== s))} className="absolute -top-2 -right-2 rounded-full bg-paper p-1 shadow ring-1 ring-line" aria-label={`Remove photo ${i + 1}`}>
                <Trash2 className="size-3.5" />
              </button>
            </div>
          ))}
        </div>
      )}
      {result && (
        <div className="mt-3 space-y-1 text-sm">
          {result.added.length > 0 && <p className="text-plate-green">{result.added.length} photo(s) learned. {result.total_faces} in total.</p>}
          {result.rejected.map((r) => (
            <p key={r.filename} className="text-plate-red">
              {r.filename}: {r.reasons.join(", ")}
            </p>
          ))}
          {result.warnings.map((w) => (
            <p key={w} className="font-semibold text-[#9a7300] dark:text-plate-yellow">{w}</p>
          ))}
        </div>
      )}
      <ErrorNote error={error} />
      {shots.length > 0 && (
        <Button type="button" className="mt-4 w-full" busy={busy} onClick={() => void save()}>
          Save {shots.length} photo{shots.length > 1 ? "s" : ""} as face data
        </Button>
      )}
    </div>
  );
}
