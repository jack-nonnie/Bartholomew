"""Generation steps: character sheet, keyframes, animation, audio, final edit."""
import json, subprocess
from pathlib import Path

from . import config, prompts
from .fal import run, download, file_uri, first_url

SHEET_VIEWS = {
    "front":     "full body, facing the camera straight on, sitting",
    "three_q":   "full body, three-quarter view turned to the left, sitting",
    "side":      "full body, side profile facing left, sitting",
    "back":      "full body, seen from behind, sitting",
    "happy":     "close-up portrait, huge delighted open smile, eyes squeezed into happy arcs",
    "surprised": "close-up portrait, wide-eyed surprised expression, little round open mouth",
}


# ---------- model argument builders (each model names its inputs differently) ----------

def image_args(model: str, prompt: str, refs: list[str], aspect: str = "9:16") -> dict:
    uris = [file_uri(r) for r in refs]
    if model == "nano_banana":
        return {"prompt": prompt, "image_urls": uris, "num_images": 1,
                "aspect_ratio": aspect, "output_format": "png"}
    if model == "nano_banana_21":
        return {"prompt": prompt, "image_urls": uris, "num_images": 1, "aspect_ratio": aspect,
                "resolution": "1K", "output_format": "png"}
    if model == "seedream55":
        return {"prompt": prompt, "image_urls": uris, "num_images": 1, "image_size": {"9:16": "portrait_16_9", "1:1": "square_hd", "16:9": "landscape_16_9"}[aspect]}
    if model == "seedream":
        return {"prompt": prompt, "image_urls": uris, "num_images": 1,
                "image_size": {"9:16": {"width": 1152, "height": 2048}, "1:1": {"width": 1536, "height": 1536},
                               "16:9": {"width": 2048, "height": 1152}}[aspect]}
    if model == "kontext_multi":
        return {"prompt": prompt, "image_urls": uris, "aspect_ratio": aspect}
    raise ValueError(model)


def clip_seconds(model: str, duration: int) -> int:
    """Seconds actually billed/generated for a shot (Veo only offers 4/6/8s)."""
    if model.startswith("veo"):
        return 4 if duration <= 4 else 6 if duration <= 6 else 8
    return max(duration, 4 if model.startswith("seedance") else 3)


def video_args(model: str, prompt: str, negative: str, image: str, duration: int,
               end_image: str | None = None, aspect: str = "9:16") -> dict:
    # Kling v4 has no aspect input: the clip takes the start image's shape.
    uri = file_uri(image)
    secs = clip_seconds(model, duration)
    if end_image and not model.startswith(("kling_v4", "happywan")):
        raise ValueError(f"end frames are only wired up for Kling v4/v4.5 and HappyWan, not {model}")
    if model == "kling_v45":
        # 1080p only (480p is a draft mode). The prompt refers to the frames as @image_1 / @image_2.
        a = {"prompt": "Animate @image_1. " + prompt, "start_image_url": uri, "duration": secs,
             "resolution": "1080p"}
        if end_image:
            a["prompt"] += " End exactly on @image_2."
            a["end_image_url"] = file_uri(end_image)
        return a
    if model.startswith("happywan"):
        a = {"prompt": prompt, "start_image_url": uri, "duration": secs, "resolution": "720p",
             "aspect_ratio": aspect, "audio": True}
        if end_image:
            a["end_image_url"] = file_uri(end_image)
        return a
    if model.startswith("kling_v4"):
        a = {"prompt": prompt, "start_image_url": uri, "duration": secs, "resolution": "720p"}
        if end_image:
            a["end_image_url"] = file_uri(end_image)
        return a
    if model.startswith("veo31"):
        return {"prompt": prompt, "image_url": uri, "duration": f"{secs}s", "negative_prompt": negative,
                "generate_audio": True, "resolution": "720p", "aspect_ratio": aspect}
    if model.startswith("seedance25"):
        return {"prompt": prompt, "image_url": uri, "duration": str(secs), "resolution": "720p",
                "aspect_ratio": aspect, "generate_audio": True}
    raise ValueError(model)


