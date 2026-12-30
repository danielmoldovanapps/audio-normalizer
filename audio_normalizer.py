#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Daniel Moldovan aka [RO]Daniel
# Contact: rodanielapps@yahoo.com

import os
import re
import json
import threading
from concurrent.futures import ThreadPoolExecutor
import subprocess
import shutil
import urllib.parse
import urllib.request
import urllib.error
import tempfile
import hashlib
import unicodedata
import tkinter as tk

from tkinter import filedialog, messagebox, ttk
from legal_ui import show_legal_dialog, first_launch_legal
from app_paths import app_config_dir, app_cache_dir


# ============================================================
# SETTINGS
# ============================================================

TARGET_DEFAULTS = {
    "I": "-14",
    "TP": "-1.0",
    "LRA": "11"
}

COMMENT_TEXT_DEFAULT = "LUFS -14, Peak -1 by [RO]Daniel"

INPUT_EXTS = {
    ".flac",
    ".mp3",
    ".wav",
    ".m4a",
    ".aac",
    ".ogg",
    ".opus",
    ".wma"
}

HTTP_TIMEOUT = 20

USER_AGENT = (
    "Audio-Normalizer/4.5.5 "
    "(https://github.com/danielmoldovanapps/audio-normalizer; rodanielapps@yahoo.com)"
)


# ============================================================
# GENERAL HELPERS
# ============================================================

def which(cmd):
    return shutil.which(cmd) is not None


def run_cmd(cmd):
    p = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True
    )

    return p.returncode, (p.stdout or "")


def http_get_json(
    url,
    user_agent=USER_AGENT
):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": user_agent,
            "Accept": "application/json",
        }
    )

    with urllib.request.urlopen(
        request,
        timeout=HTTP_TIMEOUT
    ) as response:
        raw = response.read()

    return json.loads(
        raw.decode("utf-8")
    )


def http_download(
    url,
    user_agent=USER_AGENT
):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": user_agent
        }
    )

    with urllib.request.urlopen(
        request,
        timeout=HTTP_TIMEOUT
    ) as response:
        return response.read()


def is_jpeg(data):
    return data.startswith(
        b"\xff\xd8\xff"
    )


def is_png(data):
    return data.startswith(
        b"\x89PNG\r\n\x1a\n"
    )


# ============================================================
# TEXT / MATCHING
# ============================================================

def normalize_music_text(text):
    if not text:
        return ""

    text = str(text).casefold()

    text = text.replace(
        "&",
        " and "
    )

    text = re.sub(
        r"\b(feat\.?|ft\.?|featuring)\b",
        " ",
        text
    )

    text = re.sub(
        r"\b(remaster(ed)?|remastered\s+\d{4})\b",
        " ",
        text
    )

    text = re.sub(
        r"\b(radio\s+edit|single\s+version|album\s+version)\b",
        " ",
        text
    )

    text = re.sub(
        r"[^a-z0-9]+",
        " ",
        text
    )

    return re.sub(
        r"\s+",
        " ",
        text
    ).strip()


def artist_components(text):
    """
    Split artist credits into individual artists.

    Examples:

        Cristina AS XX, Megga Dillah
        Cristina AS XX & Megga Dillah
        Cristina AS XX feat. Megga Dillah

    all become individual artist names.
    """

    if not text:
        return []

    text = str(text)

    text = re.sub(
        r"\b(feat\.?|ft\.?|featuring)\b",
        ",",
        text,
        flags=re.I
    )

    text = re.sub(
        r"\s+&\s+",
        ",",
        text
    )

    text = re.sub(
        r"\s+\band\b\s+",
        ",",
        text,
        flags=re.I
    )

    parts = [
        p.strip()
        for p in text.split(",")
        if p.strip()
    ]

    result = []
    seen = set()

    for part in parts:

        normalized = normalize_music_text(
            part
        )

        if not normalized:
            continue

        if normalized in seen:
            continue

        seen.add(normalized)
        result.append(part)

    return result


def text_similarity(
    wanted,
    actual
):
    wanted = normalize_music_text(
        wanted
    )

    actual = normalize_music_text(
        actual
    )

    if not wanted or not actual:
        return 0

    if wanted == actual:
        return 100

    wanted_tokens = set(
        wanted.split()
    )

    actual_tokens = set(
        actual.split()
    )

    if (
        not wanted_tokens
        or not actual_tokens
    ):
        return 0

    common = (
        wanted_tokens
        & actual_tokens
    )

    token_score = (
        len(common)
        / max(
            len(wanted_tokens),
            len(actual_tokens)
        )
        * 100
    )

    if (
        wanted in actual
        or actual in wanted
    ):
        token_score += 15

    return min(
        int(token_score),
        100
    )


def artist_similarity(
    wanted_artist,
    actual_artist
):
    """
    Collaboration-aware artist matching.
    """

    wanted = normalize_music_text(
        wanted_artist
    )

    actual = normalize_music_text(
        actual_artist
    )

    if not wanted or not actual:
        return 0

    if wanted == actual:
        return 100

    wanted_parts = artist_components(
        wanted_artist
    )

    actual_parts = artist_components(
        actual_artist
    )

    wanted_norm = [
        normalize_music_text(x)
        for x in wanted_parts
    ]

    actual_norm = [
        normalize_music_text(x)
        for x in actual_parts
    ]

    wanted_norm = [
        x for x in wanted_norm
        if x
    ]

    actual_norm = [
        x for x in actual_norm
        if x
    ]

    if (
        not wanted_norm
        or not actual_norm
    ):
        return text_similarity(
            wanted_artist,
            actual_artist
        )

    matches = 0

    for wanted_part in wanted_norm:

        for actual_part in actual_norm:

            if wanted_part == actual_part:
                matches += 1
                break

            if (
                wanted_part in actual_part
                or actual_part in wanted_part
            ):
                matches += 0.8
                break

            if text_similarity(
                wanted_part,
                actual_part
            ) >= 80:
                matches += 0.6
                break

    coverage = (
        matches
        / len(wanted_norm)
    )

    if coverage >= 1:
        return 100

    return int(
        coverage * 100
    )


def combined_track_score(
    wanted_artist,
    wanted_title,
    actual_artist,
    actual_title
):
    artist_score = artist_similarity(
        wanted_artist,
        actual_artist
    )

    title_score = text_similarity(
        wanted_title,
        actual_title
    )

    return (
        artist_score * 0.50
        + title_score * 0.50
    )


# ============================================================
# LOUDNORM
# ============================================================

def extract_loudnorm_json_from_ffmpeg(
    raw_text
):
    candidates = []

    for m in re.finditer(
        r"(\{.*?\})",
        raw_text,
        re.S
    ):

        try:
            obj = json.loads(
                m.group(1)
            )

        except Exception:
            continue

        if (
            isinstance(obj, dict)
            and "target_offset" in obj
            and "input_i" in obj
            and "input_tp" in obj
        ):
            candidates.append(obj)

    return (
        candidates[-1]
        if candidates
        else None
    )


def loudnorm_measure(
    ffmpeg_path,
    infile,
    I,
    TP,
    LRA
):
    cmd = [
        ffmpeg_path,
        "-hide_banner",
        "-nostdin",
        "-i",
        infile,
        "-af",
        (
            f"loudnorm="
            f"I={I}:"
            f"TP={TP}:"
            f"LRA={LRA}:"
            f"dual_mono=true:"
            f"print_format=json"
        ),
        "-f",
        "null",
        "-"
    ]

    rc, raw = run_cmd(cmd)

    if rc != 0:
        return None, raw

    return (
        extract_loudnorm_json_from_ffmpeg(
            raw
        ),
        raw
    )


OUTPUT_FORMATS = {"FLAC": ".flac", "WAV": ".wav", "MP3": ".mp3", "AAC (M4A)": ".m4a", "OGG (Vorbis)": ".ogg"}
SOURCE_OUTPUT_FORMATS = {
    ".flac": "FLAC", ".wav": "WAV", ".mp3": "MP3",
    ".m4a": "AAC (M4A)", ".aac": "AAC (M4A)", ".ogg": "OGG (Vorbis)"
}

def effective_output_options(source_file, selected_options):
    """Probe the actual audio stream; retain its encoding characteristics where possible."""
    options = dict(selected_options)
    if not options.pop("same_as_source", False):
        return options
    probe = shutil.which("ffprobe")
    if not probe:
        raise ValueError("ffprobe is required for Same as source.")
    result = subprocess.run(
        [probe, "-v", "error", "-select_streams", "a:0",
         "-show_entries", "stream=codec_name,sample_rate,channels,bits_per_raw_sample,bits_per_sample,bit_rate,sample_fmt",
         "-of", "json", source_file],
        capture_output=True, text=True, timeout=30)
    if result.returncode:
        raise ValueError("Could not inspect input audio: " + result.stderr.strip()[:200])
    streams = json.loads(result.stdout).get("streams", [])
    if not streams:
        raise ValueError("No audio stream found.")
    audio = streams[0]
    codec = audio.get("codec_name", "")
    codec_to_format = {"flac": "FLAC", "mp3": "MP3", "aac": "AAC (M4A)",
                       "vorbis": "OGG (Vorbis)", "pcm_s16le": "WAV",
                       "pcm_s24le": "WAV", "pcm_s32le": "WAV",
                       "pcm_f32le": "WAV", "pcm_f64le": "WAV"}
    if codec not in codec_to_format:
        raise ValueError(f"Same as source cannot safely preserve codec {codec!r}.")
    options["format"] = codec_to_format[codec]
    options["source_codec"] = codec
    options["same_source_properties"] = True
    options["rate"] = str(audio.get("sample_rate") or 44100)
    options["channel_count"] = int(audio.get("channels") or 2)
    options["source_bit_rate"] = int(audio.get("bit_rate") or 0)
    options["source_depth"] = int(audio.get("bits_per_raw_sample") or audio.get("bits_per_sample") or 0)
    options["source_sample_fmt"] = audio.get("sample_fmt", "")
    return options


def encode_audio(ffmpeg_path, infile, outfile, options=None, audio_filter=None):
    options = options or {"format": "FLAC", "rate": "44100", "channels": "Stereo", "depth": "16", "bitrate": "192", "compression": "8"}
    fmt = options["format"]
    cmd = [ffmpeg_path, "-hide_banner", "-nostdin", "-i", infile,
           "-map", "0:a:0", "-map_metadata", "0", "-vn"]
    if audio_filter:
        cmd += ["-af", audio_filter]
    if options.get("same_source_properties"):
        # Filters require decoding and re-encoding; no claim of bit-identical output.
        cmd += ["-ar", options["rate"], "-ac", str(options["channel_count"])]
        codec = options["source_codec"]
        if codec == "flac":
            cmd += ["-c:a", "flac"]
            if options["source_depth"] in (16, 24):
                cmd += ["-sample_fmt", "s16" if options["source_depth"] == 16 else "s32"]
        elif codec.startswith("pcm_"):
            cmd += ["-c:a", codec]
        elif codec == "vorbis":
            cmd += ["-c:a", "libvorbis"]
        elif codec == "mp3":
            cmd += ["-c:a", "libmp3lame"]
        elif codec == "aac":
            cmd += ["-c:a", "aac"]
        if codec in ("mp3", "aac", "vorbis") and options["source_bit_rate"] > 0:
            cmd += ["-b:a", str(options["source_bit_rate"])]
    else:
        cmd += ["-ar", options["rate"], "-ac", "1" if options["channels"] == "Mono" else "2"]
        if fmt == "FLAC":
            cmd += ["-c:a", "flac", "-sample_fmt", "s16" if options["depth"] == "16" else "s32", "-compression_level", options["compression"]]
        elif fmt == "OGG (Vorbis)":
            cmd += ["-c:a", "libvorbis", "-b:a", options["bitrate"] + "k"]
        elif fmt == "WAV":
            cmd += ["-c:a", "pcm_s16le" if options["depth"] == "16" else "pcm_s24le"]
        else:
            cmd += ["-c:a", "libmp3lame" if fmt == "MP3" else "aac", "-b:a", options["bitrate"] + "k"]
    cmd += ["-y", outfile]
    rc, raw = run_cmd(cmd)
    return rc == 0, raw

