"""Content checks that run before any video is rendered or uploaded.

These checks protect people who are in a hard spot: no invented phone numbers,
no invented links, no promises, and a crisis line on mental health topics.
"""

import re

import content_policy as policy

DISCLAIMER = "This video is general information, not medical, legal, or financial advice."
DISCLAIMER_TAIL = "not medical, legal, or financial advice"

# Words that never belong in the spoken words of a light story, even when the
# story carries a local help resource.
LIGHT_SPOKEN_NEVER = (
    "988", "suicide", "kill myself", "self-harm", "self harm", "crisis line",
    "hotline", "helpline", "where to get help", "text home to",
)

# AI must never present invented stories as the narrator's own real experience.
FAKE_EXPERIENCE_PHRASES = [
    "when i was homeless", "i was homeless", "i lost my home", "my story",
    "i was addicted", "when i was struggling", "i remember when i lost",
    "i grew up poor", "i became homeless", "my name is and i",
]

BANNED_PHRASES = [
    "guaranteed", "guarantee", "get rich", "risk-free", "risk free", "miracle",
    "cure", "instant approval", "definitely qualify", "you will definitely",
    "free money", "no risk",
]

PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?1[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}|988|211|911|741741|88788|838255)(?!\d)"
)
URL_RE = re.compile(r"https?://[^\s)\"'<>]+")
ALWAYS_OK_NUMBERS = {"988", "211", "911"}


def is_light_topic(topic):
    """True for a lighthearted entertainment topic (never a mental health topic)."""
    return policy.is_light_topic(topic)


def _digits(text):
    return re.sub(r"\D", "", text or "")


def allowed_numbers(resources):
    nums = set(ALWAYS_OK_NUMBERS)
    for r in resources:
        for field in ("phone", "text", "how"):
            block = r.get(field)
            if isinstance(block, list):
                block = " ".join(str(x) for x in block)
            block = str(block or "")
            for chunk in re.findall(r"\d[\d\s().-]{1,}\d", block):
                d = _digits(chunk)
                if len(d) < 3:
                    continue
                nums.add(d)
                if len(d) == 11 and d.startswith("1"):
                    nums.add(d[1:])
            for tok in re.findall(r"\d{3,6}", block):
                nums.add(tok)
    return nums


def number_ok(match_text, allowed):
    d = _digits(match_text)
    if d in allowed:
        return True
    if len(d) == 11 and d.startswith("1") and d[1:] in allowed:
        return True
    return False


def _domain(url):
    u = re.sub(r"^https?://", "", (url or "").strip().lower())
    u = u.split("/")[0].split("?")[0].split("#")[0]
    if "@" in u:
        u = u.split("@")[-1]
    if u.startswith("www."):
        u = u[4:]
    return u


def _url_ok(found, allowed_urls):
    found = found.rstrip(".,;:!?")
    for allowed in allowed_urls:
        if _domain(allowed) == _domain(found):
            return True
    return False


def all_text(script):
    parts = [script.get("title", ""), script.get("description", ""), script.get("pinnedComment", "")]
    for sc in script.get("scenes", []) or []:
        parts.append(sc.get("narration", ""))
        parts.append(sc.get("onScreenText", ""))
    return "\n".join(str(p or "") for p in parts)


