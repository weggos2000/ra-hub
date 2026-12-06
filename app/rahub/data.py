"""RetroAchievements Web API client and the app's data store."""
import hashlib
import json
import os
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

API = "https://retroachievements.org/API/"
MEDIA = "https://media.retroachievements.org"
UA = "RAHub/0.9.1 (CrossMix handheld app)"


# App-wide display preferences the data helpers need (set by the app from settings).
PREFS = {"hardcore_only": False}


class RAError(Exception):
    pass


def ach_unlocked(a):
    """Is this achievement unlocked, given the hardcore-only preference?"""
    if "DateAwarded" in a:  # entries from recent-unlock lists are always unlocked
        if PREFS["hardcore_only"]:
            return bool(int(a.get("HardcoreAchieved") or a.get("HardcoreMode") or 0))
        return True
    # a game's achievement list: the API leaves the date fields out when it's locked
    if PREFS["hardcore_only"]:
        return bool(a.get("DateEarnedHardcore"))
    return bool(a.get("DateEarnedHardcore") or a.get("DateEarned"))


def unlock_info(a):
    """(date, hardcore) for an unlocked achievement, honouring hardcore-only."""
    if a.get("DateEarnedHardcore"):
        return a["DateEarnedHardcore"], True
    if PREFS["hardcore_only"]:
        hard = bool(int(a.get("HardcoreAchieved") or a.get("HardcoreMode") or 0))
        return (a.get("DateAwarded"), True) if hard else (None, False)
    when = a.get("DateEarned") or a.get("DateAwarded")
    hard = bool(int(a.get("HardcoreAchieved") or a.get("HardcoreMode") or 0))
    return when, hard


def progress_numbers(p):
    """(unlocked, total) from a completion-progress or game-info entry."""
    total = int(p.get("MaxPossible") or p.get("NumAchievements") or p.get("NumPossibleAchievements")
                or p.get("AchievementsTotal") or 0)
    if PREFS["hardcore_only"]:
        got = p.get("NumAwardedHardcore", p.get("NumAwardedToUserHardcore", p.get("NumAchievedHardcore")))
    else:
        got = p.get("NumAwarded", p.get("NumAwardedToUser", p.get("NumAchieved")))
    return int(got or 0), total


def award_visible(kind):
    """Softcore awards are hidden in hardcore-only mode."""
    if not kind:
        return None
    if PREFS["hardcore_only"] and kind in ("completed", "beaten-softcore"):
        return None
    return kind


class Client:
    def __init__(self, user, key, cache_dir, cafile=None):
        self.user = user
        self.key = key
        self.cache_dir = cache_dir
        os.makedirs(cache_dir, exist_ok=True)
        if cafile and os.path.exists(cafile):
            self.ctx = ssl.create_default_context(cafile=cafile)
        else:
            self.ctx = ssl.create_default_context()

    def _get(self, url, timeout=20):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout, context=self.ctx) as resp:
            return resp.read()

    def _cache_file(self, endpoint, params):
        h = hashlib.sha1(json.dumps([endpoint, sorted(params.items())]).encode()).hexdigest()[:16]
        return os.path.join(self.cache_dir, endpoint + "-" + h + ".json")

    def call(self, endpoint, **params):
        q = dict(params, y=self.key)
        url = API + endpoint + ".php?" + urllib.parse.urlencode(q)
        for attempt in range(4):
            try:
                raw = self._get(url)
                data = json.loads(raw)
                break
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt < 3:  # rate limited: back off and retry
                    time.sleep(2.0 * (attempt + 1))
                    continue
                raise RAError("%s: %s" % (endpoint, e))
            except Exception as e:
                raise RAError("%s: %s" % (endpoint, e))
        if isinstance(data, dict) and data.get("Error"):
            raise RAError(str(data["Error"]))
        with open(self._cache_file(endpoint, params), "w") as f:
            json.dump(data, f)
        return data

    def cached(self, endpoint, **params):
        try:
            with open(self._cache_file(endpoint, params)) as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def media(self, path):
        return self._get(MEDIA + path, timeout=30)


