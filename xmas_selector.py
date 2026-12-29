"""
Christmas gift exchange selector.

Every participant gives a gift to two different people and receives a gift from
two different people. Nobody gives to themselves or to anyone they gave to in
the previous three years.

History is read from <year>/<year>_summary.txt. A participant who does not
appear in a year's summary has no restrictions from that year.

A draw made with --reset ignores all previous years, and its summary starts with
the line "reset". Later draws read back to that year but no further.

Results are written to a folder named for the year:
    <year>/<year>_summary.txt            one line per giver
    <year>/<Name>_gifting_<year>.txt     one file per giver, to be sent to them

Usage:
    python xmas_selector.py                 draw for the current year
    python xmas_selector.py --year 2027     draw for a specific year
    python xmas_selector.py --force         replace a draw that already exists
    python xmas_selector.py --reset         draw without using any previous years
    python xmas_selector.py --test          show a sample draw; save nothing
    python xmas_selector.py --test --email  show the emails for a sample draw; send nothing
    python xmas_selector.py --list          show the saved draw for the year
    python xmas_selector.py --remaining     show who each person may give to
    python xmas_selector.py --force --email replace the draw and email everyone
    python xmas_selector.py --resend Lucy   email Lucy their saved selection again

--email works with any real draw, with or without --force. --resend makes no new
draw; it reads <year>/<Name>_gifting_<year>.txt.

Participants are listed in the .env file as XMAS_PARTICIPANTS, in JSON on a single
line: {"Name": "email address", ...}. Spell names as in earlier summaries.

Selections are only printed by --test and --list. --list shows the real draw.
--test draws again at random each time, so it does not reveal a later real draw.
--remaining shows the choices before a draw, but people left out of someone's list
are those they gave to in the previous three years.
"""

import argparse
import random
import re
import sys
from datetime import date
from pathlib import Path

# Local module that sends the emails
import email_send_resend as mailer

GIFTS_EACH = 2       # The output file format is written for exactly two gifts
HISTORY_YEARS = 3    # How many previous years may not be repeated
RESET_MARKER = "reset"   # Summary line meaning "ignore the years before this one"

# Printed between emails by --test --email
EMAIL_SEPARATOR = "\n\n\n------------------------\n\n\n"

BASE_DIR = Path(__file__).resolve().parent
SUMMARY_LINE = re.compile(r"(.+?) gives gift to (.+?) and (.+?)\.?")


class GiftExchangeError(Exception):
    """A problem to report to the user without a traceback."""


def summary_path(base_dir, year):
    return base_dir / str(year) / f"{year}_summary.txt"


def read_summary(path):
    """Return {giver: {recipients}} from a summary file."""
    given = {}
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    for number, line in enumerate(lines, start=1):
        line = line.strip()
        if not line or line.lower() == RESET_MARKER:
            continue
        match = SUMMARY_LINE.fullmatch(line)
        if not match:
            raise GiftExchangeError(f"{path}, line {number}: cannot understand {line!r}")
        giver, first, second = match.groups()
        given[giver] = {first, second}
    return given


def is_reset(path):
    """Return True if a summary says the years before it should be ignored."""
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    return any(line.strip().lower() == RESET_MARKER for line in lines)


def load_history(base_dir, year):
    """Return {previous_year: {giver: {recipients}}} for the years that count.

    Works back from the most recent year and stops after a reset year.
    """
    history = {}
    for previous in range(year - 1, year - HISTORY_YEARS - 1, -1):
        path = summary_path(base_dir, previous)
        if path.is_file():
            history[previous] = read_summary(path)
            if is_reset(path):
                break
        else:
            print(f"Warning: {path} not found, so {previous} gifts may be repeated.",
                  file=sys.stderr)
    return history


def allowed_recipients(participants, history):
    """Return {giver: [everyone they may give to this year]}."""
    allowed = {}
    for giver in participants:
        excluded = {giver}
        for given in history.values():
            excluded |= given.get(giver, set())
        allowed[giver] = [name for name in participants if name not in excluded]
    return allowed


