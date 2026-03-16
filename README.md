# Bunting Darts - Let's go, baby!

This project now has a playable local mini game with a bit more pub energy:

```powershell
python play_darts.py
```

Controls:

- `Left` and `Right` move the launch position
- `Up` and `Down` change the throw angle
- hold `Space` to charge the throw and release `Space` to fire
- green is weak power, orange is medium power, red is a strong power throw

What it does:

- `main.cpp` keeps the dartboard scoring, launch physics, and 501 turn logic in C++
- `play_darts.py` renders the board, launcher, charge bar, and the last 3 live landing markers
- `bunting.png` is used as the window icon
- `guinness.png` decorates the left side so the board feels like it lives in a pub

The Python launcher automatically rebuilds `dart_engine.exe` when `main.cpp` changes.

If the title bar tells you "Let's go, baby!", you are in the right place. I am Titanium!
