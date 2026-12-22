"""Configuration for iMessage Wrapped: where things are, and the thresholds the analysis uses.

Everything that depends on the machine can be overridden with an environment variable, so the tool
can run on any Mac (or on a made-up one, in tests):

    WRAPPED_DB                 path of chat.db
    WRAPPED_ADDRESSBOOK        AddressBook database (a file, or a folder to search); the Contacts
                               framework is not used when this is set
    WRAPPED_OUTPUT_DIR         where reports and data files go
    WRAPPED_TIMEZONE           zone name such as Europe/London, instead of the Mac's own
    WRAPPED_NOW                ISO time to use as "now"
    WRAPPED_CONTACT_OVERRIDES  path of the manual contact names file
"""
import os
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


class WrappedError(Exception):
    """An expected problem, worded for the person running the tool: what is wrong and how to fix it."""


def _env_path(name, default):
    value = os.environ.get(name)
    return Path(value).expanduser() if value else default


# Paths
DEFAULT_CHAT_DB_PATH = Path.home() / "Library/Messages/chat.db"
CHAT_DB_PATH = _env_path("WRAPPED_DB", DEFAULT_CHAT_DB_PATH)
ADDRESSBOOK_PATH = _env_path("WRAPPED_ADDRESSBOOK", None)  # None = ask the Contacts app first
OUTPUT_DIR = _env_path("WRAPPED_OUTPUT_DIR", Path(__file__).resolve().parent / "output")
DATA_DIR = OUTPUT_DIR / "data"

# Optional manual contact fixes, applied before filtering. JSON object:
#   {"+15551234567": "Jane Doe", "someone@example.com": "Jane Doe", "Old Card Name": "New Name"}
# Keys are phone numbers / emails (any format) or an existing display name; values are display names.
# Mapping a second handle to an existing name merges the two threads. Personal data: keep it out of git.
CONTACT_OVERRIDES_PATH = _env_path(
    "WRAPPED_CONTACT_OVERRIDES", Path(__file__).resolve().parent / "contacts_overrides.json")


def _is_zone(name):
    try:
        ZoneInfo(name)
        return True
    except (KeyError, ValueError, OSError):  # ZoneInfoNotFoundError is a KeyError
        return False


def _local_zone():
    """This Mac's time zone name. A name, not an offset, so daylight saving is right all year."""
    asked = os.environ.get("WRAPPED_TIMEZONE")
    if asked:
        if not _is_zone(asked):
            raise SystemExit(f"WRAPPED_TIMEZONE={asked!r} is not a known time zone. "
                             "Use a name such as Europe/London or Asia/Kolkata.")
        return asked
    # /etc/localtime is a link to .../zoneinfo/<name>
    found = re.search(r'/zoneinfo[^/]*/(.+)$', os.path.realpath("/etc/localtime"))
    return found.group(1) if found and _is_zone(found.group(1)) else "UTC"


# Time zone used for hours, weekdays, dates and calendar years
TIMEZONE = _local_zone()


def now():
    """The current time in TIMEZONE (WRAPPED_NOW overrides it)."""
    zone = ZoneInfo(TIMEZONE)
    asked = os.environ.get("WRAPPED_NOW")
    if not asked:
        return datetime.now(zone)
    try:
        moment = datetime.fromisoformat(asked.strip().replace("Z", "+00:00"))
    except ValueError:
        raise WrappedError(f"WRAPPED_NOW={asked!r} is not a date. Use a form like 2026-12-31T18:00.")
    return moment.astimezone(zone) if moment.tzinfo else moment.replace(tzinfo=zone)


# Optional floor for extraction (None = keep everything). For a single year, run
# `./wrapped --year 2026` instead.
MIN_YEAR = None

# Your own handles are those used as destination_caller_id/account on at least this share of all
# messages; 1:1 chats with them (texting yourself) are excluded.
OWN_HANDLE_MIN_SHARE = 0.01

# Analysis thresholds
MIN_MESSAGES_FOR_TOP_CONTACT = 10
CONVERSATION_GAP_HOURS = 4  # Hours of silence before new conversation
# After a CONVERSATION_GAP_HOURS gap, answering the other person's last message is a reply, not a
# new conversation, unless the silence lasted at least this long.
CONVERSATION_REPLY_GAP_HOURS = 24
TOP_CONTACTS_COUNT = 15
# Minimum number of replies on each side before a response-time comparison is shown
MIN_RESPONSES_FOR_RESPONSE_STATS = 30