def transcode_to_flac(ffmpeg_path, infile, outfile, options=None):
    return encode_audio(ffmpeg_path, infile, outfile, options)

def write_output_metadata(ffmpeg_path, outfile, artist, title, comment, artwork=None):
    # Stream-copy audio so metadata editing never re-encodes the normalized result.
    ext = os.path.splitext(outfile)[1].lower()
    temporary = outfile + ".metadata" + ext
    cmd = [ffmpeg_path, "-hide_banner", "-nostdin", "-i", outfile]
    if artwork and ext in (".flac", ".mp3", ".m4a"):
        cmd += ["-i", artwork, "-map", "0:a:0", "-map", "1:v:0", "-c:a", "copy", "-c:v", "mjpeg", "-disposition:v", "attached_pic"]
    else:
        cmd += ["-map", "0:a:0", "-c", "copy"]
    cmd += ["-map_metadata", "0", "-metadata", "comment=" + comment]
    if artist is not None: cmd += ["-metadata", "artist=" + artist]
    if title is not None: cmd += ["-metadata", "title=" + title]
    if ext == ".mp3": cmd += ["-id3v2_version", "3"]
    cmd += ["-y", temporary]
    rc, raw = run_cmd(cmd)
    if rc == 0: os.replace(temporary, outfile)
    elif os.path.exists(temporary): os.remove(temporary)
    return rc == 0, raw


def loudnorm_apply(
    ffmpeg_path,
    infile,
    outfile,
    I,
    TP,
    LRA,
    params,
    process_lufs=True,
    process_truepeak=True,
    options=None
):
    target_offset = params[
        "target_offset"
    ]

    measured_I = params[
        "input_i"
    ]

    measured_TP = params[
        "input_tp"
    ]

    measured_LRA = params[
        "input_lra"
    ]

    measured_thresh = params[
        "input_thresh"
    ]

    # Keep the unchecked dimension out of the transformation where possible.
    # LUFS-only uses a direct gain from the measured integrated loudness, so
    # it does not impose an artificial True Peak target (FFmpeg loudnorm has
    # a limited TP target range). True-Peak-only uses loudnorm while keeping
    # integrated loudness at the measured value.
    if process_lufs and not process_truepeak:
        gain_db = float(I) - float(measured_I)
        loudnorm_filter = f"volume={gain_db:.6f}dB"
    else:
        effective_I = I if process_lufs else measured_I
        effective_TP = TP
        loudnorm_filter = (
            f"loudnorm="
            f"I={effective_I}:"
            f"TP={effective_TP}:"
            f"LRA={LRA}:"
            f"dual_mono=true:"
            f"offset={target_offset}:"
            f"measured_I={measured_I}:"
            f"measured_TP={measured_TP}:"
            f"measured_LRA={measured_LRA}:"
            f"measured_thresh={measured_thresh}"
        )

    return encode_audio(ffmpeg_path, infile, outfile, options, loudnorm_filter)


# ============================================================
# FILENAME
# ============================================================

def extract_artist_title_from_filename(
    filename
):
    base = os.path.splitext(
        os.path.basename(filename)
    )[0]

    if " - " not in base:
        return None, None

    artist, title = base.split(
        " - ",
        1
    )

    artist = artist.strip()
    title = title.strip()

    if (
        not artist
        or not title
    ):
        return None, None

    return artist, title


# ============================================================
# ARTWORK CACHE
# ============================================================

def safe_filename(text):
    text = text.strip()

    text = re.sub(
        r'[<>:"/\\|?*\x00-\x1f]',
        "_",
        text
    )

    text = re.sub(
        r"\s+",
        " ",
        text
    )

    text = text.strip(" .")

    return (
        text
        if text
        else "unknown"
    )


def artwork_temp_dir():
    path = os.path.join(
        tempfile.gettempdir(),
        "audio_normalizer_artwork"
    )
    os.makedirs(path, exist_ok=True)
    return path


def artist_artwork_cache_dir():
    """Persistent per-user cache for confirmed artist artwork."""
    path = os.path.join(str(app_cache_dir()), "artist-artwork")
    os.makedirs(path, exist_ok=True)
    return path


def primary_artist_name(artist):
    """Drop an explicit featured-artist suffix without breaking real band names."""
    if not artist:
        return ""
    text = str(artist).strip()
    # Do not split on commas, ampersands or the word "and": those are part of
    # legitimate artist names such as "Earth, Wind & Fire" and "Simon & Garfunkel".
    return re.split(
        r"\s+(?:feat\.?|ft\.?|featuring|with|vs\.?)\s+",
        text, maxsplit=1, flags=re.I)[0].strip() or text


def _legacy_artist_artwork_key(artist):
    """Return the pre-accent-folding cache key for backward compatibility."""
    artist = primary_artist_name(artist)
    if not artist:
        return None
    normalized = unicodedata.normalize("NFKC", artist).casefold()
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _artist_artwork_key(artist):
    """Canonical artist key; accents/case/spacing differences share one cache."""
    artist = primary_artist_name(artist)
    if not artist:
        return None
    normalized = unicodedata.normalize("NFKD", artist)
    normalized = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    normalized = unicodedata.normalize("NFKC", normalized).casefold()
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def artist_artwork_cache_metadata_path(artist):
    key = _artist_artwork_key(artist)
    if not key:
        return None
    return os.path.join(artist_artwork_cache_dir(), key + ".json")


def load_artist_artwork_cache_metadata(artist):
    path = artist_artwork_cache_metadata_path(artist)
    if not path or not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, json.JSONDecodeError):
        return {}


def artist_artwork_cache_path(artist):
    key = _artist_artwork_key(artist)
    if not key:
        return None
    # Reuse only a portrait explicitly confirmed as an artist image.
    # Also look for the old accent-sensitive key so caches created for
    # "Valcea" and "Vâlcea" remain usable after the normalization change.
    directory = artist_artwork_cache_dir()
    keys = [key]
    legacy_key = _legacy_artist_artwork_key(artist)
    if legacy_key and legacy_key not in keys:
        keys.append(legacy_key)
    # The old key was accent-sensitive, so the spelling in the current track
    # tags may not be sufficient to reconstruct an older accented cache name.
    # Search the small metadata directory for a confirmed equivalent artist.
    try:
        metadata_files = [name for name in os.listdir(directory) if name.endswith(".json")]
    except OSError:
        metadata_files = []
    for name in metadata_files:
        stem = name[:-5]
        if stem in keys:
            continue
        try:
            with open(os.path.join(directory, name), "r", encoding="utf-8") as f:
                saved_metadata = json.load(f)
            saved_artist = saved_metadata.get("artist", "") if isinstance(saved_metadata, dict) else ""
            if (saved_metadata.get("artist_confirmed_by_user") is True
                    and saved_artist and _artist_artwork_key(saved_artist) == key):
                keys.append(stem)
        except (OSError, ValueError, json.JSONDecodeError, TypeError):
            continue
    for candidate_key in keys:
        metadata_path = os.path.join(directory, candidate_key + ".json")
        try:
            with open(metadata_path, "r", encoding="utf-8") as f:
                metadata = json.load(f)
        except (OSError, ValueError, json.JSONDecodeError):
            metadata = {}
        if not isinstance(metadata, dict) or metadata.get("artist_confirmed_by_user") is not True:
            continue
        for suffix in (".jpg", ".png"):
            path = os.path.join(directory, candidate_key + suffix)
            if not os.path.isfile(path) or os.path.getsize(path) < 1024:
                continue
            try:
                with open(path, "rb") as f:
                    data = f.read(16)
                if not (is_jpeg(data) or is_png(data)):
                    continue
                if candidate_key != key:
                    # Migrate the old entry to the accent-insensitive canonical key.
                    new_path = os.path.join(directory, key + suffix)
                    new_metadata = os.path.join(directory, key + ".json")
                    if not os.path.exists(new_path):
                        shutil.copy2(path, new_path)
                    if not os.path.exists(new_metadata):
                        with open(new_metadata + ".tmp", "w", encoding="utf-8") as f:
                            json.dump(metadata, f, ensure_ascii=False, indent=2)
                        os.replace(new_metadata + ".tmp", new_metadata)
                    return new_path if os.path.isfile(new_path) else path
                return path
            except OSError:
                continue
    return None


def cache_manual_artist_artwork(artist, image_path, metadata=None):
    """Save confirmed artist artwork and optional source/licence information."""
    key = _artist_artwork_key(artist)
    if not key or not image_path:
        return None
    try:
        with open(image_path, "rb") as f:
            data = f.read()
        if not (is_jpeg(data) or is_png(data)) or len(data) < 1024:
            return None
        suffix = ".jpg" if is_jpeg(data) else ".png"
        directory = artist_artwork_cache_dir()
        target = os.path.join(directory, key + suffix)
        temporary = target + ".tmp"
        with open(temporary, "wb") as f:
            f.write(data)
        os.replace(temporary, target)
        other = os.path.join(directory, key + (".png" if suffix == ".jpg" else ".jpg"))
        try:
            os.remove(other)
        except OSError:
            pass

        metadata_path = os.path.join(directory, key + ".json")
        if metadata:
            metadata = dict(metadata)
            metadata.setdefault("artist", primary_artist_name(artist))
            with open(metadata_path + ".tmp", "w", encoding="utf-8") as f:
                json.dump(metadata, f, ensure_ascii=False, indent=2)
            os.replace(metadata_path + ".tmp", metadata_path)
        else:
            # A user-selected replacement must not retain stale previous source credits.
            try:
                os.remove(metadata_path)
            except OSError:
                pass
        return target
    except (OSError, ValueError, TypeError):
        return None


def prepare_artist_artwork_file(ffmpeg_path, source_path, max_dimension=500):
    """Create a bounded-size copy without stretching or upscaling."""
    try:
        with open(source_path, "rb") as f:
            header = f.read(16)
        if is_jpeg(header):
            suffix = ".jpg"
        elif is_png(header):
            suffix = ".png"
        else:
            return source_path

        fd, output_path = tempfile.mkstemp(
            prefix="audio_normalizer_artist_",
            suffix=suffix,
            dir=artwork_temp_dir(),
        )
        os.close(fd)
        vf = (
            f"scale=w='min({int(max_dimension)},iw)':"
            f"h='min({int(max_dimension)},ih)':force_original_aspect_ratio=decrease"
        )
        command = [
            ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y",
            "-i", source_path, "-vf", vf, "-frames:v", "1",
        ]
        if suffix == ".jpg":
            command += ["-q:v", "3"]
        else:
            command += ["-compression_level", "9"]
        command.append(output_path)
        rc, _raw = run_cmd(command)
        if rc == 0 and os.path.isfile(output_path) and os.path.getsize(output_path) >= 1024:
            return output_path
        try:
            os.remove(output_path)
        except OSError:
            pass
    except (OSError, ValueError, TypeError):
        pass
    return source_path


def artwork_temp_file(data):
    if is_jpeg(data):
        suffix = ".jpg"
    elif is_png(data):
        suffix = ".png"
    else:
        return None

    try:
        fd, path = tempfile.mkstemp(
            prefix="artwork_",
            suffix=suffix,
            dir=artwork_temp_dir()
        )
        with os.fdopen(fd, "wb") as f:
            f.write(data)
    except Exception:
        return None

    if (
        not os.path.isfile(path)
        or os.path.getsize(path) < 1024
    ):
        try:
            os.remove(path)
        except OSError:
            pass
        return None

    return path


