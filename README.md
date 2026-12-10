# Make 24

The 24 math card game. Use all four cards once with + − × ÷ to make 24.

**Play:** https://mnerkowski10.github.io/make-24/ (install it from Chrome's menu to get a home-screen app)

## How it plays

- **Solo (1 player):** play upright with hints, undo and full answers. Streaks and best times are tracked.
- **Flip & tap (2–4 players):** one square card is dealt face down, a 3-2-1 countdown flips it, and each number faces a different side of the table. Slap the white circle in the middle, pick your name, and solve.
- **Corner buzz (2–4 players):** lay the phone flat and sideways. Each player gets a coloured corner. The first to tap solves the hand against a 60-second clock. Miss or give up and you sit out that hand.
- **Games:** play with no limit, or first to 3, 5, 7 or 9 points. The scoreboard shows standings and every hand played; the winner screen offers a rematch.
- **Deals:** Easy (1–9, many answers), Medium (1–13), Hard (1–13, at most 3 answers) or Mixed, shown as 1, 2 or 3 dots on the cards. Every hand can be solved using whole numbers only.
- **Scores:** played inside Claude, stats, streaks and match wins sync to a Google Sheet. Anywhere else they're kept on the device.

## Tests

```
pip install pytest playwright && python -m playwright install chromium
npm i --prefix tests @fontsource/rubik @fontsource/inter   # real fonts for layout checks
pytest tests -q
```

- `tests/test_logic.py`: fractions, the solver (checked against an independent brute force on all 1,820 hands), deal rules per level, the card engine, scoring and streaks.
- `tests/test_e2e.py`: setup, solo, table mode (buzzing, give up, time-out, reveal, first-to-N, scoreboard, rematch, full screen), Google Sheets sync with a fake connector including every error state, offline storage, install files.
- `tests/test_layout.py`: every screen at 14 phone, tablet and desktop sizes, checked for sideways scrolling, numbers spilling out of cards, overlapping controls, things off screen and small tap targets. Screenshots land in `tests/screenshots/`.

## Deploy

Static files, no build step. GitHub Pages: Settings → Pages → deploy from `main`, root.

## Online play (Firebase project `make-24-fe0cf`)

- **Daily 24**: everyone gets the same hand each day (seeded from the date). One try; the clock keeps running if you leave. Times post to `daily/{date}/times/{uid}`; the board ranks the fastest. Streaks are kept on the phone.
- **Challenges**: create one, share the link (`?c=<id>`), up to 4 players.
  - *Take turns*: everyone plays the same hands whenever they like; the fastest on each hand gets a point.
  - *Live race*: the host starts it; every phone shows the same hand after a 3-2-1; the first to 24 claims the point (a conditional write, so only one phone can win a round). If everyone passes, the round goes to nobody.
- Sign-in is anonymous (players just pick a name). Firestore is called over REST, with no SDK. Rules live in `firebase/firestore.rules`.
- Push notifications need a small Cloud Function, which requires the Blaze plan. Until then invites go by link.
- Tests use an in-memory fake (`tests/fakefb.py`) and never touch the real project.
