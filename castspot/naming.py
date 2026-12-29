"""The rules that turn similarity scores into names. Standard library only.

A face is scored against every billed cast member of the film it comes from, as the highest cosine similarity between
the face and any of that actor's portraits. Because the candidates are a film's cast (about fifteen people) rather than
everyone, a plain threshold works: a face scoring NAME_AT or more against an actor is named. When two actors score
within CLOSE of each other, both are given ("A or B"): twins and siblings are often cast together."""

NAME_AT = 0.35      # in tests on three films, no face scored above 0.24 against another film's cast
CLOSE = 0.05
FOLLOW_AT = 0.40    # finding one actor in many small frames: stricter, since a miss costs less than a wrong hit


def name_faces(faces, cast, name_at=NAME_AT, close=CLOSE):
    """faces: [{"box": [x1, y1, x2, y2], "best": [[person_id, score], ...] best first}]; cast: [{"id", "name",
    "character"}]. Returns (named, unnamed): one entry per actor, at their best face, left to right, and how many faces
    weren't named."""
    by = {c["id"]: c for c in cast}
    named, unnamed = [], 0
    for f in faces:
        best = [(pid, s) for pid, s in f.get("best") or [] if pid in by]
        if not best or best[0][1] < name_at:
            unnamed += 1
            continue
        pid, s = best[0]
        c = by[pid]
        one = {"id": pid, "name": c.get("name"), "character": c.get("character"), "score": round(float(s), 3), "box": f.get("box")}
        if len(best) > 1 and best[1][1] >= name_at and s - best[1][1] < close:
            other = by[best[1][0]]
            one["or"] = {"id": other["id"], "name": other.get("name"), "character": other.get("character")}
        named.append(one)
    seen, uniq = set(), []
    for o in sorted(named, key=lambda o: -o["score"]):
        if o["id"] not in seen:
            seen.add(o["id"])
            uniq.append(o)
    uniq.sort(key=lambda o: (o["box"] or [0])[0])
    return uniq, unnamed


def is_person(face, pid, follow_at=FOLLOW_AT, close=CLOSE):
    """Is this face the given actor, for following one actor through many frames? Their score must be the best, at
    follow_at or more, with nobody else in the cast within `close`."""
    best = face.get("best") or []
    if not best or best[0][0] != pid or best[0][1] < follow_at:
        return False
    return not (len(best) > 1 and best[0][1] - best[1][1] < close)


def caption(named, unnamed=0):
    """One line for a player's on-screen message."""
    if not named:
        return "On screen: no one from the cast" + (" that can be told" if unnamed else "")
    who = [f"{n['name']}{' or ' + n['or']['name'] if n.get('or') else ''}{' (' + n['character'] + ')' if n.get('character') else ''}"
           for n in named]
    return "On screen: " + " · ".join(who)