def draw(allowed, rng):
    """Return a random {giver: [recipients]} satisfying every rule.

    Gifts are handed out one at a time in random order. When a giver's only
    options already have enough gifts, an earlier giver is moved to someone else
    to make room (an augmenting path). This finds a solution whenever one
    exists, so there is no need to restart, and failure means it is impossible.
    """
    gives = {name: set() for name in allowed}
    receives = {name: set() for name in allowed}

    def add_gift(giver, tried):
        options = [r for r in allowed[giver] if r not in gives[giver]]
        rng.shuffle(options)
        for recipient in options:
            if recipient in tried:
                continue
            tried.add(recipient)
            if len(receives[recipient]) >= GIFTS_EACH:
                # Full: see if one of the current givers can switch elsewhere
                current = sorted(receives[recipient])
                rng.shuffle(current)
                for other in current:
                    if add_gift(other, tried):
                        gives[other].remove(recipient)
                        receives[recipient].remove(other)
                        break
                else:
                    continue
            gives[giver].add(recipient)
            receives[recipient].add(giver)
            return True
        return False

    turns = list(allowed) * GIFTS_EACH
    rng.shuffle(turns)
    for giver in turns:
        if not add_gift(giver, set()):
            raise GiftExchangeError(
                "No valid selection exists for these participants and the last "
                f"{HISTORY_YEARS} years of gifts. Try adding participants, "
                "or use --reset to ignore past years.")

    result = {}
    for giver, recipients in gives.items():
        result[giver] = sorted(recipients)
        rng.shuffle(result[giver])
    return result


def check_result(result, allowed):
    """Independently confirm the rules before anything is saved."""
    received = [name for recipients in result.values() for name in recipients]
    valid = result.keys() == allowed.keys() and all(
        len(set(result[name])) == len(result[name]) == GIFTS_EACH
        and set(result[name]) <= set(allowed[name])
        and received.count(name) == GIFTS_EACH
        for name in allowed
    )
    if not valid:
        raise GiftExchangeError("Internal error: the selection broke a rule; nothing was saved.")


def other_giver(result, recipient, giver):
    """Return who else gives to this recipient."""
    return next(name for name, recipients in result.items()
                if recipient in recipients and name != giver)


def save_results(base_dir, year, result, reset=False):
    """Write the summary and one file per giver; return the folder."""
    folder = base_dir / str(year)
    folder.mkdir(exist_ok=True)

    # When replacing a draw, don't leave files behind for people who dropped out
    for old_file in folder.glob(f"*_gifting_{year}.txt"):
        old_file.unlink()

    summary = [RESET_MARKER] if reset else []
    for giver, (first, second) in result.items():
        line = f"{giver} gives gift to {first} and {second}"
        summary.append(line)
        lines = [line]
        for recipient in (first, second):
            lines.append(f"{recipient} also {other_giver(result, recipient, giver)}")
        write_lines(folder / f"{giver}_gifting_{year}.txt", lines)
    write_lines(summary_path(base_dir, year), summary)
    return folder


def write_lines(path, lines):
    with open(path, "w", encoding="utf-8", newline="\n") as file:
        file.write("\n".join(lines) + "\n")


def find_allowed(base_dir, year, participants, reset=False):
    """Return {giver: [everyone they may give to]}, ignoring history on a reset."""
    if len(set(participants)) != len(participants):
        raise GiftExchangeError("The participant list contains a duplicate name.")

    history = {} if reset else load_history(base_dir, year)
    for previous, given in history.items():
        # Also makes a misspelled name easy to notice
        missing = [name for name in participants if name not in given]
        if missing:
            print(f"Not in the {previous} summary, so no limits from that year: "
                  f"{', '.join(missing)}")

    return allowed_recipients(participants, history)


def make_selection(base_dir, year, participants, rng=None, reset=False):
    """Draw and check a selection without saving it."""
    allowed = find_allowed(base_dir, year, participants, reset)
    result = draw(allowed, rng or random.SystemRandom())
    check_result(result, allowed)
    return result


def run(base_dir, year, participants, force=False, rng=None, reset=False):
    """Draw a selection and save it; return the folder."""
    folder = base_dir / str(year)
    already_drawn = summary_path(base_dir, year).exists() or any(
        folder.glob(f"*_gifting_{year}.txt"))
    if already_drawn and not force:
        raise GiftExchangeError(
            f"A {year} selection already exists in {folder}. "
            "Use --year for a different year, or --force to replace it.")

    result = make_selection(base_dir, year, participants, rng, reset)
    return save_results(base_dir, year, result, reset)


def check_addresses(participants):
    """Make sure everyone can be emailed before a draw is made."""
    mailer.get_sender()  # Raises an error if it is not set
    missing = [name for name in participants
               if not mailer.email_lookup(participants, name)]
    if missing:
        raise GiftExchangeError(
            f"No email address in .env for: {', '.join(missing)}. "
            "No draw was made.")