def validate_script(script, topic, resources, cfg):
    """Return a list of problems. An empty list means the script may be rendered."""
    errs = []
    if not isinstance(script, dict):
        return ["the script is not a JSON object"]

    lim = cfg.get("limits", {})
    vcfg = cfg.get("video", {})
    min_scenes = int(vcfg.get("minScenes", 5))
    max_scenes = int(vcfg.get("maxScenes", 8))
    min_words = int(lim.get("minWords", 50))
    max_words = int(lim.get("maxWords", 185))
    min_scene_words = int(lim.get("minSceneWords", 8))
    max_scene_words = int(lim.get("maxSceneWords", 36))

    title = str(script.get("title", "")).strip()
    if not (5 <= len(title) <= 90):
        errs.append(f"title should be 5 to 90 characters (it is {len(title)})")
    if re.search(r"[<>]", title):
        errs.append("title contains < or >, which YouTube does not allow")

    scenes = script.get("scenes")
    if not isinstance(scenes, list):
        errs.append("scenes is missing or not a list")
        scenes = []
    if not (min_scenes <= len(scenes) <= max_scenes):
        errs.append(f"need {min_scenes} to {max_scenes} scenes (got {len(scenes)})")

    total_words = 0
    for i, sc in enumerate(scenes, 1):
        if not isinstance(sc, dict):
            errs.append(f"scene {i} is not an object")
            continue
        narration = str(sc.get("narration", "")).strip()
        words = len(narration.split())
        total_words += words
        if not (min_scene_words <= words <= max_scene_words):
            errs.append(f"scene {i} narration has {words} words (allowed {min_scene_words} to {max_scene_words})")
        if len(str(sc.get("imagePrompt", "") or "").split()) < 3:
            errs.append(f"scene {i} needs a longer imagePrompt")
        ost = str(sc.get("onScreenText", "") or "").split()
        if len(ost) > 7:
            errs.append(f"scene {i} onScreenText has {len(ost)} words (max 7)")

    if not (min_words <= total_words <= max_words):
        errs.append(f"total narration has {total_words} words (allowed {min_words} to {max_words})")

    desc = str(script.get("description", "")).strip()
    if len(desc) < 60:
        errs.append("description is too short")
    if DISCLAIMER_TAIL not in desc.lower():
        errs.append(f'description must include the line: "{DISCLAIMER}"')
    if is_light_topic(topic) and "988" in desc.lower():
        errs.append("lighthearted topic: keep 988 and crisis lines out of the description")

    tags = script.get("tags")
    if not isinstance(tags, list) or not (3 <= len(tags) <= 15):
        errs.append("tags must be a list of 3 to 15 short tags")
    elif any(len(str(t)) > 30 for t in tags):
        errs.append("each tag must be at most 30 characters")

    text = all_text(script)
    low = text.lower()

    for phrase in BANNED_PHRASES:
        if phrase in low:
            errs.append(f'banned promise phrase found: "{phrase}"')

    for phrase in FAKE_EXPERIENCE_PHRASES:
        if phrase in low:
            errs.append(f'first-person story phrasing is not allowed (AI must not pose as a real witness): "{phrase}"')

    nums = allowed_numbers(resources)
    for m in PHONE_RE.finditer(text):
        if not number_ok(m.group(0), nums):
            errs.append(f'phone number not in resources.json: "{m.group(0).strip()}"')

    allowed_urls = [r.get("url", "") for r in resources]
    for m in URL_RE.finditer(text):
        found = m.group(0).rstrip(".,;:!?)")
        if not _url_ok(found, allowed_urls):
            errs.append(f'link not in resources.json: "{found}"')

    # Mental health videos must always carry the 988 line in the spoken words.
    if topic.get("category") == "mind":
        spoken = " ".join(str(sc.get("narration", "")) for sc in scenes if isinstance(sc, dict))
        if "988" not in spoken:
            errs.append("mental health topic: the narration must include 988")

    # Light stories keep crisis talk and hotlines out of the spoken words.
    # Pure light stories (no resources) also keep links and referrals out.
    # Light stories with resources may mention only their listed resources,
    # and they must mention at least one of them in the narration.
    if is_light_topic(topic):
        spoken_parts = []
        for sc in scenes:
            if isinstance(sc, dict):
                spoken_parts.append(str(sc.get("narration", "")))
                spoken_parts.append(str(sc.get("onScreenText", "")))
        spoken = "\n".join(spoken_parts)
        spoken_low = spoken.lower()
        for phrase in LIGHT_SPOKEN_NEVER:
            if phrase in spoken_low:
                errs.append('lighthearted topic: keep crisis words and hotlines out of the narration ("%s")' % phrase)
        if not (topic.get("resources") or []):
            if PHONE_RE.search(spoken) or URL_RE.search(spoken):
                errs.append("lighthearted topic: keep phone numbers, hotlines, and links out of the narration")
            for phrase in policy.LIGHT_STORY_BANNED:
                if phrase in spoken_low:
                    errs.append('lighthearted topic: keep help referrals out of the narration ("%s")' % phrase)
        else:
            narration = "\n".join(str(sc.get("narration", "")) for sc in scenes if isinstance(sc, dict))
            if not any(_mentions_resource(narration, r) for r in resources):
                errs.append("lighthearted topic with resources: name at least one listed resource in the narration")

    return errs


