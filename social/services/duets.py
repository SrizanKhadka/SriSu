"""Duets catalogue. Stable question IDs are bound into encrypted messages."""
from django.utils import timezone
from django.http import Http404
from social.models import DuetOptIn, SparkSession

PRIVATE = "intimacy"
EXTRA = {
    "playful": [
        ("Who would turn a five-minute errand into a mini date?", ["@members"]),
        ("We’re stuck indoors. What’s our move?", ["Kitchen disco", "Blanket fort"]),
    ],
    "memories": [
        ("Which ordinary day with me would you live twice?", []),
        ("What did you notice first about me?", []),
    ],
    "romance": [
        ("Finish this line. I feel butterflies when you…", []),
        ("What’s your favourite way to be greeted after a long day?", ["A long hug", "A little kiss", "Time to settle"]),
        ("What’s one tiny thing I do that feels like a love letter?", []),
    ],
    "deep": [
        ("On a hard day, what helps you feel close to me?", ["Listen to me", "Sit beside me", "Help me solve it"]),
        ("When did you feel most understood by me?", []),
        ("What’s something you’d like us to make more room for?", []),
    ],
    "future": [
        ("Which tiny tradition should we start this month?", ["Sunday walks", "Midnight snacks", "Voice notes"]),
        ("A year from now, what does our ideal slow morning look like?", []),
        ("Where would you take me on a surprise day trip?", []),
    ],
    PRIVATE: [
        ("What words help you feel comfortable talking about desire?", []),
        ("How would you like me to check in before a kiss?", []),
        ("What helps you feel cared for after intimacy?", []),
    ],
}
NEW = {key: [dict(id=f"{key}-{n}-v2", deck=key, text=text, choices=choices)
             for n, (text, choices) in enumerate(rows, 1)] for key, rows in EXTRA.items()}


def catalogue(legacy):
    decks = []
    for key, questions in NEW.items():
        previous = next((d["questions"] for d in legacy if d["id"] == key), [])
        decks.append(dict(id=key, name=key.title(), subtitle="", questions=questions + previous))
    return decks


def rotation(decks):
    """Interleave different moods. Private prompts are always explicitly chosen."""
    public = [d["questions"] for d in decks if d["id"] != PRIVATE]
    return [rows[index]["id"] for index in range(max(map(len, public)))
            for rows in public if index < len(rows)]


def adult(user):
    birth, today = user.dob, timezone.localdate()
    return bool(birth and today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day)) >= 18)


def status(user, members):
    mine, other = sorted(members, key=lambda m: m.user_id != user.pk)
    pairs = set(DuetOptIn.objects.filter(member_id__in=[mine.pk, other.pk]).values_list("member_id", "partner_id"))
    enabled = (mine.pk, other.pk) in pairs
    eligible = adult(mine.user)
    return dict(eligible=eligible, enabled=enabled,
                available=enabled and eligible and (other.pk, mine.pk) in pairs and adult(other.user))


def withdraw_open(couple):
    for session in SparkSession.objects.select_for_update().filter(couple=couple, deck=PRIVATE, state="open"):
        session.answers.all().delete()
        session.state = "skipped"
        session.revision += 1
        session.finished_at = timezone.now()
        session.save(update_fields=["state", "revision", "finished_at"])


def preference(user, couple, members, enable):
    # Caller holds the same couple lock as start, skip, daily and submit.
    mine, other = sorted(members, key=lambda m: m.user_id != user.pk)
    if enable:
        if not adult(mine.user):
            raise Http404
        DuetOptIn.objects.update_or_create(member=mine, defaults={"partner_id": other.pk})
    else:
        DuetOptIn.objects.filter(member=mine).delete()
        withdraw_open(couple)
    return status(user, members)
