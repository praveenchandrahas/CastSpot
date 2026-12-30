"""The cast and their portraits, from TMDB. Standard library only.

Needs a TMDB API key (TMDB_API_KEY, a v3 key) or read access token (TMDB_READ_TOKEN). Only the cast list and portraits
are fetched; no frame is ever sent anywhere."""
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.themoviedb.org/3"
IMAGES = "https://image.tmdb.org/t/p/h632"
UA = "CastSpot (+https://github.com/praveenchandrahas/CastSpot)"
SAFE = re.compile(r"^/[A-Za-z0-9_-]+\.(jpg|jpeg|png)$")
CAST = 15           # the billed cast looked at; further down the list people are rarely on screen long
PORTRAITS = 8
TRIES = 4           # a request is made this many times before a dropped connection, a 429 or a 5xx is given up on


class TMDBError(OSError):
    pass


class TMDB:
    def __init__(self, key=None, token=None, opener=None):
        self.key = key if key is not None else os.environ.get("TMDB_API_KEY", "")
        self.token = token if token is not None else os.environ.get("TMDB_READ_TOKEN", "")
        self.open = opener or urllib.request.urlopen
        self.sleep = time.sleep

    def fetch(self, req, read):
        """read(response) for the request, asked again (after 1, 2, 4 s) when the connection drops or TMDB answers
        429 or 5xx. Preparing a film makes over a hundred requests, and one reset mustn't lose the lot."""
        for n in range(TRIES):
            try:
                with self.open(req, timeout=30) as r:
                    return read(r)
            except urllib.error.HTTPError as e:
                if (e.code != 429 and e.code < 500) or n == TRIES - 1:
                    raise
            except (urllib.error.URLError, ConnectionError, TimeoutError):
                if n == TRIES - 1:
                    raise
            self.sleep(2 ** n)

    def get(self, path, **params):
        if not (self.key or self.token):
            raise TMDBError("set TMDB_API_KEY or TMDB_READ_TOKEN (https://www.themoviedb.org/settings/api)")
        if self.key:
            params["api_key"] = self.key
        headers = {"User-Agent": UA, "Accept": "application/json"}
        if self.token and not self.key:
            headers["Authorization"] = "Bearer " + self.token
        url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
        try:
            return self.fetch(urllib.request.Request(url, headers=headers), json.load)
        except OSError as e:
            raise TMDBError(f"TMDB {path}: {e}") from None

    def search(self, title, year=None, kind="movie"):
        """[(id, title, year)] best first."""
        params = {"query": title}
        if year:
            params["year" if kind == "movie" else "first_air_date_year"] = int(year)
        j = self.get(f"/search/{kind}", **params)
        out = []
        for r in j.get("results") or []:
            date = r.get("release_date") or r.get("first_air_date") or ""
            out.append((r["id"], r.get("title") or r.get("name"), int(date[:4]) if date[:4].isdigit() else None))
        return out

    def cast(self, kind, tid, top=CAST):
        """The billed cast: [{"id", "name", "character", "profile_path"}], in billing order, voice-only parts left out
        (a voice is never on screen). kind is "movie" or "tv" (a series' cast across all its episodes)."""
        if kind == "tv":
            people = self.get(f"/tv/{int(tid)}/aggregate_credits").get("cast") or []
            for p in people:
                roles = p.get("roles") or []
                p["character"] = roles[0].get("character") if roles else ""
        else:
            people = self.get(f"/movie/{int(tid)}/credits").get("cast") or []
        out = []
        for c in sorted(people, key=lambda c: c.get("order", 999)):
            role = (c.get("character") or "").strip()
            if not c.get("id") or "(voice)" in role.lower():
                continue
            out.append({"id": c["id"], "name": c.get("name"), "character": role, "profile_path": c.get("profile_path")})
            if len(out) >= top:
                break
        return out

    def portraits(self, pid, folder, n=PORTRAITS):
        """Download up to n of the person's TMDB portraits (most voted first) into folder; their paths."""
        profiles = self.get(f"/person/{int(pid)}/images").get("profiles") or []
        profiles = sorted(profiles, key=lambda p: -(p.get("vote_count") or 0))[:n]
        os.makedirs(folder, exist_ok=True)
        got = []
        for p in profiles:
            fp = p.get("file_path") or ""
            if not SAFE.match(fp):
                continue
            dest = os.path.join(folder, fp.lstrip("/"))
            if not os.path.exists(dest):
                try:
                    data = self.fetch(urllib.request.Request(IMAGES + fp, headers={"User-Agent": UA}), lambda r: r.read(10_000_000))
                    with open(dest + ".part", "wb") as f:
                        f.write(data)
                    os.replace(dest + ".part", dest)
                except OSError:
                    continue
            got.append(dest)
        return got
