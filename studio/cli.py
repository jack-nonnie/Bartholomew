"""Bartholomew studio CLI. Full runbook: .claude/skills/new-episode/SKILL.md

  python -m studio.cli new       beach_day              # free: copy episodes/_template.yaml
  python -m studio.cli script    beach_day              # free: script + exact prompts -> GATE 1
  python -m studio.cli keyframes beach_day --variants 2 # ~$0.09/image
  python -m studio.cli review    keyframes beach_day    # free: variants grid for self-review + user -> GATE 2
  python -m studio.cli animate   beach_day              # ~$0.79/5s clip (Kling 4.0), run in background
  python -m studio.cli review    clips beach_day        # free: frame contact sheet to check drift
  python -m studio.cli finish    beach_day              # music + edit -> videos/<name>_<episode>.mp4
"""
import argparse, json, shutil, subprocess
from pathlib import Path

from . import config, prompts, pipeline


def cast_warnings(ep: dict) -> list[str]:
    """Consistency lint for recurring animals/props (Fishing Day: the fish came out different in 3 shots).
    1) a shot names a cast member in its own words instead of the shared {key} description;
    2) a cast member appears only in the motion, not the keyframe, so the video model redraws it
       from text alone (Fishing Day s3: the fish came out 3x too big)."""
    import re
    out = []
    for key in (ep.get("cast") or {}):
        for s in ep["shots"]:
            fields = {f: s.get(f, "") or "" for f in ("keyframe", "end_keyframe", "motion", "continuity")}
            text = " ".join(fields.values())
            # "no fish appear yet" is fine: only positive mentions count
            # strip every {placeholder} first: {big_gumdrop} is not an own-words mention of 'gumdrop'
            # (Gumdrop Forest: false positives on s2/s3)
            # and drop plain-word mentions of a longer cast key ("the big gumdrop" refers to {big_gumdrop})
            plain = re.sub(r"\{\w+\}", "", text)
            for other in (ep.get("cast") or {}):
                if other != key and key in other:
                    plain = re.sub(re.escape(other.replace("_", " ")), "", plain, flags=re.I)
            named = re.search(rf"(?<!no )\b{re.escape(key)}\b", plain, re.I)
            if named and "{" + key + "}" not in text:
                out.append(f"{s['id']}: mentions '{key}' but never uses the shared {{{key}}} description")
            if "{" + key + "}" in fields["motion"] and "{" + key + "}" not in fields["keyframe"]:
                out.append(f"{s['id']}: {{{key}}} appears mid-clip but is not in the keyframe; the video model "
                           f"will redraw it from text, so check its size/look against the other shots")
    return out


def script(ep_name: str, style_id: str | None = None) -> Path:
    ep = config.episode(ep_name)
    char = config.character()
    style_id = style_id or ep["style"]
    sty, per = config.style(style_id), config.personality(ep["personality"])
    est = pipeline.estimate(ep_name)
    total = sum(s["duration"] for s in ep["shots"])
    L = [f"# {char['name']}'s {ep['title']} — script for approval", "",
         f"**Style:** {sty['label']} · **Personality:** {per['label']} · **Length:** ~{total}s, {config.aspect(ep)} · "
         f"**Shots:** {len(ep['shots'])}", "",
         f"**Estimated cost (first pass):** ~${est['total_first_pass']} "
         f"(keyframes ${est['keyframes']:.2f}, video ${est['video']:.2f}, audio ${est['audio']:.2f})", "",
         "## Story", ""]
    warns = cast_warnings(ep)
    for w in warns:
        print("  [cast check]", w)
    if warns:
        L[-2:-2] = ["**Consistency check (recurring cast):**", *[f"- {w}" for w in warns], ""]
    for i, s in enumerate(ep["shots"], 1):
        L.append(f"{i}. **{s['beat']}** ({s['duration']}s): {prompts._fill(s['motion'], char, ep)}")
    L += ["", f"**Music:** {prompts.music_prompt(ep)}", "",
          "## Exact prompts", "",
          "The character and style text repeats in every shot on purpose; it keeps the bear consistent.", ""]
    for i, s in enumerate(ep["shots"], 1):
        L += [f"### Shot {i}: {s['beat']} (`{s['id']}`)", "",
              "**Keyframe (image) prompt**", "", "> " + prompts.keyframe_prompt(s, ep, style_id), "",
              *(["**End frame (image) prompt**", "", "> " + prompts.end_keyframe_prompt(s, ep, style_id), ""]
                if s.get("end_keyframe") else []),
              "**Animation (video) prompt**", "", "> " + prompts.video_prompt(s, ep, style_id), "",
              f"**Sound effects:** {s['sfx']}", ""]
    L += ["### Negative prompt (all shots)", "", "> " + prompts.negative_prompt(ep, style_id), ""]
    out = config.out_dir(ep_name) / f"script_{style_id}.md"
    out.write_text("\n".join(L))
    return out


