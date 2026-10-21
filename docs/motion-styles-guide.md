# Motion Styles pack: how to use

20 motion-graphics skills, installed in `~/.claude/skills/` (available in every project; restart the Claude Code session to pick them up).

## 1. What you get

- Each skill = `SKILL.md` (instructions) + `template.html` (animation) + `render.py` (renderer) + `preview.jpg`.
- Output: MP4, transparent overlay (`.mov` ProRes 4444 / `.webm`), or a PNG still.
- Deterministic: same settings always give the same video.

## 2. The 20 styles

| Skill | Makes | Good for |
|---|---|---|
| `motion-particles` | Particle swarm forms a word, then explodes | Hooks, logo reveals |
| `motion-liquid-morph` | Liquid-chrome metaballs | Abstract brand loops, AI/tech |
| `motion-holographic` | Iridescent foil ring | Futuristic, fashion, Y2K |
| `motion-neon-glow` | Flickering neon sign | Nightlife, gaming, "OPEN"/announcements |
| `motion-wireframe-3d` | Self-drawing spinning torus-knot | Tech, engineering |
| `motion-glassmorphism` | Frosted-glass UI widgets | App promos, UI showcases |
| `motion-kinetic-type` | One word per beat slams in | Hooks, quotes, ads |
| `motion-isometric` | Isometric block city | Data, growth, startup |
| `motion-clay-3d` | Bouncing clay toys | Playful brands, kids, education |
| `motion-ascii-art` | Spinning ASCII torus on CRT | Dev, hacker, AI |
| `motion-gradient-mesh` | Flowing mesh gradient | Backgrounds, quote cards |
| `motion-comic-book` | Comic panel with SFX burst, speech bubble | Memes, storytelling |
| `motion-split-flap` | Airport departures board | Announcements, countdowns, travel |
| `motion-retro-vhs` | 80s synthwave VHS scene | Nostalgia, music |
| `motion-halftone` | Halftone dot-shaded shapes | Editorial, pop-art |
| `motion-bauhaus` | Rotating Bauhaus geometric grid | Design, architecture |
| `motion-pixel-art` | 8-bit running hero scene | Gaming, retro CTAs |
| `motion-blueprint` | Meshing gears on a blueprint | Engineering, "how it's made" |
| `motion-art-deco` | Gold Art Deco reveal | Luxury, events, weddings |
| `motion-neo-brutalism` | Slamming brutalist UI cards | SaaS, startups, CTAs |

## 3. Setup (already done on this machine)

Rendering uses a venv at `~/.motion-venv` (playwright + chromium); ffmpeg is from Homebrew. Always render with that Python:

```bash
~/.motion-venv/bin/python render.py template.html out.mp4
```

System `python3 -m pip install` fails here (macOS externally-managed Python), so recreate the venv if needed:

```bash
python3 -m venv ~/.motion-venv && ~/.motion-venv/bin/pip install playwright && ~/.motion-venv/bin/playwright install chromium
```

## 4. Use it by asking Claude

Name the skill, then give text, format, length, colours:

- "Use motion-neon-glow: sign says LIVE, sub line TONIGHT 9PM, 9:16, 5 seconds."
- "Kinetic type for my hook: STOP SCROLLING NOW, red and white, square."
- "Particles forming ACME, gold on black, transparent overlay."
- "Split-flap board: NOW|BOARDING|DXB, 16:9."

Claude will check a few stills first, then render the MP4.

## 5. Parameters (same for all 20)

| What | Flag | Notes |
|---|---|---|
| Size | `--w` `--h` | Default 1080x1920. Use 1080x1080 (1:1), 1080x1350 (4:5), 1920x1080 (16:9) |
| Duration | `--dur` | Seconds; longer = slower |
| FPS | `--fps` | Default 30 |
| Main text | `--text` | |
| Sub text | `--sub` | `--sub ""` hides it |
| Colours | `--set key=hex` | e.g. `--set c1=ff0000 --set bg=000000` (keys differ per style, see its SKILL.md) |
| Transparent | `--alpha` | `.mov` or `.webm` output |
| Single frame | `--still 2.5` | PNG at t=2.5s, for checking |
| Music | `--audio track.mp3` | Muxed and trimmed |

## 6. Run it yourself (no Claude)

```bash
cd ~/.claude/skills/motion-kinetic-type
~/.motion-venv/bin/python render.py template.html out.mp4 --text "MAKE IT MOVE" --w 1080 --h 1920
~/.motion-venv/bin/python render.py template.html overlay.mov --alpha
~/.motion-venv/bin/python render.py template.html check.png --still 2.5
```

Live preview: open `template.html?text=HELLO&w=1080&h=1080` in Chrome.

## 7. Use the video in an edit

- Overlay with ffmpeg: `ffmpeg -i footage.mp4 -i overlay.mov -filter_complex "[0][1]overlay=0:0" -c:a copy out.mp4`
- Premiere / Final Cut / CapCut / DaVinci: import the `--alpha` `.mov` on the track above footage.
- HyperFrames: render `--alpha` to `.webm` and use it as a `<video>` clip.

## 8. Tips and limits

- Keep text short (kinetic type: 2-6 words, words under 10 characters).
- Leave a 5% margin; check stills before the full render.
- Text uses system fonts; to brand it, add an `@font-face` pointing to a local font next to `template.html`.
- To change a style's defaults, edit the constants at the top of its `template.html` (`DEFAULT_TEXT`, `DEFAULT_COLORS`, `DEFAULT_DUR`).
- When editing templates, keep `draw(t)` pure (no `Math.random()` / `Date.now()`), and size from the short side.
- Pack is free for client work; don't resell as-is.

## 9. Claude app (claude.ai) instead

Upload the per-skill zips from `claude-motion-styles-20/upload-to-claude/` in Settings → Skills (one zip per skill).

## 10. Browse everything

The original zip also has `gallery.html` (live demos) and `PREVIEW-all-20-styles.mp4`.
