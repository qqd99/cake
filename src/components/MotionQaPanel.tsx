import { AlertTriangle, CheckCircle2, Play, ShieldAlert } from 'lucide-react';
import type { MotionQaReport } from '../types/studio';
import type { QaSummary } from '../engine/qaRunner';
import { FRAMES, REEL_QA_SPEC } from '../engine/timeline';

interface MotionQaPanelProps {
  report: MotionQaReport | null;
  summary: QaSummary | null;
  isRunning: boolean;
  sampleStride: number;
  injectFault: boolean;
  onChangeStride: (stride: number) => void;
  onToggleInjectFault: (val: boolean) => void;
  onRunQa: () => void;
  onJumpToFrame: (frame: number) => void;
}

export function MotionQaPanel({
  report,
  summary,
  isRunning,
  sampleStride,
  injectFault,
  onChangeStride,
  onToggleInjectFault,
  onRunQa,
  onJumpToFrame,
}: MotionQaPanelProps) {
  const allFindings = report
    ? [
        ...report.errors.map(f => ({ ...f, severity: 'error' as const })),
        ...report.warnings.map(f => ({ ...f, severity: 'warning' as const })),
      ]
    : [];

  return (
    <div className="flex flex-col gap-7">
      {/* Runner Controls */}
      <section aria-labelledby="qa-heading">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-2">
          <h2 id="qa-heading" className="text-base font-semibold text-[#f3f1ea] tracking-tight">
            Motion & Geometry QA Gate
          </h2>
          <button
            type="button"
            onClick={onRunQa}
            disabled={isRunning}
            className="inline-flex items-center gap-2 px-4 py-2 text-xs font-semibold rounded-md bg-[#f5b82e] text-[#0e1016] hover:bg-[#ffc647] disabled:opacity-60 transition-colors whitespace-nowrap shrink-0 focus-visible:outline-2 focus-visible:outline-[#f5b82e] focus-visible:outline-offset-2"
          >
            <Play className="w-3.5 h-3.5 fill-current" aria-hidden="true" />
            <span>{isRunning ? 'Analyzing Scene...' : 'Run Motion QA'}</span>
          </button>
        </div>

        <p className="text-xs text-[#8d94a8] leading-relaxed mb-5">
          Executes the repository probe across scene transforms, collider pairs, bowl containment,
          surface rest contact, fractional substeps, and camera raycasts against the @deconstructia plaque.
        </p>

        <div className="flex flex-wrap items-center justify-between gap-4 py-3.5 px-4 rounded-md bg-[#13161f] border border-[#262b3a]">
          <div className="flex items-center gap-2">
            <span className="text-xs text-[#8d94a8]">Sampling:</span>
            <div className="inline-flex rounded-md bg-[#0e1016] p-0.5 border border-[#262b3a]">
              <button
                type="button"
                onClick={() => onChangeStride(6)}
                className={`px-2.5 py-1 text-xs font-medium rounded transition-colors whitespace-nowrap ${
                  sampleStride === 6
                    ? 'bg-[#262b3a] text-[#f3f1ea]'
                    : 'text-[#8d94a8] hover:text-[#f3f1ea]'
                }`}
              >
                Fast ({Math.ceil(FRAMES / 6)} frames)
              </button>
              <button
                type="button"
                onClick={() => onChangeStride(2)}
                className={`px-2.5 py-1 text-xs font-medium rounded transition-colors whitespace-nowrap ${
                  sampleStride === 2
                    ? 'bg-[#262b3a] text-[#f3f1ea]'
                    : 'text-[#8d94a8] hover:text-[#f3f1ea]'
                }`}
              >
                Deep ({Math.ceil(FRAMES / 2)} frames)
              </button>
            </div>
          </div>

          <label className="inline-flex items-center gap-2.5 text-xs text-[#d6dae6] cursor-pointer">
            <input
              type="checkbox"
              checked={injectFault}
              onChange={e => onToggleInjectFault(e.target.checked)}
              className="h-4 w-4 rounded accent-[#d97706]"
            />
            <span>Simulate Clipping + Nameplate Fault</span>
          </label>
        </div>
      </section>

      {/* Live Report Summary */}
      <section aria-labelledby="qa-report-heading" className="pt-6 border-t border-[#262b3a]">
        <h3 id="qa-report-heading" className="text-sm font-semibold text-[#f3f1ea] mb-4">
          Verification Report
        </h3>

        {!report || !summary ? (
          <div className="py-8 px-5 rounded-md border border-dashed border-[#2c3245] text-center">
            <p className="text-sm text-[#d6dae6] font-medium">No QA audit run yet</p>
            <p className="text-xs text-[#8d94a8] mt-1">
              Click Run Motion QA to evaluate determinism, collisions, and nameplate visibility across the reel.
            </p>
          </div>
        ) : (
          <div className="space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-[#262b3a]">
              <div className="flex items-center gap-2.5">
                {summary.passed ? (
                  <CheckCircle2 className="w-5 h-5 text-[#22c55e] shrink-0" aria-hidden="true" />
                ) : (
                  <ShieldAlert className="w-5 h-5 text-[#ef4444] shrink-0" aria-hidden="true" />
                )}
                <div>
                  <div className="text-sm font-semibold text-[#f3f1ea]">
                    {summary.passed ? 'Contract Gate Passed' : 'Contract Violations Detected'}
                  </div>
                  <div className="text-xs text-[#8d94a8] font-mono tabular-nums">
                    {summary.framesChecked} frames · {summary.substeps} substeps · {summary.durationMs} ms
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-6 font-mono text-xs tabular-nums">
                <div>
                  <span className="text-[#8d94a8] mr-1.5">Errors</span>
                  <span className={summary.errorCount > 0 ? 'text-[#f87171] font-semibold' : 'text-[#4ade80] font-semibold'}>
                    {summary.errorCount}
                  </span>
                </div>
                <div>
                  <span className="text-[#8d94a8] mr-1.5">Warnings</span>
                  <span className={summary.warningCount > 0 ? 'text-[#fbbf24] font-semibold' : 'text-[#d6dae6]'}>
                    {summary.warningCount}
                  </span>
                </div>
              </div>
            </div>

            {allFindings.length === 0 ? (
              <p className="text-xs text-[#9ca3b8] leading-relaxed">
                Zero geometry penetrations, zero trajectory jumps, zero outline conflicts, and unobstructed
                @deconstructia plaque visibility verified across all sampled frames.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="border-b border-[#262b3a] text-[#8d94a8]">
                      <th className="py-2 pr-3 font-medium">Severity</th>
                      <th className="py-2 pr-3 font-medium">Rule Code</th>
                      <th className="py-2 pr-3 font-medium">Station</th>
                      <th className="py-2 pr-3 font-medium">Frames</th>
                      <th className="py-2 pr-3 font-medium">Details</th>
                      <th className="py-2 text-right font-medium">Inspect</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#1e2230]">
                    {allFindings.slice(0, 12).map((finding, idx) => (
                      <tr key={`${finding.code}-${finding.from}-${idx}`} className="hover:bg-[#151822]">
                        <td className="py-2.5 pr-3 whitespace-nowrap">
                          {finding.severity === 'error' ? (
                            <span className="inline-flex items-center gap-1 text-[#f87171] font-medium">
                              <ShieldAlert className="w-3.5 h-3.5" aria-hidden="true" />
                              Error
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 text-[#fbbf24] font-medium">
                              <AlertTriangle className="w-3.5 h-3.5" aria-hidden="true" />
                              Warning
                            </span>
                          )}
                        </td>
                        <td className="py-2.5 pr-3 font-mono text-[#f3f1ea] whitespace-nowrap">
                          {finding.code}
                        </td>
                        <td className="py-2.5 pr-3 text-[#b8bece] whitespace-nowrap">
                          {finding.shot}
                        </td>
                        <td className="py-2.5 pr-3 font-mono tabular-nums text-[#8d94a8] whitespace-nowrap">
                          {finding.from}–{finding.to}
                        </td>
                        <td className="py-2.5 pr-3 text-[#b8bece] max-w-[220px] truncate" title={finding.message}>
                          {finding.message}
                        </td>
                        <td className="py-2.5 text-right whitespace-nowrap">
                          <button
                            type="button"
                            onClick={() => onJumpToFrame(finding.worstFrame)}
                            className="px-2.5 py-1 text-xs font-medium rounded border border-[#343b50] text-[#f3f1ea] hover:border-[#f5b82e] hover:text-[#f5b82e] transition-colors"
                          >
                            Jump f{finding.worstFrame}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </section>

      {/* Active QA Spec Rules */}
      <section aria-labelledby="qa-spec-heading" className="pt-6 border-t border-[#262b3a]">
        <h3 id="qa-spec-heading" className="text-sm font-semibold text-[#f3f1ea] mb-3">
          Active Contract Spec
        </h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-3 text-xs">
          <div className="py-2 border-b border-[#1e2230]">
            <div className="text-[#8d94a8]">Pair Clearance</div>
            <div className="font-mono text-[#d6dae6] mt-0.5">
              crust_tamper_head vs cup_tray_base · fork_tines vs ribbed_plate (max 0.008)
            </div>
          </div>
          <div className="py-2 border-b border-[#1e2230]">
            <div className="text-[#8d94a8]">Vessel Containment</div>
            <div className="font-mono text-[#d6dae6] mt-0.5">
              spatula_tip in cheese_glass_bowl · whisk_tip in ganache_glass_bowl
            </div>
          </div>
          <div className="py-2 border-b border-[#1e2230]">
            <div className="text-[#8d94a8]">Resting Contact</div>
            <div className="font-mono text-[#d6dae6] mt-0.5">
              cheesecake_rest_cup on ribbed_plate (y = 0.04 ± 0.015)
            </div>
          </div>
          <div className="py-2 border-b border-[#1e2230]">
            <div className="text-[#8d94a8]">Nameplate Raycast</div>
            <div className="font-mono text-[#d6dae6] mt-0.5">
              {REEL_QA_SPEC.nameplate.match} · min {(REEL_QA_SPEC.nameplate.minVisible * 100).toFixed(0)}% visible
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
