"""castspot's command line.

  castspot find "Terminator 2" --year 1991          find a film's TMDB id
  castspot prepare movie 280                        fetch its cast and portraits, make the vectors (once)
  castspot who movie 280 frame.jpg [--json]         who's on screen in a frame
  castspot follow movie 280 2713 thumbs/*.jpg       where one actor (TMDB person id) is, across frames
  castspot eval movie 280                           leave-one-out check on the cast's portraits
  castspot serve                                    JSON lines on stdin/stdout, for a player or a media app
"""
import argparse
import json
import select
import sys

from . import __version__


def _spot(args):
    from .core import Castspot
    return Castspot(home=args.home)


def _kind(s):
    s = s.lower()
    if s in ("movie", "film"):
        return "movie"
    if s in ("tv", "series", "show"):
        return "tv"
    raise argparse.ArgumentTypeError("movie or tv")


def cmd_find(args):
    from .tmdb import TMDB
    for tid, title, year in TMDB().search(args.title, args.year, args.kind)[:10]:
        print(f"{args.kind} {tid}\t{title}{f' ({year})' if year else ''}")


def cmd_prepare(args):
    spot = _spot(args)

    def say(c):
        print(f"  {c['name']}{' as ' + c['character'] if c.get('character') else ''}: {c['faces']} portrait faces", file=sys.stderr)
    cast = spot.prepare(args.kind, args.id, progress=say, again=args.again)
    print(f"{args.kind} {args.id}: {len(cast)} cast members ready" + ("" if all(c["faces"] for c in cast)
          else f" ({sum(1 for c in cast if not c['faces'])} without a usable portrait can't be named)"))


def cmd_who(args):
    r = _spot(args).who(args.image, args.kind, args.id, args.name_at, args.close)
    if args.json:
        if not args.scores:
            r.pop("scores", None)
        print(json.dumps(r, indent=2))
    else:
        print(r["caption"])
        print(f"({r['found']} faces found, {r['unnamed']} not named, {r['secs']} s)", file=sys.stderr)


def cmd_follow(args):
    hits = _spot(args).follow(args.images, args.kind, args.id, args.person, min_h=args.min_h)
    for path, h in zip(args.images, hits):
        if h or args.all:
            print(f"{path}\t{'%.3f' % h['score'] if h else '-'}\t{h['box'] if h else ''}")
    print(f"{sum(1 for h in hits if h)} of {len(hits)} frames", file=sys.stderr)


def cmd_eval(args):
    r = _spot(args).evaluate(args.kind, args.id)
    if args.json:
        print(json.dumps(r, indent=2))
        return
    print(f"{r['right']} of {r['portraits']} portraits named right ({r['people']} people with 2+ portraits); "
          f"{r['unnamed']} not named; {r['with_or']} given as 'A or B'")
    for w in r["wrong"]:
        print(f"  a portrait of {w['portrait_of']} was named {w['named']}")


def cmd_serve(args):
    """One JSON object per line in, one per line out. Ops: hello, prepare, who, follow. Leaves after --idle seconds
    without a request, so the models' memory (about 700 MB) isn't held."""
    out = sys.stdout
    spot = _spot(args)
    ops = {
        "hello": lambda r: {"version": __version__},
        "prepare": lambda r: {"cast": spot.prepare(r.get("kind", "movie"), r["id"])},
        "who": lambda r: spot.who(r["image"], r.get("kind", "movie"), r["id"]),
        "follow": lambda r: {"hits": spot.follow(r["images"], r.get("kind", "movie"), r["id"], r["person"], min_h=r.get("min_h", 24))},
    }
    while True:
        ready, _, _ = select.select([sys.stdin], [], [], args.idle)
        if not ready:
            return
        line = sys.stdin.readline()
        if not line:
            return
        try:
            req = json.loads(line)
            res = dict(ops[req["op"]](req), ok=True)
        except Exception as e:          # one bad request is answered, not fatal
            res = {"ok": False, "error": f"{type(e).__name__}: {e}"[:300]}
        out.write(json.dumps(res, default=float) + "\n")
        out.flush()


def main(argv=None):
    from .naming import CLOSE, NAME_AT
    p = argparse.ArgumentParser(prog="castspot", description="Name the actors in a film frame, among that film's own cast.")
    p.add_argument("--home", help="where portraits, vectors and casts are kept (default ~/.cache/castspot, or $CASTSPOT_HOME)")
    p.add_argument("--version", action="version", version=f"castspot {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("find", help="find a film's or series' TMDB id")
    s.add_argument("title")
    s.add_argument("--year", type=int)
    s.add_argument("--kind", type=_kind, default="movie")
    s.set_defaults(fn=cmd_find)

    s = sub.add_parser("prepare", help="fetch a film's cast and portraits and make the vectors")
    s.add_argument("kind", type=_kind)
    s.add_argument("id", type=int)
    s.add_argument("--again", action="store_true", help="redo actors already done")
    s.set_defaults(fn=cmd_prepare)

    s = sub.add_parser("who", help="who's on screen in a frame")
    s.add_argument("kind", type=_kind)
    s.add_argument("id", type=int)
    s.add_argument("image")
    s.add_argument("--json", action="store_true")
    s.add_argument("--scores", action="store_true", help="with --json: every face's best scores too")
    s.add_argument("--name-at", type=float, default=NAME_AT)
    s.add_argument("--close", type=float, default=CLOSE)
    s.set_defaults(fn=cmd_who)

    s = sub.add_parser("follow", help="where one actor is, across many frames")
    s.add_argument("kind", type=_kind)
    s.add_argument("id", type=int)
    s.add_argument("person", type=int, help="the actor's TMDB person id")
    s.add_argument("images", nargs="+")
    s.add_argument("--min-h", type=int, default=24, help="smallest face height in pixels (default 24, for thumbnails)")
    s.add_argument("--all", action="store_true", help="list frames without them too")
    s.set_defaults(fn=cmd_follow)

    s = sub.add_parser("eval", help="leave-one-out check on the cast's portraits")
    s.add_argument("kind", type=_kind)
    s.add_argument("id", type=int)
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_eval)

    s = sub.add_parser("serve", help="answer JSON lines on stdin")
    s.add_argument("--idle", type=float, default=300.0, help="leave after this many seconds without a request")
    s.set_defaults(fn=cmd_serve)

    args = p.parse_args(argv)
    try:
        args.fn(args)
    except (LookupError, ValueError, OSError) as e:
        print(f"castspot: {e}", file=sys.stderr)
        return 1
    except ImportError as e:
        print(f"castspot: {e}. The face models need the extra: pip install 'castspot[insightface]'", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
