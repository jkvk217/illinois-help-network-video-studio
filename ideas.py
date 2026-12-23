"""Generate new topic ideas.

Uses the configured AI model when one is ready. When AI is not set up (or its
reply is unusable), it adds ready-made ideas from a built-in list for the
chosen category. Template ideas are marked createdBy: "template".

Content mix (see content_policy.py): about 60% of ideas are lighthearted
entertainment with tone "light"; about 40% are meaningful help topics with
checked resource ids. Generate with no category to get the balanced mix. Light
ideas can stay pure fun or carry 1 or 2 local resources for a funny, friendly
hand-off; crisis lines never go on a light idea. Mental health ideas always
stay serious and include 988.
"""

import re

import content_policy as policy
import llm
import prompts
import storage
from storage import LOCK, RESOURCES_PATH, TOPICS_PATH, now_iso, slugify


# Built-in ideas used when AI is not available. Each idea lists only checked
# resource ids and points of 24 words or fewer. Light ideas (categories "humor"
# and "uplift") may stay pure fun or carry a local resource for a friendly,
# funny hand-off. Crisis lines never go on a light idea.
TEMPLATE_IDEAS = {
    "money": [
        {
            "title": "Your grocery list called. It wants a plan.",
            "points": [
                "Check what you already have in the cupboard before you shop.",
                "Plan three cheap dinners from what you have, then buy only what fills the gaps.",
                "Frozen vegetables and store-brand items often cost less and still taste good.",
                "Call 211 or visit feedingamerica.org to find a food pantry near you.",
            ],
            "resources": ["211", "feedingamerica", "findhelp"],
        },
        {
            "title": "What to do when a bill goes to collections",
            "points": [
                "Do not ignore letters or calls about a debt.",
                "Ask the collector to confirm the debt in writing, and check the amount and company name.",
                "You can ask for a payment plan or a smaller monthly amount.",
                "Call 211 or visit findhelp.org to search for local programs near you.",
            ],
            "resources": ["211", "findhelp", "benefits"],
        },
        {
            "title": "How to split one paycheck across the whole month",
            "points": [
                "Write down the date and amount of each bill before the month starts.",
                "Put the must-pay bills first: housing, utilities, food, and medicine.",
                "Call companies with bills due before your next check and ask for a later date.",
                "Use findhelp.org or call 211 if the money still will not stretch.",
            ],
            "resources": ["211", "findhelp", "benefits"],
        },
        {
            "title": "How to read your pay stub",
            "points": [
                "Look at the top for your pay period, hours, and hourly rate.",
                "Check the taxes and deductions taken out. Ask payroll if a number looks wrong.",
                "Keep each pay stub where you can find it for taxes and benefit forms.",
                "If you think you were paid too little, ask your employer in writing and keep a copy.",
            ],
            "resources": ["211", "benefits", "findhelp"],
        },
        {
            "title": "Lower one bill without losing the service",
            "points": [
                "Call the company and ask for the current price and any lower-cost plan.",
                "Ask about discounts for low income, seniors, veterans, or people with disabilities.",
                "Ask what happens if you switch plans, and write down the answer.",
                "Call 211 to ask about local help with utility bills.",
            ],
            "resources": ["211", "findhelp", "benefits"],
        },
    ],
    "housing": [
        {
            "title": "Your landlord will not fix the heat. What now?",
            "points": [
                "Tell your landlord in writing about the problem and keep a copy.",
                "Take photos and write down the dates and times the heat was out.",
                "Call 211 to ask about local tenant help or housing programs near you.",
                "If it is an emergency, call 911. Do not stay in a home that is not safe.",
            ],
            "resources": ["211", "findhelp", "hud"],
        },
        {
            "title": "Moving soon? A few ways to keep the cost down",
            "points": [
                "Start with a list of what truly needs to move and what you can give away.",
                "Ask friends, family, or neighbors for boxes and a few hours of help.",
                "Use grocery bags and suitcases for heavy things. They already have wheels.",
                "Call 211 to ask about local moving help or storage programs.",
            ],
            "resources": ["211", "findhelp", "hud"],
        },
        {
            "title": "What to bring to a shelter",
            "points": [
                "Bring ID and important papers if you have them, like a birth certificate or benefit letters.",
                "Pack medicine, a phone charger, and a change of clothes if you can.",
                "Leave valuables with someone you trust if the shelter cannot store them.",
                "Call 211 first to check for an open bed and what the shelter allows.",
            ],
            "resources": ["211", "hud", "findhelp"],
        },
        {
            "title": "Roommates and shared rent: put it in writing",
            "points": [
                "Agree on who pays what and when it is due before you move in.",
                "Write a simple shared list of bills and put it where everyone can see it.",
                "Keep receipts for the bills you paid in case of a disagreement.",
                "Call 211 if you need help with rent or a local mediation program.",
            ],
            "resources": ["211", "findhelp", "hud"],
        },
        {
            "title": "A notice on your door: read it before you panic",
            "points": [
                "Read the whole notice and find the date and the reason it was posted.",
                "Take a photo of it and write down the name on it.",
                "Call 211 to find local housing help or legal aid near you.",
                "Answer or go to any court date listed on the notice. Do not ignore it.",
            ],
            "resources": ["211", "hud", "findhelp"],
        },
    ],
    "mind": [
        {
            "title": "When worry keeps you awake at 2 a.m.",
            "points": [
                "Get up for a few minutes instead of fighting your mind in bed.",
                "Write the worry on paper, then write one small thing you can do tomorrow.",
                "Take slow breaths and make each breath out a little longer.",
                "If the worry feels too heavy to carry, call or text 988. It is free and private.",
            ],
            "resources": ["988", "samhsa", "crisistextline"],
        },
        {
            "title": "How to tell a friend you are not okay",
            "points": [
                "Pick a quiet moment and say it simply: I am not doing well right now.",
                "Tell them what helps, like listening, a meal, or a ride to an appointment.",
                "You do not have to explain everything at once.",
                "If talking feels too hard, you can text HOME to 741741.",
            ],
            "resources": ["988", "crisistextline", "samhsa"],
        },
        {
            "title": "Small routines that help on low days",
            "points": [
                "Pick one thing that takes five minutes, like a shower or stepping outside.",
                "Keep food easy: a sandwich, soup, or fruit you can eat with one hand.",
                "Tell one person how today looks, even in a short text.",
                "You can call 988 on a hard day, even if you are not in crisis.",
            ],
            "resources": ["988", "crisistextline", "211"],
        },
        {
            "title": "After a panic attack: how to settle back down",
            "points": [
                "Find a quiet place and sit with your feet flat on the floor.",
                "Name what you can see and hear around you to remind yourself you are safe.",
                "Slow your breath. Breathe out longer than you breathe in.",
                "If this happens often, talk to a doctor. Call or text 988 for support.",
            ],
            "resources": ["988", "samhsa", "211"],
        },
        {
            "title": "How to talk to someone you are worried about",
            "points": [
                "Ask directly: are you thinking about killing yourself? It does not plant the idea.",
                "Listen without arguing, and stay with them if they are in immediate danger.",
                "Call or text 988 together. In an emergency, call 911.",
                "Keep checking in after the hard day has passed.",
            ],
            "resources": ["988", "crisistextline", "samhsa"],
        },
    ],
    "rebuild": [
        {
            "title": "Free and low-cost ways to learn a new skill",
            "points": [
                "Check your local library for free classes, computers, and online courses.",
                "Look for short job training programs through your state or community college.",
                "Ask a community center about classes in trades, cooking, or computers.",
                "Call 211 to ask about job training programs near you.",
            ],
            "resources": ["211", "findhelp"],
        },
        {
            "title": "Interview outfit on a small budget",
            "points": [
                "Check resale shops in the best part of town. Nice clothes often cost less there.",
                "Ask a local clothing closet or shelter if they have interview clothes to lend.",
                "Pick one clean, simple outfit that fits. Neat beats fancy.",
                "Call 211 to ask about local programs that help with work clothes.",
            ],
            "resources": ["211", "findhelp"],
        },
        {
            "title": "When a job application asks about a criminal record",
            "points": [
                "Read the question carefully and answer it honestly.",
                "Write one short sentence about what you changed since then.",
                "Ask about employers that hire people with records. Call 211 for local job programs.",
                "When you can, bring up the record after they meet you.",
            ],
            "resources": ["211", "findhelp"],
        },
        {
            "title": "How to ask a former boss for a reference",
            "points": [
                "Pick someone who saw your work and liked it.",
                "Send a short, polite message asking if they feel able to give a reference.",
                "Share the job description so they know what to highlight.",
                "Give them plenty of time, and thank them afterward.",
            ],
            "resources": ["211", "findhelp"],
        },
        {
            "title": "Starting work again after time away",
            "points": [
                "Start with part-time or temporary work if a full week feels like too much.",
                "Plan your first week: when you wake, how you get there, and what you eat.",
                "Ask about help with bus fare or work clothes. Call 211 to learn what is local.",
                "Tell your new boss early if you need a fixed schedule.",
            ],
            "resources": ["211", "findhelp"],
        },
    ],
    "community": [
        {
            "title": "What to say when a neighbor's week goes sideways",
            "points": [
                "Skip the advice and ask one simple question: how are you holding up?",
                "Offer one small, real thing, like a meal or a ride to the store.",
                "Listen more than you talk. You do not need to fix it.",
                "If you are worried about their safety, help them call or text 988.",
            ],
            "resources": ["988", "211"],
        },
        {
            "title": "Start a small food drive at your church or work",
            "points": [
                "Ask the food pantry first what they need most right now.",
                "Pick one simple item, like peanut butter or canned soup, and set a goal.",
                "Put a box where people can see it and add a short note that explains it.",
                "Deliver the box and thank everyone who helped.",
            ],
            "resources": ["feedingamerica", "211"],
        },
        {
            "title": "Volunteer at a food pantry: what to expect",
            "points": [
                "Wear closed shoes and comfortable clothes you can move in.",
                "Tell the coordinator what you can do, like lift boxes, sort food, or greet guests.",
                "Treat every guest with respect and keep their information private.",
                "Call a local pantry or visit feedingamerica.org to find one near you.",
            ],
            "resources": ["feedingamerica", "211"],
        },
        {
            "title": "You have one free evening. Here is how to help",
            "points": [
                "Ask a local school or shelter what they need this week.",
                "Offer one skill you have, like driving, cooking, or fixing a bike.",
                "Bring a friend. Two people can do twice as much.",
                "Call 211 to find community programs that need helpers.",
            ],
            "resources": ["211", "findhelp"],
        },
        {
            "title": "How to give things you no longer need",
            "points": [
                "Wash and fold clothes before you give them.",
                "Call ahead and ask what items a shelter or pantry accepts.",
                "Pair socks and check zippers so the donation is ready to use.",
                "Give at a time they are open so it does not sit outside.",
            ],
            "resources": ["211", "findhelp"],
        },
    ],
    "humor": [
        {
            "title": "Your squeaky shoe is now part of the show",
            "tone": "light",
            "points": [
                "Every step to the mailbox sounds like a tiny door opening. Squeak. Squeak.",
                "The neighbor's cat looks up, judging the rhythm like a music critic.",
                "You try walking on your toes. The squeak just gets higher and happier.",
                "By the time you get home, the whole sidewalk feels like a stage.",
            ],
            "resources": [],
        },
        {
            "title": "The elevator button that nobody needs to press twice",
            "tone": "light",
            "points": [
                "Someone already pressed the down button, but the next person presses it again for luck.",
                "Everyone nods like the elevator needed the extra encouragement.",
                "The doors open. A small fanfare plays in your head.",
                "You step in feeling like the ceremony went well.",
            ],
            "resources": [],
        },
        {
            "title": "The pasta pot that learned to whistle",
            "tone": "light",
            "points": [
                "The lid starts to rattle. The pot is clearly trying to tell you something.",
                "You turn down the heat. The pot settles and pretends nothing happened.",
                "Two minutes later it is at it again, louder and more dramatic.",
                "Dinner is served, with one slightly dramatic kitchen performance.",
            ],
            "resources": [],
        },
        {
            "title": "The one chair that holds all your laundry",
            "tone": "light",
            "points": [
                "No one knows how the chair got this job. It has never applied for it.",
                "Every clean shirt passes through the chair before it reaches the closet.",
                "You clear it off on Sunday. By Tuesday, the chair is back in charge.",
                "Some say it is furniture. Others say it is the real boss of the house.",
            ],
            "resources": [],
        },
        {
            "title": "The microwave beep has a secret language",
            "tone": "light",
            "points": [
                "One beep means the food is ready. Three beeps mean it has decided you need a minute.",
                "You press stop. The microwave gives one long beep that sounds almost offended.",
                "You apologize to an appliance. It beeps again, softer this time.",
                "Sometimes a hot burrito is worth a small negotiation.",
            ],
            "resources": [],
        },
        {
            "title": "The phone charger that only works at a friend's house",
            "tone": "light",
            "points": [
                "At home, the charger sits on the table like a decorative noodle.",
                "Plug it in at your friend's place, and it charges like a champion.",
                "You have started calling it the vacation charger.",
                "Your friend says it just likes their snacks better.",
            ],
            "resources": [],
        },
        {
            "title": "The bill that arrived dressed like a horror movie",
            "tone": "light",
            "points": [
                "It arrives in the mailbox with a red stamp and a creepy soundtrack only you can hear.",
                "You open the envelope slowly, like it might jump out and demand a sequel.",
                "It is just a normal bill. Rude, dramatic, and somehow still not haunted.",
                "You laugh at the envelope, pay what you can, and refuse to let paper win.",
            ],
            "resources": ["211", "benefits"],
        },
        {
            "title": "Your grocery receipt has entered its scroll era",
            "tone": "light",
            "points": [
                "You buy milk, bread, and one sad lemon, and the register prints a receipt.",
                "The receipt keeps coming, unfolding past your elbow like an ancient map.",
                "It lists your snacks, your regrets, and one mystery fee simply called misc.",
                "You fold it into a paper crown and wear it out of the store like royalty.",
            ],
            "resources": ["feedingamerica", "211"],
        },
        {
            "title": "The landlord special: one coat of paint on everything",
            "tone": "light",
            "points": [
                "The kitchen light switch is painted shut, and so is the light switch next to it.",
                "The window now opens only in spirit. The doorknob has a fresh coat of beige.",
                "You hang a sign on the wall that says: this wall is 40 percent paint.",
                "You start a photo album titled Landlord Masterpieces, and it is already full.",
            ],
            "resources": ["211", "hud"],
        },
    ],
    "uplift": [
        {
            "title": "A neighbor's lemonade stand made the whole street smile",
            "tone": "light",
            "points": [
                "Two kids set up a table at the end of the block with a hand-painted sign.",
                "The first customer pays with a handful of change and a big tip: one dad joke.",
                "Soon three neighbors are standing around, laughing in the afternoon sun.",
                "The lemonade runs out. The good mood stays all evening.",
            ],
            "resources": [],
        },
        {
            "title": "The rainy day that turned into a blanket fort",
            "tone": "light",
            "points": [
                "The picnic gets canceled, so the family brings the blankets to the living room.",
                "Chairs, pillows, and one brave sheet become a fort with room for everyone.",
                "They read old comics by flashlight and invent a new rule: snacks are allowed inside.",
                "Rain taps the window while the fort stays warm and bright.",
            ],
            "resources": [],
        },
        {
            "title": "A perfectly ripe peach at the right moment",
            "tone": "light",
            "points": [
                "You pick it up at the market without thinking and take a bite at the bus stop.",
                "It is sweet and juicy and exactly what the afternoon needed.",
                "You eat it slowly while the sun goes down behind the buildings.",
                "No lesson. Just a really good peach on a good day.",
            ],
            "resources": [],
        },
        {
            "title": "The radio played a song from your best day",
            "tone": "light",
            "points": [
                "You turn the key and a familiar song spills out of the speakers.",
                "Suddenly you are back at that cookout, that road trip, that perfect summer.",
                "You drum the wheel at the red light. The driver next to you smiles.",
                "The light turns green. The song stays with you all the way home.",
            ],
            "resources": [],
        },
        {
            "title": "A tiny garden grows in a cracked coffee mug",
            "tone": "light",
            "points": [
                "A chipped mug with a hairline crack finds a new job on the windowsill.",
                "A few beans sprout and reach for the morning light.",
                "Every day the mug has a little more green and a little more swagger.",
                "It is not a farm. It is still a wonderful thing to water.",
            ],
            "resources": [],
        },
        {
            "title": "The bubble wrap that made the whole office giggle",
            "tone": "light",
            "points": [
                "A package arrives and someone sets the bubble wrap on the break room table.",
                "One pop. Then another. Then five people are hunched over it, seriously at work.",
                "The boss walks in, raises an eyebrow, and pops one too.",
                "The afternoon feels lighter. Nobody mentions it. Everyone notices.",
            ],
            "resources": [],
        },
        {
            "title": "The community fridge got a bow and a joke contest",
            "tone": "light",
            "points": [
                "Someone ties a bright bow to the community fridge and tapes a blank note to the door.",
                "By noon the note says: take what you need, leave a joke.",
                "A neighbor adds apples. A kid adds three knock-knock jokes and a bag of oranges.",
                "By dinner, the fridge is full, the jokes are terrible, and the block is smiling.",
            ],
            "resources": ["211", "feedingamerica"],
        },
    ],
}

