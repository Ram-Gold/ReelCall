import React, { useEffect, useState } from "react";
import { ExternalLink, FileText, Eye, ScanText, Sparkles, Trash2 } from "lucide-react";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";

export function ReelDetailModal({ open, onOpenChange, reel, loading, onDelete }) {
  const [aiSummary, setAiSummary] = useState(null);
  const [summarizing, setSummarizing] = useState(false);
  const [summaryError, setSummaryError] = useState("");

  useEffect(() => {
    setAiSummary(reel?.ai_summary || null);
    setSummaryError("");
    setSummarizing(false);
  }, [reel?.id, reel?.ai_summary]);

  async function handleGenerateSummary() {
    if (!reel?.id) return;
    setSummarizing(true);
    setSummaryError("");
    try {
      const res = await fetch(`/api/reels/${reel.id}/summary`, { method: "POST" });
      const data = await res.json();
      if (!res.ok) {
        setSummaryError(data.detail || "Could not generate summary.");
      } else {
        setAiSummary(data.ai_summary);
      }
    } catch {
      setSummaryError("Network error while generating summary.");
    } finally {
      setSummarizing(false);
    }
  }

  const combinedOcr = reel?.frames
    ?.map((f) => f.ocr_text)
    .filter(Boolean)
    .join("\n");

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-hidden p-0">
        {loading || !reel ? (
          <div className="grid grid-cols-1 gap-6 p-6 md:grid-cols-2">
            <Skeleton className="h-[420px] w-full rounded-lg" />
            <div className="space-y-4">
              <Skeleton className="h-7 w-3/4" />
              <Skeleton className="h-4 w-1/3" />
              <Skeleton className="h-32 w-full" />
              <Skeleton className="h-24 w-full" />
            </div>
          </div>
        ) : (
          <div className="grid max-h-[88vh] grid-cols-1 md:grid-cols-2">
            {/* Left: Video Reel Player */}
            <div className="flex flex-col items-center justify-center bg-black/90 p-4">
              {reel.video_url ? (
                <video
                  src={reel.video_url}
                  controls
                  playsInline
                  className="max-h-[75vh] w-full rounded-lg object-contain"
                />
              ) : reel.frames?.[0]?.image_url ? (
                <img
                  src={reel.frames[0].image_url}
                  alt={reel.title}
                  className="max-h-[75vh] w-full rounded-lg object-contain"
                />
              ) : (
                <div className="py-20 text-sm text-muted-foreground">No video preview available.</div>
              )}
            </div>

            {/* Right: Title, Description, Transcript, OCR & Keyframes */}
            <div className="flex max-h-[88vh] flex-col gap-4 overflow-y-auto p-6">
              <div>
                <div className="mb-2 flex flex-wrap items-center gap-2 pr-8">
                  <Badge variant="secondary" className="capitalize">
                    {reel.platform}
                  </Badge>
                  <Badge
                    variant={
                      reel.status === "ready"
                        ? "success"
                        : reel.status === "analyzing"
                          ? "warning"
                          : "destructive"
                    }
                  >
                    {reel.status}
                  </Badge>
                </div>
                <DialogTitle className="text-xl">{reel.title}</DialogTitle>
                {reel.source_url && (
                  <a
                    href={reel.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-1 inline-flex items-center gap-1 text-xs text-primary hover:underline"
                  >
                    Open original Reel <ExternalLink className="h-3 w-3" />
                  </a>
                )}
              </div>

              {reel.error_message && (
                <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-xs text-red-300">
                  {reel.error_message}
                </div>
              )}

              {/* On-Demand Cached AI Summary */}
              <div className="rounded-lg border border-primary/25 bg-primary/5 p-3.5">
                <div className="mb-2 flex items-center justify-between">
                  <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-primary">
                    <Sparkles className="h-3.5 w-3.5" />
                    AI Summary
                  </div>
                  {!aiSummary && !summarizing && reel.status === "ready" && (
                    <Button size="sm" variant="secondary" onClick={handleGenerateSummary}>
                      <Sparkles className="h-3.5 w-3.5" />
                      Summarize Reel
                    </Button>
                  )}
                </div>
                {summarizing ? (
                  <div className="space-y-2">
                    <Skeleton className="h-3.5 w-full" />
                    <Skeleton className="h-3.5 w-4/5" />
                  </div>
                ) : aiSummary ? (
                  <p className="whitespace-pre-wrap text-sm leading-relaxed">{aiSummary}</p>
                ) : summaryError ? (
                  <p className="text-xs text-red-300">{summaryError}</p>
                ) : (
                  <p className="text-xs text-muted-foreground">
                    Click &ldquo;Summarize Reel&rdquo; to generate and cache an AI takeaway.
                  </p>
                )}
              </div>

              {/* Transcript */}
              <div className="rounded-lg border bg-secondary/40 p-3.5">
                <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                  <FileText className="h-3.5 w-3.5 text-primary" />
                  Transcript
                </div>
                <p className="whitespace-pre-wrap text-sm leading-relaxed">
                  {reel.transcript || "No speech detected in this Reel."}
                </p>
              </div>

              {/* Visual Description */}
              <div className="rounded-lg border bg-secondary/40 p-3.5">
                <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                  <Eye className="h-3.5 w-3.5 text-emerald-400" />
                  What Happens in the Video
                </div>
                <p className="whitespace-pre-wrap text-sm text-muted-foreground">
                  {reel.visual_summary || "No visual summary generated (Ollama moondream optional)."}
                </p>
              </div>

              {/* OCR On-Screen Text */}
              <div className="rounded-lg border bg-secondary/40 p-3.5">
                <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                  <ScanText className="h-3.5 w-3.5 text-amber-400" />
                  On-Screen Text (OCR)
                </div>
                <p className="whitespace-pre-wrap text-sm text-muted-foreground">
                  {combinedOcr || "No on-screen text detected."}
                </p>
              </div>

              {/* Scene-Change Keyframes */}
              {reel.frames?.length > 0 && (
                <div>
                  <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    Scene-Change Keyframes ({reel.frames.length})
                  </div>
                  <div className="grid grid-cols-3 gap-2">
                    {reel.frames.map((frame) => (
                      <div key={frame.id} className="overflow-hidden rounded-md border bg-black">
                        <img
                          src={frame.image_url}
                          alt={`Frame at ${frame.timestamp_sec}s`}
                          className="h-20 w-full object-cover"
                        />
                        <div className="px-1.5 py-0.5 text-[10px] text-muted-foreground">
                          {frame.timestamp_sec}s
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div className="mt-auto flex justify-end pt-2">
                <Button
                  variant="destructive"
                  size="sm"
                  onClick={() => onDelete(reel.id)}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Delete Reel
                </Button>
              </div>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
