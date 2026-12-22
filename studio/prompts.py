"""Builds every prompt from four layers: character + style + personality + shot.

Keeping the layers separate is what makes the series consistent: the character and
style text is identical in every shot of every episode; only the shot text changes.
"""
from . import config


def _fill(text: str, char: dict, ep: dict | None = None) -> str:
    """Fill {name} and any recurring cast member, e.g. {fish}, from the episode's `cast:` block.
    Fishing Day: the fish was described differently in s3/s4/s5 and came out as three different fish.
    One shared description pasted into every shot keeps a recurring animal or prop identical."""
    cast = {k: " ".join(str(v).split()) for k, v in ((ep or {}).get("cast") or {}).items()}
    return " ".join(text.format(name=char["name"], **cast).split())


def keyframe_prompt(shot: dict, ep: dict, style_id: str | None = None, cast_ref_count: int = 0) -> str:
    """Style first (so the model commits to the look), then character, then the shot."""
    char = config.character()
    sty = config.style(style_id or ep["style"])
    per = config.personality(shot.get("personality") or ep["personality"])
    if sty.get("bear") and sty.get("world"):
        look = (f"WORLD STYLE (most important, apply to everything except the bear): {' '.join(sty['world'].split())} "
                f"BEAR RENDERING: {' '.join(sty['bear'].split())} ")
    else:
        look = f"VISUAL STYLE (most important, apply to the whole image): {sty['prompt']} "
    return (
        look +
        f"CHARACTER: the reference photos show {char['name']}, a real plush teddy bear; keep his exact "
        f"design: {'; '.join(char['must_keep'])}. Full description: {char['identity']} "
        f"SCENE: {_fill(shot['keyframe'], char, ep)}. "
        + (f"CAST REFERENCE: the {cast_ref_count} reference image(s) just before the LAST one show the recurring "
           f"characters of this episode ({', '.join(k for k in (ep.get('cast') or {}) if '{' + k + '}' in shot['keyframe'])}). Wherever they appear in this scene, "
           f"copy them EXACTLY from that reference: the same fur color, markings, face, ears and body shape, and the same "
           f"size compared to {char['name']}. Only their pose may change. Use that reference only for them, not for the "
           f"background. " if cast_ref_count and any("{" + k + "}" in shot['keyframe'] for k in (ep.get('cast') or {})) else "") +
        # a shot may override the episode setting with its own `setting:` (Star Wars Day: desert -> battle station);
        # cast placeholders like {washer} are filled there too (Laundry Day)
        # Knight Day s2 + Gumdrop Forest s5: sitting poses showed brown suede foot pads despite 'padless feet'
        f"FEET: if the soles of his feet are visible (sitting, lying, feet up), they are covered in the same "
        f"curly caramel fur as the rest of him, with NO brown suede foot pads and no pad shapes. "
        f"SETTING: {_fill(shot.get('setting') or ep['setting'], char, ep)}, rendered in the world style above. "
        f"Personality: {per['label'].lower()}, expressive animated face. "
        f"{config.FRAME_WORDS[config.aspect(ep)]}, the bear clearly visible and in focus. Do not copy the backgrounds of the reference images."
    )


def end_keyframe_prompt(shot: dict, ep: dict, style_id: str | None = None) -> str:
    """The LAST frame of a shot, made as a short direct EDIT of its start frame (refs: [start, style ref]).
    Ski Day: the long full-scene prompt + start frame as a middle reference kept the chair in place and
    left the bear standing beside it (4 misses); the short edit instruction worked first try."""
    char = config.character()
    return ("Edit the FIRST image. Keep everything else exactly identical: the background, buildings, trees, "
            "sky, props, camera angle, framing, lighting and art style, and the bear's exact look (curly caramel "
            "fur, tiny black bead eyes, brown suede nose) and outfit. Every background object (planets, moon, "
            "sun, clouds, buildings, hills, props) keeps EXACTLY the same size, shape and position as in the "
            "FIRST image, so the two images line up perfectly when laid on top of each other. The bear stays EXACTLY the same size as in the FIRST image (Scuba Day: "
            "end frames shrank him when he moved up), even when he moves to a new spot; do not zoom, "
            "crop, shift or reframe. Every part of a prop or animal (a hole, handle, button, lid, a whale's "
            "blowhole) stays on exactly the same spot, and anything coming out of it (water, smoke, sparkles) "
            "comes out of that same spot (Scuba Day: the spout moved to a new spot under the bear). "
            "Every prop, seat and background object also keeps EXACTLY the same COLOR as in the FIRST image "
            "(Baseball Game: a mint seat turned yellow). Anything that moves during the shot (a ball that is "
            "caught, a prop that is picked up) appears ONLY in its new place, never also in its old place "
            "(Baseball Game: the caught ball stayed in the sky as well). "
            "Change only this: "
            f"{_fill(shot['end_keyframe'], char, ep)}. The SECOND image only shows how the bear's fur is rendered.")