# Help-line mentions that do not belong in a light story idea.
_LIGHT_BANNED_RE = re.compile(
    r"(?i)(?:\b211\b|\b988\b|\b741741\b|\b838255\b|\b88788\b|\bfindhelp\b|\bfeedingamerica\b|"
    r"\bsamhsa\b|\bhud\.gov\b|\busa\.gov\b|211\.org|988lifeline|where to get help|"
    r"crisis line|hotline|helpline|call or text|https?://)"
)


def load_topics_doc():
    return storage.load_json(TOPICS_PATH, {"topics": []}) or {"topics": []}


def load_resources():
    return (storage.load_json(RESOURCES_PATH, {"resources": []}) or {}).get("resources") or []


def resources_for(topic):
    by_id = {r["id"]: r for r in load_resources()}
    return [by_id[rid] for rid in (topic.get("resources") or []) if rid in by_id]


def _kind_of(category):
    """Light entertainment categories use the light story path. All others are meaningful help."""
    return "light" if str(category or "") in policy.LIGHT_CATEGORIES else "meaningful"


def _light_idea_bad(title, points):
    """True when a supposedly light idea mentions a help line, resource, or link."""
    text = " ".join([str(title or "")] + [str(p or "") for p in (points or [])])
    low = text.lower()
    if _LIGHT_BANNED_RE.search(text):
        return True
    return any(phrase in low for phrase in policy.LIGHT_STORY_BANNED)