def _ref_images(style_id: str | None = None) -> list[str]:
    """Bear photos (or approved sheet) first, then the style's rendering references last."""
    char = config.character()
    sheet = config.ROOT / "character" / "sheet"
    approved = sorted(sheet.glob("*.png")) if sheet.exists() else []
    refs = [str(p) for p in approved] or char["reference_images"]
    missing = [r for r in refs if not (config.ROOT / r).exists()]
    if missing:
        raise SystemExit(f"Missing reference images: {missing}\nPut the bear photos in character/photos/.")
    refs = refs[:6]
    if style_id:
        refs += config.style(style_id).get("style_refs", [])
    return refs


# ---------- step 1: character sheet ----------

def sheet(style_id: str, image_model: str, views: list[str] | None = None) -> list[Path]:
    m = config.models()["image_models"][image_model]
    char = config.character()
    sty = config.style(style_id)
    out = config.ROOT / "output" / "_sheet" / f"{style_id}_{image_model}"
    log = out.parent / "cost.json"
    files = []
    for view in views or SHEET_VIEWS:
        p = (f"Character turnaround sheet image. Recreate this exact plush from the reference photos: "
             f"{char['identity']} Pose: {SHEET_VIEWS[view]}. Plain soft warm-cream seamless background. "
             f"Style: {sty['prompt']} Keep exactly: {'; '.join(char['must_keep'])}.")
        r = run(m["endpoint"], image_args(image_model, p, char["reference_images"]),
                est_cost=m["est_cost"], log=log, label=f"sheet {style_id}/{image_model}/{view}")
        files.append(download(first_url(r, "images", "image"), out / f"{view}.png"))
    return files


# ---------- step 2: keyframes ----------

def keyframes(ep_name: str, image_model: str | None = None, style_id: str | None = None,
              shot_ids: list[str] | None = None, variants: int = 1, end_only: bool = False,
              only_variant: int | None = None) -> list[Path]:
    ep = config.episode(ep_name)
    if not ep.get("approved"):
        raise SystemExit("Episode script not approved yet (set `approved: true` after review).")
    cfg = config.models()
    image_model = image_model or ep.get("image_model") or cfg["defaults"]["image_model"]
    style_id = style_id or ep["style"]
    m = cfg["image_models"][image_model]
    out = config.out_dir(ep_name) / "keyframes" / f"{style_id}_{image_model}"
    log = config.out_dir(ep_name) / "cost.json"
    refs = _ref_images(style_id)
    # Bear Buddies: `cast_refs:` = approved crops of recurring animals/props, inserted before the style
    # reference (which must stay LAST), so the same animals look identical in every shot.
    # Santa Adventure: a shot can set its own `cast_refs:` (replacing the episode's), so a character who is only
    # in the finale never leaks into the other shots.
    n_style = len(config.style(style_id).get("style_refs", []))
    base_refs = refs
    files = []
    for shot in ep["shots"]:
        if shot_ids and shot["id"] not in shot_ids:
            continue
        cast_refs = shot.get("cast_refs", ep.get("cast_refs")) or []
        missing = [r for r in cast_refs if not (config.ROOT / r).exists()]
        if missing:
            raise SystemExit(f"{shot['id']}: missing cast_refs {missing}")
        split = len(base_refs) - n_style
        refs = base_refs[:split] + cast_refs + base_refs[split:]
        p = prompts.keyframe_prompt(shot, ep, style_id, cast_ref_count=len(cast_refs))
        # only_variant: (re)make just vN (e.g. one end frame) instead of v1..vN, so nothing else is re-billed
        for v in ([only_variant - 1] if only_variant else range(variants)):
            start = out / f"{shot['id']}_v{v + 1}.png"
            if end_only:  # re-roll only the end frames, from the existing start frames
                if not shot.get("end_keyframe") or not start.exists():
                    continue
            else:
                prompt = p if v == 0 else p + f" (variation {v + 1})"
                r = run(m["endpoint"], image_args(image_model, prompt, refs, config.aspect(ep)), est_cost=m["est_cost"],
                        log=log, label=f"keyframe {shot['id']} v{v + 1}")
                start = download(first_url(r, "images", "image"), start)
                files.append(start)
            if shot.get("end_keyframe"):
                # end frame for this variant: a direct edit of its own start frame, so the scene matches
                end_refs = [str(start)] + (config.style(style_id).get("style_refs", []) or refs[-1:])
                ep_prompt = prompts.end_keyframe_prompt(shot, ep, style_id)
                r = run(m["endpoint"], image_args(image_model, ep_prompt, end_refs, config.aspect(ep)), est_cost=m["est_cost"],
                        log=log, label=f"end keyframe {shot['id']} v{v + 1}")
                files.append(download(first_url(r, "images", "image"), out / f"{shot['id']}_end_v{v + 1}.png"))
    return files