def remove_temporary_artwork(path):
    if not path:
        return

    try:
        temp_root = os.path.realpath(artwork_temp_dir())
        real_path = os.path.realpath(path)
        if os.path.commonpath([temp_root, real_path]) == temp_root:
            os.remove(real_path)
    except (OSError, ValueError):
        pass




# ============================================================
# ARTWORK SOURCES: artist-only DuckDuckGo-first image search
# ============================================================

SRC_AUTO = "Auto (title, then album/artist)"
SRC_MANUAL = "Manual only"
DEFAULT_ARTWORK_SOURCE = SRC_AUTO
ARTWORK_SOURCES = [SRC_AUTO, SRC_MANUAL]

# Older preferences are safely migrated to Auto; removed online providers are
# not called by this version.
LEGACY_SOURCE_NAMES = {
    "Auto (album/single + artist fallback)": SRC_AUTO,
    "Auto (album + artist artwork)": SRC_AUTO,
    "Auto (try all sources)": SRC_AUTO,
    "Apple / iTunes": SRC_AUTO,
    "TheAudioDB": SRC_AUTO,
    "Discogs": SRC_AUTO,
    "Discogs (free token needed)": SRC_AUTO,
    "Spotify (free keys needed)": SRC_AUTO,
}

APP_VERSION = "4.5.5"
LOOKUP_UA = (
    f"Audio-Normalizer/{APP_VERSION} "
    "(https://github.com/danielmoldovanapps/audio-normalizer; "
    "contact: rodanielapps@yahoo.com)"
)

_json_cache = {}


def artwork_settings_path():
    return str(app_config_dir() / "settings.json")


def load_setting(key, default=None):
    try:
        with open(artwork_settings_path(), "r", encoding="utf-8") as f:
            return json.load(f).get(key, default)
    except Exception:
        return default


def save_setting(key, value):
    try:
        path = artwork_settings_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        old = {}
        try:
            with open(path, "r", encoding="utf-8") as f:
                old = json.load(f)
        except Exception:
            pass
        if value in (None, ""):
            old.pop(key, None)
        else:
            old[key] = value
        with open(path, "w", encoding="utf-8") as f:
            json.dump(old, f, indent=2)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    except Exception:
        pass


def load_artwork_source():
    value = load_setting("artwork_source", DEFAULT_ARTWORK_SOURCE)
    value = LEGACY_SOURCE_NAMES.get(value, value)
    return value if value in ARTWORK_SOURCES else DEFAULT_ARTWORK_SOURCE


def save_artwork_source(value):
    save_setting("artwork_source", value)


# ---------- shared lookup helpers ----------


def http_get_json_retry(url, headers=None, tries=3, timeout=HTTP_TIMEOUT):
    """GET JSON with bounded retries; callers may shorten the network timeout."""
    import time
    hdrs = {"User-Agent": LOOKUP_UA, "Accept": "application/json"}
    hdrs.update(headers or {})
    cached = _json_cache.get(url)
    if cached is not None:
        return cached
    last = None
    for attempt in range(max(1, int(tries))):
        try:
            req = urllib.request.Request(url, headers=hdrs)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            if len(_json_cache) > 300:
                _json_cache.clear()
            _json_cache[url] = data
            return data
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code in (429, 500, 502, 503, 504) and attempt < tries - 1:
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                try:
                    delay = min(float(retry_after), 10)
                except (TypeError, ValueError):
                    delay = 1.5 * (attempt + 1)
                time.sleep(delay)
                continue
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last = exc
            if attempt < tries - 1:
                time.sleep(1.0 * (attempt + 1))
                continue
            raise
    raise last


def download_search_image(url, ffmpeg_path):
    """Download a search-result image and convert supported formats to JPEG/PNG."""
    safe_url = _safe_image_url(url)
    if not safe_url:
        return None
    try:
        request = urllib.request.Request(
            safe_url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*;q=0.8",
            },
        )
        with urllib.request.urlopen(request, timeout=IMAGE_SEARCH_TIMEOUT) as response:
            data = response.read(15_000_000)
        if len(data) < 1024:
            return None
        if is_jpeg(data) or is_png(data):
            return data
        fd, source_path = tempfile.mkstemp(
            prefix="audio_normalizer_search_source_", suffix=".img",
            dir=artwork_temp_dir(),
        )
        os.close(fd)
        output_path = source_path + ".png"
        try:
            with open(source_path, "wb") as image_file:
                image_file.write(data)
            rc, _raw = run_cmd([
                ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y",
                "-i", source_path, "-frames:v", "1", output_path,
            ])
            if rc == 0 and os.path.isfile(output_path) and os.path.getsize(output_path) >= 1024:
                with open(output_path, "rb") as image_file:
                    converted = image_file.read(15_000_000)
                return converted if is_png(converted) else None
        finally:
            for path in (source_path, output_path):
                try:
                    os.remove(path)
                except OSError:
                    pass
    except Exception:
        return None
    return None


def download_candidate_image(candidate, ffmpeg_path):
    """Download a result, falling back to its thumbnail when the full image is blocked."""
    seen = set()
    for field in ("image_url", "thumbnail_url"):
        url = _safe_image_url(candidate.get(field))
        if not url or url in seen:
            continue
        seen.add(url)
        data = download_search_image(url, ffmpeg_path)
        if data:
            return data, field
    return None, None


def _describe_error(exc):
    if isinstance(exc, urllib.error.HTTPError):
        return f"HTTP {exc.code} {exc.reason}"
    return f"{type(exc).__name__}: {exc}"


# ---------- artist-only in-app image providers ----------

IMAGE_SEARCH_TIMEOUT = 10
IMAGE_SEARCH_LIMIT = 6
IMAGE_SEARCH_POOL = 18
IMAGE_SEARCH_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
}


ITUNES_SEARCH_API = "https://itunes.apple.com/search"
TRACK_LOOKUP_TIMEOUT = 8
TRACK_LOOKUP_COUNTRIES = ("RO", "US", "GB")


def _catalog_normalize(value):
    """Accent-insensitive comparison form for Apple catalogue metadata."""
    text = unicodedata.normalize("NFKD", str(value or "").casefold())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"\b(feat\.?|ft\.?|featuring)\b.*$", " ", text)
    text = re.sub(
        r"\s*[\[(](?:radio edit|single version|album version|remaster(?:ed)?(?:\s*\d{4})?|\d{4 remaster})[\])]\s*",
        " ", text, flags=re.I,
    )
    text = re.sub(r"\b(remaster(?:ed)?|radio edit|single version|album version)\b", " ", text, flags=re.I)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _catalog_artist_matches(wanted, actual):
    """Require the requested artist to match an exact credited artist name."""
    wanted_norm = _catalog_normalize(primary_artist_name(wanted))
    actual_norm = _catalog_normalize(actual)
    if not wanted_norm or not actual_norm:
        return False
    if wanted_norm == actual_norm:
        return True
    parts = re.split(
        r"\s*(?:,|;|&|\+|\band\b|\bfeat\.?(?=\s|$)|\bft\.?(?=\s|$)|\bfeaturing\b|\bwith\b|\bvs\.?(?=\s|$))\s*",
        str(actual or ""), flags=re.I,
    )
    return any(_catalog_normalize(part) == wanted_norm for part in parts)


def _catalog_titles_match(wanted, actual):
    wanted_norm = _catalog_normalize(wanted)
    actual_norm = _catalog_normalize(actual)
    return bool(wanted_norm and actual_norm and wanted_norm == actual_norm)


def _catalog_release_type(item, track_title=""):
    """Classify a matched iTunes collection as a single or an album."""
    collection_type = _catalog_normalize(item.get("collectionType", ""))
    collection_name = str(item.get("collectionName") or "").strip()
    name_norm = _catalog_normalize(collection_name)
    track_norm = _catalog_normalize(track_title)
    if "single" in collection_type.split() or re.search(r"\b-?\s*single\s*$", collection_name, re.I):
        return "single"
    # Some Apple song results omit collectionType. The explicit collection
    # name and one/two-track count are the safe fallback signals for a single.
    try:
        track_count = int(item.get("trackCount") or 0)
    except (TypeError, ValueError):
        track_count = 0
    if track_count in (1, 2) and name_norm and name_norm == track_norm:
        return "single"
    return "album"


def lookup_track_release(artist, title, log_callback=None, prefer="single"):
    """Identify the exact track's Apple catalogue release; no image search here.

    Search-engine image queries are built only from the identified collection
    name and artist. The track title is used solely to identify the correct
    catalogue record.
    """
    artist = primary_artist_name(artist)
    title = str(title or "").strip()
    if not artist or not title:
        return None
    log = log_callback or (lambda _message: None)
    cache_key = (_catalog_normalize(artist), _catalog_normalize(title), prefer)
    cached = _track_release_cache.get(cache_key)
    if cached is not None:
        return dict(cached)

    all_matches = []
    seen = set()
    term = f"{artist} {title}"
    for country in TRACK_LOOKUP_COUNTRIES:
        params = urllib.parse.urlencode({
            "term": term,
            "media": "music",
            "entity": "song",
            "limit": 50,
            "country": country,
        })
        url = ITUNES_SEARCH_API + "?" + params
        try:
            data = http_get_json_retry(
                url, tries=1, timeout=TRACK_LOOKUP_TIMEOUT,
            )
        except Exception as exc:
            log(f"  -> Apple catalogue ({country}) unavailable: {_describe_error(exc)}")
            continue
        for item in data.get("results", []) if isinstance(data, dict) else []:
            if not isinstance(item, dict):
                continue
            if item.get("wrapperType") not in (None, "track"):
                continue
            if item.get("kind") not in (None, "song"):
                continue
            if not _catalog_artist_matches(artist, item.get("artistName", "")):
                continue
            if not _catalog_titles_match(title, item.get("trackName", "")):
                continue
            collection_name = str(item.get("collectionName") or "").strip()
            if not collection_name:
                continue
            collection_id = item.get("collectionId")
            track_id = item.get("trackId")
            key = str(collection_id or "") + "|" + str(track_id or "")
            if key == "|":
                key = "|".join((item.get("artistName", ""), item.get("trackName", ""), collection_name))
            if key in seen:
                continue
            seen.add(key)
            release_type = _catalog_release_type(item, title)
            all_matches.append({
                "artist": str(item.get("artistName") or artist),
                "track_title": str(item.get("trackName") or title),
                "release_name": re.sub(r"\s*-\s*Single\s*$", "", collection_name, flags=re.I).strip(),
                "release_type": release_type,
                "collection_name": collection_name,
                "collection_id": collection_id,
                "track_id": track_id,
                "track_count": item.get("trackCount"),
                "release_date": item.get("releaseDate"),
                "country": country,
                "collection_artist": str(item.get("collectionArtistName") or ""),
            })

    if not all_matches:
        log(f"  -> No exact Apple catalogue match for {artist} — {title}.")
        _track_release_cache[cache_key] = None
        return None

    # When the same track appears on both an album and a separately-issued
    # single, prefer the single artwork. Otherwise prefer the fullest album
    # result, then the first country in the configured region order.
    country_rank = {country: index for index, country in enumerate(TRACK_LOOKUP_COUNTRIES)}
    if prefer == "album":
        # The artist's own, earliest album; compilations only as a last resort.
        all_matches.sort(key=lambda item: (
            0 if item["release_type"] == "album" else 1,
            1 if _catalog_normalize(item["collection_artist"]) == "various artists" else 0,
            str(item.get("release_date") or "9999"),
            country_rank.get(item.get("country"), 99),
        ))
    else:
        all_matches.sort(key=lambda item: (
            0 if item["release_type"] == "single" else 1,
            -int(item.get("track_count") or 0),
            country_rank.get(item.get("country"), 99),
        ))
    selected = all_matches[0]
    log(
        f"  -> Identified {selected['release_type']}: "
        f"{selected['release_name']} — {selected['artist']}"
    )
    _track_release_cache[cache_key] = dict(selected)
    return dict(selected)