def template_ideas(category, count, existing_titles):
    """Pick unused ready-made ideas for a category."""
    pool = TEMPLATE_IDEAS.get(category) or []
    known = {str(t).strip().lower() for t in existing_titles}
    unused = [it for it in pool if it["title"].strip().lower() not in known]
    return unused[:count]


def generate_ideas(cfg, category, count, log=print):
    """Add `count` new topics in `category` to topics.json.

    Uses AI when it is ready. If AI is not available or gives no usable ideas,
    adds ready-made ideas from the built-in list (source: "template").
    Light categories ("humor", "uplift") produce light stories with no help
    resources. Other categories produce meaningful help topics with resources.
    """
    count = max(1, min(int(count or 3), 5))
    category = str(category or "").strip()
    kind = _kind_of(category)
    if category == "mind":
        kind = "meaningful"
    doc = load_topics_doc()
    resources = load_resources()
    refs = (cfg.get("channel") or {}).get("referenceChannels") or []
    existing = [t.get("title", "") for t in doc.get("topics", [])]
    res_by_id = {r["id"]: r for r in resources}
    added, skipped = [], []
    known_titles = {str(t.get("title", "")).strip().lower() for t in doc.get("topics", [])}
    known_ids = {t.get("id") for t in doc.get("topics", [])}
    model = ""
    ai_error = ""
    raw = None
    ai_ready = bool((llm.status(cfg) or {}).get("active"))
    if ai_ready:
        system, prompt = prompts.ideas_prompt(cfg, category, count, existing, resources, refs, kind=kind)
        try:
            data, model, _ = llm.generate_json(cfg, system, prompt, kind="research", temperature=0.95, log=log)
            raw = data.get("topics") if isinstance(data, dict) else None
            if not isinstance(raw, list):
                ai_error = "The AI reply had no topics list."
                raw = None
        except llm.LLMError as e:
            ai_error = str(e)
            raw = None

    for item in (raw or [])[:count + 3]:
        if not isinstance(item, dict):
            continue
        title = re.sub(r"\s+", " ", str(item.get("title", ""))).strip()
        points = [re.sub(r"\s+", " ", str(p)).strip() for p in (item.get("points") or []) if str(p).strip()][:5]
        if len(title) < 6 or len(title) > 75:
            skipped.append(title or "(missing title)")
            continue
        if len(points) < 3 or any(len(p.split()) > 24 for p in points):
            skipped.append(title + " (points missing or too long)")
            continue
        if title.lower() in known_titles:
            skipped.append(title + " (duplicate)")
            continue
        rids = []
        if kind == "light":
            if _light_idea_bad(title, points):
                skipped.append(title + " (mentions help resources in the title or points, not a light story)")
                continue
            for rid in item.get("resources") or []:
                rid = str(rid).strip()
                if rid in res_by_id and rid not in rids and policy.is_light_resource(res_by_id[rid]):
                    rids.append(rid)
            rids = rids[:2]
        else:
            for rid in item.get("resources") or []:
                rid = str(rid).strip()
                if rid in res_by_id and rid not in rids:
                    rids.append(rid)
            if category == "mind" and "988" not in rids:
                rids.insert(0, "988")
            if not rids:
                skipped.append(title + " (no valid resource)")
                continue
        tid = category + "-" + slugify(title)
        base = tid
        n = 2
        while tid in known_ids:
            tid = "%s-%d" % (base, n)
            n += 1
        topic = {
            "id": tid,
            "category": category,
            "title": title,
            "points": points,
            "resources": rids[:2] if kind == "light" else rids[:4],
            "createdBy": "ai",
            "createdAt": now_iso(),
        }
        if kind == "light":
            topic["tone"] = "light"
        added.append(topic)
        known_titles.add(title.lower())
        known_ids.add(tid)
        if len(added) >= count:
            break

    source = "ai"
    warning = ""
    if not added:
        picks = template_ideas(category, count, existing + [t["title"] for t in added])
        for item in picks:
            title = item["title"].strip()
            points = list(item["points"])
            if kind == "light" and _light_idea_bad(title, points):
                continue
            rids = [rid for rid in (item.get("resources") or []) if rid in res_by_id]
            if kind == "light":
                rids = [rid for rid in rids if policy.is_light_resource(res_by_id[rid])][:2]
            else:
                if category == "mind" and "988" not in rids:
                    rids.insert(0, "988")
                if not rids:
                    continue
            tid = category + "-" + slugify(title)
            base = tid
            n = 2
            while tid in known_ids:
                tid = "%s-%d" % (base, n)
                n += 1
            topic = {"id": tid, "category": category, "title": title, "points": points,
                     "resources": rids[:2] if kind == "light" else rids[:4],
                     "createdBy": "template", "createdAt": now_iso()}
            if kind == "light":
                topic["tone"] = "light"
            added.append(topic)
            known_titles.add(title.lower())
            known_ids.add(tid)
            if len(added) >= count:
                break
        if added:
            source = "template"
            if ai_error:
                warning = "Built-in template ideas: AI was not available (%s)." % ai_error
            elif not ai_ready:
                warning = "Built-in template ideas: no AI service is active."
            else:
                warning = "Built-in template ideas: the AI reply had no usable ideas."
            log("    " + warning)
        else:
            if not ai_ready:
                if category not in TEMPLATE_IDEAS:
                    raise llm.LLMError("New category words need AI to write ideas. "
                                       "Add a free Gemini key or start Ollama in Settings, or choose a built-in category.")
                raise llm.LLMError("All built-in ideas for this category are already in the queue. "
                                   "Add your own idea below, or add a free Gemini key or Ollama in Settings for fresh ideas.")
            if category not in TEMPLATE_IDEAS:
                raise llm.LLMError("The AI reply had no usable ideas for that category word. Try again or use a shorter, common word.")
            raise llm.LLMError("The AI reply had no usable ideas, and all built-in ideas for this category are already in the queue. Try again.")

    with LOCK:
        fresh = load_topics_doc()
        fresh.setdefault("topics", []).extend(added)
        storage.save_json(TOPICS_PATH, fresh)
    return {"added": added, "skipped": skipped, "model": model, "source": source, "warning": warning}


