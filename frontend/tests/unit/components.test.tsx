import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { StatusChip } from "@/components/ui";
import { DeltaCard } from "@/components/DeltaCard";
import { ResultsTable } from "@/components/ResultsTable";
import { TraceDrawer } from "@/components/TraceDrawer";
import { compare, row, trace } from "./fixtures";

describe("StatusChip", () => {
  it.each(["queued", "running", "judging", "done", "failed", "cancelled"] as const)("renders %s", (s) => {
    render(<StatusChip status={s} />);
    const chip = screen.getByTestId("status-chip");
    expect(chip).toHaveTextContent(s);
    expect(chip).toHaveAttribute("data-status", s);
  });
});

describe("DeltaCard", () => {
  it("colours a pass-rate drop as worse", () => {
    render(<DeltaCard label="Pass rate" metric="pass_rate" delta={compare.delta.pass_rate} base="80.0%" head="50.0%" />);
    expect(screen.getByTestId("delta-pass_rate")).toHaveAttribute("data-tone", "worse");
    expect(screen.getByTestId("delta-value")).toHaveTextContent("−30.0 pp");
    expect(screen.getByText("80.0% → 50.0%")).toBeInTheDocument();
  });
  it("colours a latency drop as better", () => {
    render(<DeltaCard label="p50" metric="latency_p50_ms" delta={-120} base="200 ms" head="80 ms" />);
    expect(screen.getByTestId("delta-latency_p50_ms")).toHaveAttribute("data-tone", "better");
  });
});

describe("ResultsTable", () => {
  const base = {
    items: [row, { ...row, id: 12, idx: 3, passed: true, output: "42" }],
    total: 2,
    filter: "all" as const,
    query: "",
    selectedId: null,
  };
  it("switches filter tabs and marks the active one", () => {
    const onFilter = vi.fn();
    render(<ResultsTable {...base} onFilter={onFilter} onQuery={() => {}} onSelect={() => {}} />);
    expect(screen.getByTestId("filter-all")).toHaveAttribute("aria-selected", "true");
    fireEvent.click(screen.getByTestId("filter-failed"));
    expect(onFilter).toHaveBeenCalledWith("failed");
    fireEvent.click(screen.getByTestId("filter-errors"));
    expect(onFilter).toHaveBeenCalledWith("errors");
  });
  it("selects a row and reports search input", () => {
    const onSelect = vi.fn();
    const onQuery = vi.fn();
    render(<ResultsTable {...base} onFilter={() => {}} onQuery={onQuery} onSelect={onSelect} />);
    expect(screen.getAllByTestId("result-row")).toHaveLength(2);
    fireEvent.click(screen.getAllByTestId("result-row")[0]);
    expect(onSelect).toHaveBeenCalledWith(row);
    fireEvent.change(screen.getByTestId("results-search"), { target: { value: "41" } });
    expect(onQuery).toHaveBeenCalledWith("41");
  });
  it("shows an empty state", () => {
    render(<ResultsTable {...base} items={[]} total={0} onFilter={() => {}} onQuery={() => {}} onSelect={() => {}} />);
    expect(screen.getByTestId("empty-state")).toBeInTheDocument();
  });
});

describe("TraceDrawer", () => {
  it("renders messages, output, scorer chips and the judge section", () => {
    render(<TraceDrawer row={row} trace={trace} onClose={() => {}} />);
    expect(screen.getByTestId("msg-system")).toHaveTextContent("careful math tutor");
    expect(screen.getByTestId("trace-output")).toHaveTextContent("The answer is 41");
    expect(screen.getByTestId("trace-expected")).toHaveTextContent("42");
    expect(screen.getByTestId("scorer-numeric_match")).toBeInTheDocument();
    expect(screen.getByTestId("judge-section")).toBeInTheDocument();
    expect(screen.getByTestId("judge-verdict")).toHaveTextContent("incorrect");
    expect(screen.getByTestId("judge-reasoning")).toHaveTextContent("reference is 42");
    expect(screen.getByTestId("trace-timings")).toHaveTextContent("55 ms");
  });
  it("omits the judge section when absent", () => {
    render(<TraceDrawer row={row} trace={{ ...trace, judge: null }} onClose={() => {}} />);
    expect(screen.queryByTestId("judge-section")).toBeNull();
  });
  it("collapses raw JSON until toggled", () => {
    render(<TraceDrawer row={row} trace={trace} onClose={() => {}} />);
    expect(screen.queryByText(/"temperature": 0/)).toBeNull();
    fireEvent.click(screen.getByText("Request JSON"));
    expect(screen.getByText(/"temperature": 0/)).toBeInTheDocument();
  });
  it("handles Esc, j and k", () => {
    const onClose = vi.fn();
    const onNext = vi.fn();
    const onPrev = vi.fn();
    render(<TraceDrawer row={row} trace={trace} onClose={onClose} onNext={onNext} onPrev={onPrev} />);
    fireEvent.keyDown(window, { key: "j" });
    fireEvent.keyDown(window, { key: "k" });
    fireEvent.keyDown(window, { key: "Escape" });
    expect(onNext).toHaveBeenCalledOnce();
    expect(onPrev).toHaveBeenCalledOnce();
    expect(onClose).toHaveBeenCalledOnce();
  });
});
