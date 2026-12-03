# Contributing

Thanks for helping! The most valuable contributions are **bug reports with real hardware details** and
**patches that were tested on the platform they target**.

## Reporting a bug
1. Run `python -m streamdeck_driver diagnose` and paste the output into the issue.
2. Say which device (Elgato Mini / DECK ONE / other), OS and what you pressed.
3. Attach the relevant lines of `logs/daemon.log` (remove anything private).

## Setting up for development
```
python -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
pytest                                               # must stay green
ruff check .
```
`config/profiles.yaml` and the other `config/*.yaml` are personal and git-ignored; start from the `*.example.yaml`.

## Where things live
| Area | Where |
|---|---|
| Action types (name, fields, text for the GUI) | `streamdeck_driver/action_schema.py` + `actions.py` |
| Key rendering | `streamdeck_driver/icon_render.py`, `deckone_controller.py` |
| Settings page | `gui/server.py` (API), `gui/static/index.html` (UI, no build step), `gui/recipes.json` (ready-made keys) |
| Config validation | `streamdeck_driver/config_check.py` |
| Window layouts | `streamdeck_driver/windowing/` |
| Reference of every config option | `SEITEN-LOGIK.md` |

A new action type = entry in `action_schema.py` + branch in `actions.dispatch()` + test + a line in `SEITEN-LOGIK.md`
and `CHANGELOG.md`; the settings page, wizard and checks pick it up automatically.

## Please don't
- Change the USB protocol code (`devices/base.py`, `deckone.py`, `elgato_mini.py`) without hardware to test it on.
- Open `320F:505A` over USB: that is a keyboard, not the DECK ONE.
- Send a pull request that you could not run; say clearly what you did and did not test.

## License
By contributing you agree that your contribution is provided under the project's license
(PolyForm Noncommercial 1.0.0, see `LICENSE`). The project is *source-available*, not OSI open source.
