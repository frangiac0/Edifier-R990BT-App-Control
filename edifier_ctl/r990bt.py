"""Edifier R990BT specific values (firmware 1.0.2), found with the diagnostic tool."""

SOURCE_GROUP = 0x06

SOURCES = {
    0x01: "Bluetooth",
    0x02: "Line 1",
    0x03: "Line 2",
}

VOLUME_MAX = 16

# EQ presets, from the ConneX app (EQ profile 15), in the order ConneX lists them.
# Values are i18n keys.
EQ_PRESETS = {
    0x00: "eq_music",
    0x02: "eq_movie",
    0x01: "eq_game",
}


# --- Custom EQ (6-band, confirmed on firmware 1.0.2) ---
# The speaker stores a frequency per band; ConneX reads them from the speaker
# (unset on this model), so these centres are our choice.
#
# Gain encoding, from ConneX's EQ type 2 (the R990BT's): the gain byte is a
# slider position 0..12 where 6 is 0 dB and each step is 0.5 dB, so the range
# is -3..+3 dB. It is NOT a signed dB value: a negative number would go out as
# 0xFF..., far out of range, which the speaker turns into distortion.
EQ_BANDS_HZ = (60, 150, 400, 1000, 4000, 12000)
EQ_GAIN_LIMIT = 3.0   # dB
EQ_GAIN_STEP = 0.5    # dB per step
EQ_GAIN_CENTER = 6    # byte value for 0 dB
EQ_CUSTOM_LABEL_KEY = "eq_custom"  # i18n key for the "Custom EQ" entry

# Built-in starting points, in dB (+/-3 is the speaker's whole range).
DEFAULT_EQ_PROFILES = {
    "Flat": (0, 0, 0, 0, 0, 0),
    "Rock": (2.5, 1.5, -1, -0.5, 1.5, 2),
    "Pop": (1, 1.5, 0.5, 1, 1, 0.5),
    "Instrumental": (1, 0, 0.5, 1, 1.5, 1),
    "Vocal": (-1, -0.5, 1.5, 2, 1, 0),
    "Bass boost": (3, 2, 0.5, 0, 0, 0),
    "Treble boost": (0, 0, 0, 0.5, 2, 3),
}


def clamp_gains(gains) -> tuple[float, ...]:
    """Six gains in dB, each rounded to 0.5 dB and within +/-EQ_GAIN_LIMIT."""
    out = [0.0] * len(EQ_BANDS_HZ)
    for i in range(len(out)):
        try:
            g = round(float(gains[i]) / EQ_GAIN_STEP) * EQ_GAIN_STEP
        except (IndexError, TypeError, ValueError):
            g = 0.0
        out[i] = max(-EQ_GAIN_LIMIT, min(EQ_GAIN_LIMIT, g)) + 0.0  # +0.0 turns -0.0 into 0.0
    return tuple(out)


def gain_to_byte(db: float) -> int:
    return EQ_GAIN_CENTER + int(round(clamp_gains([db] * len(EQ_BANDS_HZ))[0] / EQ_GAIN_STEP))


def byte_to_gain(value: int) -> float:
    return (value - EQ_GAIN_CENTER) * EQ_GAIN_STEP


def format_gain(db: float) -> str:
    return f"{db:+.1f}".replace(".0", "") if db else "0"


def custom_eq_frames(gains):
    """Yield the (opcode, payload) pairs that set a full custom EQ: one per band."""
    import edifier_ctl.protocol as p

    for band, (freq, gain) in enumerate(zip(EQ_BANDS_HZ, clamp_gains(gains))):
        payload = bytes([band, (freq >> 8) & 0xFF, freq & 0xFF, gain_to_byte(gain)])
        yield p.OP_CUSTOM_EQ_SET, payload


def legacy_gains_to_db(gains) -> tuple[float, ...]:
    """Profiles saved by 1.2/1.3 used slider steps of +/-6 shown as dB; keep their shape."""
    try:
        return clamp_gains([float(g) / 2 for g in gains])
    except TypeError:
        return clamp_gains(())


# --- Playback control (AVRCP through the speaker, opcode 0xC2) ---
# Codes from ConneX's music bar; they reach the phone or PC playing over Bluetooth.
MEDIA_CODES = {"play": 0, "pause": 1, "next": 4, "previous": 5}
# 0xC3 (A2DP state) reads 0x0D while audio streams and 0x03 when paused (observed).
A2DP_STREAMING = 0x0D