_track_release_cache = {}


MUSICBRAINZ_SEARCH_API = "https://musicbrainz.org/ws/2/recording"


def _album_lookup_title(title):
    """Drop video/download suffixes that stop a catalogue from matching a song."""
    text = re.sub(
        r"\s*[\[(][^\])]*\b(?:official|video|audio|lyrics?|hd|hq|4k|videoclip)\b[^\])]*[\])]",
        "", str(title or ""), flags=re.I,
    )
    return text.strip() or str(title or "").strip()


def _musicbrainz_album(artist, title, log):
    """Earliest official studio album that contains the song, or None."""
    quoted = [value.replace("\\", " ").replace('"', " ") for value in (title, artist)]
    url = MUSICBRAINZ_SEARCH_API + "?" + urllib.parse.urlencode({
        "query": f'recording:"{quoted[0]}" AND artist:"{quoted[1]}"',
        "fmt": "json", "limit": 100,
    })
    try:
        data = http_get_json_retry(url, tries=1, timeout=TRACK_LOOKUP_TIMEOUT)
    except Exception as exc:
        log(f"  -> MusicBrainz unavailable: {_describe_error(exc)}")
        return None
    albums = []
    for recording in (data.get("recordings") or []) if isinstance(data, dict) else []:
        if not _catalog_titles_match(title, recording.get("title", "")):
            continue
        if not any(_catalog_artist_matches(artist, credit.get("name", ""))
                   for credit in recording.get("artist-credit") or [] if isinstance(credit, dict)):
            continue
        for release in recording.get("releases") or []:
            group = release.get("release-group") or {}
            # Secondary types mark compilations, live albums, remixes and so on.
            if group.get("primary-type") != "Album" or group.get("secondary-types"):
                continue
            if release.get("status") not in (None, "Official") or not release.get("title"):
                continue
            albums.append((str(release.get("date") or "9999"), str(release["title"])))
    if not albums:
        return None
    return {"artist": artist, "track_title": title,
            "release_name": min(albums)[1], "release_type": "album"}


def lookup_track_album(artist, title, log_callback=None):
    """Find which album a song belongs to: Apple first, then MusicBrainz.

    A single is returned only when neither catalogue knows an album.
    """
    log = log_callback or (lambda _message: None)
    artist = primary_artist_name(artist)
    title = _album_lookup_title(title)
    if not artist or not title:
        return None
    apple = lookup_track_release(artist, title, log, prefer="album")
    if apple and apple.get("release_type") == "album" and _catalog_normalize(
            apple.get("collection_artist")) != "various artists":
        return apple
    found = _musicbrainz_album(artist, title, log)
    if found:
        log(f"  -> MusicBrainz album: {found['release_name']} — {artist}")
        return found
    return apple


def release_image_search_query(release):
    """Search for the release cover, never for the artist-plus-track phrase."""
    if not isinstance(release, dict):
        return ""
    artist = str(release.get("artist") or "").strip()
    release_name = str(release.get("release_name") or "").strip()
    if not artist or not release_name:
        return ""
    release_kind = "single" if release.get("release_type") == "single" else "album"
    return f'"{artist}" "{release_name}" {release_kind} cover art'


def title_image_search_query(artist, title):
    """First search: the complete "Artist - Title" phrase."""
    parts = [str(value or "").strip() for value in (artist, title)]
    return " - ".join(part for part in parts if part)


def artist_image_search_query(artist):
    """Return a search phrase containing only the artist name."""
    primary = primary_artist_name(artist)
    return f'"{primary}"' if primary else ""


def _safe_image_url(value):
    value = str(value or "").strip()
    if value.startswith("//"):
        value = "https:" + value
    try:
        parsed = urllib.parse.urlparse(value)
        if parsed.scheme != "https" or not parsed.hostname:
            return ""
        host = parsed.hostname.casefold()
        if host in {"localhost"} or host.endswith(".localhost") or host.endswith(".local"):
            return ""
        return value
    except ValueError:
        return ""


def _normalise_image_candidate(image_url, thumbnail_url=None, title="Image", source="Image search",
                               page_url="", license_name="", attribution=""):
    image = _safe_image_url(image_url)
    if not image:
        return None
    thumb = _safe_image_url(thumbnail_url) or image
    return {
        "image_url": image,
        "thumbnail_url": thumb,
        "title": str(title or "Image")[:240],
        "source": str(source or "Image search"),
        "page_url": _safe_image_url(page_url),
        "license": str(license_name or ""),
        "attribution": str(attribution or ""),
    }


def _duckduckgo_image_search(query, limit=IMAGE_SEARCH_LIMIT):
    """DuckDuckGo Images adapter. This is the primary image-search provider."""
    landing = "https://duckduckgo.com/?" + urllib.parse.urlencode({
        "q": query, "iax": "images", "ia": "images",
    })
    request = urllib.request.Request(landing, headers={
        **IMAGE_SEARCH_HEADERS, "Accept": "text/html,application/xhtml+xml",
    })
    with urllib.request.urlopen(request, timeout=IMAGE_SEARCH_TIMEOUT) as response:
        html = response.read(2 * 1024 * 1024).decode("utf-8", "replace")
    match = re.search(r"""vqd=['\"]([^'\"]+)['\"]""", html)
    if not match:
        match = re.search(r"""vqd=([0-9A-Za-z._-]+)[&;]""", html)
    if not match:
        raise ValueError("DuckDuckGo did not provide an image-search token")
    token = match.group(1)

    candidates, seen = [], set()
    # DDG normally returns a large first batch. Ask for additional batches only
    # if filtering/deduplication leaves fewer than the requested number.
    for offset in (0, 100, 200):
        params = urllib.parse.urlencode({
            "l": "us-en", "o": "json", "q": query, "vqd": token,
            "f": ",,,", "p": "1", "s": offset,
        })
        request = urllib.request.Request(
            "https://duckduckgo.com/i.js?" + params,
            headers={**IMAGE_SEARCH_HEADERS, "Referer": "https://duckduckgo.com/"},
        )
        with urllib.request.urlopen(request, timeout=IMAGE_SEARCH_TIMEOUT) as response:
            payload = json.loads(response.read(3 * 1024 * 1024).decode("utf-8", "replace"))
        items = payload.get("results", [])
        if not items:
            break
        for item in items:
            if not isinstance(item, dict):
                continue
            candidate = _normalise_image_candidate(
                item.get("image"), item.get("thumbnail"), item.get("title") or "DuckDuckGo image",
                "DuckDuckGo Images", item.get("url"),
            )
            if candidate and candidate["image_url"] not in seen:
                seen.add(candidate["image_url"])
                candidates.append(candidate)
                if len(candidates) >= limit:
                    return candidates[:limit]
        if len(items) < 20:
            break
    return candidates[:limit]


def _openverse_image_search(query, limit=IMAGE_SEARCH_LIMIT):
    """Openverse fallback; returns openly-licensed image results and attribution."""
    params = urllib.parse.urlencode({
        "q": query, "page_size": min(max(int(limit), 6), 20), "mature": "false",
    })
    url = "https://api.openverse.org/v1/images/?" + params
    data = http_get_json_retry(url, tries=1, timeout=IMAGE_SEARCH_TIMEOUT)
    candidates = []
    for item in data.get("results", []):
        if not isinstance(item, dict):
            continue
        license_name = item.get("license") or ""
        license_version = item.get("license_version") or ""
        license_label = (str(license_name) + (" " + str(license_version) if license_version else "")).strip()
        candidate = _normalise_image_candidate(
            item.get("url"), item.get("thumbnail"), item.get("title") or "Openverse image",
            "Openverse" + (f" · {license_label}" if license_label else ""),
            item.get("foreign_landing_url"), license_label,
            item.get("attribution") or item.get("creator") or "",
        )
        if candidate:
            candidates.append(candidate)
        if len(candidates) >= limit:
            break
    return candidates


def _wikimedia_commons_image_search(query, limit=IMAGE_SEARCH_LIMIT):
    """Wikimedia Commons fallback using its documented MediaWiki Action API."""
    params = urllib.parse.urlencode({
        "action": "query", "generator": "search", "gsrsearch": query,
        "gsrnamespace": 6, "gsrlimit": min(max(int(limit) * 3, 12), 30),
        "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": 400,
        "format": "json", "formatversion": 2,
    })
    url = "https://commons.wikimedia.org/w/api.php?" + params
    data = http_get_json_retry(url, headers={"Api-User-Agent": LOOKUP_UA},
                               tries=1, timeout=IMAGE_SEARCH_TIMEOUT)
    pages = ((data.get("query") or {}).get("pages") or [])
    if isinstance(pages, dict):
        pages = list(pages.values())
    candidates = []
    for page in pages:
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        metadata = info.get("extmetadata") or {}
        license_name = ((metadata.get("LicenseShortName") or {}).get("value") or "").strip()
        artist = ((metadata.get("Artist") or {}).get("value") or "").strip()
        title = str(page.get("title") or "Wikimedia Commons image")
        candidate = _normalise_image_candidate(
            info.get("url"), info.get("thumburl") or info.get("url"), title,
            "Wikimedia Commons" + (f" · {license_name}" if license_name else ""),
            info.get("descriptionurl"), license_name, artist,
        )
        if candidate:
            candidates.append(candidate)
        if len(candidates) >= limit:
            break
    return candidates


def search_online_image_candidates(query, log_callback=None, limit=IMAGE_SEARCH_LIMIT):
    """Search DDG first, then Openverse and Wikimedia Commons to fill six slots."""
    log = log_callback or (lambda _message: None)
    found, seen = [], set()
    providers = (
        ("DuckDuckGo Images", _duckduckgo_image_search),
        ("Openverse", _openverse_image_search),
        ("Wikimedia Commons", _wikimedia_commons_image_search),
    )
    for name, searcher in providers:
        if len(found) >= limit:
            break
        needed = limit - len(found)
        try:
            log(f"  -> Searching {name} ({len(found)}/{limit} candidates so far)…")
            results = searcher(query, limit=max(needed, limit))
            for item in results:
                key = item.get("image_url")
                if key and key not in seen:
                    seen.add(key)
                    found.append(item)
                    if len(found) >= limit:
                        break
        except Exception as exc:
            log(f"  -> {name} unavailable: {_describe_error(exc)}")
    log(f"  -> Image search returned {len(found)} of {limit} requested candidates.")
    return found[:limit]



def embed_artwork(
    metaflac_path,
    outfile,
    artwork_path
):
    run_cmd([
        metaflac_path,
        "--remove",
        "--block-type=PICTURE",
        outfile
    ])

    rc, raw = run_cmd([
        metaflac_path,
        "--import-picture-from",
        artwork_path,
        outfile
    ])

    if rc != 0:
        return False, raw

    return True, ""


# ============================================================
# FLAC TAGS
# ============================================================

def set_flac_tags(
    metaflac_path,
    outfile,
    artist,
    title,
    comment_text
):
    for tag in (
        "ARTIST",
        "TITLE",
        "COMMENT"
    ):

        run_cmd([
            metaflac_path,
            f"--remove-tag={tag}",
            outfile
        ])

    rc_artist, _ = run_cmd([
        metaflac_path,
        f"--set-tag=ARTIST={artist}",
        outfile
    ])

    rc_title, _ = run_cmd([
        metaflac_path,
        f"--set-tag=TITLE={title}",
        outfile
    ])

    rc_comment, _ = run_cmd([
        metaflac_path,
        f"--set-tag=COMMENT={comment_text}",
        outfile
    ])

    return (
        rc_artist == 0
        and rc_title == 0
        and rc_comment == 0
    )


# ============================================================
# GUI
# ============================================================

