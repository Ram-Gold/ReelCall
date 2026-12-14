import React, { useEffect, useRef, useState } from "react";
import { BookmarkPlus, Loader2, Search, Upload, Video } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { ReelDetailModal } from "@/components/ReelDetailModal";

const PAGE_SIZE = 4;

export default function App() {
  const [urlInput, setUrlInput] = useState("");
  const [saving, setSaving] = useState(false);
  const fileInputRef = useRef(null);

  const [reels, setReels] = useState([]);
  const [loadingLibrary, setLoadingLibrary] = useState(true);

  // Search state with 4-visible + 4-preloaded buffering
  const [query, setQuery] = useState("");
  const [activeQuery, setActiveQuery] = useState("");
  const [searching, setSearching] = useState(false);
  const [visibleResults, setVisibleResults] = useState([]);
  const [preloadedResults, setPreloadedResults] = useState([]);
  const [hasMoreBackend, setHasMoreBackend] = useState(false);
  const [totalMatches, setTotalMatches] = useState(0);

  // Detail modal
  const [modalOpen, setModalOpen] = useState(false);
  const [selectedReel, setSelectedReel] = useState(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  async function fetchLibrary() {
    try {
      const res = await fetch("/api/reels");
      if (res.ok) {
        const data = await res.json();
        setReels(data);
      }
    } finally {
      setLoadingLibrary(false);
    }
  }

  useEffect(() => {
    fetchLibrary();
  }, []);

  // Poll every 3s while any Reel is still analyzing
  useEffect(() => {
    const hasAnalyzing = reels.some((r) => r.status === "analyzing");
    if (!hasAnalyzing) return;
    const timer = setInterval(fetchLibrary, 3000);
    return () => clearInterval(timer);
  }, [reels]);

  async function handleSaveUrl(e) {
    e.preventDefault();
    if (!urlInput.trim()) return;
    setSaving(true);
    try {
      const res = await fetch("/api/reels", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: urlInput.trim() }),
      });
      if (res.ok) {
        setUrlInput("");
        toast.success("Reel saved", { description: "Analyzing audio, OCR, and scenes in background." });
        await fetchLibrary();
      } else {
        toast.error("Could not save Reel");
      }
    } catch {
      toast.error("Network error while saving Reel");
    } finally {
      setSaving(false);
    }
  }

  async function handleUploadMp4(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    setSaving(true);
    try {
      const formData = new FormData();
      formData.append("file", file);
      formData.append("title", file.name.replace(/\.[^.]+$/, ""));
      const res = await fetch("/api/reels/upload", {
        method: "POST",
        body: formData,
      });
      if (res.ok) {
        toast.success("Video uploaded", { description: "Analyzing in background." });
        await fetchLibrary();
      } else {
        toast.error("Upload failed");
      }
    } catch {
      toast.error("Network error during upload");
    } finally {
      setSaving(false);
      e.target.value = "";
    }
  }

  async function handleSearch(e) {
    e.preventDefault();
    const clean = query.trim();
    if (!clean) {
      clearSearch();
      return;
    }

    setActiveQuery(clean);
    setSearching(true);
    setVisibleResults([]);
    setPreloadedResults([]);

    try {
      // Fetch 8 upfront: show 4 immediately, keep 4 preloaded under "Show more"
      const res = await fetch(
        `/api/search?q=${encodeURIComponent(clean)}&limit=${PAGE_SIZE * 2}&offset=0`
      );
      if (res.ok) {
        const data = await res.json();
        setVisibleResults(data.results.slice(0, PAGE_SIZE));
        setPreloadedResults(data.results.slice(PAGE_SIZE));
        setHasMoreBackend(data.has_more);
        setTotalMatches(data.total);
      }
    } finally {
      setSearching(false);
    }
  }

  async function handleShowMore() {
    if (preloadedResults.length === 0) return;

    const nextVisible = [...visibleResults, ...preloadedResults];
    setVisibleResults(nextVisible);
    setPreloadedResults([]);

    // Silently prefetch the next 4 in the background
    if (hasMoreBackend && activeQuery) {
      const nextOffset = nextVisible.length;
      const res = await fetch(
        `/api/search?q=${encodeURIComponent(activeQuery)}&limit=${PAGE_SIZE}&offset=${nextOffset}`
      );
      if (res.ok) {
        const data = await res.json();
        setPreloadedResults(data.results);
        setHasMoreBackend(data.has_more);
      }
    }
  }

  function clearSearch() {
    setQuery("");
    setActiveQuery("");
    setVisibleResults([]);
    setPreloadedResults([]);
    setHasMoreBackend(false);
    setTotalMatches(0);
  }

  async function openReelDetail(reelId) {
    setModalOpen(true);
    setLoadingDetail(true);
    setSelectedReel(null);
    try {
      const res = await fetch(`/api/reels/${reelId}`);
      if (res.ok) {
        setSelectedReel(await res.json());
      }
    } finally {
      setLoadingDetail(false);
    }
  }

  async function handleDeleteReel(reelId) {
    const res = await fetch(`/api/reels/${reelId}`, { method: "DELETE" });
    if (res.ok) {
      setModalOpen(false);
      setVisibleResults((prev) => prev.filter((r) => r.id !== reelId));
      setPreloadedResults((prev) => prev.filter((r) => r.id !== reelId));
      toast.success("Reel deleted");
      await fetchLibrary();
    } else {
      toast.error("Could not delete Reel");
    }
  }

  return (
    <div className="min-h-screen bg-background">
      {/* Apple-inspired translucent sticky header */}
      <header className="sticky top-0 z-40 border-b border-white/10 bg-background/75 backdrop-blur-xl">
        <div className="mx-auto flex max-w-6xl flex-col gap-3 px-4 py-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-baseline gap-2.5">
            <h1 className="text-xl font-semibold tracking-tight">ReelCall</h1>
            <span className="text-xs text-muted-foreground">Local AI Reel Library</span>
          </div>

          <form onSubmit={handleSearch} className="flex w-full max-w-md gap-2">
            <div className="relative flex-1">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search quotes, transcripts, visuals..."
                className="h-9 rounded-full border-white/10 bg-secondary/60 pl-9 text-sm"
              />
            </div>
            <Button type="submit" size="sm" variant="secondary" className="h-9 rounded-full px-4" disabled={searching}>
              {searching ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : "Search"}
            </Button>
            {activeQuery && (
              <Button type="button" size="sm" variant="ghost" className="h-9 rounded-full" onClick={clearSearch}>
                Clear
              </Button>
            )}
          </form>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-8">
        {/* Save / Upload Bar */}
        <Card className="mb-10 border-white/10 bg-card/80">
          <CardContent className="p-3.5">
            <form onSubmit={handleSaveUrl} className="flex flex-col gap-2.5 sm:flex-row">
              <Input
                value={urlInput}
                onChange={(e) => setUrlInput(e.target.value)}
                placeholder="Paste a Facebook, Instagram, or Threads Reel link..."
                className="flex-1 border-white/10 bg-background/60"
              />
              <div className="flex gap-2">
                <Button type="submit" disabled={saving || !urlInput.trim()}>
                  {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <BookmarkPlus className="h-4 w-4" />}
                  Save Reel
                </Button>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="video/mp4,video/*"
                  className="hidden"
                  onChange={handleUploadMp4}
                />
                <Button
                  type="button"
                  variant="outline"
                  disabled={saving}
                  onClick={() => fileInputRef.current?.click()}
                >
                  <Upload className="h-4 w-4" />
                  Upload MP4
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

      {/* Search Results (with Skeletons + 4+4 Preloading) */}
      {activeQuery && (
        <section className="mb-10">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-lg font-semibold">
              Search Results for &ldquo;{activeQuery}&rdquo;
            </h2>
            {!searching && (
              <span className="text-xs text-muted-foreground">{totalMatches} matches ranked</span>
            )}
          </div>

          {searching ? (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {Array.from({ length: 4 }).map((_, i) => (
                <Card key={i} className="overflow-hidden">
                  <Skeleton className="h-40 w-full rounded-none" />
                  <div className="space-y-2 p-4">
                    <Skeleton className="h-4 w-3/4" />
                    <Skeleton className="h-3 w-1/2" />
                    <div className="flex gap-1.5 pt-2">
                      <Skeleton className="h-5 w-14 rounded-full" />
                      <Skeleton className="h-5 w-16 rounded-full" />
                    </div>
                  </div>
                </Card>
              ))}
            </div>
          ) : visibleResults.length === 0 ? (
            <Card className="p-8 text-center text-sm text-muted-foreground">
              No analyzed Reels matched yet. Save a Reel first and wait for status to become Ready.
            </Card>
          ) : (
            <>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                {visibleResults.map((item) => (
                  <Card
                    key={item.id}
                    onClick={() => openReelDetail(item.id)}
                    className="cursor-pointer overflow-hidden transition hover:border-primary/60"
                  >
                    <div className="relative h-40 bg-black">
                      {item.preview_image ? (
                        <img
                          src={item.preview_image}
                          alt={item.title}
                          className="h-full w-full object-cover"
                        />
                      ) : (
                        <div className="flex h-full items-center justify-center text-muted-foreground">
                          <Video className="h-8 w-8" />
                        </div>
                      )}
                      <Badge className="absolute right-2 top-2 bg-black/80 text-white">
                        {item.confidence}% match
                      </Badge>
                    </div>
                    <CardHeader className="p-3.5 pb-2">
                      <CardTitle className="line-clamp-2 text-sm">{item.title}</CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-2 p-3.5 pt-0">
                      <div className="flex flex-wrap gap-1">
                        <Badge variant="outline" className="text-[10px]">
                          OCR {item.match_breakdown.ocr}%
                        </Badge>
                        <Badge variant="outline" className="text-[10px]">
                          Transcript {item.match_breakdown.transcript}%
                        </Badge>
                        <Badge variant="outline" className="text-[10px]">
                          Visual {item.match_breakdown.visual}%
                        </Badge>
                      </div>
                    </CardContent>
                  </Card>
                ))}
              </div>

              {preloadedResults.length > 0 && (
                <div className="mt-5 flex justify-center">
                  <Button variant="outline" onClick={handleShowMore}>
                    Show more ({preloadedResults.length} ready)
                  </Button>
                </div>
              )}
            </>
          )}
        </section>
      )}

      {/* Saved Reels Library */}
      <section>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold">Saved Reels ({reels.length})</h2>
        </div>

        {loadingLibrary ? (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-56 w-full rounded-xl" />
            ))}
          </div>
        ) : reels.length === 0 ? (
          <Card className="p-10 text-center text-sm text-muted-foreground">
            No Reels saved yet. Paste a Facebook, Instagram, or Threads Reel link above—or upload an MP4.
          </Card>
        ) : (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {reels.map((reel) => (
              <Card
                key={reel.id}
                onClick={() => openReelDetail(reel.id)}
                className="cursor-pointer overflow-hidden transition hover:border-primary/60"
              >
                <div className="relative h-40 bg-black">
                  {reel.preview_image ? (
                    <img
                      src={reel.preview_image}
                      alt={reel.title}
                      className="h-full w-full object-cover"
                    />
                  ) : (
                    <div className="flex h-full items-center justify-center text-muted-foreground">
                      {reel.status === "analyzing" ? (
                        <Loader2 className="h-6 w-6 animate-spin text-primary" />
                      ) : (
                        <Video className="h-8 w-8" />
                      )}
                    </div>
                  )}
                  <Badge
                    variant={
                      reel.status === "ready"
                        ? "success"
                        : reel.status === "analyzing"
                          ? "warning"
                          : "destructive"
                    }
                    className="absolute right-2 top-2 capitalize"
                  >
                    {reel.status}
                  </Badge>
                </div>
                <CardHeader className="p-3.5">
                  <div className="mb-1 text-[11px] uppercase tracking-wide text-muted-foreground">
                    {reel.platform}
                  </div>
                  <CardTitle className="line-clamp-2 text-sm">{reel.title}</CardTitle>
                </CardHeader>
              </Card>
            ))}
          </div>
        )}
      </section>

      <ReelDetailModal
        open={modalOpen}
        onOpenChange={setModalOpen}
        reel={selectedReel}
        loading={loadingDetail}
        onDelete={handleDeleteReel}
      />
      </main>
    </div>
  );
}