def email_all(folder, year):
    """Email everyone their saved selection. Return True if all were sent."""
    return mailer.email(mailer.load_gifting_files(folder, year, strict=True), year)


def preview_emails(result, year):
    """Print the emails a selection would produce, without sending them."""
    print(EMAIL_SEPARATOR.join(
        mailer.preview(mailer.GiftRecord(giver, first, second,
                                         other_giver(result, first, giver),
                                         other_giver(result, second, giver), ""), year)
        for giver, (first, second) in result.items()))


def resend(base_dir, year, name):
    """Email one person their saved selection again. Return True if sent."""
    folder = base_dir / str(year)
    suffix = f"_gifting_{year}.txt"
    for path in folder.glob(f"*{suffix}"):
        if path.name[:-len(suffix)].lower() == name.strip().lower():
            return mailer.email([mailer.parse_file(path)], year)
    raise GiftExchangeError(f"No saved {year} selection for {name!r} in {folder}")


def list_selection(base_dir, year):
    """Print the saved selection for a year."""
    path = summary_path(base_dir, year)
    if not path.is_file():
        print("No selection has been generated for this year")
        return
    note = " (reset: earlier years were ignored)" if is_reset(path) else ""
    print(f"Selection for {year}{note}:")
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if line.strip() and line.strip().lower() != RESET_MARKER:
            print(f"  {line.strip()}")


def list_remaining(base_dir, year, participants, reset=False):
    """Print everyone each participant may give to, before any draw is made."""
    allowed = find_allowed(base_dir, year, participants, reset)
    print(f"Available recipients for {year}:")
    for giver, recipients in allowed.items():
        print(f"  {giver} can give to {', '.join(recipients) or 'nobody'}")


def main():
    parser = argparse.ArgumentParser(description="Draw names for the Christmas gift exchange.")
    parser.add_argument("--year", type=int, default=date.today().year,
                        help="year to draw for (default: current year)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--force", action="store_true",
                      help="replace an existing selection for that year")
    mode.add_argument("--test", action="store_true",
                      help="show a sample selection on screen without saving anything")
    mode.add_argument("--list", action="store_true",
                      help="show the saved selection for the year on screen")
    mode.add_argument("--remaining", action="store_true",
                      help="show who each person may give to that year, without a draw")
    mode.add_argument("--resend", metavar="NAME",
                      help="email one person their saved selection again, without a new draw")
    parser.add_argument("--email", action="store_true",
                        help="email everyone their selection after the draw is saved; "
                             "with --test, show the emails without sending them")
    parser.add_argument("--reset", action="store_true",
                        help="start fresh: ignore all previous years, and have later "
                             "draws ignore the years before this one")
    args = parser.parse_args()
    if args.email and (args.list or args.remaining or args.resend is not None):
        parser.error("--email cannot be used with --list, --remaining or --resend")
    if args.reset and (args.list or args.resend is not None):
        parser.error("--reset cannot be used with --list or --resend")

    try:
        if args.list:
            list_selection(BASE_DIR, args.year)
            return 0
        if args.resend is not None:
            return 0 if resend(BASE_DIR, args.year, args.resend) else 1
        participants = mailer.load_participants()
        if args.remaining:
            list_remaining(BASE_DIR, args.year, list(participants), args.reset)
            return 0
        if args.email:
            check_addresses(participants)
        if args.test:
            result = make_selection(BASE_DIR, args.year, list(participants), reset=args.reset)
            if args.email:
                print(f"TEST emails for {args.year} (nothing saved or sent):\n")
                preview_emails(result, args.year)
                return 0
            print(f"TEST selection for {args.year} (nothing saved):")
            for giver, (first, second) in result.items():
                print(f"  {giver} gives gift to {first} and {second}")
            return 0
        folder = run(BASE_DIR, args.year, list(participants), args.force,
                     reset=args.reset)
        print(f"Saved the {args.year} selections for {len(participants)} people in {folder}")
        if args.email and not email_all(folder, args.year):
            print("The draw is saved, but not every email was sent. Use --resend NAME for "
                  f"one person, or email_send_resend.py --year {args.year} for everyone.",
                  file=sys.stderr)
            return 1
    except (GiftExchangeError, mailer.GiftingParseError, mailer.SettingsError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