def _mentions_resource(text, resource):
    """True when spoken text names a resource by name, phone, link, or how-to line."""
    low = str(text or "").lower()
    if not low or not isinstance(resource, dict):
        return False
    words = re.findall(r"[a-z0-9.]+", low)
    name = str(resource.get("name") or "").strip().lower()
    url = str(resource.get("url") or "")
    host = _domain(url)
    phone = _digits(str(resource.get("phone") or resource.get("text") or ""))
    if phone and len(phone) >= 3:
        spoken_digits = _digits(low)
        if phone in spoken_digits:
            return True
    if name and name in low:
        return True
    if host and any(w.startswith(host) or host in w for w in words):
        return True
    for how in (resource.get("how") or []):
        h = str(how or "").strip().lower()
        if h and h in low:
            return True
    return False


def validate_description(desc, topic, resources, cfg=None):
    """Check only the YouTube description text. Returns a list of problems."""
    errs = []
    desc = str(desc or "").strip()
    if len(desc) < 60:
        errs.append("description is too short")
    if DISCLAIMER_TAIL not in desc.lower():
        errs.append(f'description must include the line: "{DISCLAIMER}"')
    low = desc.lower()
    if is_light_topic(topic) and "988" in low:
        errs.append("lighthearted topic: keep 988 and crisis lines out of the description")
    for phrase in BANNED_PHRASES:
        if phrase in low:
            errs.append(f'banned promise phrase found: "{phrase}"')
    for phrase in FAKE_EXPERIENCE_PHRASES:
        if phrase in low:
            errs.append(f'first-person story phrasing is not allowed: "{phrase}"')
    resources = resources or []
    nums = allowed_numbers(resources)
    for m in PHONE_RE.finditer(desc):
        if not number_ok(m.group(0), nums):
            errs.append(f'phone number not in resources.json: "{m.group(0).strip()}"')
    allowed_urls = [r.get("url", "") for r in resources]
    for m in URL_RE.finditer(desc):
        found = m.group(0).rstrip(".,;:!?)")
        if not _url_ok(found, allowed_urls):
            errs.append(f'link not in resources.json: "{found}"')
    return errs


# Character limits for social media posts. These follow the platforms' own limits,
# with room kept below each hard limit.
SOCIAL_LIMITS = {
    "instagram": 2200,
    "facebook": 2000,
    "x": 280,
    "tiktok": 2200,
    "linkedin": 3000,
    "threads": 500,
    "bluesky": 300,
    "pinterest": 500,
    "nextdoor": 2000,
}

def validate_social_posts(posts, topic, resources, cfg=None):
    """Check drafted social media posts. Returns a list of problems (empty means OK)."""
    errs = []
    if not isinstance(posts, dict) or not posts:
        return ["no social posts were drafted"]
    allowed_urls = [r.get("url", "") for r in resources]
    nums = allowed_numbers(resources)
    topic = topic or {}
    for key, limit in SOCIAL_LIMITS.items():
        text = str(posts.get(key) or "").strip()
        if not text:
            errs.append("%s post is empty" % key)
            continue
        if len(text) > limit:
            errs.append("%s post is %d characters (max %d)" % (key, len(text), limit))
        low = text.lower()
        if is_light_topic(topic) and "988" in low:
            errs.append("%s post must not mention 988 (lighthearted topic)" % key)
        if topic.get("category") == "mind" and "988" not in text:
            errs.append("%s post must mention 988 (mental health topic)" % key)
        for phrase in BANNED_PHRASES:
            if phrase in low:
                errs.append('%s post uses a banned promise phrase: "%s"' % (key, phrase))
        for phrase in FAKE_EXPERIENCE_PHRASES:
            if phrase in low:
                errs.append('%s post uses first-person story phrasing: "%s"' % (key, phrase))
        for m in PHONE_RE.finditer(text):
            if not number_ok(m.group(0), nums):
                errs.append('%s post has a phone number not in resources.json: "%s"' % (key, m.group(0).strip()))
        for m in URL_RE.finditer(text):
            found = m.group(0).rstrip(".,;:!?)")
            if not _url_ok(found, allowed_urls):
                errs.append('%s post has a link not in resources.json: "%s"' % (key, found))
    return errs