def parse_time(s):
    """RA timestamps are UTC, either 'YYYY-MM-DD HH:MM:SS' or ISO 8601."""
    if not s:
        return None
    try:
        if "T" in s:
            return datetime.fromisoformat(s.replace("Z", "+00:00"))
        return datetime.strptime(s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def ago(s):
    t = parse_time(s)
    if not t:
        return ""
    secs = (datetime.now(timezone.utc) - t).total_seconds()
    if secs < 90:
        return "just now"
    if secs < 3600:
        return "%dm ago" % (secs // 60)
    if secs < 86400:
        return "%dh ago" % (secs // 3600)
    if secs < 86400 * 30:
        return "%dd ago" % (secs // 86400)
    return t.astimezone().strftime("%d %b %Y")


def nice_date(s):
    t = parse_time(s)
    return t.astimezone().strftime("%d %b %Y") if t else ""


def userpic(name):
    return "/UserPic/%s.png" % name


def badge(name, locked=False):
    return "/Badge/%s%s.png" % (name, "_lock" if locked else "")


class Store:
    """Holds everything the screens show. Loading runs in background threads;
    screens just read the attributes and redraw."""

    def __init__(self, client, local_friends=(), local_wtp=()):
        self.c = client
        self.user = client.user
        self.local_friends = list(local_friends)  # people added in RA Hub only (the API can't follow)
        self.followers = None       # GetUsersFollowingMe results, loaded on demand
        self.local_wtp = [dict(e, Local=True) for e in local_wtp]  # Want to Play entries kept in RA Hub only
        self.extra = {}             # key -> API result for the extra screens (stats, leaderboards, ...)
        self.extra_err = {}
        self.summary = None
        self.progress = []
        self.awards = None
        self.friends = []          # list of dicts from GetUsersIFollow
        self.friend_summaries = {}  # name -> summary
        self.games = {}             # (game id, user) -> GetGameInfoAndUserProgress
        self.loading = set()
        self.error = None
        self.updated = None
        self.version = 0
        self.offline = False
        self._lock = threading.Lock()
        self._load_cached()

    # ----- cached data for instant start -----
    def _load_cached(self):
        u = self.user
        self.summary = self.c.cached("API_GetUserSummary", u=u, g=12, a=20)
        p = self.c.cached("API_GetUserCompletionProgress", u=u, c=500)
        self.progress = (p or {}).get("Results", [])
        self.awards = self.c.cached("API_GetUserAwards", u=u)
        f = self.c.cached("API_GetUsersIFollow", count=100)
        self.friends = self._with_local((f or {}).get("Results", []))
        for fr in self.friends:
            s = self.c.cached("API_GetUserSummary", u=fr["User"], g=6, a=10)
            if s:
                self.friend_summaries[fr["User"]] = s

    def _with_local(self, followed):
        """Followed people plus RA Hub-only friends (skipping anyone you already follow on RA)."""
        names = {f["User"].lower() for f in followed}
        out = list(followed)
        for name in self.local_friends:
            if name.lower() not in names:
                s = self.friend_summaries.get(name) or {}
                out.append({"User": name, "Points": s.get("TotalPoints", 0),
                            "PointsSoftcore": s.get("TotalSoftcorePoints", 0), "IsFollowingMe": False,
                            "Local": True})
        return out

    def follows_on_ra(self, name):
        return any(f["User"].lower() == name.lower() and not f.get("Local") for f in self.friends)

    def is_friend(self, name):
        return any(f["User"].lower() == name.lower() for f in self.friends)

    def add_local(self, name):
        if name.lower() not in (n.lower() for n in self.local_friends):
            self.local_friends.append(name)
        self.friends = self._with_local([f for f in self.friends if not f.get("Local")])
        self._bump()
        if not self.offline:
            def fn():
                self.friend_summaries[name] = self.c.call("API_GetUserSummary", u=name, g=6, a=10)
                self.friends = self._with_local([f for f in self.friends if not f.get("Local")])
            self._run("friend-" + name, fn)

    def remove_local(self, name):
        self.local_friends = [n for n in self.local_friends if n.lower() != name.lower()]
        self.friends = self._with_local([f for f in self.friends if not f.get("Local")])
        self._bump()

    def lookup_user(self, name, done):
        """Look someone up by username in the background; done(profile or None, error or None)."""
        def job():
            try:
                done(self.c.call("API_GetUserProfile", u=name), None)
            except RAError as e:
                done(None, "No user called \"%s\"" % name if "422" in str(e) or "404" in str(e) else str(e))
            except Exception as e:
                done(None, str(e))
            self._bump()
        threading.Thread(target=job, daemon=True).start()

    def fetch(self, key, endpoint, empty_if_missing=False, **params):
        """Cached result right away (or None), refreshed once per session in the background.
        empty_if_missing: a 422/404 means "nothing there" (e.g. no leaderboard entries), not an error."""
        if key not in self.extra:
            self.extra[key] = self.c.cached(endpoint, **params)
            if not self.offline:
                def fn():
                    try:
                        self.extra[key] = self.c.call(endpoint, **params)
                        self.extra_err.pop(key, None)
                    except RAError as e:
                        if empty_if_missing and ("422" in str(e) or "404" in str(e)):
                            self.extra[key] = {"Count": 0, "Total": 0, "Results": []}
                        else:
                            print("fetch failed", key, e, flush=True)
                            self.extra_err[key] = str(e)
                self._run("x-%r" % (key,), fn)
        return self.extra[key]

    def fetching(self, key):
        return ("x-%r" % (key,)) in self.loading

    # ----- extras -----
    def aotw(self):
        return self.fetch("aotw", "API_GetAchievementOfTheWeek")

    def earned(self):
        """Every achievement you've unlocked, newest first (hardcore-only setting respected)."""
        data = self.fetch("earned", "API_GetAchievementsEarnedBetween", u=self.user, f=0, t=2000000000)
        if data is None:
            return None
        out = []
        for e in data if isinstance(data, list) else []:
            if PREFS["hardcore_only"] and not e.get("HardcoreMode"):
                continue
            out.append({"ID": e.get("AchievementID"), "Title": e.get("Title"), "Description": e.get("Description"),
                        "Points": e.get("Points"), "TrueRatio": e.get("TrueRatio"), "BadgeName": e.get("BadgeName"),
                        "GameID": e.get("GameID"), "GameTitle": e.get("GameTitle"), "GameIcon": e.get("GameIcon"),
                        "ConsoleName": e.get("ConsoleName"), "DateAwarded": e.get("Date"),
                        "HardcoreAchieved": e.get("HardcoreMode"), "Type": e.get("Type")})
        out.sort(key=lambda a: a["DateAwarded"] or "", reverse=True)
        return out

    def want_to_play(self):
        """Your RA Want to Play list plus games added in RA Hub (None while the RA list loads)."""
        d = self.fetch("wtp", "API_GetUserWantToPlayList", u=self.user, c=500)
        if d is None and not self.local_wtp:
            return None
        ra = (d or {}).get("Results", [])
        ids = {int(e.get("ID") or 0) for e in ra}
        return ra + [e for e in self.local_wtp if int(e["ID"]) not in ids]

    def wtp_state(self, gid):
        """'ra' if the game is on your RA list, 'local' if only in RA Hub, else None."""
        gid = int(gid)
        d = self.extra.get("wtp") or {}
        if any(int(e.get("ID") or 0) == gid for e in d.get("Results", [])):
            return "ra"
        if any(int(e["ID"]) == gid for e in self.local_wtp):
            return "local"
        return None

    def add_wtp(self, entry):
        if self.wtp_state(entry["ID"]) is None:
            self.local_wtp.append(dict(entry, Local=True))
            self._bump()

    def remove_wtp(self, gid):
        self.local_wtp = [e for e in self.local_wtp if int(e["ID"]) != int(gid)]
        self._bump()

    def consoles(self):
        d = self.fetch("consoles", "API_GetConsoleIDs", a=1, g=1)
        return None if d is None else sorted(d, key=lambda c: c.get("Name", "").lower())

    def game_list(self, console_id):
        return self.fetch(("gamelist", int(console_id)), "API_GetGameList", i=int(console_id), f=1)

    def friend_progress(self, name):
        d = self.fetch(("progress", name), "API_GetUserCompletionProgress", u=name, c=500)
        return None if d is None else d.get("Results", [])

    def game_leaderboards(self, gid):
        d = self.fetch(("lbs", gid), "API_GetGameLeaderboards", i=gid, c=500)
        return None if d is None else d.get("Results", [])

    def my_game_leaderboards(self, gid):
        d = self.fetch(("mylbs", gid), "API_GetUserGameLeaderboards", empty_if_missing=True, i=gid, u=self.user,
                       c=500)
        return None if d is None else {r["ID"]: r.get("UserEntry") for r in d.get("Results", [])}

    def leaderboard_entries(self, lbid):
        return self.fetch(("lb", lbid), "API_GetLeaderboardEntries", i=lbid, c=100)

    def load_followers(self):
        if self.followers is None:
            self.followers = (self.c.cached("API_GetUsersFollowingMe", c=100) or {}).get("Results")
        if self.offline:
            return

        def fn():
            self.followers = self.c.call("API_GetUsersFollowingMe", c=100).get("Results", [])
        self._run("followers", fn)

    def _bump(self):
        self.version += 1

    def _run(self, name, fn):
        def job():
            try:
                fn()
                self.error = None
            except Exception as e:
                print("load failed:", name, e, flush=True)
                self.error = str(e)
            finally:
                self.loading.discard(name)
                self._bump()
        if name in self.loading:
            return
        self.loading.add(name)
        threading.Thread(target=job, daemon=True).start()

    # ----- loaders -----
    def refresh(self):
        u = self.user

        def me():
            self.summary = self.c.call("API_GetUserSummary", u=u, g=12, a=20)
            self._bump()
            self.progress = self.c.call("API_GetUserCompletionProgress", u=u, c=500).get("Results", [])
            self._bump()
            self.awards = self.c.call("API_GetUserAwards", u=u)
            self.updated = time.time()

        def friends():
            self.friends = self._with_local(self.c.call("API_GetUsersIFollow", count=100).get("Results", []))
            self._bump()
            for fr in list(self.friends):
                time.sleep(0.4)  # stay well under RA's rate limit
                try:
                    self.friend_summaries[fr["User"]] = self.c.call("API_GetUserSummary", u=fr["User"], g=6, a=10)
                    self._bump()
                except Exception as e:
                    print("friend failed", fr["User"], e, flush=True)
            # local friends' points come from their summaries, so rebuild once those are in
            self.friends = self._with_local([f for f in self.friends if not f.get("Local")])

        self.extra.clear()  # extra screens re-fetch what they show
        self._run("me", me)
        self._run("friends", friends)

    def game(self, game_id, user=None):
        return self.games.get((int(game_id), user or self.user))

    def load_game(self, game_id, user=None, force=False):
        gid, user = int(game_id), user or self.user
        key = (gid, user)
        if key in self.games and not force:
            return
        cached = self.c.cached("API_GetGameInfoAndUserProgress", g=gid, u=user, a=1)
        if cached and key not in self.games:
            self.games[key] = cached
        if self.offline:
            return

        def fn():
            self.games[key] = self.c.call("API_GetGameInfoAndUserProgress", g=gid, u=user, a=1)
        self._run("game%d-%s" % (gid, user), fn)

    def busy(self):
        return bool(self.loading)

    # ----- derived views -----
    def recent_unlocks(self, summary=None):
        s = summary if summary is not None else self.summary
        out = []
        ra = (s or {}).get("RecentAchievements") or {}
        if isinstance(ra, dict):
            for game in ra.values():
                if isinstance(game, dict):
                    out.extend(game.values())
        if PREFS["hardcore_only"]:
            out = [a for a in out if int(a.get("HardcoreAchieved") or a.get("HardcoreMode") or 0)]
        out.sort(key=lambda a: a.get("DateAwarded") or "", reverse=True)
        return out

    def recent_games(self, summary=None):
        s = summary if summary is not None else self.summary
        return list((s or {}).get("RecentlyPlayed") or [])

    def game_progress(self, game_id):
        for p in self.progress:
            if int(p.get("GameID", -1)) == int(game_id):
                return p
        return None

    def game_icon(self, game_id):
        """A game's icon path from anything we already have (unlock lists don't include it)."""
        gid = int(game_id or 0)
        for g in self.recent_games():
            if int(g.get("GameID") or 0) == gid and g.get("ImageIcon"):
                return g["ImageIcon"]
        p = self.game_progress(gid)
        if p and p.get("ImageIcon"):
            return p["ImageIcon"]
        for key, info in list(self.games.items()):
            if key[0] == gid and info.get("ImageIcon"):
                return info["ImageIcon"]
        return None

    def award_for(self, game_id):
        """Best award on a game: 'mastered', 'completed', 'beaten-hardcore', 'beaten-softcore' or None."""
        p = self.game_progress(game_id)
        return award_visible((p or {}).get("HighestAwardKind"))

    def counts(self):
        a = self.awards or {}
        hc = PREFS["hardcore_only"]
        return {
            "mastered": a.get("MasteryAwardsCount", 0) or 0,
            "completed": 0 if hc else (a.get("CompletionAwardsCount", 0) or 0),
            "beaten": (a.get("BeatenHardcoreAwardsCount", 0) or 0) + (0 if hc else (a.get("BeatenSoftcoreAwardsCount", 0) or 0)),
            "games": len(self.progress),
        }

    def friend_online(self, name):
        s = self.friend_summaries.get(name) or {}
        if s.get("Status") == "Online":
            return True
        t = parse_time(s.get("RichPresenceMsgDate"))
        return bool(t and (datetime.now(timezone.utc) - t).total_seconds() < 600)


def check_account(user, key, cafile=None, timeout=15):
    """Try the credentials against the API. Returns (ok, message, profile)."""
    if not user or not key:
        return False, "Enter your username and Web API key", None
    if cafile and os.path.exists(cafile):
        ctx = ssl.create_default_context(cafile=cafile)
    else:
        ctx = ssl.create_default_context()
    url = API + "API_GetUserProfile.php?" + urllib.parse.urlencode({"u": user, "y": key})
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            data = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return False, "That Web API key was not accepted", None
        if e.code == 404:
            return False, "No RetroAchievements user called %s" % user, None
        return False, "RetroAchievements answered %d, try again" % e.code, None
    except Exception as e:
        return False, "Can't reach RetroAchievements (%s)" % e.__class__.__name__, None
    if not isinstance(data, dict) or not data.get("User"):
        return False, "No RetroAchievements user called %s" % user, None
    return True, "Signed in as %s" % data["User"], data


def retroarch_username():
    """The RA username RetroArch is signed in with, if any (to pre-fill the login)."""
    for path in ("/mnt/SDCARD/RetroArch/.retroarch/retroarch.cfg", "/mnt/SDCARD/RetroArch/retroarch.cfg",
                 os.path.expanduser("~/.config/retroarch/retroarch.cfg")):
        try:
            with open(path) as f:
                for line in f:
                    if line.startswith("cheevos_username"):
                        v = line.split("=", 1)[1].strip().strip('"')
                        if v:
                            return v
        except OSError:
            continue
    return ""
