# Roadmap

## Stage 1 — tour map ✅

`menu → PLAY → choose player → tour maze → walk → Enter → venue`

- A maze of 18 rooms (6 x 3) joined by a spanning tree plus a few braided
  doorways, so it is explorable but never a single dead-end snake. One cell of
  wall sits between rooms, which makes every corridor 64 px wide and lets the
  walls be drawn as 64 px brick blocks.
- `genMaze()` is deterministic (`mulberry32(2025)`), so the layout is stable.
- Movement collides with the bricks: the feet box is 34 x 18 px and each axis is
  resolved separately, so you slide along walls rather than sticking.
  `MAP_SPEED = 190`. The character is drawn over the walls; a 56 px sprite
  cannot be occluded in a 64 px room without losing its head.
- Stops take rooms in boustrophedon order. `atNode` is the nearest stop within
  40 px; the bottom bar shows its song, flag and unlock price, and **Enter**
  opens it. Clicking a pad runs BFS over the maze and auto-walks the route.
- The four corner floodlights are drawn live each frame, aimed at the token.

## Venue dressing ✅

Every venue is themed from `stop.country`:

- a 32x20 pixel flag hand-drawn in `flagCanvas()`, hung as a 6x banner;
- bunting across the top in the flag's colours;
- the stage floor line and the room glow tinted with the country;
- a prop worn or held by the character (`PROPS`): mariachi hat in Mexico, a
  football in Brazil, a pint in Ireland, a hachimaki in Japan, a wine glass in
  Chile, mate in Argentina, a boomerang in Australia, a maple leaf in Canada,
  a baseball in the USA, a thistle in Scotland, a rose in England, a daffodil
  in Wales, a fan in Korea.

## Stage 2 — the guitar engine ✅

Two chart sources, switchable per venue on the card (**CHART: ENGINE / TAB**).

### Hand-authored tab

`site/chords.js` holds the song as data: BPM, how long each chord is held, a
chord-to-lane map, and the sections written line by line from the transcription.

```js
['F#5','E5','F#5','A','B'],   // I need to be myself
['F#m','E5','F#5','A','B'],   // I can't be no one else
```

`chordChart()` walks those lines, turns each chord into 1 / 2 / 4 evenly spaced
strums (easy / medium / hard) and picks the lane from the chord map. The tab has
176 chords; Supersonic gives **176 / 352 / 704** notes. With `fit: true` the
grid stretches so the last note lands on the end of the recording (200.9 s).

### The engine service

`engine/` is a standalone FastAPI pipeline:

1. Demucs `htdemucs_6s` splits out `guitar.wav`
2. Basic Pitch transcribes it to MIDI
3. `midi_to_charts()` groups near-simultaneous pitches and emits five lanes
   (green/red/yellow/blue/orange) with easy/medium/hard/expert tiers

```powershell
python -c "from pathlib import Path; from engine.engine import transcribe_guitar, midi_to_charts; ..."
# or the API: uvicorn engine.main:app --port 8000
python tools/import_engine.py stems/engine/cardiff/output/chart.json cardiff
```

The importer folds five lanes onto the game's three or four (0,1 -> 0 / 2 -> 1 /
3,4 -> 2 on easy) and writes `songs/engine/<slug>.json` plus
`site/engine-charts.js`. Cardiff comes out at **254 / 405 / 566** notes against
the tab's 176 / 352 / 704.

### Music offset

`MUSIC START` is a 0-100 s slider on the venue card: it seeks the MP3 to that
timecode and the chart starts at zero. The clock is `audio.currentTime - offset`.

### Fallbacks

A song with no authored tab and no engine chart still gets one: separated
guitar-stem onsets if `songs/<city>.json` exists, else the beat-grid template.
The analyser (`tools/analyze_song.py`, optionally `--guitar` after Demucs)
covers those cases.

| Difficulty | Lanes | Keys | Scroll |
|---|---|---|---|
| Easy | 3 | D F G | 150 px/s |
| Medium | 4 | D F G H | 220 px/s |
| Hard | 4 | D F G H | 320 px/s |

Feedback: ±70 ms PERFECT, ±140 ms GOOD. A timed hit flashes that lane in its
colour, fires an expanding ring at the strike line and plays a synthesised blip.

## Stage 3 — records

Scores are already persisted, minimally: `localStorage['ogt.progress']` holds a
map of city slug → best score, and the unlock total is their sum. That is the
same shape a server would receive:

```json
{ "cardiff": 20000, "manchester": 18400 }
```

A real backend (accounts, leaderboards) would replace `recordScore()` and the
read at startup with a fetch; nothing else changes.

## Decisions still open

1. **Difficulty** — one chart per song, or three from the same source with
   different density filters?
2. **Who plays** — one character for the whole tour, or a switch at any venue?
3. **Engine vs tab** — which should be the default once every song has both?