def new_episode(name: str) -> Path:
    dest = config.ROOT / "episodes" / f"{name}.yaml"
    if dest.exists():
        raise SystemExit(f"{dest} already exists")
    shutil.copy(config.ROOT / "episodes" / "_template.yaml", dest)
    return dest


def _ff(args: list[str]) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def _ghost_sheet(pairs: list[tuple[str, Path, Path, float | None]], out: Path, size: int = 480) -> Path | None:
    """Overlay check: each cell is image A and image B blended 50/50. Anything that should stay still
    (sky, planets, buildings, hills) must look sharp; a doubled outline means it moved or changed size.
    pairs = (label, file A, file B, seek-from-end for B or None for an image)."""
    pairs = [p for p in pairs if p[1].exists() and p[2].exists()]
    if not pairs:
        return None
    inputs, f, cells = [], [], []
    for i, (_, a, b, eof) in enumerate(pairs):
        inputs += ["-ss", "0.05", "-i", str(a)] if a.suffix == ".mp4" else ["-i", str(a)]
        inputs += (["-sseof", f"-{eof}", "-i", str(b)] if eof else ["-i", str(b)])
        for k in (0, 1):
            f.append(f"[{2 * i + k}:v]scale={size}:{size}:force_original_aspect_ratio=decrease,"
                     f"pad={size}:{size}:(ow-iw)/2:(oh-ih)/2:white,setsar=1,format=rgb24,trim=end_frame=1[g{i}{k}]")
        f.append(f"[g{i}0][g{i}1]blend=all_mode=average[gh{i}]")
        cells.append(f"[gh{i}]")
    f.append("".join(cells) + (f"hstack=inputs={len(cells)}" if len(cells) > 1 else "null"))
    out.parent.mkdir(parents=True, exist_ok=True)
    _ff([*inputs, "-frames:v", "1", "-filter_complex", ";".join(f), str(out)])
    print(f"Ghost check {out.name}: " + ", ".join(p[0] for p in pairs)
          + " -- the background must be SHARP (no doubled edges on planets, sky, buildings, hills)")
    return out


