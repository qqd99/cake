"""Publish a recipe reel only after visual sign-off for the exact candidate."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CHECKS = ("collision", "branding", "motion", "outlines", "encoded_native_frames")
SLUG = re.compile(r"[a-z0-9]+(?:_[a-z0-9]+)*")


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def passed(entry, label):
    if (not isinstance(entry, dict) or entry.get("status") != "pass"
            or not isinstance(entry.get("evidence"), str) or not entry["evidence"].strip()):
        raise ValueError(f"{label}: pass and concrete evidence required")


def require_review(record, candidate_hash, frames):
    if not isinstance(record, dict) or record.get("candidate_sha256") != candidate_hash:
        raise ValueError("Missing or stale review: SHA-256 must match the encoded candidate")
    if record.get("fps") != 60 or record.get("frame_count") != frames:
        raise ValueError("Review frame rate/count differs from the candidate")
    passed(record.get("playback"), "Full encoded playback")
    passed(record.get("loop"), "Encoded last-to-first loop")
    shots = record.get("shots")
    if not isinstance(shots, list) or not shots:
        raise ValueError("Per-shot visual sign-off is required")
    next_frame = 0
    for i, shot in enumerate(shots):
        name = shot.get("id") if isinstance(shot, dict) else None
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"Shot {i}: missing ID")
        start, end = shot.get("start_frame"), shot.get("end_frame")
        if type(start) is not int or type(end) is not int or start != next_frame or not start < end <= frames:
            raise ValueError(f"{name}: shot ranges must cover the candidate without gaps or overlaps")
        next_frame = end
        for check in CHECKS:
            passed(shot.get(check), f"{name}/{check}")
        view = shot.get("second_view")
        if isinstance(view, dict) and view.get("status") == "not_applicable":
            if not isinstance(view.get("reason"), str) or not view["reason"].strip():
                raise ValueError(f"{name}: document why no alternate view is needed")
        else:
            passed(view, f"{name}/second_view")
        spans = shot.get("critical_spans")
        if not isinstance(spans, list) or not spans:
            raise ValueError(f"{name}: at least one reviewed critical span is required")
        for span in spans:
            passed(span, f"{name}/critical_span")
            a, b = span.get("start_frame"), span.get("end_frame")
            if type(a) is not int or type(b) is not int or not start <= a < b <= end:
                raise ValueError(f"{name}: invalid critical span")
    if next_frame != frames:
        raise ValueError("Per-shot review does not reach the last frame")


def require_motion_report(report, candidate_hash, frames, project_root):
    if not isinstance(report, dict) or report.get("tool") != "motion_qa":
        raise ValueError("Invalid motion QA report: expected tool='motion_qa'")
    if report.get("passed") is not True or not isinstance(report.get("errors"), list) or report["errors"]:
        raise ValueError("Motion QA report did not pass")
    if report.get("mode") != "contract":
        raise ValueError("Motion QA must run in contract mode (scene must expose reel.qa)")
    substeps = report.get("substeps")
    if type(substeps) is not int or substeps < 4:
        raise ValueError("Motion QA requires at least 4 substeps")
    if report.get("fps") != 60 or report.get("frames_checked") != frames:
        raise ValueError("Motion QA frame rate/count differs from the candidate")
    if report.get("candidate_sha256") != candidate_hash:
        raise ValueError("Missing or stale motion QA report: candidate_sha256 must match the encoded candidate")
    source_files = report.get("source_files")
    if not isinstance(source_files, dict) or not source_files:
        raise ValueError("Motion QA report missing served source_files manifest")
    resolved_root = project_root.resolve()
    for rel_path, expected_digest in source_files.items():
        if not isinstance(rel_path, str) or not isinstance(expected_digest, str):
            raise ValueError("Malformed source_files entry in motion QA report")
        candidate_file = (resolved_root / rel_path).resolve()
        if not candidate_file.is_relative_to(resolved_root) or not candidate_file.is_file():
            raise ValueError(f"Scene sources changed after motion QA: {rel_path}; rerun motion_qa.mjs")
        if digest(candidate_file) != expected_digest:
            raise ValueError(f"Scene sources changed after motion QA: {rel_path}; rerun motion_qa.mjs")
    return {
        "mode": report["mode"],
        "substeps": substeps,
        "frames_checked": report["frames_checked"],
        "warnings": len(report.get("warnings") or []),
        "spec_sha256": report.get("spec_sha256"),
    }


def verify(path, duration):
    command = [sys.executable, "-B", str(Path(__file__).with_name("verify_reel.py")),
               str(path), "--duration", str(duration), "--fps", "60"]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    metrics = json.loads(result.stdout)
    if result.returncode or not metrics.get("structure_ok") or metrics.get("errors"):
        raise ValueError(f"Technical verification failed: {metrics.get('errors')}")
    if metrics["audio_join"]["review_recommended"]:
        raise ValueError("Audio seam requires review before publication")
    return metrics


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("candidate", type=Path)
    ap.add_argument("--review", type=Path, required=True)
    ap.add_argument("--motion-report", type=Path, required=True)
    ap.add_argument("--duration", type=float, required=True)
    ap.add_argument("--project-root", type=Path, required=True)
    ap.add_argument("--slug", required=True)
    ap.add_argument("--check-only", action="store_true", help="Validate without creating a file")
    args = ap.parse_args()
    try:
        if not SLUG.fullmatch(args.slug) or args.candidate.suffix.lower() != ".mp4":
            raise ValueError("Use a lowercase underscore-separated slug and an MP4 candidate")
        source = args.candidate.resolve(strict=True)
        root = args.project_root.resolve(strict=True)
        final_dir = root / "out" / "video" / "final"
        if source.is_relative_to(final_dir.resolve()):
            raise ValueError("Stage the candidate outside the final folder")
        expected_hash = digest(source)
        frames = round(args.duration * 60)
        record = json.loads(args.review.read_text(encoding="utf-8-sig"))
        require_review(record, expected_hash, frames)
        motion_record = json.loads(args.motion_report.read_text(encoding="utf-8-sig"))
        motion_summary = require_motion_report(motion_record, expected_hash, frames, root)
        metrics = verify(source, args.duration)
        if digest(source) != expected_hash:
            raise ValueError("Candidate changed during verification")
        if args.check_only:
            print(json.dumps({"status": "checks_passed", "published": False, "technical": metrics, "motion": motion_summary}))
            return 0
        if final_dir.resolve() != final_dir:
            raise ValueError("Final folder redirects elsewhere; leave the candidate in review")
        final_dir.mkdir(parents=True, exist_ok=True)
        final = final_dir / f"{args.slug}_pixel_final.mp4"
        if final.exists():
            if final.is_symlink() or digest(final) != expected_hash:
                raise ValueError(f"Different final already exists: {final}; no overwrite performed")
            verify(final, args.duration)
        else:
            # Stage a checked copy on the same filesystem; link without overwriting any existing final.
            with tempfile.TemporaryDirectory(prefix=".publish-", dir=final_dir.parent) as work:
                pending = Path(work) / "candidate.mp4"
                shutil.copyfile(source, pending)
                if digest(pending) != expected_hash:
                    raise ValueError("Staged copy differs from the signed candidate")
                verify(pending, args.duration)
                final.hardlink_to(pending)
            if digest(final) != expected_hash:
                raise ValueError("Final copy differs from the signed candidate")
            verify(final, args.duration)
        print(json.dumps({"status": "published", "path": str(final), "sha256": expected_hash, "motion": motion_summary}))
        return 0
    except (OSError, ValueError, KeyError, TypeError, OverflowError) as error:
        print(f"Publication blocked: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