def reframe(ep_name: str, src_dir: str, shot_ids: list[str] | None = None) -> list[Path]:
    """Re-shape approved keyframes (e.g. Ep 1-5's vertical ones in episodes/assets/<ep>/) into the episode's
    current `aspect:`, as v1 start frames. End frames are then re-made with `keyframes --end-only`, so they
    line up with the new start frame. ~$0.09 per shot."""
    ep = config.episode(ep_name)
    cfg = config.models()
    image_model = ep.get("image_model") or cfg["defaults"]["image_model"]
    m = cfg["image_models"][image_model]
    out = config.ROOT / default_dirs(ep_name)["keyframes"]
    log = config.out_dir(ep_name) / "cost.json"
    style_refs = config.style(ep["style"]).get("style_refs", [])
    src = config.ROOT / src_dir
    files = []
    for shot in ep["shots"]:
        if shot_ids and shot["id"] not in shot_ids:
            continue
        cands = sorted(f for f in src.glob(f"{shot['id']}*.png") if "_end" not in f.name)
        pick = [f for f in cands if f.stem.endswith(f"_v{shot.get('keyframe_pick', 1)}")]
        if not cands:
            raise SystemExit(f"No source keyframe for {shot['id']} in {src}")
        source = (pick or cands)[-1]
        print(f"  {shot['id']}: from {source.name}")
        r = run(m["endpoint"], image_args(image_model, prompts.reframe_prompt(shot, ep), [str(source)] + style_refs,
                                          config.aspect(ep)), est_cost=m["est_cost"], log=log,
                label=f"reframe {shot['id']}")
        files.append(download(first_url(r, "images", "image"), out / f"{shot['id']}_v1.png"))
    return files


# ---------- step 3: animate ----------

def animate(ep_name: str, keyframe_dir: str, video_model: str | None = None,
            shot_ids: list[str] | None = None, style_id: str | None = None,
            require_approval: bool = True) -> list[Path]:
    ep = config.episode(ep_name)
    if require_approval and not ep.get("keyframes_approved"):
        raise SystemExit("Keyframes not approved yet (set `keyframes_approved: true` after review).")
    cfg = config.models()
    video_model = video_model or ep.get("video_model") or cfg["defaults"]["video_model"]
    m = cfg["video_models"][video_model]
    style_id = style_id or ep["style"]
    kdir = config.ROOT / keyframe_dir
    out = config.out_dir(ep_name) / "clips" / f"{kdir.name}_{video_model}"
    log = config.out_dir(ep_name) / "cost.json"
    files = []
    for shot in ep["shots"]:
        if shot_ids and shot["id"] not in shot_ids:
            continue
        if shot.get("lock_clip") and (out / f"{shot['id']}.mp4").exists():
            print(f"  [locked] {shot['id']} (keeping approved clip)")
            files.append(out / f"{shot['id']}.mp4")
            continue
        chosen = shot.get("keyframe_pick", 1)
        img = kdir / f"{shot['id']}_v{chosen}.png"
        # use_end_frame: false keeps the end_keyframe text but animates from the start frame only
        # (Scuba Day s5: every end frame drew him ~25% smaller, so the clip shrank him)
        end = (kdir / f"{shot['id']}_end_v{chosen}.png"
               if shot.get("end_keyframe") and shot.get("use_end_frame", True) else None)
        if end and not end.exists():
            raise SystemExit(f"Missing end frame {end}")
        args = video_args(video_model, prompts.video_prompt(shot, ep, style_id),
                          prompts.negative_prompt(ep, style_id), str(img), shot["duration"],
                          str(end) if end else None, config.aspect(ep))
        secs = clip_seconds(video_model, shot["duration"])
        r = run(m["endpoint"], args, est_cost=m["est_cost_per_sec"] * secs, log=log,
                label=f"clip {shot['id']} ({video_model})")
        url = first_url(r, "video")
        (out / f"{shot['id']}.url").parent.mkdir(parents=True, exist_ok=True)
        (out / f"{shot['id']}.url").write_text(url)
        files.append(download(url, out / f"{shot['id']}.mp4"))
    return files