def review_keyframes(ep_name: str) -> Path:
    """Grid: one column per shot, one row per variant (v1, v2, ...). Missing cells are blank."""
    ep = config.episode(ep_name)
    kdir = config.ROOT / pipeline.default_dirs(ep_name)["keyframes"]
    shots = []
    for s in ep["shots"]:
        shots += [s["id"]] + ([s["id"] + "_end"] if s.get("end_keyframe") else [])
    nvar = max([int(p.stem.rsplit("_v", 1)[1]) for p in kdir.glob("*_v*.png")] or [0])
    if not nvar:
        raise SystemExit(f"No keyframes in {kdir}")
    cw, ch = 480, round(480 * config.FRAME_SIZES[config.aspect(ep)][1] / 1080)
    inputs, f, rows = [], [], []
    n = 0
    for v in range(1, nvar + 1):
        cells = []
        for sid in shots:
            img = kdir / f"{sid}_v{v}.png"
            if img.exists():
                inputs += ["-i", str(img)]
                f.append(f"[{n}:v]scale={cw}:{ch}:force_original_aspect_ratio=decrease,"
                         f"pad={cw}:{ch}:(ow-iw)/2:(oh-ih)/2:white,setsar=1[c{n}]")
            else:
                inputs += ["-f", "lavfi", "-i", f"color=white:s={cw}x{ch}:d=1"]
                f.append(f"[{n}:v]setsar=1[c{n}]")
            cells.append(f"[c{n}]")
            n += 1
        f.append("".join(cells) + (f"hstack=inputs={len(cells)}" if len(cells) > 1 else "null") + f"[r{v}]")
        rows.append(f"[r{v}]")
    f.append("".join(rows) + (f"vstack=inputs={len(rows)}" if len(rows) > 1 else "null"))
    out = config.out_dir(ep_name) / "review" / "keyframes_grid.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    _ff([*inputs, "-frames:v", "1", "-filter_complex", ";".join(f), str(out)])
    print(f"Columns = shots {shots}; rows = variants v1..v{nvar}")
    # end frames must line up with their start frame, or the video morphs the background between them
    # (Moon Day s5: the end frame's Earth was slightly smaller, so the Earth shrank during the clip)
    ends = [(f"{s['id']} v{v}", kdir / f"{s['id']}_v{v}.png", kdir / f"{s['id']}_end_v{v}.png", None)
            for s in ep["shots"] if s.get("end_keyframe") for v in range(1, nvar + 1)]
    _ghost_sheet(ends, out.parent / "end_frames_ghost.png")
    return out


def review_clips(ep_name: str, fracs=(0.06, 0.3, 0.54, 0.78, 0.97)) -> Path:
    """Contact sheet: one row per shot, 5 frames spread across each clip's own duration
    (works for any clip length, e.g. 3s or 7s shots). Use it to spot drift."""
    ep = config.episode(ep_name)
    cdir = config.ROOT / pipeline.default_dirs(ep_name)["clips"]
    clips = [cdir / f"{s['id']}.mp4" for s in ep["shots"] if (cdir / f"{s['id']}.mp4").exists()]
    if not clips:
        raise SystemExit(f"No clips in {cdir}")
    W, H = config.FRAME_SIZES[config.aspect(ep)]
    cw, ch = 216, round(216 * H / W)
    inputs, f, rows, n = [], [], [], 0
    for r, c in enumerate(clips):
        cells = []
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                    "-of", "csv=p=0", str(c)], capture_output=True, text=True).stdout)
        for fr in fracs:
            inputs += ["-ss", f"{fr * dur:.2f}", "-i", str(c)]
            f.append(f"[{n}:v]scale={cw}:{ch},setsar=1[f{n}]")
            cells.append(f"[f{n}]")
            n += 1
        f.append("".join(cells) + f"hstack=inputs={len(cells)}[r{r}]")
        rows.append(f"[r{r}]")
    f.append("".join(rows) + (f"vstack=inputs={len(rows)}" if len(rows) > 1 else "null"))
    out = config.out_dir(ep_name) / "review" / "clips_contact_sheet.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    _ff([*inputs, "-frames:v", "1", "-filter_complex", ";".join(f), str(out)])
    print("Rows = " + ", ".join(c.stem for c in clips) + f"; columns = {[int(x * 100) for x in fracs]}% through each clip")
    # first frame vs last frame of every clip: catches backgrounds that grow, shrink or slide (unintended side effects)
    _ghost_sheet([(c.stem, c, c, 0.1) for c in clips], out.parent / "clips_ghost.png", size=360)
    return out