class App(tk.Tk):

    def __init__(self):
        super().__init__()

        self.title(
            f"Audio Normalizer {APP_VERSION}"
        )

        # Leave enough horizontal room for the input field and its two
        # adjacent actions on first launch.
        self.geometry("1040x780")
        self.minsize(1000, 740)

        icon_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "icons",
            "audio-normalizer.png"
        )
        if os.path.isfile(icon_path):
            try:
                self._icon_image = tk.PhotoImage(file=icon_path)
                self.iconphoto(True, self._icon_image)
            except tk.TclError:
                self._icon_image = None

        self._stop_flag = (
            threading.Event()
        )
        self.selected_input_files = []

        self.ffmpeg_path = (
            shutil.which("ffmpeg")
            or "ffmpeg"
        )

        self.metaflac_path = (
            shutil.which("metaflac")
            or "metaflac"
        )

        self._build_ui()
        self.after(250, lambda: first_launch_legal(self))

    # --------------------------------------------------------
    # UI
    # --------------------------------------------------------

    def _build_ui(self):

        frm = ttk.Frame(
            self,
            padding=12
        )

        frm.pack(
            fill="both",
            expand=True
        )

        ttk.Label(frm, text="Artwork source:").grid(row=0, column=0, sticky="w")
        self.artwork_source_var = tk.StringVar(value=load_artwork_source())
        source_menu = ttk.Combobox(frm, textvariable=self.artwork_source_var,
                                   values=ARTWORK_SOURCES, state="readonly", width=34)
        source_menu.grid(row=0, column=1, sticky="w", padx=8)
        source_menu.bind("<<ComboboxSelected>>", lambda _event: save_artwork_source(self.artwork_source_var.get()))
        ttk.Label(frm, text="Auto searches by Artist - Title first. You can then search by album, artist or your own words.",
                  wraplength=310).grid(row=0, column=2, sticky="w")

        ttk.Label(
            frm,
            text="Input audio:"
        ).grid(
            row=1,
            column=0,
            sticky="w"
        )

        self.in_dir_var = (
            tk.StringVar()
        )

        self.input_entry = ttk.Entry(
            frm,
            textvariable=self.in_dir_var,
            width=48
        )
        self.input_entry.grid(
            row=1,
            column=1,
            sticky="nswe",
            padx=8
        )

        # Compact picker buttons to match the height of the path entry fields.
        picker_button_style = "PathPicker.TButton"
        ttk.Style(self).configure(picker_button_style, padding=(3, 0))

        input_buttons = ttk.Frame(frm)
        input_buttons.grid(row=1, column=2, sticky="ew", padx=(4, 0))
        # Both input actions share the full action-column width equally.
        input_buttons.columnconfigure(0, weight=1, uniform="input_actions")
        input_buttons.columnconfigure(1, weight=1, uniform="input_actions")
        ttk.Button(
            input_buttons,
            text="Add folder",
            command=self.pick_in_dir,
            style=picker_button_style
        ).grid(row=0, column=0, sticky="ew", padx=(0, 4))
        ttk.Button(
            input_buttons,
            text="Add files",
            command=self.pick_input_files,
            style=picker_button_style
        ).grid(row=0, column=1, sticky="ew", padx=(4, 0))
        self.input_entry.bind("<KeyRelease>", self._clear_selected_files_on_edit)

        ttk.Label(
            frm,
            text="Output folder:"
        ).grid(
            row=2,
            column=0,
            sticky="w",
            pady=(10, 0)
        )

        self.out_dir_var = (
            tk.StringVar(
                value=""
            )
        )

        ttk.Entry(
            frm,
            textvariable=self.out_dir_var,
            width=65
        ).grid(
            row=2,
            column=1,
            sticky="nswe",
            padx=8
        )

        ttk.Button(
            frm,
            text="Choose output",
            command=self.pick_out_dir,
            style=picker_button_style
        ).grid(
            row=2,
            column=2,
            sticky="ew",
            padx=(4, 0)
        )

        row = 3
        export = ttk.LabelFrame(frm, text="Output type and settings", padding=8)
        export.grid(row=row, column=0, columnspan=3, sticky="ew", pady=8)
        self.output_vars = {}
        fields = [("format", "Format", list(OUTPUT_FORMATS), "FLAC"),
                  ("rate", "Sample rate (Hz)", ["44100", "48000", "96000"], "44100"),
                  ("channels", "Channels", ["Stereo", "Mono"], "Stereo"),
                  ("depth", "Bit depth", ["16", "24"], "16"),
                  ("bitrate", "Bitrate (kbps)", ["96", "128", "192", "256", "320"], "192"),
                  ("compression", "FLAC compression", [str(n) for n in range(9)], "8")]
        self.output_widgets = {}
        for n, (key, label, values, default) in enumerate(fields):
            ttk.Label(export, text=label).grid(row=n // 3 * 2, column=n % 3, sticky="w", padx=5)
            var = tk.StringVar(value=default)
            self.output_vars[key] = var
            widget = ttk.Combobox(export, textvariable=var, values=values, state="readonly", width=20)
            widget.grid(row=n // 3 * 2 + 1, column=n % 3, sticky="ew", padx=5, pady=3)
            self.output_widgets[key] = widget
        self.same_as_source_var = tk.BooleanVar(value=False)

        def update_export(event=None):
            """Recalculate *all* widget states after every toggle or format change.

            Always restore Format, Sample Rate and Channels explicitly when
            Same as source is switched off. The old handler re-enabled only
            the format-specific fields, leaving these three permanently disabled.
            """
            fmt = self.output_vars["format"].get()
            rates = ["44100", "48000"] if fmt == "MP3" else ["44100", "48000", "96000"]
            self.output_widgets["rate"].configure(values=rates)
            if self.output_vars["rate"].get() not in rates:
                self.output_vars["rate"].set("48000")

            editable = {
                "format": True,
                "rate": True,
                "channels": True,
                "depth": fmt in ("FLAC", "WAV"),
                "bitrate": fmt in ("MP3", "AAC (M4A)", "OGG (Vorbis)"),
                "compression": fmt == "FLAC",
            }
            from_source = self.same_as_source_var.get()
            for key, widget in self.output_widgets.items():
                widget.configure(state="readonly" if editable[key] and not from_source else "disabled")

        ttk.Checkbutton(
            export, text="Same as source (codec, bitrate, sample rate, channels, bit depth)",
            variable=self.same_as_source_var,
            command=update_export,
        ).grid(row=4, column=0, columnspan=3, sticky="w", padx=5, pady=(8, 3))
        self.output_widgets["format"].bind("<<ComboboxSelected>>", update_export)
        update_export()
        ttk.Label(export, text="Artwork is embedded in FLAC, MP3 and M4A; OGG and WAV receive text tags only.").grid(row=5, column=0, columnspan=3, sticky="w", pady=4)
        row += 1

        ttk.Label(
            frm,
            text="Target LUFS:"
        ).grid(
            row=row,
            column=0,
            sticky="w",
            pady=(10, 0)
        )

        self.i_var = (
            tk.StringVar(
                value=TARGET_DEFAULTS["I"]
            )
        )

        ttk.Entry(
            frm,
            textvariable=self.i_var,
            width=12
        ).grid(
            row=row,
            column=1,
            sticky="w",
            padx=8
        )

        row += 1

        ttk.Label(
            frm,
            text="Target True Peak:"
        ).grid(
            row=row,
            column=0,
            sticky="w"
        )

        self.tp_var = (
            tk.StringVar(
                value=TARGET_DEFAULTS["TP"]
            )
        )

        ttk.Entry(
            frm,
            textvariable=self.tp_var,
            width=12
        ).grid(
            row=row,
            column=1,
            sticky="w",
            padx=8
        )

        row += 1

        process_frame = ttk.LabelFrame(
            frm,
            text="Process",
            padding=(10, 6)
        )
        process_frame.grid(
            row=row,
            column=0,
            columnspan=3,
            sticky="we",
            pady=(8, 4)
        )

        self.process_lufs_var = tk.BooleanVar(value=True)
        self.process_truepeak_var = tk.BooleanVar(value=True)
        self.process_artwork_var = tk.BooleanVar(value=True)

        ttk.Checkbutton(
            process_frame,
            text="LUFS",
            variable=self.process_lufs_var
        ).pack(side="left", padx=(0, 18))

        ttk.Checkbutton(
            process_frame,
            text="True Peak",
            variable=self.process_truepeak_var
        ).pack(side="left", padx=18)

        ttk.Checkbutton(
            process_frame,
            text="Artwork",
            variable=self.process_artwork_var
        ).pack(side="left", padx=18)

        row += 1

        ttk.Label(
            frm,
            text="COMMENT tag:"
        ).grid(
            row=row,
            column=0,
            sticky="w",
            pady=(10, 0)
        )

        self.comment_var = (
            tk.StringVar(
                value=COMMENT_TEXT_DEFAULT
            )
        )

        ttk.Entry(
            frm,
            textvariable=self.comment_var,
            width=60
        ).grid(
            row=row,
            column=1,
            sticky="we",
            padx=8,
            columnspan=2
        )

        row += 1

        ttk.Label(
            frm,
            text=(
                "Accepted input: "
                + ", ".join(
                    sorted(INPUT_EXTS)
                )
            ),
            foreground="#444"
        ).grid(
            row=row,
            column=0,
            columnspan=3,
            sticky="w",
            pady=(0, 8)
        )

        row += 1

        ttk.Label(frm, text="Tags for artist and title will be written based on the filename (Artist - Title).",
                  wraplength=590).grid(row=row, column=0, columnspan=3, sticky="w", pady=(0, 6))
        row += 2

        btns = ttk.Frame(frm)

        btns.grid(
            row=row,
            column=0,
            columnspan=3,
            sticky="we",
            pady=(14, 6)
        )

        self.start_btn = ttk.Button(
            btns,
            text="Start",
            command=self.start
        )

        self.start_btn.pack(
            side="left"
        )

        self.stop_btn = ttk.Button(
            btns,
            text="Stop",
            command=self.stop,
            state="disabled"
        )

        self.stop_btn.pack(
            side="left",
            padx=10
        )

        ttk.Button(
            btns, text="About / Donate",
            command=lambda: show_legal_dialog(self)
        ).pack(side="right")

        self.progress = (
            ttk.Progressbar(
                frm,
                mode="determinate"
            )
        )

        self.progress.grid(
            row=row + 1,
            column=0,
            columnspan=3,
            sticky="we"
        )

        row += 2

        ttk.Label(
            frm,
            text="Log:"
        ).grid(
            row=row,
            column=0,
            sticky="w",
            pady=(10, 0)
        )

        row += 1

        self.log = tk.Text(
            frm,
            height=22
        )

        self.log.grid(
            row=row,
            column=0,
            columnspan=3,
            sticky="nsew"
        )

        ttk.Label(
            frm,
            text=(f"Audio Normalizer {APP_VERSION}  |  "
                  "Proudly made by Daniel Moldovan, aka [RO]Daniel, from Brasov-Romania."),
            foreground="#555"
        ).grid(row=row + 1, column=0, columnspan=3, sticky="w", pady=(6, 0))

        frm.rowconfigure(
            row,
            weight=1
        )

        # Give the text entry and action column room to expand. The action
        # column is shared by the full-width output button and the two
        # half-width input buttons above it.
        frm.columnconfigure(1, weight=1)
        frm.columnconfigure(2, weight=1)

    # --------------------------------------------------------
    # FOLDERS
    # --------------------------------------------------------

    def _clear_selected_files_on_edit(self, _event=None):
        self.selected_input_files = []

    def pick_in_dir(self):
        d = filedialog.askdirectory()
        if d:
            self.selected_input_files = []
            self.in_dir_var.set(d)
            self.out_dir_var.set(os.path.join(os.path.abspath(d), "Normalized"))

    def pick_input_files(self):
        paths = filedialog.askopenfilenames(
            title="Select audio files",
            filetypes=[("Supported audio", "*.flac *.mp3 *.wav *.m4a *.aac *.ogg *.opus *.wma"),
                       ("All files", "*.*")]
        )
        if not paths:
            return
        valid = [os.path.abspath(p) for p in paths
                 if os.path.isfile(p) and os.path.splitext(p)[1].lower() in INPUT_EXTS]
        if not valid:
            messagebox.showerror(
                "No supported audio files",
                "Select at least one supported audio file: " + ", ".join(sorted(INPUT_EXTS))
            )
            return
        self.selected_input_files = sorted(valid)
        if len(valid) == 1:
            self.in_dir_var.set(valid[0])
        else:
            self.in_dir_var.set(f"{len(valid)} audio files selected (first: {os.path.basename(valid[0])})")
        # For a mixed-directory selection, use the first file's directory
        # rather than silently placing output in a broad common ancestor.
        common_dir = os.path.dirname(valid[0])
        self.out_dir_var.set(os.path.join(common_dir, "Normalized"))

    def collect_input_files(self):
        if self.selected_input_files:
            return [p for p in self.selected_input_files
                    if os.path.isfile(p) and os.path.splitext(p)[1].lower() in INPUT_EXTS]
        path = self.in_dir_var.get().strip()
        if os.path.isfile(path):
            return [os.path.abspath(path)] if os.path.splitext(path)[1].lower() in INPUT_EXTS else []
        if os.path.isdir(path):
            return [os.path.join(path, name) for name in sorted(os.listdir(path))
                    if os.path.isfile(os.path.join(path, name))
                    and os.path.splitext(name)[1].lower() in INPUT_EXTS]
        return []

    def pick_out_dir(self):

        d = filedialog.askdirectory()

        if d:
            self.out_dir_var.set(d)

    # --------------------------------------------------------
    # LOG
    # --------------------------------------------------------

    def append_log(self, s):

        self.log.insert(
            "end",
            s + "\n"
        )

        self.log.see(
            "end"
        )

        self.update_idletasks()

    # --------------------------------------------------------
    # IN-APP ARTWORK IMAGE SEARCH
    # --------------------------------------------------------

    def ask_track_artwork_via_search(self, artist, title, cached_artist_path=None, full_artist=None):
        """Search by "Artist - Title" first; album, artist or custom search on demand."""
        primary = primary_artist_name(artist)
        track_title = str(title or "").strip()
        title_query = title_image_search_query(full_artist or artist, track_title)
        result = {"path": None, "error": None}
        done = threading.Event()

        def show_dialog():
            dialog = None
            preview_paths = []
            generation = {"value": 0}
            current_candidates = {"items": [], "kind": "title"}
            active_release = {"value": None}
            completed = {"value": False}
            try:
                dialog = tk.Toplevel(self)
                dialog.title(f"Find cover — {track_title} — {primary}")
                dialog.transient(self)
                dialog.grab_set()
                height = max(600, min(820, dialog.winfo_screenheight() - 80))
                dialog.geometry(f"1080x{height}")
                dialog.minsize(900, 600)

                outer = ttk.Frame(dialog, padding=14)
                outer.pack(fill="both", expand=True)
                heading = ttk.Label(
                    outer,
                    text=f"Find artwork for {title_query}",
                    font=("TkDefaultFont", 11, "bold"), wraplength=950,
                )
                heading.pack(anchor="w", pady=(0, 6))
                status = ttk.Label(
                    outer,
                    text="Searching by artist and title…",
                    wraplength=950,
                )
                status.pack(anchor="w", pady=(0, 10))
                # The footer is packed first so the cards can never push it off screen.
                footer = ttk.Frame(outer)
                footer.pack(fill="x", side="bottom", pady=(10, 0))
                cards = ttk.Frame(outer)
                cards.pack(fill="both", expand=True)

                def finish(path=None):
                    if completed["value"]:
                        return
                    completed["value"] = True
                    result["path"] = path
                    for preview in preview_paths:
                        remove_temporary_artwork(preview)
                    try:
                        if dialog and dialog.winfo_exists():
                            dialog.grab_release()
                            dialog.destroy()
                    except tk.TclError:
                        pass
                    finally:
                        done.set()

                def set_status(message):
                    if dialog and dialog.winfo_exists() and not completed["value"]:
                        status.configure(text=message)

                def show_candidates(candidates, kind):
                    if not dialog.winfo_exists() or completed["value"]:
                        return
                    for child in cards.winfo_children():
                        child.destroy()
                    current_candidates.update({"items": candidates, "kind": kind})
                    release = active_release["value"] or {}
                    release_type = "Single" if release.get("release_type") == "single" else "Album"
                    if kind == "release":
                        label = f"{release_type}-cover candidates for {release.get('release_name', '')}"
                    else:
                        label = {
                            "title": "Results for artist - title",
                            "artist": "Artist-photo candidates",
                            "custom": "Results for your search",
                        }[kind]

                    if not candidates:
                        status.configure(
                            text=(f"No usable images were found for {label}. "
                                  "Try another search below, choose a local image, or continue without artwork.")
                        )
                        return

                    count_note = (
                        f"Found {len(candidates)} of {IMAGE_SEARCH_LIMIT} requested images. "
                        if len(candidates) < IMAGE_SEARCH_LIMIT else
                        f"Found {len(candidates)} images. "
                    )
                    status.configure(
                        text=f"{count_note}{label}. Select a result; if none is correct, search another way below."
                    )
                    for index, candidate in enumerate(candidates[:IMAGE_SEARCH_LIMIT]):
                        type_label = {"title": "Title", "artist": "Artist",
                                      "custom": "Search", "release": release_type}[kind]
                        card = ttk.LabelFrame(
                            cards,
                            text=f"{index + 1}. {type_label} · {candidate.get('source', '')}",
                            padding=8,
                        )
                        card.grid(row=index // 3, column=index % 3, padx=6, pady=4, sticky="nsew")
                        cards.columnconfigure(index % 3, weight=1)
                        cards.rowconfigure(index // 3, weight=1)
                        preview = None
                        preview_path = candidate.get("preview_path")
                        if preview_path and os.path.isfile(preview_path):
                            try:
                                preview = tk.PhotoImage(file=preview_path)
                            except tk.TclError:
                                preview = None
                        if preview is not None:
                            image_label = ttk.Label(card, image=preview)
                            image_label.image = preview
                            image_label.pack(pady=(0, 6))
                        else:
                            ttk.Label(card, text="Preview unavailable", width=28).pack(pady=(20, 20))
                        ttk.Label(
                            card, text=candidate.get("title", "Image")[:80],
                            wraplength=300, justify="center",
                        ).pack(fill="x", pady=(0, 6))
                        ttk.Button(
                            card, text="Choose this image",
                            command=lambda item=candidate, candidate_kind=kind: choose_candidate(item, candidate_kind),
                        ).pack(fill="x")
                    for index in range(3):
                        cards.columnconfigure(index, weight=1)

                def show_confirmation(prepared_path, candidate, kind):
                    if not dialog.winfo_exists() or completed["value"]:
                        remove_temporary_artwork(prepared_path)
                        return
                    confirm = tk.Toplevel(dialog)
                    confirm.title("Confirm artwork")
                    confirm.transient(dialog)
                    confirm.grab_set()
                    frame = ttk.Frame(confirm, padding=14)
                    frame.pack(fill="both", expand=True)
                    preview_path = None
                    photo = None
                    try:
                        fd, preview_path = tempfile.mkstemp(
                            prefix="audio_normalizer_selected_preview_", suffix=".png"
                        )
                        os.close(fd)
                        rc, _raw = run_cmd([
                            self.ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y",
                            "-i", prepared_path,
                            "-vf", "scale=360:260:force_original_aspect_ratio=decrease,"
                                   "pad=360:260:(ow-iw)/2:(oh-ih)/2:color=white",
                            "-frames:v", "1", preview_path,
                        ])
                        if rc == 0 and os.path.isfile(preview_path):
                            photo = tk.PhotoImage(file=preview_path)
                    except Exception:
                        photo = None
                    if photo is not None:
                        image_label = ttk.Label(frame, image=photo)
                        image_label.image = photo
                        image_label.pack(pady=(0, 8))

                    if kind == "artist":
                        prompt = f"Is this a correct representation of {primary}?"
                    elif kind == "release":
                        release = active_release["value"] or {}
                        release_label = "single" if release.get("release_type") == "single" else "album"
                        prompt = (
                            f"Is this the correct {release_label} cover for "
                            f"{release.get('release_name', '')} by {primary}?"
                        )
                    else:
                        prompt = f"Is this the right image for {title_query}?"
                    ttk.Label(frame, text=prompt, font=("TkDefaultFont", 11, "bold"), wraplength=460).pack(pady=(0, 8))
                    ttk.Label(frame, text=f"Source: {candidate.get('source', 'image search')}", wraplength=430).pack(pady=(0, 10))

                    buttons = ttk.Frame(frame)
                    buttons.pack(fill="x")

                    def close(choice):
                        try:
                            confirm.grab_release()
                            confirm.destroy()
                        except tk.TclError:
                            pass
                        if preview_path:
                            try:
                                os.remove(preview_path)
                            except OSError:
                                pass
                        if choice == "retry":
                            remove_temporary_artwork(prepared_path)
                            if dialog.winfo_exists() and not completed["value"]:
                                show_candidates(current_candidates["items"], current_candidates["kind"])
                            return
                        if choice == "once":
                            finish(prepared_path)
                            return
                        cache_metadata = {
                            "selection_method": f"user_selected_{kind}_search",
                            "provider": candidate.get("source"),
                            "image_url": candidate.get("image_url"),
                            "page_url": candidate.get("page_url"),
                            "license": candidate.get("license", ""),
                            "attribution": candidate.get("attribution", ""),
                            "artist": primary,
                            "artist_confirmed_by_user": True,
                        }
                        cached_path = cache_manual_artist_artwork(primary, prepared_path, metadata=cache_metadata)
                        if cached_path:
                            self.append_log(f"  -> Image remembered for future tracks by {primary}.")
                            remove_temporary_artwork(prepared_path)
                            finish(cached_path)
                        else:
                            messagebox.showerror(
                                "Artwork cache error",
                                "The selected image could not be saved for this artist. It will be used for this track only.",
                                parent=dialog,
                            )
                            finish(prepared_path)

                    ttk.Button(
                        buttons, text="Use for this track only",
                        command=lambda: close("once"),
                    ).pack(side="left", padx=4)
                    ttk.Button(
                        buttons, text="Use and remember for this artist",
                        command=lambda: close("yes"),
                    ).pack(side="left", padx=4)
                    ttk.Button(
                        buttons, text="Choose another",
                        command=lambda: close("retry"),
                    ).pack(side="right", padx=4)
                    confirm.protocol("WM_DELETE_WINDOW", lambda: close("retry"))

                def choose_candidate(candidate, kind):
                    if completed["value"]:
                        return
                    chosen_generation = generation["value"]
                    status.configure(text="Downloading the selected image…")
                    for child in cards.winfo_children():
                        for widget in child.winfo_children():
                            if isinstance(widget, ttk.Button):
                                widget.configure(state="disabled")

                    def restore_choices(message):
                        if not dialog.winfo_exists() or completed["value"]:
                            return
                        status.configure(text=message)
                        for child in cards.winfo_children():
                            for widget in child.winfo_children():
                                if isinstance(widget, ttk.Button):
                                    widget.configure(state="normal")

                    def worker():
                        original = None
                        prepared = None
                        try:
                            local_path = candidate.get("local_path")
                            if local_path and os.path.isfile(local_path):
                                with open(local_path, "rb") as image_file:
                                    raw = image_file.read(15_000_000)
                            else:
                                raw, _used_field = download_candidate_image(candidate, self.ffmpeg_path)
                            if not raw:
                                self.after(0, lambda: restore_choices(
                                    "This image and its thumbnail could not be downloaded. The choices remain available; try another image."
                                ))
                                return
                            original = artwork_temp_file(raw)
                            if not original:
                                self.after(0, lambda: restore_choices(
                                    "This result is not a supported JPEG or PNG image. Please choose another."
                                ))
                                return
                            prepared = prepare_artist_artwork_file(self.ffmpeg_path, original, 500)
                            if prepared != original:
                                remove_temporary_artwork(original)
                                original = None
                            def confirm_if_current(path=prepared):
                                if generation["value"] == chosen_generation:
                                    show_confirmation(path, candidate, kind)
                                else:
                                    remove_temporary_artwork(path)
                            self.after(0, confirm_if_current)
                            prepared = None
                        except Exception as exc:
                            message = f"Could not use this image ({type(exc).__name__}). Choose another image."
                            self.after(0, lambda text=message: restore_choices(text))
                        finally:
                            if original:
                                remove_temporary_artwork(original)
                            if prepared:
                                remove_temporary_artwork(prepared)

                    threading.Thread(target=worker, daemon=True).start()

                def prepare_one_preview(candidate):
                    local_path = candidate.get("local_path")
                    if local_path and os.path.isfile(local_path):
                        thumb_path = local_path
                        remove_thumb_after = False
                    else:
                        thumb_data = download_search_image(candidate.get("thumbnail_url"), self.ffmpeg_path)
                        if not thumb_data:
                            return None
                        thumb_path = artwork_temp_file(thumb_data)
                        if not thumb_path:
                            return None
                        remove_thumb_after = True
                    fd, preview_path = tempfile.mkstemp(
                        prefix="audio_normalizer_search_thumb_", suffix=".png"
                    )
                    os.close(fd)
                    rc, _raw = run_cmd([
                        self.ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y",
                        "-i", thumb_path,
                        "-vf", "scale=200:135:force_original_aspect_ratio=decrease,"
                               "pad=200:135:(ow-iw)/2:(oh-ih)/2:color=white",
                        "-frames:v", "1", preview_path,
                    ])
                    if remove_thumb_after:
                        remove_temporary_artwork(thumb_path)
                    if rc == 0 and os.path.isfile(preview_path) and os.path.getsize(preview_path) > 100:
                        candidate["preview_path"] = preview_path
                        preview_paths.append(preview_path)
                        return candidate
                    try:
                        os.remove(preview_path)
                    except OSError:
                        pass
                    return None

                def start_image_search(query, kind, message):
                    generation["value"] += 1
                    this_generation = generation["value"]
                    status.configure(text=message)
                    for child in cards.winfo_children():
                        child.destroy()

                    def worker():
                        try:
                            log_from_worker = lambda message: self.after(
                                0, lambda msg=message: self.append_log(msg)
                            )
                            candidates = search_online_image_candidates(
                                query, log_from_worker, IMAGE_SEARCH_POOL
                            )
                            for item in candidates:
                                item["artwork_kind"] = kind
                            with ThreadPoolExecutor(max_workers=6) as pool:
                                candidates = [
                                    item for item in pool.map(prepare_one_preview, candidates) if item
                                ]
                            candidates = candidates[:IMAGE_SEARCH_LIMIT]
                            if len(candidates) < IMAGE_SEARCH_LIMIT:
                                self.after(0, lambda count=len(candidates): self.append_log(
                                    f"  -> Only {count} usable {kind} image(s) were available."
                                ))
                            def deliver():
                                if dialog.winfo_exists() and not completed["value"] and generation["value"] == this_generation:
                                    show_candidates(candidates, kind)
                            self.after(0, deliver)
                        except Exception as exc:
                            error_text = _describe_error(exc)
                            def report():
                                if dialog.winfo_exists() and not completed["value"] and generation["value"] == this_generation:
                                    status.configure(text=f"Image search failed: {error_text}. Try another search, choose manually, or continue without artwork.")
                            self.after(0, report)

                    threading.Thread(target=worker, daemon=True).start()

                def search_by_title():
                    if completed["value"]:
                        return
                    start_image_search(title_query, "title", f"Searching for {title_query}…")

                def search_by_album():
                    if completed["value"]:
                        return
                    generation["value"] += 1
                    this_generation = generation["value"]
                    status.configure(text="Identifying the album in the music catalogue…")
                    for child in cards.winfo_children():
                        child.destroy()

                    def is_current():
                        return (dialog.winfo_exists() and not completed["value"]
                                and generation["value"] == this_generation)

                    def not_found():
                        status.configure(
                            text=(f"Could not identify the album for {title_query}. "
                                  "Type the album name under 'Other search' and press Search.")
                        )
                        custom_query.set(f"{primary} ")
                        custom_entry.focus_set()
                        custom_entry.icursor("end")

                    def worker():
                        try:
                            log_from_worker = lambda message: self.after(
                                0, lambda msg=message: self.append_log(msg)
                            )
                            release = lookup_track_album(primary, track_title, log_from_worker)
                        except Exception as exc:
                            log_error = f"  -> Album lookup failed: {_describe_error(exc)}"
                            self.after(0, lambda text=log_error: self.append_log(text))
                            release = None

                        def deliver():
                            if not is_current():
                                return
                            if not release:
                                not_found()
                                return
                            active_release["value"] = release
                            release_type = "single" if release.get("release_type") == "single" else "album"
                            start_image_search(
                                release_image_search_query(release), "release",
                                f"Identified {release_type}: {release['release_name']}. Searching for its cover…",
                            )
                        self.after(0, deliver)

                    threading.Thread(target=worker, daemon=True).start()

                def search_artist_only():
                    if completed["value"]:
                        return
                    start_image_search(
                        artist_image_search_query(primary), "artist",
                        f"Searching for images of {primary}…",
                    )

                def search_custom(_event=None):
                    query = custom_query.get().strip()
                    if completed["value"] or not query:
                        return
                    start_image_search(query, "custom", f"Searching for {query}…")

                def use_remembered_image():
                    if completed["value"]:
                        return
                    self.append_log(f"  -> Using the remembered image for {primary}.")
                    finish(cached_artist_path)

                def choose_manual_artwork():
                    if completed["value"]:
                        return
                    path = filedialog.askopenfilename(
                        parent=dialog,
                        title=f"Choose artwork for {track_title}",
                        filetypes=[
                            ("Artwork files", "*.jpg *.jpeg *.png"),
                            ("JPEG", "*.jpg *.jpeg"),
                            ("PNG", "*.png"),
                        ],
                    )
                    if not path:
                        return
                    try:
                        with open(path, "rb") as image_file:
                            data = image_file.read(25_000_000)
                    except OSError as exc:
                        messagebox.showerror("Artwork error", f"Could not read the selected image:\n{exc}", parent=dialog)
                        return
                    if len(data) < 1024 or not (is_jpeg(data) or is_png(data)):
                        messagebox.showerror("Invalid artwork", "Choose a valid JPEG or PNG image.", parent=dialog)
                        return
                    remember = messagebox.askyesnocancel(
                        "Remember artist image",
                        f"Remember this image for future tracks by {primary}?\n\n"
                        "Yes: use it and remember it.\n"
                        "No: use it for this track only.\n"
                        "Cancel: do not use it.",
                        parent=dialog,
                    )
                    if remember is None:
                        return
                    prepared = prepare_artist_artwork_file(self.ffmpeg_path, path, 500)
                    if remember:
                        saved = cache_manual_artist_artwork(primary, prepared, metadata={
                            "selection_method": "local_file_and_user_confirmed",
                            "artist": primary,
                            "artist_confirmed_by_user": True,
                        })
                        if saved:
                            self.append_log(f"  -> Image remembered for future tracks by {primary}.")
                            if prepared != path:
                                remove_temporary_artwork(prepared)
                            finish(saved)
                            return
                        self.append_log("  ! Could not remember the image; using it for this track only.")
                    else:
                        self.append_log("  -> Manually selected artwork for this track only.")
                    finish(prepared)

                searches = ttk.Frame(footer)
                searches.pack(fill="x", pady=(0, 8))
                ttk.Label(searches, text="Search by:").pack(side="left", padx=(0, 8))
                for text, command in (
                    ("Artist - Title", search_by_title),
                    ("Album", search_by_album),
                    ("Artist only", search_artist_only),
                ):
                    ttk.Button(searches, text=text, command=command).pack(side="left", padx=(0, 8))

                custom = ttk.Frame(footer)
                custom.pack(fill="x", pady=(0, 8))
                ttk.Label(custom, text="Other search:").pack(side="left", padx=(0, 8))
                custom_query = tk.StringVar(master=dialog)
                custom_entry = ttk.Entry(custom, textvariable=custom_query)
                custom_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
                custom_entry.bind("<Return>", search_custom)
                ttk.Button(custom, text="Search", command=search_custom).pack(side="left")

                actions = ttk.Frame(footer)
                actions.pack(fill="x")
                if cached_artist_path and os.path.isfile(cached_artist_path):
                    ttk.Button(
                        actions, text="Use remembered artist image", command=use_remembered_image,
                    ).pack(side="left", padx=(0, 8))
                ttk.Button(
                    actions, text="Choose manually…", command=choose_manual_artwork,
                ).pack(side="left", padx=(0, 8))
                ttk.Button(
                    actions, text="Continue without artwork", command=lambda: finish(None),
                ).pack(side="right")
                dialog.protocol("WM_DELETE_WINDOW", lambda: finish(None))

                search_by_title()
                dialog.wait_visibility()
                dialog.focus_set()
            except Exception as exc:
                result["error"] = str(exc)
                try:
                    if dialog and dialog.winfo_exists():
                        dialog.destroy()
                except tk.TclError:
                    pass
                finally:
                    done.set()

        try:
            self.after(0, show_dialog)
            done.wait()
        except Exception as exc:
            result["error"] = str(exc)
            done.set()

        if result.get("error"):
            self.append_log(f"  ! Artwork search window failed: {result['error']}")
            return None
        return result.get("path")

    # --------------------------------------------------------
    # ARTWORK USER PROMPT
    # --------------------------------------------------------

    def ask_artwork_action(
        self,
        artist=None,
        reason="",
        next_source=None
    ):
        result = {
            "action": "continue"
        }

        done = threading.Event()

        def show_dialog():

            dialog = tk.Toplevel(
                self
            )

            dialog.title(
                "Artwork not found"
            )

            dialog.transient(
                self
            )

            dialog.grab_set()

            dialog.geometry(
                "820x300"
            )

            dialog.resizable(
                False,
                False
            )

            frame = ttk.Frame(
                dialog,
                padding=20
            )

            frame.pack(
                fill="both",
                expand=True
            )

            ttk.Label(
                frame,
                text=(
                    "No artwork was found automatically."
                ),
                font=(
                    "TkDefaultFont",
                    11,
                    "bold"
                )
            ).pack(
                anchor="w",
                pady=(0, 10)
            )

            if reason:

                ttk.Label(
                    frame,
                    text=reason,
                    wraplength=600
                ).pack(
                    anchor="w",
                    pady=(0, 15)
                )

            ttk.Label(
                frame,
                text="What would you like to do?"
            ).pack(
                anchor="w",
                pady=(0, 15)
            )

            buttons = ttk.Frame(
                frame
            )

            buttons.pack(
                fill="x",
                pady=(5, 0)
            )

            def continue_without():

                result[
                    "action"
                ] = "continue"

                dialog.grab_release()
                dialog.destroy()

                done.set()

            def try_next():

                result[
                    "action"
                ] = "next"

                dialog.grab_release()
                dialog.destroy()

                done.set()

            def select_manual():

                result[
                    "action"
                ] = "manual"

                dialog.grab_release()
                dialog.destroy()

                done.set()

            ttk.Button(
                buttons,
                text=(
                    "Continue without artwork"
                ),
                command=continue_without
            ).pack(
                side="left",
                padx=(0, 8)
            )

            ttk.Button(
                buttons,
                text=(
                    "Select artwork manually..."
                ),
                command=select_manual
            ).pack(
                side="left",
                padx=8
            )

            if next_source:
                ttk.Button(
                    buttons,
                    text=f"Try next source: {next_source}",
                    command=try_next
                ).pack(
                    side="left",
                    padx=8
                )

            dialog.protocol(
                "WM_DELETE_WINDOW",
                continue_without
            )

        self.after(
            0,
            show_dialog
        )

        done.wait()

        if result["action"] == "next":
            return ARTWORK_NEXT_SOURCE

        # ----------------------------------------------------
        # Manual artwork selection
        # ----------------------------------------------------

        if result["action"] == "manual":

            manual_path = (
                filedialog.askopenfilename(
                    parent=self,
                    title="Select artwork",
                    filetypes=[
                        (
                            "Artwork files",
                            "*.jpg *.jpeg *.png"
                        ),
                        (
                            "JPEG",
                            "*.jpg *.jpeg"
                        ),
                        (
                            "PNG",
                            "*.png"
                        ),
                        (
                            "All files",
                            "*.*"
                        )
                    ]
                )
            )

            if not manual_path:
                return None

            try:

                with open(
                    manual_path,
                    "rb"
                ) as f:
                    data = f.read()

            except Exception as exc:

                messagebox.showerror(
                    "Artwork error",
                    (
                        "Could not read the "
                        "selected image:\n\n"
                        + str(exc)
                    ),
                    parent=self
                )

                return None

            if not (
                is_jpeg(data)
                or is_png(data)
            ):

                messagebox.showerror(
                    "Invalid artwork",
                    (
                        "The selected file is not "
                        "a valid JPEG or PNG image."
                    ),
                    parent=self
                )

                return None

            if artist:
                choice = messagebox.askyesnocancel(
                    "Confirm artist artwork",
                    f"Is this a correct representation for {artist}?\n\n"
                    "Yes: use it and remember it for future tracks by this artist.\n"
                    "No: use it only for this track.\n"
                    "Cancel: do not use this image.",
                    parent=self,
                )
                if choice is None:
                    return None
                prepared_path = prepare_artist_artwork_file(self.ffmpeg_path, manual_path, 500)
                if choice is True:
                    cached_path = cache_manual_artist_artwork(
                        artist,
                        prepared_path,
                        metadata={"selection_method": "local_file_and_user_confirmed", "artist_confirmed_by_user": True},
                    )
                    if cached_path:
                        self.append_log(f"  -> Confirmed artist artwork saved for future tracks by: {artist} (max 500 px per side).")
                    else:
                        self.append_log("  ! Could not save artist artwork to the cache; using it for this track only.")
                    if cached_path:
                        if prepared_path != manual_path:
                            remove_temporary_artwork(prepared_path)
                        return cached_path
                    if prepared_path != manual_path:
                        return prepared_path
                else:
                    self.append_log(f"  -> Using selected artwork for this track only (not cached for {artist}).")
                    if prepared_path != manual_path:
                        return prepared_path

            return manual_path

        return None

    # --------------------------------------------------------
    # VALIDATE
    # --------------------------------------------------------

    def validate(self):

        if not which("ffmpeg"):

            return (
                False,
                "Lipsă ffmpeg (în PATH)."
            )

        if not which("ffprobe"):

            return (
                False,
                "Lipsă ffprobe (în PATH). "
                "Necesită pentru procesarea "
                "tuturor stream-urilor."
            )

        if not self.collect_input_files():
            return (
                False,
                "Choose a valid input folder or one or more supported audio files."
            )

        if not self.out_dir_var.get().strip():

            return (
                False,
                "Output folder invalid."
            )

        return True, ""

    # --------------------------------------------------------
    # START
    # --------------------------------------------------------

    def start(self):

        ok, msg = self.validate()

        if not ok:

            messagebox.showerror(
                "Error",
                msg
            )

            return

        input_description = self.in_dir_var.get().strip()
        input_files = self.collect_input_files()

        out_dir = (
            self.out_dir_var.get().strip()
        )

        I = (
            self.i_var.get().strip()
        )

        TP = (
            self.tp_var.get().strip()
        )

        comment_text = (
            self.comment_var.get().strip()
        )

        output_options = {key: var.get() for key, var in self.output_vars.items()}
        output_options["same_as_source"] = self.same_as_source_var.get()
        files = input_files

        if not files:
            messagebox.showerror(
                "Error",
                "No supported audio files were found in the selected input.\n"
                "Supported extensions: " + ", ".join(sorted(INPUT_EXTS))
            )
            return

        os.makedirs(
            out_dir,
            exist_ok=True
        )

        self._stop_flag.clear()

        self.start_btn.config(
            state="disabled"
        )

        self.stop_btn.config(
            state="normal"
        )

        self.progress[
            "maximum"
        ] = len(files)

        self.progress[
            "value"
        ] = 0

        self.log.delete(
            "1.0",
            "end"
        )

        self.append_log(
            f"Input: {input_description}"
        )

        self.append_log(
            f"Output: {out_dir}"
        )

        self.append_log(
            f"Targets: I={I}, TP={TP}, LRA={TARGET_DEFAULTS['LRA']} (internal)"
        )
        self.append_log(
            "Processing: "
            f"LUFS={'on' if self.process_lufs_var.get() else 'off'}, "
            f"True Peak={'on' if self.process_truepeak_var.get() else 'off'}, "
            f"Artwork={'on' if self.process_artwork_var.get() else 'off'}"
        )

        self.append_log(
            "Output format: " + str(output_options)
        )

        self.append_log(
            "ARTIST/TITLE: extrase din filename "
            "(Artist - Title)"
        )

        self.append_log(
            "COMMENT: written to selected output format"
        )

        # ----------------------------------------------------
        # WORKER
        # ----------------------------------------------------

        def worker():

            for idx, infile in enumerate(
                files,
                start=1
            ):
                fn = os.path.basename(infile)

                if self._stop_flag.is_set():

                    self.append_log(
                        "Oprit de către user."
                    )

                    break

                base = os.path.splitext(
                    fn
                )[0]

                try:
                    file_output_options = effective_output_options(infile, output_options)
                except ValueError as exc:
                    self.append_log(f"  ! {exc}")
                    self.progress["value"] = idx
                    continue
                outfile = os.path.join(
                    out_dir,
                    base + OUTPUT_FORMATS[file_output_options["format"]]
                )

                self.append_log(
                    f"\nProcessing: {fn}"
                )

                self.append_log(
                    f"  -> writing: {outfile}"
                )

                # =================================================
                # ARTIST / TITLE
                # =================================================

                artist, title = extract_artist_title_from_filename(fn)

                if (
                    artist is None
                    or title is None
                ) :

                    self.append_log(
                        "  ! WARNING: filename nu respectă formatul:"
                    )

                    self.append_log(
                        "    Artist - Title.ext"
                    )

                    self.append_log(
                        "  ! Fișierul va fi procesat, "
                        "dar imaginile artistului nu pot fi căutate "
                        "fără numele ARTIST."
                    )

                else:

                    self.append_log(
                        f"  -> ARTIST: {artist}"
                    )

                    self.append_log(
                        f"  -> TITLE:  {title}"
                    )

                # =================================================
                # ARTWORK
                # =================================================

                artwork_path = None

                if self.process_artwork_var.get():
                    if artist is not None:
                        selected_source = self.artwork_source_var.get()
                        cache_artist = primary_artist_name(artist)
                        cached_artist_path = artist_artwork_cache_path(cache_artist)
                        if selected_source != SRC_MANUAL:
                            # "Artist - Title" is searched first. A remembered image
                            # is offered in the dialog and used only if the user picks it.
                            artwork_path = self.ask_track_artwork_via_search(
                                cache_artist, title, cached_artist_path=cached_artist_path,
                                full_artist=artist,
                            )

                        if artwork_path is None and selected_source == SRC_MANUAL:
                            self.append_log("  -> Manual-only mode: waiting for manual artwork selection.")
                            artwork_path = self.ask_artwork_action(
                                artist=cache_artist,
                                reason=(
                                    f"Artist: {artist}\n"
                                    "Manual-only mode is active; online image search was not used."
                                ),
                                next_source=None
                            )
                        elif artwork_path is None and selected_source != SRC_MANUAL:
                            self.append_log(
                                "  -> No image selected; continuing without artwork."
                            )
                    else:
                        self.append_log(
                            "  ! Automatic artist-image search is not possible without ARTIST metadata."
                        )
                        artwork_path = self.ask_artwork_action(
                            artist=None,
                            reason="Artist metadata is unavailable for this track."
                        )
                else:
                    self.append_log("  -> Artwork processing disabled.")

                # =================================================
                # LOUDNESS / TRUE PEAK PROCESSING
                # =================================================

                if (
                    self.process_lufs_var.get()
                    or self.process_truepeak_var.get()
                ):
                    self.append_log("  -> Measuring loudness...")
                    params, measure_raw = loudnorm_measure(
                        self.ffmpeg_path,
                        infile,
                        I,
                        TP,
                        TARGET_DEFAULTS["LRA"]
                    )

                    if not params:
                        self.append_log(
                            "  ! Could not calculate loudness measurement (no JSON loudnorm)."
                        )
                        tail = "\n".join(measure_raw.splitlines()[-80:])
                        if tail.strip():
                            self.append_log(tail)
                        self.progress["value"] = idx
                        continue

                    self.append_log("  -> Loudness measurement OK.")
                    self.append_log("  -> Applying selected audio processing...")
                    ok_apply, apply_raw = loudnorm_apply(
                        self.ffmpeg_path,
                        infile,
                        outfile,
                        I,
                        TP,
                        TARGET_DEFAULTS["LRA"],
                        params,
                        self.process_lufs_var.get(),
                        self.process_truepeak_var.get(),
                        options=file_output_options
                    )
                else:
                    self.append_log("  -> LUFS and True Peak processing disabled; converting only.")
                    ok_apply, apply_raw = transcode_to_flac(
                        self.ffmpeg_path,
                        infile,
                        outfile,
                        file_output_options
                    )

                if not ok_apply:
                    self.append_log("  ! FFmpeg processing failed.")
                    tail = "\n".join(apply_raw.splitlines()[-120:])
                    if tail.strip():
                        self.append_log(tail)
                    remove_temporary_artwork(artwork_path)
                    self.progress["value"] = idx
                    continue

                self.append_log("  -> Audio processing OK.")

                # =================================================
                # TAGS
                # =================================================

                metadata_ok, metadata_raw = write_output_metadata(
                    self.ffmpeg_path, outfile, artist, title, comment_text, artwork_path)
                self.append_log("  -> Tags/artwork saved." if metadata_ok else "  ! Metadata update failed: " + metadata_raw[-1000:])
                if artwork_path and file_output_options["format"] == "WAV":
                    self.append_log("  -> WAV does not embed cover artwork.")

                remove_temporary_artwork(artwork_path)

                self.append_log(
                    "  -> done"
                )

                self.progress[
                    "value"
                ] = idx

            self.start_btn.config(
                state="normal"
            )

            self.stop_btn.config(
                state="disabled"
            )

            self.append_log(
                "\nFinished."
            )

        threading.Thread(
            target=worker,
            daemon=True
        ).start()

    # --------------------------------------------------------
    # STOP
    # --------------------------------------------------------

    def stop(self):
        self._stop_flag.set()


# ============================================================
# MAIN
# ============================================================

if __name__ == "__main__":
    import sys
    if '--license' in sys.argv:
        here = os.path.dirname(os.path.abspath(__file__))
        for filename in ('COPYRIGHT', 'LICENSE'):
            with open(os.path.join(here, filename)) as license_file: print(license_file.read())
        sys.exit(0)

    app = App()

    app.mainloop()
