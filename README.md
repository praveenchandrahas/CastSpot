# CastSpot

**Name the actors in a film frame by matching faces only against that film's own billed cast.**

Pause a film, hand CastSpot the frame and the film's TMDB id, and it tells you who's on screen:

```
$ castspot who movie 280 frame.jpg
On screen: Linda Hamilton (Sarah Connor) · Edward Furlong (John Connor)
```

It's an "X-Ray" (Prime Video's name for it) for your own films. It runs on your computer, frames never leave it, and
it needs no training and no labelled data. Use it from the command line, from Python, or as a small JSON-lines service
that a player or media app starts when it needs it. The project is CastSpot; its command and its Python package are `castspot`.

> **Research use only, as shipped.** CastSpot's code is Apache-2.0. The face models it uses by default, InsightFace's
> `buffalo_l`, are licensed by InsightFace for **non-commercial research only**. See [Licences](#licences).

## Why it works with no training

General face recognition asks "who, among everyone, is this?". That's hard, and it's a tool for identifying people,
which CastSpot isn't trying to be. CastSpot asks a much smaller question: **which of this film's fifteen billed actors
is this?** The film is already known (your library knows what's playing), and TMDB knows who is in it. So:

- the candidates are about fifteen people, not millions, and a plain similarity threshold separates them;
- a face that belongs to nobody in the cast (an extra, a crowd, an uncredited cameo) scores low against all fifteen
  and is left unnamed instead of being forced onto the nearest celebrity;
- voice-only parts are dropped from the cast, since a voice is never on screen.

## How it works

1. **Once per film:** fetch the billed cast from TMDB (up to 15, in billing order, voice-only parts left out), and up
   to eight TMDB portraits of each actor, most voted first. InsightFace finds the largest face in each portrait and
   turns it into a 512-number vector (ArcFace). Each actor is done once, however many films they're in.
2. **Per frame:** detect the faces (SCRFD), skip any under 40 pixels tall or below 0.6 detector confidence, and turn
   each into a vector. A face's score against an actor is its highest cosine similarity to any of that actor's
   portraits.
3. **Naming:** a face scoring **0.35** or more against an actor is named. If the next actor is also over 0.35 and
   within **0.05**, both are given ("A or B"); twins and siblings are often cast together. Each actor is named once, at
   their best face, left to right.
4. **Following one actor** across many small frames (seek-bar thumbnails, say): a face counts when the actor is the
   best match at **0.40** or more with nobody else in the cast within 0.05, and faces from 24 pixels tall are looked
   at.

Everything after step 1 is offline. A frame took about 0.17 s on the author's laptop CPU; the models use about 700 MB of
memory while loaded.

## Install

Python 3.10 or newer.

```
pip install "castspot[insightface] @ git+https://github.com/praveenchandrahas/CastSpot"
```

The first run downloads InsightFace's `buffalo_l` models (about 280 MB) into `~/.cache/castspot/models`. You also need
a free [TMDB API key](https://www.themoviedb.org/settings/api): set `TMDB_API_KEY` (or a read access token in
`TMDB_READ_TOKEN`).

## Use

```
castspot find "Terminator 2" --year 1991          # -> movie 280  Terminator 2 (1991)
castspot prepare movie 280                        # the cast and their portraits, once
castspot who movie 280 frame.jpg                  # who's on screen; --json for boxes and scores
castspot follow movie 280 2713 thumbs/*.jpg       # where Linda Hamilton (TMDB person 2713) appears
castspot eval movie 280                           # how well the cast's portraits tell them apart
castspot serve                                    # JSON lines on stdin and stdout
```

Series work the same way with `tv` and the series' id; the cast is the series' cast across all its episodes.

From Python:

```python
from castspot import CastSpot

spot = CastSpot()
spot.prepare("movie", 280)
r = spot.who("frame.jpg", "movie", 280)
print(r["caption"])                  # On screen: Linda Hamilton (Sarah Connor) · Edward Furlong (John Connor)
for face in r["faces"]:
    print(face["name"], face["character"], face["score"], face["box"], face.get("or"))
```

As a service, for a player or a media app: start `castspot serve`, write one JSON object per line, read one back.
It leaves after five minutes without a request (`--idle`), so the models' memory isn't held.

```
{"op": "prepare", "kind": "movie", "id": 280}
{"op": "who", "kind": "movie", "id": 280, "image": "/tmp/frame.jpg"}
{"op": "follow", "kind": "movie", "id": 280, "person": 2713, "images": ["t1.jpg", "t2.jpg"], "min_h": 24}
```

With mpv, a key that saves the frame (`screenshot-to-file /tmp/frame.jpg video`) and sends it to CastSpot, then
`show-text` with the caption, puts the names on the screen itself. [Foyer](https://github.com/praveenchandrahas/foyer),
where this method started, does that on pause, and uses the follow mode to make a reel of one actor's scenes across a
library.

## How well it works

**Three films, the author's library (December 2026).** With each TMDB portrait left out in turn and named among its
film's cast (`castspot eval`): Dune: Part Two 108 of 108, Guardians of the Galaxy 108 of 108, Terminator 2 37 of 39.
Both misses were Linda Hamilton named as her twin sister, who is also in Terminator 2's cast; that's why close scores
give both names. Faces from 119 film frames were never given a name from another film's cast: the highest score any
of them got against another film's cast was 0.24, under the 0.35 needed. Guardians' voice-only actors were never
named. Of the 126 faces found in those frames, 54 were named; most of the rest were small faces in the background.
Whether those 54 names are right was not checked one by one. In use, pauses in The Martian named Matt Damon, Chiwetel
Ejiofor, Benedict Wong and Nick Mohammed.

**The tests here.** `tests/test_real.py` (run with `CASTSPOT_REAL=1`) uses the two pictures InsightFace ships: the
six faces of its group photo stand in for a cast (each "portrait" is the face cropped, flipped, scaled or re-lit), and
each face in the photo is named as itself (scores 0.97–0.995), every portrait is named right when left out (24 of 24),
and a face from outside that cast scores 0.14 against it and is left unnamed. The rest of the tests use a stand-in
model and stand-in TMDB answers, and run in CI.

**What it doesn't do well.** Portraits are red-carpet photos: frontal, well lit, made up as the actor rather than as
the character. So heavy prosthetics, age make-up, masks, profiles, motion blur, very dark scenes and small faces (wide
shots) are named less often. It never guesses past the cast: an actor missing from TMDB's billed cast, or beyond the
fifteenth, can't be named. Twins playing one part are given as "A or B". These numbers come from three films and one
person's checking; a proper benchmark (labelled frames from many films) hasn't been done.

## Responsible use

CastSpot only ever chooses among the credited cast of the film you say the frame is from, and names nobody else. It
has no gallery of the public, it doesn't search for a person across the web, and it keeps nothing but the cast's
public TMDB portraits and the vectors made from them. Don't point it at footage of private people: a home video has no
cast list, and the method has nothing to offer there.

## Licences

- **CastSpot's code:** [Apache License 2.0](LICENSE).
- **The default face models:** InsightFace's code is MIT, but its pretrained models, `buffalo_l` included, are for
  [non-commercial research only](https://github.com/deepinsight/insightface#license); a commercial licence is
  available from InsightFace. They are not part of this repository; InsightFace downloads them onto your computer.
- **Another model:** anything with the two methods of `castspot/engine.py` (`portrait`, `faces`) can be passed in as
  the engine. Two with licences that allow commercial use, not yet tried here: [AuraFace](https://huggingface.co/fal/AuraFace-v1)
  (Apache-2.0, ArcFace-compatible recognition; its pack reuses InsightFace's detector, which keeps the research-only
  licence) and OpenCV Zoo's YuNet detector with the SFace recogniser.
- **TMDB:** cast lists and portraits come from [TMDB](https://www.themoviedb.org/). This product uses the TMDB API but
  is not endorsed or certified by TMDB. Use your own key, under TMDB's terms.

## Related work

**Research on naming people in films and TV.** CastSpot's idea, using the cast list as the set of answers and actor
photos as the only labels, has a long history:

- Everingham, Sivic and Zisserman, *"Hello! My name is... Buffy" – Automatic naming of characters in TV video* (BMVC 2006), and [*Taking the bite out of automated naming of characters in TV video*](https://eprints.whiterose.ac.uk/7889/) (Image and Vision Computing, 2009): names from aligned subtitles and transcripts.
- Sivic, Everingham and Zisserman, *"Who are you?" – Learning person specific classifiers from video* (CVPR 2009).
- Ortiz, Wright and Shah, *Face recognition in movie trailers via mean sequence sparse representation-based classification* (CVPR 2013), with the [Movie Trailer Face Dataset](https://www.crcv.ucf.edu/projects/video-face-recognition/).
- Aljundi, Chakravarty and Tuytelaars, [*Who's that actor? Automatic labelling of actors in TV series starting from IMDB images*](https://arxiv.org/abs/1611.09162) (2016): actor photos from IMDb as the only labels, adapted to the show.
- Nagrani and Zisserman, [*From Benedict Cumberbatch to Sherlock Holmes: Character identification in TV series without a script*](https://arxiv.org/abs/1801.10442) (BMVC 2017): only a cast list and web images of the actors.
- Huang et al., [*Person search in videos with one portrait through visual and temporal links*](https://arxiv.org/abs/1807.10510) (ECCV 2018): the Cast Search in Movies dataset, 127K tracklets of 1,218 cast members from 192 films, one portrait each. Followed by Wu et al., *Cast search via two-stream label propagation* (ICCV Workshops 2019), and Xia et al., [*Online multi-modal person search in videos*](https://movienet.github.io/projects/eccv20onlineperson.html) (ECCV 2020), part of [MovieNet](https://movienet.github.io/).
- Somandepalli, Hebbar and Narayanan, [*Robust character labeling in movie videos*](https://arxiv.org/abs/2008.11289) (IEEE Transactions on Multimedia, 2021): face tracks from 240 Hollywood films for adapting face vectors to film.
- Aggarwal et al., [*Robust actor recognition in entertainment multimedia at scale*](https://doi.org/10.1145/3503161.3548408) (ACM Multimedia 2022): Amazon's actor tagging over thousands of titles.
- Bamman, Samberg, So and Zhou, [*Measuring diversity in Hollywood through the large-scale computational analysis of film*](https://doi.org/10.1073/pnas.2409770121) (PNAS 2024): screen time of the cast in over 2,300 films, matching faces to the film's own cast list.
- Kerepecký, Šroubek, Zitová and Flusser, *STAR: Screen time and actor recognition in video content* (2025), with a screen-time dataset.

**Products and services.** [Prime Video's X-Ray](https://www.aboutamazon.com/news/entertainment/what-is-x-ray-on-prime-video)
shows the actors in a scene on its own catalogue; Apple TV+ has a similar feature, InSight.
[Amazon Rekognition's celebrity recognition](https://docs.aws.amazon.com/rekognition/latest/dg/celebrities.html) is a
cloud API that recognises tens of thousands of well-known people in images and video, among everyone rather than a
cast. Requests for the same on your own library come up regularly for Plex, Emby and Jellyfin.

**Open source.**

- [InsightFace](https://github.com/deepinsight/insightface): the detection and recognition models CastSpot uses.
- [WhosOnScreen](https://github.com/rohanrjoshii/WhosOnScreen) (MIT): a Chrome extension that does much the same for streaming sites in the browser: SCRFD and ArcFace on-device, a cast index per title built from TMDB, subtitles as a fallback.
- [face-recognition-in-movies](https://github.com/kuzmoyev/face-recognition-in-movies): a console application using the `face_recognition` library, TMDB casts and photos, producing an annotated video and a timeline of appearances.
- [Actor-Recognition-In-Movies](https://github.com/mju-oss-project-team-shh/Actor-Recognition-In-Movies): recognises actors in clips and stills against a crawled dataset of actor photos.

What CastSpot adds: it is a small, documented, tested building block for a home library rather than a research system
or a whole application. It uses current models, a calibrated closed-set rule with "A or B" for near ties, a
leave-one-out check you can run on any film, a follow mode for thumbnails, and a service mode for players.

## Status

Version 0.1.0, written with an AI assistant (Claude, Anthropic). The method has been used in Foyer since December 2026
on one library (Ubuntu, CPU only). This package was split out of it: its tests pass with a stand-in model and, with
the real models, on InsightFace's sample pictures. The TMDB calls are tested against recorded-style answers, not the
live API. Not tried on Windows or macOS, or with a GPU.

**On the author's laptop, 2026-12-30** (Ubuntu, 8 CPU threads, no GPU). `CASTSPOT_REAL=1 python -m unittest
tests.test_real` passed: the six faces named as themselves (0.970–0.995), 24 of 24 portraits right when left out, a
stranger at 0.14. Against the live TMDB API, for The Martian (movie 286217): `castspot prepare` readied the 15 billed
cast members (94 portrait faces, about two minutes), and `castspot eval` named 94 of 94 portraits right, none as "A or
B". The first two attempts at `prepare` died on a connection reset by TMDB partway through; requests are now made up
to four times, and the third attempt carried on from the portraits already fetched. `castspot who` on eight frames
taken from the film at 15-minute steps (HDR frames, not tone-mapped, so dim): it gave one name for a man alone at a
podium, three names for three men at a desk, one name each in a wide press-conference shot and in an office scene
with two men in front, and nobody for a face in profile, the back of a head and two shots without people. Whether
those six names are the right people has not been checked by a person yet.
