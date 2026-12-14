# Lessons learned

This is a living document. **Read it before starting any episode**, and **append to it after every episode** (the retro step in `.claude/skills/new-episode/SKILL.md`). When a lesson keeps coming up, build the fix into the code, the template or the prompts, then mark it here as *(built in)*.

---

## The user's preferences (standing instructions)
- **Approval gate 1:** before any paid generation, show the script **and the exact prompts**. The user wants to approve them first.
- **Approval gate 2:** the user picks the keyframes (still images) before any video is generated.
- **Video prompts should be richly detailed** (requested after Gym Day): describe each motion step by step, not in one short line.
- **Giggling:** keep it to a minimum. After Spa Day the user said "a little is good, but it was overdone". *(built in: the video prompt says no giggling except at most one brief soft chuckle; "giggling" is removed from the playful personality)*
- They like **options with a clear recommendation**: "here are A/B, I'd pick B because…". When asked for "more options", vary one dimension at a time; the world-realism ladder worked well.
- **Budget:** spending more early to get the product right is fine. Over time, push costs down. Always state the cost before spending and the running total after.
- **Look:** expressive animation (expressions don't need to be subtle), playful personality (configurable), no on-screen text, music + sound effects with no voice, **square 1:1** (since 2026-12-07; episodes 1–5 were vertical 9:16), 15–30s. *(built in: `defaults.aspect_ratio` in config.yaml, per-episode `aspect:`)*
- Keep messages short: say what's happening, show results, ask one clear question.
- The user is non-technical with git/GitHub. Give exact click paths (e.g. "Add file → Upload files").

## Setup and environment *(mostly built into scripts/check_env.sh and CLAUDE.md)*
- **Images pasted into chat never reach the disk.** The user must upload files to the repo on GitHub (e.g. `character/photos/`) so they can be pulled. Don't promise to save chat images.
- **fal.ai hosts must be on the environment allowlist:** `fal.run`, `queue.fal.run`, `api.fal.ai`, `rest.alpha.fal.ai`, `fal.media`, `v2.fal.media`, `v3.fal.media`, `v3b.fal.media`. Saved on the Default environment on 2026-11-21.
- **The fal key** is saved as a proxy-injected network credential for `queue.fal.run` (generation) and `api.fal.ai` (catalog, pricing, schemas), with prefix `Key`. Code may send any placeholder in `FAL_KEY`, because the proxy overwrites the header. The `FAL_KEY` environment variable was also fixed, but env-var edits only apply after a restart.
- **Avoid the upload host:** local files go to fal as **data URIs** (`fal_client.encode_file`), so `rest.alpha.fal.ai` is never needed. *(built in: `studio/fal.py`)*
- **GitHub repo creation:** this environment can't create repos. The user creates them, then `add_repo` attaches one. If a push is refused (403), the Claude GitHub App needs access to the repo (github.com/apps/claude/installations/select_target).
- The remote must be `https://github.com/jack-nonnie/Bartholomew.git` (capital B), otherwise git prints a "repository moved" notice.
- A stop hook insists on committing and pushing. **Commit and push after every meaningful step.**
- **Run long jobs in the background** (video renders take about 3–7 minutes per clip). **Pass `timeout: 7200000`**: the default 30-minute background limit killed Hiking Day's render mid-clip, and fal probably still billed the lost clip. The session is notified when they finish, so the user doesn't need to prompt again. Tell them so.

## Model selection
- **My memory of fal's model lineup is out of date. Check the live catalog every time** (see `.claude/skills/model-scout/SKILL.md`). On day one my config pointed at Kling 2.1, Veo 3 and Seedance 1, while Kling 4.0, Veo 3.1 and Seedance 2.5 were live.
- Prices come from the pricing API: `GET api.fal.ai/v1/models/pricing?endpoint_id=…`. For token-billed models, use `POST /v1/models/pricing/estimate` with `historical_api_price`. The estimate endpoint rate-limits quickly, so space calls about 3s apart.
- **Seedance bills per token, not per second:** about 108k tokens for 5s of 720p, which is about $2.30 per clip. That's expensive, so don't assume per-second pricing.
- **Catalog check 2026-12-14** (before Ep 7). New since the series lock: **Kling 4.5 Preview** (`kling/v4.5-preview/image-to-video`, released that day, $0.197/s = ~$0.99/5s, 1080p, 3–45s, start+end frame, prompt refers to `@image_1`/`@image_2`, a 480p **Draft Mode** whose `draft_id` converts to 1080p); **HappyWan Prime** (`alibaba/happy-wan/prime/image-to-video`, $0.025/s = ~$0.13/5s, `audio` toggle, `aspect_ratio` incl. 1:1, end frame); **Seedance 2.5 Flash** (token-billed $0.014/1k tokens); **Nano Banana 3 edit** (`google/nano-banana-3/edit`, ~$0.41/image historical average, about 4.5× Nano Banana 2.1; has `thinking_level`, `resolution` up to 8K); music **seed-audio-1.5** ($0.15/min vs ElevenLabs $0.60/min) and **Mureka v9 instrumental**. Pricing API shows image models as "$1/unit" (meaningless); use the estimate endpoint with ~12s gaps.
- **Kling 4.5 Preview isn't open to API users yet** (2026-12-14, launch day): the job was queued, but fetching the result returned 403 "API access is currently unavailable but will be available soon". Probably not billed. Retry in a later session before relying on it.
- **HappyWan Prime first test** (Knight Day s2, sword in the stone, $0.125/5s): the whole gag read clearly (strain → pop → falls back onto bottom → amazed → grin). One sword, the boulder stayed put, outfit and helmet held, bead eyes. 960×960 with native audio (quieter than Kling: mean −30 dB, max −6 dB). One glitch: sitting down showed **brown suede foot pads** that his real feet don't have (the keyframe hid his soles).
- **HappyWan Prime made a full episode** (Knight Day, $0.65 for 26s of video, about $1.98 per episode in total). The user kept every clip. Its weak spots vs Kling: tamer bouncy motion, and small prop drift. **The user made it the series default on 2026-12-14** (Kling v4 stays as the fallback). *(built in: config, template, CLAUDE.md)*
- Catalog listings can be incomplete: **Kling 4.0 returned native audio** even though its listing has no audio tag. Inspect real outputs with `ffprobe`.

## Image generation (keyframes)
- **The original `fal-ai/nano-banana/edit` rendered every style nearly the same** (stop-motion, 3D and live-action all looked alike). **Nano Banana 2.1 (`google/nano-banana-2.1/edit`) plus a style-first prompt** fixed it. *(built in: prompt order is style → character → scene → setting)*
- **Bear and world are rendered separately.** The chosen look is a cinematic film bear (rich, realistic curly fur) in a stylized pastel storybook world. The style YAML has separate `bear:` and `world:` texts, and the prompt says outright that the bear is *more realistic than the world*. *(built in: `styles/film3d_bear_storybook_world.yaml`)*
- **A style reference image anchors the bear's look.** `character/style_refs/film_bear.png` is passed after the 4 real photos, with "render the bear like the LAST reference image". Keep doing this. If the bear starts drifting in future episodes, add a second reference (a full-body shot from an approved episode).
- **Use literal, physical pose wording, and say what is NOT happening yet.** "Standing on the rim, about to jump in" produced a bear already *in* the foam. "Standing on top of the wide wooden rim, completely dry and NOT yet in the water, knees bent" worked, after one floating miss.
- **Always generate 2 variants per shot** (about $0.18). Roughly 1 in 3 first takes has a pose or framing problem. Variant B won all three shots in the second batch.
- **The character description must not contradict the personality.** "No visible mouth stitching" fought against "big smiles". It now reads: "no stitched mouth at rest (a small soft mouth appears only when he smiles, laughs or gasps)".
- **"About to throw/toss" keyframes come out mid-throw** (Cooking Day s2: both variants had the dough already in the air despite "NOT yet thrown"). Cheapest fix: rewrite the motion to start mid-toss instead of re-rolling. Next time, write the keyframe mid-toss on purpose.
- Nano Banana 2.1 output is 768×1376 at 1K (9:16). For 1:1 (checked on New York): keyframes are 1024×1024, Kling keeps the square (940×940 clips) and the final is 1080×1080. Earlier note: check the size and that Kling keeps the square shape (Kling v4 has no aspect input; it follows the start image). That's plenty for 720p video.

## Video generation
- **Per-shot personality:** a shot can set `personality:` (e.g. `sleepy` for a nap finale). It changes the performance text for that shot only. *(built in)*
- **Bake-off results** (2 shots, same keyframes, 2026-11-21):
  - **Kling 4.0** (~$0.79/5s): the most energetic, fun motion and the best bath gag (a bubble crown), but it **drifted**: the robe vanished and one frame had cartoon googly eyes. **The user chose this one.**
  - **Veo 3.1 Fast** (~$0.90 for 6s; only 4, 6 or 8s): a big splash, but it changed the white robe to blue-grey, and the wet fur looked blotchy.
  - **Seedance 2.5** (~$2.30/5s): the most faithful to the keyframe, but calmer and 3× the price.
- **Kling's drift was fixed with a continuity line** in every video prompt: "keep everything from the first frame; the same outfit and props stay on; eyes always stay tiny glossy black beads, no white eye whites, no cartoon eyes", plus a per-shot `continuity:` field. After that, all 4 production clips stayed on-model. *(built in: `studio/prompts.py`, the template's `continuity:`)*
- Kling v4 parameters: `start_image_url`, `duration` (integer, 3–30), `resolution` (720p/1080p/4k), optional `end_image_url`/`multi_prompt`. **There's no negative-prompt field**, so anything that must not change goes in the positive prompt.
- **One beat per 5s shot.** Kling plays "action + reaction" well, e.g. "takes a sip, grins at camera, flops back".
- **Detailed motion text wins** (Gym Day, and the user's standing request). The rope wrap ("coils around his tummy, pins his arms, wrapped shoulders to knees in pink loops, handles dangling") and the treadmill face-plant came out exactly as written. The vague "slowly tips over and falls asleep" was ignored: he just closed his eyes. Rewriting it as "within the first two seconds, tips sideways until lying fully on his side along the bench, head on the bench… asleep for the rest of the shot", with a static camera, worked first try. *(built in: template + skill guidance)*
- **Physical gags need a visible cause in the first frame** (Hiking Day stepping stones). The script said "the last stone tips under his foot", but no particular stone was set up in the keyframe, so Kling invented one: a stone flipped up out of the water from nowhere, he leapt instead of being tipped, and the cause and effect didn't read. Fixes: (1) put the prop that causes the gag **in the keyframe, named and placed** ("one round wobbly stone directly in front of him, already tilted slightly"); (2) describe the physics like a stage direction ("the stone rocks forward like a seesaw under his weight; he slides off its front edge; the stone stays where it is"); (3) **one physical event per 5s**: cut lead-in actions (the extra hop and wobble) so the gag gets the time; (4) for a must-land gag, consider an `end_image_url` frame. **Confirmed:** the take-2 redo with fixes 1–3 worked first try. *(built in: template comment on `keyframe:` / `motion:`)*
- **Kling fills gaps to match the text, so the keyframe and the motion must agree** (Beach Day, three re-rolls):
  - **Missing setting:** the motion said "hot sand" but he started on a boardwalk, so sand appeared under him from nowhere. The keyframe must already contain the ground, prop or animal the motion needs. *(built in: template + skill Gate 1 check)*
  - **Contradicting effects:** "water dripping from his hat brim" when the wave only reached his tummy made Kling splash water out of his hat. Only describe effects where contact happened. *(built in: template + skill Gate 1 check)*
  - **Hidden body parts get invented:** lying on his back, his chest was out of view; when he stood up, a white fluffy chest patch appeared. Prefer keyframes that show his front, and the continuity line now names his chest, tummy and back. *(built in: `studio/prompts.py`)*
  - **Counts:** "exactly one small red crab" still gave a second crab. "Only ONE crab in the entire scene at all times, no other crab ever appears" fixed it, and the built-in line now says no extra animals or copies of props appear. *(built in)*
- **End frames work** (Ski Day chairlift scoop, a mechanical gag): giving Kling both the first and last frame (`end_keyframe:` → `end_image_url`) produced a clean scoop with one chair, first try. **Make the end frame as a short direct edit of the start frame** ("Edit the FIRST image. Keep everything identical. Change only: …", refs = [start frame, style ref]). The long full-scene prompt with the start frame as a middle reference failed 4 times: the chair stayed put and the bear stood beside it. *(built in: `prompts.end_keyframe_prompt`, `keyframes --end-only`)*
- **The end frame locked the finale's closed-mouth wink** (New York s5), but Kling still added a mid-clip pop-up above the ferry railing. For a bear standing behind a rail/counter, say "stays at the same height behind the railing, never rises or jumps".
- **End frames can swap which paw holds a prop** (Wizard School s5: the wand jumped to his other paw, which would morph mid-clip). Name the paw *and its side of the image* ("his RIGHT paw, the one already holding the wand, on the LEFT side of the image"), say the other paw stays empty, and check the ghost overlay for a prop in two places.
- **Big grins show teeth and fast camera moves bring googly eyes** (Ski Day s5, both takes). For finales, ask for a "small soft closed-mouth smile, no teeth" and a static camera, or lock the final pose with an end frame.
- **Unintended side effects: everything the motion doesn't name must stay put** (Moon Day s5, the user: "make sure unintended side effects like that do not happen again"). The re-render with a still-Earth prompt *still* changed the Earth's size. The real cause: **the end frame had a slightly smaller Earth than the start frame**, so the video morphed between them. Image-edit end frames drift in the background. Fixes, all built in: (1) the end-frame prompt demands every background object keep exactly the same size and position so the two images "line up perfectly when laid on top of each other"; (2) every video prompt says the background stays completely fixed and the camera never zooms unless asked; (3) **ghost checks**: `review keyframes` writes `end_frames_ghost.png` (start+end blended) and `review clips` writes `clips_ghost.png` (first+last frame blended); a doubled edge on anything that should be still = a defect, re-roll before showing the user. A pixel-difference score was tried and couldn't tell this apart from normal motion; the overlay can. *(built in: `prompts.py`, `cli.py`, skill steps 3–4)*
- **Don't ask for background objects to move** (Moon Day s5): "the Earth slowly rises above the horizon" made HappyWan grow and shrink the Earth in a weird way. Keep big background objects (planets, buildings, the sun) still: "stays perfectly still, exactly the same size, shape and position as in the first frame, like a painted backdrop". Put the motion on the bear.
- **A push-in camera can swallow the action.** Use a static camera with "the whole bench in frame" when the beat is a body movement.
- Kling sometimes swaps a topple for something bigger: a cartwheel tumble in the warm-up, or flying over the *front* of the treadmill. These were fun and kept, but if direction matters, state it ("falls backward off the rear end").
- **Kling exaggerates coating effects** (Cooking Day s4: "face dusted with flour" became his whole body white). When a later shot has to match, limit the effect explicitly ("only his face, hat and apron; the rest of his fur stays caramel").
- **Lock good clips.** `lock_clip: true` keeps an approved take when prompt text changes, which otherwise changes the cache key and re-bills. *(built in)*
- After rendering, **always run `review clips` and look at the contact sheet** before showing the user. Re-roll at most one bad shot without asking; ask before spending more.

## Audio
- **Per-episode music mood:** `music.mood` in the episode yaml overrides the personality's `music_mood`. Gym Day used "upbeat funny workout-montage, plucky synth bass, claps, marimba". *(built in)*
- **All three video models produce usable native audio** (sound effects and ambience), so the separate sound-effects step (MMAudio) isn't needed for Kling. `add_sfx` only touches silent clips.
- **Music:** `elevenlabs/music/v2.5` ($0.60/min, `music_length_ms`, `force_instrumental: true`) gave a good 25s marimba and pizzicato track. `google/lyria-3.5` ($0.10 per track) is a cheaper alternative worth trying.
- **Native clip audio must be sound effects only, no music** (the user, Moon Day 2026-12-14): HappyWan was adding its own background music under the sound effects, which clashes with the music added in `finish`. The video prompt now says "sound effects and natural ambience only… NO music at all". Avoid music-like words in `sfx:` too ("chime", "twinkle chime", "fanfare"); use "a soft sparkle sound". *(built in: `prompts.video_prompt`, template `sfx:` comment)*
- **Music level** (Wizard School, the user: "music could be slightly louder"): the music bed now mixes at 0.5 (about −6 dB) instead of 0.35, roughly 7 dB under HappyWan's leveled sound effects. Per-episode override: `music: volume:`. *(built in: `pipeline.edit`, template)*
- **I can't hear audio.** Check with `ffmpeg -af volumedetect`; music should have a mean around −20 dB. **Ask the user to listen** to the final cut.
- **Quieter models get leveled:** HappyWan's native audio averages about −30 dB (Kling's about −21). `edit` now lifts each clip toward a −21 dB mean, capped so peaks stay under −1 dB, so the music balance doesn't depend on the model. *(built in: `pipeline.clip_gain_db`)*
- **Clipping:** mixing Kling's audio with music at 35% hit 0 dB. A limiter (`alimiter=limit=0.89`) now keeps peaks around −1 dB. *(built in: `pipeline.edit`)*

