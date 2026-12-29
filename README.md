# Christmas Gift Exchange

Draws names for a gift exchange in which everyone gives a gift to two different
people and receives a gift from two different people.

- The draw is random.
- Nobody gives to themselves.
- Nobody gives to a person they gave to in any of the previous three years.
- Someone who is not in a previous year's summary has no limits from that year.

If no draw can satisfy the rules, the program says so and saves nothing. Small groups
run out of choices: with three full years of history, eight people always do. Use
`--reset` to start fresh (see below).

## Setup

1. Install Python 3.8 or later. No other packages are needed.
2. Create a file named `.env` in this folder. Each setting goes on a single line:

   ```
   XMAS_SENDER=your Gmail address
   XMAS_SMTP_PASSWORD=your Gmail app password
   XMAS_PARTICIPANTS={"Charlie": "charlie@example.com", "Lucy": "lucy@example.com"}
   ```

   - `XMAS_PARTICIPANTS` is required for draws and emails. It is JSON: a name and
     an email address for each person. Spell names as in earlier summaries, so
     past gifts are recognised. Use `""` for someone without an email address.
   - `XMAS_SENDER` is the address emails are sent from. It is only needed for email.
   - `XMAS_SMTP_PASSWORD` is only needed to send email. If it is blank, the
     program asks for it.
   - Environment variables with the same names take priority over the file.

`.env` and the year folders hold private information and are excluded from git, so
keep your own copies. Later draws need the last three year folders to avoid repeats.

## Usage

```
python xmas_selector.py [--year YEAR] [--force | --test | --list | --remaining | --resend NAME] [--email] [--reset]
```

With no arguments, it draws for the current year and saves the result. It will not
replace a draw that already exists unless `--force` is given.

| Argument | What it does |
| --- | --- |
| `--year YEAR` | Year to work with. Default: the current year. |
| `--force` | Replace the existing draw for that year. |
| `--test` | Show a sample draw on screen. Nothing is saved. |
| `--list` | Show the saved draw for the year on screen. |
| `--remaining` | Show everyone each person may give to that year, given the previous three years. No draw is made and nothing is saved. |
| `--resend NAME` | Email one person their saved selection again, without a new draw. |
| `--email` | Email everyone after the draw is saved. With `--test`, show the emails on screen without sending them. |
| `--reset` | Start fresh: ignore all previous years for this draw, and have later draws ignore the years before it. |
| `-h`, `--help` | Show help. |

`--force`, `--test`, `--list`, `--remaining` and `--resend` cannot be combined with
each other. `--email` cannot be combined with `--list`, `--remaining` or `--resend`.
`--reset` cannot be combined with `--list` or `--resend`.

### Examples

```
python xmas_selector.py --test --year 2027            # try a draw
python xmas_selector.py --test --email --year 2027    # preview the emails
python xmas_selector.py --year 2027 --email           # draw, save and email everyone
python xmas_selector.py --year 2027 --force --email   # redo the draw and email everyone
python xmas_selector.py --year 2027 --reset           # draw without using past years
python xmas_selector.py --year 2027 --resend Lucy     # email Lucy again
python xmas_selector.py --list --year 2026            # show the 2026 draw
python xmas_selector.py --remaining --year 2027       # show who each person may give to
```

`--list` shows the real selections, which spoils the surprise if you are taking part.
`--remaining` gives hints about past draws, because it leaves out recent recipients.

### Starting fresh

`--reset` lets anyone give to anyone else, whatever happened in earlier years. It
does not replace an existing draw unless `--force` is also given.

The summary of a reset draw starts with the line `reset`. Later draws still avoid
repeating gifts from the reset year, but do not read any year before it. For example,
after a reset in 2027, the 2028 draw uses only 2027, and the 2029 draw uses 2027 and 2028.

### Emailing everyone again

`email_send_resend.py` emails everyone their saved selection without a new draw:

```
python email_send_resend.py [--year YEAR] [--test]
```

Here `--test` lists who would be emailed, without sending anything.

## Files

Each draw is saved in a folder named for the year:

- `<year>/<year>_summary.txt` has one line per giver, and is the history used by later draws:

  ```
  Charlie gives gift to Linus and Sally
  ```

- `<year>/<Name>_gifting_<year>.txt` has that person's selections and who else
  gives to each of their recipients:

  ```
  Charlie gives gift to Linus and Sally
  Linus also Lucy
  Sally also Schroeder
  ```

The 2025 files have only the first line, so 2025 emails cannot be resent.
