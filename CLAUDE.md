# CLAUDE.md

Family gift exchange: everyone gives to two people and receives from two, with no
repeats from the previous two years. See README.md for usage and arguments.

## Layout

- `xmas_selector.py`: main program. Reads history, draws, saves, and handles all arguments.
- `email_send_resend.py`: imported by the selector as `mailer`. Reads `.env`, parses
  gifting files, and builds, previews and sends emails. Also runs on its own to email everyone.
- `email_module.py`: thin SMTP wrapper.
- `<year>/`: saved draws. These are real data and the history for later draws. They are
  ignored by git, so git cannot restore them. Never commit them.

## Safety

- Never print, commit or copy the contents of `.env`. It holds the Gmail password and
  the family's names and email addresses. `*.bak*` files are ignored by git because old ones
  contain a password and addresses.
- Never put real names or addresses in tracked files or commit messages. Use Peanuts
  characters (Charlie, Lucy, Linus, Sally, Schroeder) in examples.
- Never send real email while testing. `--email` (without `--test`), `--resend` and
  `email_send_resend.py` (without `--test`) all send to real people.
- Never run a draw with `--force`, or edit a year folder, unless the user asks. The
  default year is the current one, which may already have a real draw.
- The person running the program usually takes part. Normal runs must not show
  selections; only `--test` and `--list` may. `--remaining` shows allowed recipients only.

## Behaviour to keep

- File formats must match the 2026 folder exactly (UTF-8, LF line endings). In
  `<Name>_gifting_<year>.txt`, the "also" lines name the recipient's other giver.
- History comes only from `<year>_summary.txt` for the previous two years. A missing
  year is a warning, not an error.
- Keep `HISTORY_YEARS` at 2 for a group of eight. Three years was tried: it leaves each
  person one choice, so no draw is possible. It needs about 11 people.
- A `reset` line (first line of a summary made with `--reset`) means later draws use that
  year's gifts but read no year before it.
- `draw()` uses augmenting paths, so it finds a draw whenever one exists. Don't replace
  it with retry loops, which cannot tell when a draw is impossible.
- Validate everything (participants, addresses, existing draw) before saving, because
  `--force` deletes the old gifting files.
- `--test --email` must use `build_message()`, so previews match the real emails.
- Standard library only.

## Testing

There is no test suite in the repository. Test on a copy of the folder with a made-up
`.env`, and replace `smtplib.SMTP` and `getpass.getpass` with fakes before calling
`main()`. Check the rules by re-reading the saved files, and confirm the real year
folders are unchanged.

`python` may be only the Microsoft Store stub on this PC. If so, GIMP's copy works:
`%LOCALAPPDATA%\Programs\GIMP 3\bin\python.exe` (use `-B` to avoid `__pycache__`).