# People and groups to leave out, by the name the report would show, e.g. {"Jane Doe", "Book Club"}.
# You, businesses and unsaved short codes are already left out.
EXCLUDED_CONTACTS = set()

# Minimum scored (text-bearing) messages for per-contact sentiment
MIN_MESSAGES_FOR_SENTIMENT = 200

# A direct chat counts only when at least this share of it goes in each direction, which filters
# out notification-only senders
MIN_TWO_WAY_RATIO = 0.05
# A number or email that is not in Contacts needs this many messages in each direction as well
UNSAVED_MIN_EACH_WAY = 3
# Numbers with this many digits or fewer are short codes (2FA, alerts), not people, unless you saved them
SHORT_CODE_MAX_DIGITS = 6

# Boring phrases to exclude from phrase analysis
BORING_PHRASES = {
    # Greetings and closings
    "sounds good", "on my way", "be there", "see you", "got it",
    "ok", "okay", "yeah", "yep", "yea", "ya", "haha", "hahaha", "lol",
    "omg", "idk", "i know", "i think", "thank you", "thanks", "no problem",
    "good morning", "good night", "have a good", "talk to you",
    "let me know", "i will", "i can", "i don't", "do you", "are you",
    "what time", "how are", "i'm good", "that's good", "sounds great",
    "see you soon", "on the way", "almost there", "be right there",
    "i'm here", "where are", "what's up", "not much", "same here",
    # Filler phrases
    "i feel like", "trying to", "going to", "want to", "need to",
    "have to", "about it", "about that", "it was", "it is", "that is",
    "that was", "this is", "i was", "i am", "kind of", "sort of",
    "a lot", "a bit", "so much", "too much", "right now", "at least",
    "i mean", "you know", "i guess", "i just", "just like", "like that",
    "like this", "for the", "in the", "on the", "to the", "at the",
    "and the", "but the", "with the", "from the", "of the", "is the",
    "was the", "be like", "would be", "could be", "should be", "might be",
    "dont know", "didnt know", "im not", "im gonna", "im going",
    "thats so", "its so", "so good", "so bad", "so much", "so many",
    "to talk about", "talk about it", "think about it", "about this",
    "both of us", "one of us", "all of us", "any of us",
    "accept the invite", "gmail com", "yahoo com", "hotmail com",
}

