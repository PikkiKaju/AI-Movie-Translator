

SUPPORTED_LANGUAGES = {
    'en': 'English',
    'es': 'Spanish',
}

SUPPORTED_LANGUAGE_LEVELS = {
    "A1": "A1",
    "A2": "A2",
    "B1": "B1",
    "B2": "B2",
}

ALLOWED_VIDEO_HOSTS = frozenset({
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtu.be",
})

STATUSES = [('pending', 'Pending'), ('processing', 'Processing'), ('ready', 'Ready'),('completed', 'Completed'),('failed', 'Failed')]

SUB_BUFFER_SIZE = 180  # Number of seconds of subtitles to buffer before sending to the client