## Editing
- The finished edit has 0.4s crossfades, one shared color grade (`eq` + `colorbalance`), 1080×1920 at 24fps, a 0.4s fade-in, a 0.6s video and audio fade-out, and music fading out over the last 1.5s. *(built in)*
- 5 × 5s clips with crossfades come to about 23.6s.
- **Shot lengths can vary** (Kling takes any integer from 3 to 30s). Hiking Day used 3s + 5s + 7s + 5s + 5s to give the busiest gag more room at the same cost. `review clips` samples by percentage of each clip, so any length works. *(built in)*

## Bugs fixed (so they don't come back)
- `fal.download()` skipped existing files, so a regenerated image with the same filename showed the **old** image. It now always overwrites. *(built in)*
- `video_args` builders differ per model family (Kling uses `start_image_url`, Veo durations look like `"6s"`, Seedance durations are strings). Keep them in `pipeline.video_args`.

## Process
- **Before sending anything visual, look at it yourself first**, using a grid or contact sheet. Twice I caught problems before the user saw them: styles too similar, and a floating bear.
- **The user spots small glitches** and wants them fixed. Treat every continuity glitch as a defect and offer the re-roll before `finish`, instead of judging it "minor" for them. *(built in: skill step 4)*
- Tell the user honestly when results miss the brief, then fix them cheaply before asking for a decision.
- **Offer a rough cut before deciding on re-rolls** (New York): concatenating the raw clips (no music, free) lets the user judge real motion; they kept a clip the contact sheet made look worse.
- Run tests on 2 representative shots (one calm, one action-heavy) before spending on a full episode.