# Boring single words to exclude
BORING_WORDS = {
    # Articles, prepositions, conjunctions
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "could",
    "should", "may", "might", "must", "shall", "can", "need", "dare",
    "ought", "used", "to", "of", "in", "for", "on", "with", "at", "by",
    "from", "as", "into", "through", "during", "before", "after",
    "above", "below", "between", "under", "again", "further", "then",
    "once", "here", "there", "when", "where", "why", "how", "all", "each",
    "few", "more", "most", "other", "some", "such", "no", "nor", "not",
    "only", "own", "same", "so", "than", "too", "very", "just", "i", "me",
    "my", "myself", "we", "our", "you", "your", "he", "him", "his", "she",
    "her", "it", "its", "they", "them", "their", "what", "which", "who",
    "this", "that", "these", "those", "am", "but", "if", "or", "because",
    "and", "up", "down", "out", "off", "over", "now", "get", "got", "like",
    # Common verbs
    "going", "go", "come", "back", "want", "know", "think", "see", "look",
    "make", "take", "give", "well", "also", "way", "even", "new", "any",
    "say", "said", "one", "two", "first", "last", "long", "great", "little",
    "right", "still", "find", "tell", "ask", "work", "seem", "feel",
    "try", "leave", "call", "keep", "let", "begin", "show", "hear",
    "play", "run", "move", "live", "believe", "bring", "happen", "write",
    "provide", "sit", "stand", "lose", "pay", "meet", "include", "continue",
    "set", "learn", "change", "lead", "understand", "watch", "follow",
    "stop", "create", "speak", "read", "allow", "add", "spend", "grow",
    "open", "walk", "win", "offer", "remember", "love", "consider", "appear",
    "buy", "wait", "serve", "die", "send", "expect", "build", "stay",
    "fall", "cut", "reach", "kill", "remain",
    # Casual/filler words and text speak
    "yeah", "yes", "no", "oh", "ok", "okay", "um", "uh", "ah", "haha", "lol",
    "gonna", "wanna", "gotta", "kinda", "sorta", "maybe", "probably",
    "really", "actually", "basically", "literally", "definitely", "absolutely",
    "totally", "completely", "exactly", "simply", "highly", "likely", "certainly",
    "usually", "always", "never", "sometimes", "often", "already",
    "honestly", "tbh", "idk", "bc", "tho", "rn", "omg", "lmao", "lmfao",
    "smh", "ngl", "imo", "imho", "btw", "fyi", "jk", "irl", "asap",
    "dont", "didnt", "cant", "couldnt", "wont", "wouldnt", "shouldnt",
    "don", "didn", "doesn", "hasn", "hadn", "isn", "aren", "wasn", "weren",
    "won", "wouldn", "couldn", "shouldn", "ll", "ve", "re", "em",
    "im", "ive", "youre", "youve", "hes", "shes", "theyre", "theyve",
    "thats", "whats", "hows", "whos", "wheres", "itll", "theyll", "youll",
    "feels", "sounds", "looks", "seems", "means", "goes", "comes", "gets",
    "makes", "takes", "gives", "puts", "says", "tells", "asks", "thinks",
    "knows", "wants", "needs", "tries", "starts", "keeps", "helps", "works",
    # More filler and casual expressions
    "ppl", "rly", "prob", "def", "obv", "sry", "thx", "plz", "pls", "ur",
    "cuz", "cus", "cos", "tht", "wht", "abt", "diff", "oops", "yay", "ooh",
    "ugh", "hmm", "hm", "mhm", "aww", "wow", "yikes", "damn", "dang", "gosh",
    "shit", "fuck", "crap", "hell", "god", "omfg", "wtf", "lmk", "hbu",
    "wbu", "gtg", "brb", "ttyl", "ily", "luv", "bday", "rip",
    "sorry", "thanks", "thank", "please", "hello", "hey", "hi", "bye",
    "sup", "yo", "dude", "bro", "sis", "fam", "babe", "hun",
    "cute", "nice", "cool", "awesome", "amazing", "sweet", "sick", "dope",
    "crazy", "insane", "wild", "weird", "random", "funny", "hilarious",
    "sad", "mad", "happy", "excited", "nervous", "scared", "tired", "bored",
    "busy", "free", "late", "early", "soon", "quick", "fast", "slow",
    "hard", "easy", "tough", "rough", "bad", "worse", "worst", "better", "best",
    "fun", "fair", "true", "false", "wrong", "guess", "bet", "hope",
    "loved", "liked", "hated", "forgot", "remembered", "realized", "noticed",
    "thought", "thinking", "feeling", "doing", "going", "coming", "getting",
    "trying", "talking", "saying", "asking", "telling", "looking", "seeing",
    "waiting", "checking", "working", "sleeping", "eating", "drinking",
    "half", "whole", "full", "empty", "couple", "few", "several",
    "just", "also", "even", "still", "already", "finally", "actually",
    "apparently", "obviously", "clearly", "basically", "essentially",
    "worries", "worry", "worried", "matters", "matter", "mattered",
    # Generic nouns
    "today", "tomorrow", "yesterday", "tonight", "morning", "night",
    "day", "week", "month", "year", "time", "thing", "things", "stuff",
    "lot", "bit", "much", "many", "people", "person", "man", "woman",
    "child", "world", "life", "hand", "part", "place", "case", "point",
    "government", "company", "number", "group", "problem", "fact",
    "something", "anything", "nothing", "everything", "someone", "anyone",
    "everyone", "way", "kind", "sort", "type", "sense", "idea", "reason",
    "good", "bad", "nice", "cool", "great", "fine", "sure", "real",
}



def make_output_dirs():
    """Create the output folders. They hold a readable copy of your messages, so other accounts on
    this Mac cannot open them."""
    for folder in (OUTPUT_DIR, DATA_DIR):
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)


try:
    make_output_dirs()
except OSError:
    pass  # main.py reports a folder that cannot be written
