"use client";
import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useAsync } from "@/lib/hooks";
import { Button, Card, ErrorBanner, PageHeader, Skeleton } from "@/components/ui";

const field = "w-full rounded-md border border-line bg-white px-2.5 py-1.5 text-sm outline-none focus:border-navy disabled:bg-paper";

function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block text-xs font-semibold uppercase tracking-wider text-slate">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-slate">{hint}</span>}
    </label>
  );
}

export default function NewRunPage() {
  const router = useRouter();
  const datasets = useAsync(() => api.datasets(), []);
  const models = useAsync(() => api.models(), []);
  const scorers = useAsync(() => api.scorers(), []);

  const [datasetId, setDatasetId] = useState("");
  const [promptId, setPromptId] = useState("");
  const [modelId, setModelId] = useState("");
  const [judgeId, setJudgeId] = useState("");
  const [picked, setPicked] = useState<string[] | null>(null);
  const [limit, setLimit] = useState("");
  const [concurrency, setConcurrency] = useState("4");
  const [temperature, setTemperature] = useState("0");
  const [maxTokens, setMaxTokens] = useState("512");
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const ds = datasets.data?.find((d) => d.id === (datasetId || datasets.data?.[0]?.id));
  const dsId = ds?.id ?? "";
  const prompts = useAsync(() => (dsId ? api.prompts(dsId) : Promise.resolve([])), [dsId]);

  const effectivePrompt = promptId || prompts.data?.[prompts.data.length - 1]?.id || "";
  const prompt = prompts.data?.find((p) => p.id === effectivePrompt);
  const firstAvail = models.data?.find((m) => m.available)?.id ?? "";
  const effectiveModel = modelId || firstAvail;
  const activeScorers = picked ?? ds?.default_scorers ?? [];
  const needsJudge = activeScorers.includes("llm_judge");
  const judgeCandidates = useMemo(() => (models.data ?? []).filter((m) => m.available), [models.data]);

  const loading = datasets.loading || models.loading || scorers.loading;
  const error = datasets.error ?? models.error ?? scorers.error;
  const canSubmit = !!dsId && !!effectivePrompt && !!effectiveModel && activeScorers.length > 0 && !submitting && (!needsJudge || !!judgeId || !!effectiveModel);

  const toggleScorer = (id: string) =>
    setPicked((p) => {
      const cur = p ?? ds?.default_scorers ?? [];
      return cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id];
    });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setSubmitError(null);
    try {
      const run = await api.createRun({
        dataset_id: dsId,
        prompt_id: effectivePrompt,
        model_id: effectiveModel,
        scorers: activeScorers,
        judge_model_id: needsJudge ? judgeId || effectiveModel : undefined,
        limit: limit ? Number(limit) : undefined,
        concurrency: Number(concurrency) || 4,
        temperature: Number(temperature) || 0,
        max_tokens: Number(maxTokens) || 512,
      });
      router.push(`/runs/${run.id}`);
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : String(err));
      setSubmitting(false);
    }
  }

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title="New run" subtitle="Choose a dataset, prompt and model. Scoring happens as results arrive." />
      {error && <div className="mb-4"><ErrorBanner message={error} onRetry={() => { datasets.reload(); models.reload(); scorers.reload(); }} /></div>}
      <form onSubmit={submit} data-testid="new-run-form">
        <Card bodyClassName="grid gap-4 p-5 sm:grid-cols-2">
          {loading ? (
            Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-10 w-full" />)
          ) : (
            <>
              <Field label="Dataset">
                <select data-testid="run-dataset" className={field} value={dsId} onChange={(e) => { setDatasetId(e.target.value); setPromptId(""); setPicked(null); }}>
                  {datasets.data?.map((d) => <option key={d.id} value={d.id}>{d.name} ({d.size})</option>)}
                </select>
              </Field>
              <Field label="Prompt" hint={prompt?.notes ?? undefined}>
                <select data-testid="run-prompt" className={field} value={effectivePrompt} onChange={(e) => setPromptId(e.target.value)}>
                  {prompts.data?.map((p) => <option key={p.id} value={p.id}>{p.name} (v{p.version})</option>)}
                </select>
              </Field>
              <Field label="Model">
                <select data-testid="run-model" className={field} value={effectiveModel} onChange={(e) => setModelId(e.target.value)}>
                  {models.data?.map((m) => (
                    <option key={m.id} value={m.id} disabled={!m.available}>
                      {m.display_name} · {m.kind}{m.available ? "" : ` — unavailable${m.reason ? `: ${m.reason}` : ""}`}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Judge model" hint={needsJudge ? "Required for llm_judge (defaults to the run model)." : "Optional."}>
                <select data-testid="run-judge" className={field} value={judgeId} onChange={(e) => setJudgeId(e.target.value)}>
                  <option value="">{needsJudge ? "Same as model" : "None"}</option>
                  {judgeCandidates.map((m) => <option key={m.id} value={m.id}>{m.display_name}</option>)}
                </select>
              </Field>
              <div className="sm:col-span-2">
                <span className="mb-1 block text-xs font-semibold uppercase tracking-wider text-slate">Scorers</span>
                <div className="flex flex-wrap gap-2" data-testid="run-scorers">
                  {scorers.data?.map((s) => {
                    const on = activeScorers.includes(s.id);
                    return (
                      <label key={s.id} title={s.description} className={`flex cursor-pointer items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs ${on ? "border-navy bg-navy-soft text-navy" : "border-line bg-white text-slate"}`}>
                        <input type="checkbox" checked={on} onChange={() => toggleScorer(s.id)} className="accent-navy" />
                        {s.name}
                        {!s.deterministic && <span className="text-[10px] uppercase text-ember">judge</span>}
                      </label>
                    );
                  })}
                </div>
              </div>
              <Field label="Limit" hint={`Number of items (dataset has ${ds?.size ?? "?"}). Blank = all.`}>
                <input data-testid="run-limit" className={field} type="number" min={1} value={limit} onChange={(e) => setLimit(e.target.value)} placeholder="all" />
              </Field>
              <Field label="Concurrency">
                <input data-testid="run-concurrency" className={field} type="number" min={1} max={32} value={concurrency} onChange={(e) => setConcurrency(e.target.value)} />
              </Field>
              <Field label="Temperature">
                <input className={field} type="number" min={0} max={2} step={0.1} value={temperature} onChange={(e) => setTemperature(e.target.value)} />
              </Field>
              <Field label="Max tokens">
                <input className={field} type="number" min={1} value={maxTokens} onChange={(e) => setMaxTokens(e.target.value)} />
              </Field>
              {prompt && (
                <div className="sm:col-span-2">
                  <span className="mb-1 block text-xs font-semibold uppercase tracking-wider text-slate">Prompt preview</span>
                  <pre className="max-h-40 overflow-auto whitespace-pre-wrap rounded-md border border-line bg-paper px-3 py-2 font-mono text-xs">{prompt.system ? `[system] ${prompt.system}\n\n` : ""}{prompt.template}</pre>
                </div>
              )}
            </>
          )}
        </Card>
        {submitError && <div className="mt-4"><ErrorBanner message={submitError} /></div>}
        <div className="mt-4 flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={() => router.push("/")}>Cancel</Button>
          <Button type="submit" variant="cta" data-testid="run-submit" disabled={!canSubmit}>{submitting ? "Starting…" : "Start run"}</Button>
        </div>
      </form>
    </div>
  );
}