# ---------- step 4: audio ----------

def has_audio(path: Path) -> bool:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
                        "stream=index", "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    return bool(r.stdout.strip())


def add_sfx(ep_name: str, clip_dir: str) -> list[Path]:
    """Give every silent clip matching sound effects (video-to-audio)."""
    ep = config.episode(ep_name)
    m = config.models()["audio_models"]["sfx"]
    cdir = config.ROOT / clip_dir
    log = config.out_dir(ep_name) / "cost.json"
    files = []
    for shot in ep["shots"]:
        clip = cdir / f"{shot['id']}.mp4"
        if not clip.exists():
            continue
        if has_audio(clip):
            files.append(clip)
            continue
        url_file = cdir / f"{shot['id']}.url"
        video_url = url_file.read_text().strip() if url_file.exists() else file_uri(clip)
        r = run(m["endpoint"], {"video_url": video_url, "prompt": prompts.sfx_prompt(shot),
                                "negative_prompt": "music, speech, voices",
                                "duration": shot["duration"]},
                est_cost=m["est_cost"], log=log, label=f"sfx {shot['id']}")
        files.append(download(first_url(r, "video"), cdir / "sfx" / f"{shot['id']}.mp4"))
    return files


def music(ep_name: str) -> Path:
    ep = config.episode(ep_name)
    m = config.models()["audio_models"]["music"]
    log = config.out_dir(ep_name) / "cost.json"
    secs = ep.get("music", {}).get("duration", 25)
    if m["endpoint"].startswith("elevenlabs/music"):
        args = {"prompt": prompts.music_prompt(ep), "music_length_ms": int(secs * 1000),
                "force_instrumental": True}
        name = "music.mp3"
    else:
        args = {"prompt": prompts.music_prompt(ep), "seconds_total": secs}
        name = "music.wav"
    r = run(m["endpoint"], args, est_cost=m["est_cost"], log=log, label="music bed")
    return download(first_url(r, "audio", "audio_file"), config.out_dir(ep_name) / name)


# ---------- step 5: edit ----------

SFX_TARGET_MEAN_DB = -21.0   # Kling's typical native-audio level; quieter models (HappyWan ~-30) get lifted


