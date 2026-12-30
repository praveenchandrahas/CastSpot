"""CastSpot: who's on screen, among a film's own cast.

    spot = CastSpot()                       # ~/.cache/castspot, InsightFace, TMDB from the environment
    spot.prepare("movie", 693134)           # the billed cast and a vector per portrait: once per film
    spot.who("frame.jpg", "movie", 693134)  # {"faces": [{"name", "character", "score", "box", "or"?}], ...}

Everything after `prepare` runs offline; frames never leave the computer."""
import json
import os
import time

import numpy as np

from . import naming
from .tmdb import TMDB

TOP = 3             # scores kept per face: enough for "A or B"


def home_dir():
    return os.path.expanduser(os.environ.get("CASTSPOT_HOME") or "~/.cache/castspot")


class CastSpot:
    def __init__(self, home=None, engine=None, tmdb=None):
        self.home = home or home_dir()
        self._engine, self.tmdb = engine, tmdb or TMDB()

    @property
    def engine(self):
        if self._engine is None:
            from .engine import InsightFace
            self._engine = InsightFace(root=os.path.join(self.home, "models"))
        return self._engine

    # ------------------------------------------------------------ the store
    def _film(self, kind, tid):
        return os.path.join(self.home, "films", f"{kind}-{int(tid)}.json")

    def _person(self, pid):
        return os.path.join(self.home, "people", f"{int(pid)}.npy")

    def cast_of(self, kind, tid):
        """The prepared cast of a film, or None."""
        try:
            with open(self._film(kind, tid)) as f:
                return json.load(f)["cast"]
        except (OSError, ValueError, KeyError):
            return None

    def gallery(self, pids):
        gal = {}
        for pid in pids:
            try:
                g = np.load(self._person(pid))
            except (OSError, ValueError):
                continue
            if len(g):
                gal[pid] = g.astype(np.float32)
        return gal

    # ------------------------------------------------------------ preparing a film
    def add_person(self, pid, portraits):
        """A vector for the largest face in each portrait; how many were found."""
        vecs = [v for v in (self.engine.portrait(p) for p in portraits) if v is not None]
        path = self._person(pid)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        np.save(path + ".part.npy", np.asarray(vecs, dtype=np.float32).reshape(-1, 512))
        os.replace(path + ".part.npy", path)
        return len(vecs)

    def prepare(self, kind, tid, progress=None, again=False):
        """Fetch the billed cast and their portraits from TMDB, and make each actor's vectors (once per actor, however
        many films they're in). Returns the cast, each with "faces": how many portraits had a usable face."""
        cast = self.tmdb.cast(kind, tid)
        for c in cast:
            if os.path.exists(self._person(c["id"])) and not again:
                c["faces"] = len(np.load(self._person(c["id"])))
            else:
                photos = self.tmdb.portraits(c["id"], os.path.join(self.home, "portraits", str(int(c["id"]))))
                c["faces"] = self.add_person(c["id"], photos)
            if progress:
                progress(c)
        path = self._film(kind, tid)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".part", "w") as f:
            json.dump({"kind": kind, "id": int(tid), "cast": cast, "at": int(time.time())}, f)
        os.replace(path + ".part", path)
        return cast

    # ------------------------------------------------------------ scoring
    @staticmethod
    def score(faces, gal, top=TOP):
        """Each face's best actors: [[person_id, score], ...], the score being the highest cosine similarity to any of
        that actor's portraits."""
        out = []
        for f in faces:
            sc = sorted(((float(np.max(g @ f["vec"])), pid) for pid, g in gal.items()), reverse=True)[:top]
            out.append({"box": f["box"], "det": f.get("det"), "best": [[pid, round(s, 4)] for s, pid in sc]})
        return out

    def _need(self, kind, tid):
        cast = self.cast_of(kind, tid)
        if cast is None:
            raise LookupError(f"{kind} {tid} isn't prepared: run `castspot prepare {kind} {tid}` first")
        return cast

    def who(self, image, kind, tid, name_at=naming.NAME_AT, close=naming.CLOSE):
        """Who's on screen in one frame."""
        cast = self._need(kind, tid)
        t0 = time.time()
        faces = self.score(self.engine.faces(image), self.gallery([c["id"] for c in cast]))
        named, unnamed = naming.name_faces(faces, cast, name_at, close)
        return {"faces": named, "unnamed": unnamed, "found": len(faces), "secs": round(time.time() - t0, 3),
                "caption": naming.caption(named, unnamed), "scores": faces}

    def follow(self, images, kind, tid, pid, min_h=24, follow_at=naming.FOLLOW_AT, close=naming.CLOSE):
        """Where one actor is, across many frames (thumbnails, say): per image, their face's box and score, or None."""
        cast = self._need(kind, tid)
        if pid not in {c["id"] for c in cast}:
            raise LookupError(f"person {pid} isn't in the billed cast of {kind} {tid}")
        gal = self.gallery([c["id"] for c in cast])
        out = []
        for image in images:
            hit = None
            try:
                faces = self.score(self.engine.faces(image, min_h=min_h), gal)
            except ValueError:
                faces = []
            for f in faces:
                if naming.is_person(f, pid, follow_at, close) and (hit is None or f["best"][0][1] > hit["score"]):
                    hit = {"box": f["box"], "score": f["best"][0][1]}
            out.append(hit)
        return out

    # ------------------------------------------------------------ measuring
    def evaluate(self, kind, tid, name_at=naming.NAME_AT, close=naming.CLOSE):
        """Leave-one-out on the portraits: each portrait in turn is taken out of its actor's gallery and named among
        the film's cast. A check of the method on a film without labelling any frames; portraits are easier than
        frames (frontal, well lit), so read it as an upper bound."""
        cast = self._need(kind, tid)
        gal = self.gallery([c["id"] for c in cast])
        names = {c["id"]: c["name"] for c in cast}
        total = right = ties = unnamed = 0
        wrong = []
        for pid, g in gal.items():
            if len(g) < 2:
                continue
            for i in range(len(g)):
                held = dict(gal)
                held[pid] = np.delete(g, i, axis=0)
                face = self.score([{"box": [0, 0, 0, 0], "vec": g[i]}], held)[0]
                named, _ = naming.name_faces([face], cast, name_at, close)
                total += 1
                if not named:
                    unnamed += 1
                elif named[0]["id"] == pid:
                    right += 1
                    ties += bool(named[0].get("or"))
                elif named[0].get("or", {}).get("id") == pid:
                    ties += 1
                    wrong.append({"portrait_of": names[pid], "named": f"{named[0]['name']} or {names[pid]}"})
                else:
                    wrong.append({"portrait_of": names[pid], "named": named[0]["name"], "score": named[0]["score"]})
        return {"portraits": total, "right": right, "with_or": ties, "unnamed": unnamed, "wrong": wrong,
                "people": sum(1 for g in gal.values() if len(g) >= 2)}