def _spread(cats, n):
    """Split n ideas across categories as evenly as possible: [(category, count), ...]."""
    if n <= 0 or not cats:
        return []
    order = []
    counts = {}
    for i in range(n):
        c = cats[i % len(cats)]
        if c not in counts:
            counts[c] = 0
            order.append(c)
        counts[c] += 1
    return [(c, counts[c]) for c in order]


def generate_stories(cfg, count, mode="mix", category="", log=print):
    """Add ideas using the 60/40 content mix.

    With a category, ideas stay in that category and follow its kind (light for
    humor/uplift, meaningful help for the rest). With no category and mode
    "mix", the batch is split between light entertainment and meaningful help
    so the unused queue stays near 60% light and 40% meaningful. Modes "light"
    and "meaningful" add only that kind.
    """
    count = max(1, min(int(count or 3), 5))
    if category:
        res = generate_ideas(cfg, category, count, log=log)
        added = res.get("added") or []
        light_n = sum(1 for t in added if policy.is_light_topic(t))
        res["mix"] = {"light": light_n, "meaningful": len(added) - light_n}
        return res

    mode = str(mode or "mix").strip().lower()
    if mode not in ("mix", "light", "meaningful"):
        mode = "mix"
    light_cats = policy.light_categories(cfg)
    help_cats = policy.meaningful_categories(cfg)
    if mode == "light":
        light_n, help_n = count, 0
    elif mode == "meaningful":
        light_n, help_n = 0, count
    else:
        state = storage.load_json(storage.STATE_PATH, {}) or {}
        doc = load_topics_doc()
        light_n, help_n = policy.plan_batch_mix(cfg, count, doc.get("topics") or [],
                                                state.get("usedTopics") or {})
    if light_n and not light_cats:
        raise llm.LLMError("No lighthearted category is left. Add one back, or choose meaningful ideas.")
    if help_n and not help_cats:
        raise llm.LLMError("No meaningful category is left. Add one back, or choose lighthearted ideas.")

    groups = _spread(light_cats, light_n) + _spread(help_cats, help_n)
    added, skipped, models, warnings, errors = [], [], [], [], []
    sources = set()
    for cat, n in groups:
        try:
            res = generate_ideas(cfg, cat, n, log=log)
        except llm.LLMError as e:
            errors.append(str(e))
            log("    Could not add %d idea(s) in %s: %s" % (n, cat, e))
            continue
        added.extend(res.get("added") or [])
        skipped.extend(res.get("skipped") or [])
        if res.get("model"):
            models.append(res["model"])
        if res.get("warning"):
            warnings.append(res["warning"])
        sources.add(res.get("source") or "ai")
    if not added:
        raise llm.LLMError(errors[0] if errors else "No ideas could be added.")
    if sources == {"ai"}:
        source = "ai"
    elif sources == {"template"}:
        source = "template"
    else:
        source = "mixed"
    warning = " ".join(dict.fromkeys(warnings))
    light_added = sum(1 for t in added if policy.is_light_topic(t))
    return {
        "added": added,
        "skipped": skipped,
        "model": ", ".join(dict.fromkeys(models)),
        "source": source,
        "warning": warning,
        "mix": {"light": light_added, "meaningful": len(added) - light_added},
    }
