"""Content mix policy for Illinois Help Network.

About 60% of videos and generated ideas are lighthearted entertainment: humor,
everyday life, relatable moments, and uplifting stories. About 40% are
meaningful help topics: social issues, education, overcoming adversity, and
resource referrals.

The mix is enforced here, in the generation code, not only in individual
prompts. Some light stories are pure entertainment. Some carry one or two
local resource ids: the story stays funny, warm, or gently dark about an
everyday hassle, then gives the resource in a casual, friendly way. Light
stories never mention crisis lines, and they never need a sad tone.
"""

LIGHT_SHARE = 0.6
LIGHT_CATEGORIES = ("humor", "uplift")
MEANINGFUL_CATEGORIES = ("money", "housing", "mind", "rebuild", "community")
# Auto-picked topics follow this repeating pattern: 3 light, then 2 meaningful.
MIX_PATTERN = ("light", "light", "light", "meaningful", "meaningful")

# Crisis and crisis-adjacent resources never go on a light story.
CRISIS_RESOURCE_IDS = ("988", "crisistextline", "veterans", "dvhotline", "samhsa")
CRISIS_RESOURCE_TAGS = ("crisis", "substance-use")

# Help-line words and domains that do not belong in a pure light story's words.
LIGHT_STORY_BANNED = (
    "where to get help", "call 211", "text 988", "call 988", "call or text 988",
    "crisis line", "hotline", "helpline", "findhelp", "feedingamerica",
    "samhsa", "hud.gov", "usa.gov", "988lifeline", "211.org",
)


def is_light_topic(topic):
    """True for a lighthearted entertainment topic. Mental health topics are never light."""
    if not isinstance(topic, dict):
        return False
    if str(topic.get("category") or "") == "mind":
        return False
    return (str(topic.get("tone") or "").strip().lower() == "light"
            or str(topic.get("category") or "") in LIGHT_CATEGORIES)


def light_has_resources(topic):
    """True for a light topic that also carries local help resources."""
    return is_light_topic(topic) and bool((topic or {}).get("resources"))


def is_light_resource(resource):
    """True when a resource can appear in a light story (no crisis lines)."""
    if not isinstance(resource, dict):
        return False
    if str(resource.get("id") or "") in CRISIS_RESOURCE_IDS:
        return False
    tags = {str(t).strip().lower() for t in (resource.get("tags") or [])}
    return not (tags & set(CRISIS_RESOURCE_TAGS))


def light_categories(cfg):
    """Light entertainment categories that are currently enabled in the config."""
    cats = list((cfg or {}).get("categories") or [])
    return [c for c in cats if c in LIGHT_CATEGORIES]


def meaningful_categories(cfg):
    """Help-topic categories that are currently enabled in the config."""
    cats = list((cfg or {}).get("categories") or [])
    return [c for c in cats if c not in LIGHT_CATEGORIES]


def plan_batch_mix(cfg, count, topics, used_ids):
    """Split a new batch into (light, meaningful) so the unused queue stays near 60/40."""
    count = max(0, int(count or 0))
    if count == 0:
        return 0, 0
    used_ids = used_ids or {}
    unused = [t for t in (topics or []) if t.get("id") not in used_ids]
    cur_light = sum(1 for t in unused if is_light_topic(t))
    cur_total = len(unused)
    target = int(round((cur_total + count) * LIGHT_SHARE))
    light = max(0, min(count, target - cur_light))
    if not light_categories(cfg):
        light = 0
    if not meaningful_categories(cfg):
        light = count
    return light, count - light


def next_kind(state, has_light, has_meaningful):
    """Kind for the next auto-picked topic, following the 3 light : 2 meaningful pattern."""
    turn = int((state or {}).get("mixTurn") or 0)
    kind = MIX_PATTERN[turn % len(MIX_PATTERN)]
    if kind == "light" and not has_light:
        kind = "meaningful"
    if kind == "meaningful" and not has_meaningful:
        kind = "light"
    return kind