def reframe_prompt(shot: dict, ep: dict, style_id: str | None = None) -> str:
    """Re-shape an approved keyframe from another aspect (the vertical Ep 1-5) into this episode's aspect,
    as a direct edit (refs: [old keyframe, style ref]), so the approved pose and scene are kept."""
    char = config.character()
    return ("Edit the FIRST image. Recompose it as a " + config.FRAME_WORDS[config.aspect(ep)] + " picture of "
            "the exact same moment: the same bear, pose, facial expression, outfit, props, animals, lighting, "
            "camera angle and storybook world, all kept identical. Extend the scene naturally to the sides to "
            "fill the new frame, and trim a little empty sky or floor at the top and bottom if needed. The whole "
            "bear (ears, hat, paws and feet) and every prop in the scene stay fully inside the frame, at the same "
            "size compared to the scenery. Do not add any new characters, animals or props, and no copies of "
            "existing ones. The bear keeps his exact look: curly caramel fur, tiny glossy black bead eyes, brown "
            "suede nose; if the soles of his feet are visible they are covered in the same curly caramel fur, with "
            "NO brown foot pads. The scene shows: " + _fill(shot['keyframe'], char, ep) + ". "
            "The SECOND image only shows how the bear's fur is rendered.")


def video_prompt(shot: dict, ep: dict, style_id: str | None = None) -> str:
    char = config.character()
    sty = config.style(style_id or ep["style"])
    per = config.personality(shot.get("personality") or ep["personality"])
    return (
        f"{_fill(shot['motion'], char, ep).rstrip('.')}. "
        f"Camera: {shot['camera']}. "
        f"Character performance: {per['motion']}; expressive face with {per['expressions']}. "
        f"Continuity: keep everything from the first frame; the same outfit and props stay on the whole time, "
        f"same framing and size. {_fill(shot.get('continuity', ''), char, ep).rstrip('.')}. "
        f"The bear keeps the same curly caramel fur and brown suede nose throughout; his chest, tummy and back "
        f"are the same curly caramel fur as the rest of him, with no white or lighter patches; his eyes always "
        f"stay tiny glossy black beads, with no white eye whites and no cartoon eyes. "
        # Ski Day s5 (teeth in both grins) + Knight Day s2 / Date Day (foot pads when sitting): recurring, so built in
        f"His smiles and grins are a small soft plush mouth, closed or only slightly open, never showing teeth. "
        f"The soles of his feet are the same curly caramel fur, with no brown suede foot pads. "
        f"No extra characters, animals or copies of props appear that are not in the first frame. "
        f"Only what the motion describes changes: the background (sky, planets, moon, sun, clouds, buildings, "
        f"hills, scenery) stays completely fixed, with every object keeping exactly the same size, shape and "
        f"position, and the camera never zooms, unless the camera direction above asks for a camera move. "
        f"Sound: sound effects and natural ambience only: {shot.get('sfx', '')}. NO music at all: no background "
        f"score, no melody, no instruments, no singing (music is added separately in the edit). "
        f"No voice, no speech, no giggling or laughing sounds (at most one brief soft chuckle). "
        f"Style: {sty['prompt']}"
    )


def negative_prompt(ep: dict, style_id: str | None = None) -> str:
    char = config.character()
    sty = config.style(style_id or ep["style"])
    return ", ".join(char["avoid"]) + ", " + sty["negative"] + ", morphing, extra limbs, flicker"


def sfx_prompt(shot: dict) -> str:
    return shot["sfx"]


def music_prompt(ep: dict) -> str:
    mood = ep.get("music", {}).get("mood") or config.personality(ep["personality"])["music_mood"]
    return f"{' '.join(mood.split())}, instrumental, warm, loopable, no vocals, high quality"
