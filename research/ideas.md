# Ideas

Things that are not done, kept so they are not lost. Nothing here is in the builds.

- **Transmission whine on race cars.** A tone at 0.3 Hz per rpm (the mesh pitch of an 18-tooth gear) and its octave, mixed into the loops of the
  engine's set A (`engine_sound.WHINE`; `engine_sound convert --car ... --whine` renders a preview). Wanted for race cars first
  (Forza's race body families, `host_select.forza_info(...).body == "race"`: 86 of the 828 car entries), and for upgraded cars if the mod
  gets an upgrade system. Open: Forza's real recordings are in the shared `Transmissions.fsb` bank (FM4 has helix and straight-cut whine
  loops at several rpm, FH1 three); which loop belongs to which car is not worked out. The mixed tone has not been heard in the game.
- **Single-speed gearing for the electric cars.** The Nissan Leaf and the Tesla Roadster drive with their host car's gearbox (their own
  handling could not be fitted), so their rpm, and anything that follows it, drops at every upshift.
- **An electric motor sound.** The synthetic whine of commit f9d43ca (a clean tone from about 500 Hz at idle to 1.5 kHz) is in the git
  history; the electric cars are silent for now.
