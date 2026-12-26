"""
claude_resend_all.py

Emails each participant their gift exchange selections, using the
``<year>/<Person>_gifting_<year>.txt`` files saved by xmas_selector.py.

Expected file contents:

    Person gives gift to Person2 and Person3
    Person2 also Person4
    Person3 also Person5

Usage:
    python claude_resend_all.py                 email this year's selections
    python claude_resend_all.py --year 2027     email a specific year
    python claude_resend_all.py --test          list who would be emailed; send nothing

Private settings are kept in a file named .env in the same folder, each on a
single line:

    XMAS_SENDER=your Gmail address
    XMAS_SMTP_PASSWORD=your Gmail app password
    XMAS_PARTICIPANTS={"Charlie": "charlie@example.com", "Lucy": "lucy@example.com"}

Environment variables of the same names take priority over the file. If there is
no password, the script asks for it. Never share or commit the .env file.
"""

from __future__ import annotations

import argparse
import getpass
import html
import json
import os
import re
import smtplib
import sys
from datetime import date
from dataclasses import dataclass
from pathlib import Path
from email.mime.text import MIMEText

#Import local modules
import email_module

BASE_DIR = Path(__file__).resolve().parent
SENDER_VARIABLE = "XMAS_SENDER"
PASSWORD_VARIABLE = "XMAS_SMTP_PASSWORD"
PARTICIPANTS_VARIABLE = "XMAS_PARTICIPANTS"
ENV_FILE = BASE_DIR / ".env"

# Filename: <Person>_gifting_<year>.txt
FILENAME_RE = re.compile(r"^(?P<person>.+)_gifting_(?P<year>\d{4})\.txt$", re.IGNORECASE)

# Line 1: "Person gives gift to Person2 and Person3."
LINE1_RE = re.compile(
    r"^\s*(?P<person>.+?)\s+gives\s+gift\s+to\s+(?P<person2>.+?)\s+and\s+(?P<person3>.+?)\s*\.?\s*$",
    re.IGNORECASE,
)

# Lines 2 and 3: "PersonX also PersonY"
ALSO_RE = re.compile(r"^\s*(?P<giver>.+?)\s+also\s+(?P<receiver>.+?)\s*\.?\s*$", re.IGNORECASE)


@dataclass
class GiftRecord:
    person: str
    person2: str
    person3: str
    person4: str
    person5: str
    source_file: str


class GiftingParseError(ValueError):
    """Raised when a file does not match the expected format."""


class SettingsError(ValueError):
    """Raised when a setting in .env is missing or not valid."""


def parse_file(path: str | Path) -> GiftRecord:
    """Parse a single gifting file and return a GiftRecord."""
    path = Path(path)
    lines = [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]

    if len(lines) < 3:
        raise GiftingParseError(f"{path.name}: expected 3 non-empty lines, found {len(lines)}")

    m1 = LINE1_RE.match(lines[0])
    if not m1:
        raise GiftingParseError(f"{path.name}: line 1 not in expected format: {lines[0]!r}")
    person, person2, person3 = m1.group("person", "person2", "person3")

    m2 = ALSO_RE.match(lines[1])
    if not m2:
        raise GiftingParseError(f"{path.name}: line 2 not in expected format: {lines[1]!r}")
    if m2.group("giver").lower() != person2.lower():
        raise GiftingParseError(
            f"{path.name}: line 2 should start with {person2!r}, found {m2.group('giver')!r}"
        )
    person4 = m2.group("receiver")

    m3 = ALSO_RE.match(lines[2])
    if not m3:
        raise GiftingParseError(f"{path.name}: line 3 not in expected format: {lines[2]!r}")
    if m3.group("giver").lower() != person3.lower():
        raise GiftingParseError(
            f"{path.name}: line 3 should start with {person3!r}, found {m3.group('giver')!r}"
        )
    person5 = m3.group("receiver")

    # Sanity check: the name in the filename should match the first giver.
    fm = FILENAME_RE.match(path.name)
    if fm and fm.group("person").lower() != person.lower():
        print(
            f"Warning: {path.name}: filename names {fm.group('person')!r} "
            f"but the file says {person!r}",
            file=sys.stderr,
        )

    return GiftRecord(person, person2, person3, person4, person5, str(path))


def load_gifting_files(folder: str | Path, year: int, strict: bool = False) -> list[GiftRecord]:
    """
    Read every ``*_gifting_<year>.txt`` file in ``folder``.

    If ``strict`` is False (default), files that fail to parse are reported
    to stderr and skipped. If True, the first bad file raises an error.
    """
    folder = Path(folder)
    if not folder.is_dir():
        raise NotADirectoryError(f"Not a folder: {folder}")

    records: list[GiftRecord] = []
    for path in sorted(folder.glob(f"*_gifting_{year}.txt")):
        try:
            records.append(parse_file(path))
        except GiftingParseError as exc:
            if strict:
                raise
            print(f"Skipping {exc}", file=sys.stderr)
    return records


def email_lookup(participants, name):
    """Return the address for a name (ignoring case), or None if there is none."""
    for person, address in participants.items():
        if person.lower() == name.lower():
            return address or None
    return None


def read_env_file(path, name):
    """Return the value of ``name`` from a .env file, or "" if it is not there."""
    if not path.is_file():
        return ""
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        key, _, value = line.partition("=")
        if key.strip() == name:
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            return value
    return ""