def clip_gain_db(clip: Path) -> float:
    """Gain that brings a clip's native audio to the Kling-like mean level, without pushing peaks past -1 dB."""
    r = subprocess.run(["ffmpeg", "-i", str(clip), "-af", "volumedetect", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    try:
        mean = float(r.split("mean_volume:")[1].split("dB")[0])
        peak = float(r.split("max_volume:")[1].split("dB")[0])
    except (IndexError, ValueError):
        return 0.0
    return max(0.0, min(SFX_TARGET_MEAN_DB - mean, -1.0 - peak))


def edit(ep_name: str, clips: list[Path], music_file: Path | None, xfade: float = 0.4) -> Path:
    """Scale to the episode's frame (1080x1920 or 1080x1080), crossfade clips, grade, mix music under SFX."""
    out = config.out_dir(ep_name) / "final.mp4"
    W, H = config.FRAME_SIZES[config.aspect(config.episode(ep_name))]
    grade = "eq=saturation=1.06:contrast=1.03,colorbalance=rs=0.02:bs=-0.02"
    inputs, filters = [], []
    durs = []
    # per-shot `sfx_trim_db` (e.g. -5) turns a clip's native audio down, e.g. when the video model baked in music
    trims = {sh["id"]: float(sh.get("sfx_trim_db", 0)) for sh in config.episode(ep_name)["shots"]}
    for i, c in enumerate(clips):
        inputs += ["-i", str(c)]
        d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                  "-of", "csv=p=0", str(c)], capture_output=True, text=True).stdout)
        durs.append(d)
        filters.append(f"[{i}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                       f"fps=24,format=yuv420p,{grade},setpts=PTS-STARTPTS[v{i}]")
        if has_audio(c):
            gain = clip_gain_db(c) + trims.get(Path(c).stem, 0.0)
            filters.append(f"[{i}:a]aresample=48000,volume={gain:.1f}dB,asetpts=PTS-STARTPTS[a{i}]")
        else:
            filters.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{d}[a{i}]")
    v, a, offset = "v0", "a0", 0.0
    for i in range(1, len(clips)):
        offset += durs[i - 1] - xfade
        filters.append(f"[{v}][v{i}]xfade=transition=fade:duration={xfade}:offset={offset:.3f}[vx{i}]")
        filters.append(f"[{a}][a{i}]acrossfade=d={xfade}[ax{i}]")
        v, a = f"vx{i}", f"ax{i}"
    total = sum(durs) - xfade * (len(clips) - 1)
    if music_file:
        inputs += ["-i", str(music_file)]
        mi = len(clips)
        # music level under the SFX: 0.5 (about -6 dB) since Wizard School, when the user asked for slightly
        # louder music than the old 0.35; an episode can override it with `music: volume:`
        mvol = float((config.episode(ep_name).get("music") or {}).get("volume", 0.5))
        filters.append(f"[{mi}:a]aresample=48000,volume={mvol},atrim=0:{total:.3f},"
                       f"afade=t=out:st={max(total - 1.5, 0):.3f}:d=1.5[mus]")
        filters.append(f"[{a}][mus]amix=inputs=2:duration=first:normalize=0[amixed]")
        a = "amixed"
    filters.append(f"[{a}]alimiter=limit=0.89:level=false,afade=t=out:st={max(total - 0.6, 0):.3f}:d=0.6[afinal]")
    a = "afinal"
    filters.append(f"[{v}]fade=t=in:d=0.4,fade=t=out:st={max(total - 0.6, 0):.3f}:d=0.6[vfinal]")
    cmd = ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filters),
           "-map", "[vfinal]", "-map", f"[{a}]", "-c:v", "libx264", "-crf", "18", "-preset", "medium",
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True, capture_output=True)
    return out


def default_dirs(ep_name: str) -> dict:
    """Where this episode's keyframes and clips live, from its own style/model settings."""
    ep = config.episode(ep_name)
    d = config.models()["defaults"]
    style = ep["style"]
    im = ep.get("image_model") or d["image_model"]
    vm = ep.get("video_model") or d["video_model"]
    kdir = f"output/{ep_name}/keyframes/{style}_{im}"
    return {"keyframes": kdir, "clips": f"output/{ep_name}/clips/{style}_{im}_{vm}"}


def estimate(ep_name: str) -> dict:
    ep = config.episode(ep_name)
    cfg = config.models()
    im = cfg["image_models"][ep.get("image_model") or cfg["defaults"]["image_model"]]
    vm_name = ep.get("video_model") or cfg["defaults"]["video_model"]
    vm = cfg["video_models"][vm_name]
    n = len(ep["shots"])
    secs = sum(clip_seconds(vm_name, s["duration"]) for s in ep["shots"])
    sfx = 0 if vm.get("native_audio") else n * cfg["audio_models"]["sfx"]["est_cost"]
    n += sum(1 for s in ep["shots"] if s.get("end_keyframe"))
    est = {"keyframes": n * im["est_cost"] * 2, "video": secs * vm["est_cost_per_sec"],
           "audio": sfx + cfg["audio_models"]["music"]["est_cost"]}
    est["total_first_pass"] = round(sum(est.values()), 2)
    return est
