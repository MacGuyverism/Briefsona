"""Check prominence and completeness of required spoken credit on a single historical fact."""
import datetime as dt
from http import HTTPStatus
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError

from radio_audio import validate_chapters
from radio_production import ai, produce


CREDIT = (
    "The information used here was obtained free of charge from and is copyrighted by Retrosheet. "
    'Interested parties may contact Retrosheet at "www.retrosheet.org".'
)
ENDPOINT = "96396e09-590b-5c51-b924-21145382af9d"
FACT = {
    "title": "Baseball archive: Los Angeles Dodgers 4, Chicago Cubs 1",
    "category": "Sports",
    "article": "On March 18, 2025, the Los Angeles Dodgers defeated the Chicago Cubs 4–1.",
    "url": "https://www.retrosheet.org/gamelogs/gl2025.zip",
    "credit": CREDIT,
    "corroboration": (
        "Retrosheet is the credited source. The game date, teams, and final score match the MLB box score "
        "at https://www.mlb.com/gameday/dodgers-vs-cubs/2025/03/18/778563/final/box."
    ),
    "ai_conditions": "Use only this historical fact and its required credit. Put the complete notice before the fact.",
}
STATION = {
    "name": "Briefsona source credit sample",
    "minutes": 5,
    "instructions": (
        "This is a short, private attribution check. Keep Opening to one sentence about an archive test, "
        "with no game details. In the report, start with the complete credit notice exactly as supplied, "
        "including its required site name as part of the notice, then one headline that states the original "
        "game date, teams, and final score. Use the score in spoken words. Closing is one short sign-off."
    ),
    "segments": [
        {"id": "open", "name": "Opening", "duration_seconds": 15},
        {
            "id": "retrosheet",
            "name": "Baseball archive",
            "endpoint_ids": [ENDPOINT],
            "duration_seconds": 35,
            "instructions": "Read the credit notice first, then one historical headline from the fact.",
        },
        {"id": "close", "name": "Closing", "duration_seconds": 10},
    ],
}


def canonical(text):
    return " ".join(text.replace("“", '"').replace("”", '"').split())


def main():
    if os.environ.get("RADIO_TEST_ONLY") != "1" or not os.environ.get("OPENAI_API_KEY"):
        raise RuntimeError("This sample needs test mode and the configured Actions OpenAI credential")
    out = Path("credit-test")
    out.mkdir(exist_ok=True)
    (out / "station.json").write_text(json.dumps(STATION, indent=2) + "\n")
    (out / "fact-and-credit.json").write_text(json.dumps(FACT, indent=2) + "\n")
    narrated = []

    def provider(endpoint, payload):
        if endpoint == "audio/speech":
            narrated.append(payload["input"])
        try:
            return ai(endpoint, payload)
        except HTTPError as error:
            raise RuntimeError(f"OpenAI {endpoint} returned HTTP {error.code} ({HTTPStatus(error.code).phrase})") from None

    audio, _ = produce(
        dt.date(2026, 12, 12),
        station=STATION,
        directory=out,
        read_facts=lambda requested: [FACT] if requested == ENDPOINT else [],
        provider=provider,
    )
    metadata = validate_chapters(audio)
    transcript = canonical((out / "script.txt").read_text())
    narration_input = canonical(" ".join(narrated))
    required = canonical(CREDIT)
    first_headline = re.search(r"\b(?:Dodgers|Cubs)\b", narration_input, re.IGNORECASE)
    checks = {
        "full_credit_in_transcript": required in transcript,
        "full_credit_sent_to_narration": required in narration_input,
        "full_credit_precedes_first_team_mention": bool(
            required in narration_input and first_headline and narration_input.index(required) < first_headline.start()
        ),
        "retrosheet_named_in_narration": "retrosheet" in narration_input.casefold(),
        "retrosheet_contact_in_narration": "www.retrosheet.org" in narration_input.casefold(),
        "required_date_in_narration": bool(re.search(r"march\s+(?:18(?:th)?|eighteenth),?\s+(?:2025|twenty twenty-five)", narration_input, re.I)),
        "required_teams_in_narration": all(name in narration_input.casefold() for name in ("dodgers", "cubs")),
        "required_score_in_narration": bool(re.search(r"\b(?:4|four)(?:\s+to\s+|\s*[-–]\s*)(?:1|one)\b", narration_input, re.I)),
        "mp3_chapters_validated": bool(metadata.get("chapters")),
    }
    (out / "narration-input.txt").write_text("\n\n".join(narrated) + "\n")
    (out / "checks.json").write_text(json.dumps(checks, indent=2) + "\n")
    print(json.dumps(checks, sort_keys=True))
    if not all(checks.values()):
        raise SystemExit("Sample rendered but one or more credit or headline checks did not pass")


if __name__ == "__main__":
    main()