def get_setting(name):
    """Return a setting from the environment or .env, or "" if it is not set."""
    return os.environ.get(name) or read_env_file(ENV_FILE, name)


def load_participants():
    """Return {name: email address} from the JSON in XMAS_PARTICIPANTS."""
    text = get_setting(PARTICIPANTS_VARIABLE)
    if not text:
        raise SettingsError(f"{PARTICIPANTS_VARIABLE} is not set in {ENV_FILE}")
    try:
        # Keep the pairs as a list, because a dict would hide repeated names
        pairs = json.loads(text, object_pairs_hook=list)
    except json.JSONDecodeError as exc:
        raise SettingsError(
            f"{PARTICIPANTS_VARIABLE} in {ENV_FILE} is not valid JSON on a single line: {exc}"
        ) from exc

    if not (text.startswith("{") and pairs and all(
            isinstance(address, str) and name.strip() for name, address in pairs)):
        raise SettingsError(
            f'{PARTICIPANTS_VARIABLE} in {ENV_FILE} must look like {{"Name": "email address"}}')

    participants = {name.strip(): address.strip() for name, address in pairs}
    if len({name.lower() for name in participants}) != len(pairs):
        raise SettingsError(f"{PARTICIPANTS_VARIABLE} in {ENV_FILE} contains a duplicate name")
    return participants


def get_sender():
    """Return the address the emails are sent from."""
    sender = get_setting(SENDER_VARIABLE)
    if not sender:
        raise SettingsError(f"{SENDER_VARIABLE} (the sending address) is not set in {ENV_FILE}")
    return sender


def get_password(sender):
    """Return the app password from the environment or .env, or ask for it."""
    return (get_setting(PASSWORD_VARIABLE)
            or getpass.getpass(f"App password for {sender}: "))

def build_message(r, year, toEmail):
    """Return the email telling one person their selections."""
    message = ("<html><head></head>"
      "<body>"
      f"<span style='font-size:11.0pt'><p>Welcome to Christmas {year} Gift Exchange Selection Party!</p>"
        "<p>drum roll please...</p>"
        f"<p>{r.person} your lucky gift recipients for this year {year}&#8217;s gift exchange are: <b>{r.person2}</b> and <b>{r.person3}</b></p>"
        "<p></p>"
      f"<p><i>{r.person2}</i> is also given a gift by <b>{r.person4}</b>, <i>{r.person3}</i> is also given a gift by <b>{r.person5}</b></p>"
      "</span>"
      "<span style='font-size:10.0pt'><p>(<i>this list was randomly generated with you being the only person who knows your recipients</i>)</p></span>"
      "</body></html>")

    msg = MIMEText(message,'html')
    msg['From'] = get_sender()
    msg['To'] = toEmail
    msg['Subject'] = f'Christmas {year} Gift Exchange Selection Results (FINAL)'
    return msg


def preview(record, year):
    """Return the email for one record as readable text, without sending it."""
    msg = build_message(record, year, email_lookup(load_participants(), record.person))
    body = msg.get_payload(decode=True).decode(msg.get_content_charset())
    body = html.unescape(re.sub(r"<[^>]+>", "", body.replace("</p>", "\n\n")))
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    return f"From: {msg['From']}\nTo: {msg['To']}\nSubject: {msg['Subject']}\n\n{body}"


def email(records, year, test=False):
    """Email every record. Return True if all of them were sent."""
    participants = load_participants()
    server = 'smtp.gmail.com'
    smtp = None
    if not test:
        sender = get_sender()
        password = get_password(sender)
        if not password:
            print("No password given; nothing was sent.", file=sys.stderr)
            return False
        smtp = email_module.get_SMTP_connection(server,sender,password)
        if smtp is None:
            print("Could not sign in to the mail server; nothing was sent.", file=sys.stderr)
            return False

    all_sent = True

    for r in records:
        # Retrieve email of person
        toEmail = email_lookup(participants,r.person)
        if toEmail is None:
            print(f"No email address listed for {r.person}; skipped", file=sys.stderr)
            all_sent = False
            continue

        if test:
            print(f"Would email {r.person} at {toEmail}")
            continue

        msg = build_message(r, year, toEmail)

        # Send the Email
        try:
            sent = email_module.send_SMTP_email(sender,toEmail,msg.as_string(),smtp)
        except (smtplib.SMTPException, OSError) as exc:
            print(exc, file=sys.stderr)
            sent = False
        if sent:
            print(f"Sent email to {r.person} at {toEmail}")
        else:
            print(f"Sending email to {r.person} at {toEmail} failed")
            all_sent = False

    if smtp:
        try:
            email_module.close_SMTP_connection(smtp)
        except (smtplib.SMTPException, OSError):
            pass  # The connection was already closed

    return all_sent


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Email the gift exchange selections.")
    parser.add_argument("--year", type=int, default=date.today().year,
                        help="year to email (default: current year)")
    parser.add_argument("--test", action="store_true",
                        help="list who would be emailed without sending anything")
    args = parser.parse_args(argv)

    folder = BASE_DIR / str(args.year)
    try:
        # strict: send nothing at all if any file is damaged
        records = load_gifting_files(folder, args.year, strict=True)
    except (GiftingParseError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if not records:
        print(f"No *_gifting_{args.year}.txt files found in {folder}", file=sys.stderr)
        return 1

    try:
        return 0 if email(records, args.year, args.test) else 1
    except SettingsError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
