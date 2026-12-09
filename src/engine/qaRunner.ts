import type * as THREE from 'three';
import { runMotionQa } from '../../templates/motion-qa-probe.mjs';
import type { MotionQaReport, QaFindingSpan } from '../types/studio';
import { FPS, FRAMES, REEL_QA_SPEC } from './timeline';

export interface QaSummary {
  passed: boolean;
  errorCount: number;
  warningCount: number;
  framesChecked: number;
  substeps: number;
  durationMs: number;
  byCode: Array<{ code: string; severity: 'error' | 'warning'; count: number }>;
}

export function summarizeQaReport(report: MotionQaReport): QaSummary {
  const counts = new Map<string, { severity: 'error' | 'warning'; count: number }>();
  for (const e of report.errors) {
    const prev = counts.get(`error:${e.code}`);
    counts.set(`error:${e.code}`, {
      severity: 'error',
      count: (prev?.count ?? 0) + e.count,
    });
  }
  for (const w of report.warnings) {
    const prev = counts.get(`warning:${w.code}`);
    counts.set(`warning:${w.code}`, {
      severity: 'warning',
      count: (prev?.count ?? 0) + w.count,
    });
  }
  const byCode = Array.from(counts.entries()).map(([key, val]) => ({
    code: key.split(':')[1],
    severity: val.severity,
    count: val.count,
  }));

  return {
    passed: report.ok && report.errors.length === 0,
    errorCount: report.errors.length,
    warningCount: report.warnings.length,
    framesChecked: report.frames,
    substeps: report.substeps,
    durationMs: Math.round(report.durationMs),
    byCode,
  };
}

export function executeReelMotionQa(options: {
  THREE: typeof THREE;
  scene: THREE.Scene;
  camera: THREE.Camera;
  pose: (frame: number) => unknown;
  shotAt: (frame: number) => string;
  outlineGroupOf: (obj: THREE.Object3D) => unknown;
  sampleStride?: number;
  substeps?: number;
}): { report: MotionQaReport; summary: QaSummary } {
  const stride = Math.max(1, Math.round(options.sampleStride ?? 6));
  const substeps = Math.max(1, Math.round(options.substeps ?? 2));
  const sampledFrames = Math.floor(FRAMES / stride);

  // Map sampled indices back into reel frames while preserving continuous substeps.
  const scaledSpec = {
    ...REEL_QA_SPEC,
    fps: FPS / stride,
    frames: sampledFrames,
    substeps,
    cuts: REEL_QA_SPEC.cuts.map(f => Math.ceil(f / stride)),
    trajectory: {
      ...REEL_QA_SPEC.trajectory,
      maxStep: REEL_QA_SPEC.trajectory.maxStep * stride,
      maxAngleStepDeg: Math.min(140, REEL_QA_SPEC.trajectory.maxAngleStepDeg * stride),
      accelWarn: REEL_QA_SPEC.trajectory.accelWarn * stride * 1.5,
    },
    contain: REEL_QA_SPEC.contain.map(r => ({
      ...r,
      from: Math.round(r.from / stride),
      to: Math.round(r.to / stride),
    })),
    rest: REEL_QA_SPEC.rest.map(r => ({
      ...r,
      from: Math.round(r.from / stride),
      to: Math.round(r.to / stride),
    })),
  };

  const raw = runMotionQa({
    THREE: options.THREE,
    scene: options.scene,
    camera: options.camera,
    pose: (f: number) => options.pose(f * stride),
    shotAt: (f: number) => options.shotAt(f * stride),
    frames: sampledFrames,
    substeps,
    spec: scaledSpec,
    outlineGroupOf: options.outlineGroupOf,
    mode: 'contract',
    width: 270,
    height: 480,
  });

  // Remap frame numbers back to real 60 FPS reel frame indices for click-to-jump
  const remapSpan = (span: QaFindingSpan): QaFindingSpan => ({
    ...span,
    from: Math.min(FRAMES - 1, Math.round(span.from * stride)),
    to: Math.min(FRAMES, Math.round(span.to * stride)),
    worstFrame: Math.min(FRAMES - 1, Math.round(span.worstFrame * stride)),
  });

  const errors = (raw.errors as unknown as QaFindingSpan[]).map(remapSpan);
  const warnings = (raw.warnings as unknown as QaFindingSpan[]).map(remapSpan);

  const report: MotionQaReport = {
    ok: errors.length === 0,
    mode: 'contract',
    frames: raw.stats.framesChecked,
    substeps: raw.stats.substeps,
    totalPoses: raw.stats.totalPoses,
    durationMs: raw.stats.elapsedMs,
    errors,
    warnings,
    totalErrorSpans: raw.stats.errorSpans,
    totalWarningSpans: raw.stats.warningSpans,
  };

  return {
    report,
    summary: summarizeQaReport(report),
  };
}
