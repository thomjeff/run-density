"""Execute-safe display constants. Combined image keeps utils.constants."""

DISPLAY_TIMEZONE = "America/Halifax"
DISPLAY_DATETIME_FMT = "%m-%d %H:%M"
# Historical display fallback for the execute image. New events keep the name
# stored on the published plan; this list does not have to match Settings.
COURSE_EVENT_IDS = ["full", "half", "10k", "5k", "elite", "open"]
EVENT_LABELS = {
    "full": "Full",
    "half": "Half",
    "10k": "10K",
    "5k": "5K",
    "elite": "5K Elite",
    "open": "5K Open",
}
