SUPPORTED_LANGUAGES = {
    "en": "English",
}

SUPPORTED_LANGUAGE_LEVELS = {
    "A1": "A1",
    "A2": "A2",
    "B1": "B1",
    "B2": "B2",
    "C1": "C1",
    "C2": "C2",
}

ALLOWED_VIDEO_HOSTS = frozenset(
    {
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "youtu.be",
    }
)

STATUSES = [
    ("pending", "Pending"),
    ("processing", "Processing"),
    ("ready", "Ready"),
    ("completed", "Completed"),
    ("failed", "Failed"),
]