def finish(ep_name: str, clip_dir: str | None, use_music: bool = True) -> Path:
    clip_dir = clip_dir or pipeline.default_dirs(ep_name)["clips"]
    clips = pipeline.add_sfx(ep_name, clip_dir)  # only adds SFX to silent clips
    mus = pipeline.music(ep_name) if use_music else None
    final = pipeline.edit(ep_name, clips, mus)
    name = config.character()["name"].lower()
    dest = config.ROOT / "videos" / f"{name}_{ep_name}.mp4"
    dest.parent.mkdir(exist_ok=True)
    shutil.copy(final, dest)
    r = subprocess.run(["ffmpeg", "-i", str(dest), "-af", "volumedetect", "-vn", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    levels = [l.split("] ")[-1] for l in r.splitlines() if "_volume" in l]
    print("Audio levels:", "; ".join(levels), "(max should be about -1 dB, mean about -16 to -22 dB)")
    return dest


def main():
    ap = argparse.ArgumentParser(prog="studio")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("new"); s.add_argument("episode")
    s = sub.add_parser("review"); s.add_argument("what", choices=["keyframes", "clips"]); s.add_argument("episode")
    s = sub.add_parser("script"); s.add_argument("episode"); s.add_argument("--style")
    s = sub.add_parser("sheet"); s.add_argument("--style", required=True)
    s.add_argument("--image-model", default="nano_banana"); s.add_argument("--views")
    s = sub.add_parser("keyframes"); s.add_argument("episode"); s.add_argument("--style")
    s.add_argument("--end-only", action="store_true", help="re-roll only end frames, from the existing start frames")
    s.add_argument("--image-model"); s.add_argument("--shots"); s.add_argument("--variants", type=int, default=1)
    s.add_argument("--variant", type=int, help="make ONLY this variant number (e.g. re-roll just v3's end frame); others are not re-billed")
    s = sub.add_parser("reframe", help="re-shape approved keyframes from another aspect into the episode's aspect (v1)")
    s.add_argument("episode"); s.add_argument("--from", dest="src", required=True); s.add_argument("--shots")
    s = sub.add_parser("animate"); s.add_argument("episode"); s.add_argument("--keyframes")
    s.add_argument("--video-model"); s.add_argument("--shots"); s.add_argument("--style")
    s.add_argument("--test", action="store_true", help="bake-off mode: skip keyframe approval gate")
    s = sub.add_parser("finish"); s.add_argument("episode"); s.add_argument("--clips")
    s.add_argument("--no-music", action="store_true")
    a = ap.parse_args()
    shots = a.shots.split(",") if getattr(a, "shots", None) else None

    if a.cmd == "new":
        print(new_episode(a.episode))
    elif a.cmd == "review":
        print(review_keyframes(a.episode) if a.what == "keyframes" else review_clips(a.episode))
    elif a.cmd == "script":
        print(script(a.episode, a.style))
    elif a.cmd == "sheet":
        for f in pipeline.sheet(a.style, a.image_model, a.views.split(",") if a.views else None):
            print(f)
    elif a.cmd == "keyframes":
        for f in pipeline.keyframes(a.episode, a.image_model, a.style, shots, a.variants, a.end_only, getattr(a, 'variant', None)):
            print(f)
    elif a.cmd == "reframe":
        for f in pipeline.reframe(a.episode, a.src, shots):
            print(f)
    elif a.cmd == "animate":
        kdir = a.keyframes or pipeline.default_dirs(a.episode)["keyframes"]
        for f in pipeline.animate(a.episode, kdir, a.video_model, shots, a.style,
                                  require_approval=not a.test):
            print(f)
    elif a.cmd == "finish":
        print(finish(a.episode, a.clips, not a.no_music))
    log = config.out_dir(getattr(a, "episode", "_sheet")) / "cost.json"
    if log.exists():
        spent = sum(e["est_cost"] for e in json.loads(log.read_text()))
        print(f"Estimated spend so far for this episode: ${spent:.2f}")


if __name__ == "__main__":
    main()