## Open ideas (try these, then record the result above)
- [~] **Kling 4.0 Flash** (`kling/v4/flash/image-to-video`, $0.094/s = $0.47/5s). **Tested on Gym Day s3 (treadmill):** nearly the same motion as standard, a slightly weaker face-plant and ending, and a brief red band appeared around his waist mid-fall. **It does have native audio** (−21 dB mean; config fixed). The user hasn't decided yet; ask before switching. Side by side: the Gym Day `flash_vs_standard_treadmill.mp4` comparison (output, not kept).
- [ ] **Kling 4.0 reference-to-video** (`kling/v4/reference-to-video`, `elements` + `image_urls`) for even stronger character lock. It takes the photos and `film_bear.png`.
- [ ] A **canonical character sheet** (front, 3/4, side, back, plus expressions) in the locked style, via `python -m studio.cli sheet`. Use it as references instead of raw photos once approved.
- [x] An **end frame** (`end_image_url`): worked on Ski Day's chairlift scoop (see Video generation). Next: try it on a finale and on lying → standing. Original note: for shots with a big pose change, to stop drift mid-action. Top candidates: a physical gag like Hiking Day's stepping-stone topple, or lying → standing (Beach Day's crab shot, where his hidden chest was invented).
- [ ] Try `google/lyria-3.5` for music ($0.10 vs $0.25).
- [ ] Generate keyframes at `resolution: 2K` if a final at 1080p looks soft.
