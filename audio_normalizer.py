#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Daniel Moldovan aka [RO]Daniel
# Contact: rodanielapps@yahoo.com

import os
import re
import json
import threading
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

ITUNES_API = "https://itunes.apple.com/search"
ITUNES_LIMIT = 50

HTTP_TIMEOUT = 20

USER_AGENT = (
    "Audio-Normalizer/4.5.3 "
    "(audio artwork lookup)"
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
    """Persistent per-user cache for artwork selected manually by artist."""
    path = os.path.join(
        str(app_cache_dir()), "artist-artwork"
    )
    os.makedirs(path, exist_ok=True)
    return path


def artist_artwork_cache_path(artist):
    if not artist or not artist.strip():
        return None
    normalized = unicodedata.normalize("NFKC", artist).casefold()
    normalized = re.sub(r"\s+", " ", normalized).strip()
    key = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    directory = artist_artwork_cache_dir()
    for suffix in (".jpg", ".png"):
        path = os.path.join(directory, key + suffix)
        if os.path.isfile(path) and os.path.getsize(path) >= 1024:
            try:
                with open(path, "rb") as f:
                    data = f.read(16)
                if is_jpeg(data) or is_png(data):
                    return path
            except OSError:
                pass
    return None


def cache_manual_artist_artwork(artist, image_path):
    """Save a chosen image for future tracks credited to this artist."""
    if not artist or not image_path:
        return None
    try:
        with open(image_path, "rb") as f:
            data = f.read()
        if not (is_jpeg(data) or is_png(data)) or len(data) < 1024:
            return None
        normalized = unicodedata.normalize("NFKC", artist).casefold()
        normalized = re.sub(r"\s+", " ", normalized).strip()
        key = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        suffix = ".jpg" if is_jpeg(data) else ".png"
        directory = artist_artwork_cache_dir()
        target = os.path.join(directory, key + suffix)
        temporary = target + ".tmp"
        with open(temporary, "wb") as f:
            f.write(data)
        os.replace(temporary, target)
        # Remove an older cache entry if its format changed.
        other = os.path.join(directory, key + (".png" if suffix == ".jpg" else ".jpg"))
        try:
            os.remove(other)
        except OSError:
            pass
        return target
    except (OSError, ValueError):
        return None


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
# ITUNES / APPLE
# ============================================================

def itunes_large_artwork_url(
    url
):
    if not url:
        return None

    large = re.sub(
        r"100x100",
        "1200x1200",
        url
    )

    if large.startswith(
        "http://"
    ):
        large = (
            "https://"
            + large[7:]
        )

    return large


def itunes_search_term(
    term,
    country
):
    params = urllib.parse.urlencode({
        "term": term,
        "media": "music",
        "entity": "song",
        "limit": ITUNES_LIMIT,
        "country": country
    })

    url = (
        ITUNES_API
        + "?"
        + params
    )

    try:

        data = http_get_json(
            url
        )

    except Exception:

        return []

    return data.get(
        "results",
        []
    )


def build_itunes_search_terms(
    artist,
    title
):
    """
    Generate several Apple searches.

    Examples:

        Cristina AS XX, Megga Dillah Soare
        Cristina AS XX & Megga Dillah Soare
        Soare
        Cristina AS XX Soare
        Megga Dillah Soare
    """

    terms = []

    def add(value):

        value = (
            value or ""
        ).strip()

        if not value:
            return

        if value not in terms:
            terms.append(value)

    add(
        f"{artist} {title}"
    )

    normalized_artist = re.sub(
        r"\s*,\s*",
        " & ",
        artist
    )

    add(
        f"{normalized_artist} {title}"
    )

    add(title)

    for component in artist_components(
        artist
    ):
        add(
            f"{component} {title}"
        )

    return terms


def itunes_search(
    artist,
    title,
    log_callback=None
):
    """
    Search multiple countries and
    multiple query forms.
    """

    all_results = []
    seen = set()

    terms = build_itunes_search_terms(
        artist,
        title
    )

    countries = [
        "RO",
        "US",
        "GB",
        "DE",
        "FR",
        "IT",
        "ES"
    ]

    for country in countries:

        for term in terms:

            results = itunes_search_term(
                term,
                country
            )

            for result in results:

                track_id = result.get(
                    "trackId"
                )

                if track_id:

                    key = str(
                        track_id
                    )

                else:

                    key = (
                        result.get(
                            "trackName",
                            ""
                        )
                        + "|"
                        + result.get(
                            "artistName",
                            ""
                        )
                        + "|"
                        + str(
                            result.get(
                                "collectionId",
                                ""
                            )
                        )
                    )

                if key in seen:
                    continue

                seen.add(key)
                all_results.append(
                    result
                )

    if log_callback:

        log_callback(
            "  -> Apple search examined "
            f"{len(all_results)} unique result(s)."
        )

    return all_results


def choose_itunes_result(
    results,
    artist,
    title,
    log_callback=None
):
    if not results:
        return None

    candidates = []

    for result in results:

        if result.get(
            "wrapperType"
        ) != "track":
            continue

        result_artist = result.get(
            "artistName",
            ""
        )

        result_title = result.get(
            "trackName",
            ""
        )

        artwork = result.get(
            "artworkUrl100"
        )

        if (
            not result_artist
            or not result_title
        ):
            continue

        if not artwork:
            continue

        # Never accept another artist's release, or a different song with the same title.
        if not artist_names_match(artist, result_artist):
            continue
        if not title_match(title, result_title):
            continue

        score = combined_track_score(
            artist,
            title,
            result_artist,
            result_title
        )

        normalized_title = (
            normalize_music_text(
                title
            )
        )

        normalized_result_title = (
            normalize_music_text(
                result_title
            )
        )

        if (
            normalized_title
            == normalized_result_title
        ):
            score += 30

        artist_score = artist_similarity(
            artist,
            result_artist
        )

        if artist_score >= 100:
            score += 25

        elif artist_score >= 80:
            score += 15

        elif artist_score >= 60:
            score += 5

        if result.get(
            "collectionName"
        ):
            score += 2

        candidates.append(
            (
                score,
                result
            )
        )

    if not candidates:
        return None

    candidates.sort(
        key=lambda x: x[0],
        reverse=True
    )

    best_score, best = (
        candidates[0]
    )

    if log_callback:

        log_callback(
            "  -> Apple best candidate: "
            + best.get(
                "artistName",
                ""
            )
            + " - "
            + best.get(
                "trackName",
                ""
            )
        )

        log_callback(
            f"  -> Apple match score: "
            f"{best_score:.1f}"
        )

        if best.get(
            "collectionName"
        ):

            log_callback(
                "  -> Apple release: "
                + best[
                    "collectionName"
                ]
            )

    if best_score < 60:
        return None

    return best


def itunes_album_search_term(
    term,
    country
):
    """Search Apple/iTunes for releases rather than individual tracks."""
    params = urllib.parse.urlencode({
        "term": term,
        "media": "music",
        "entity": "album",
        "limit": ITUNES_LIMIT,
        "country": country
    })

    url = ITUNES_API + "?" + params

    try:
        data = http_get_json(url)
    except Exception:
        return []

    return data.get("results", [])


def build_artist_artwork_search_terms(artist):
    """Generate broad artist-focused searches for artwork fallback."""
    terms = []

    def add(value):
        value = (value or "").strip()
        if value and value not in terms:
            terms.append(value)

    add(artist)

    # Collaboration-aware fallbacks: search each credited artist too.
    for component in artist_components(artist):
        add(component)

    return terms


def search_itunes_artist_artwork(
    artist,
    log_callback=None
):
    """
    Artist-first artwork fallback.

    We deliberately do not require the requested track or album to match.
    A strong artist match on any Apple release is sufficient because the
    embedded image is intended to represent the artist, not the exact song.
    """
    terms = build_artist_artwork_search_terms(artist)
    countries = ["RO", "US", "GB", "DE", "FR", "IT", "ES"]
    candidates = []
    seen = set()

    for country in countries:
        for term in terms:
            for result in itunes_album_search_term(term, country):
                collection_id = result.get("collectionId")
                key = str(collection_id) if collection_id else (
                    result.get("artistName", "") + "|"
                    + result.get("collectionName", "") + "|"
                    + result.get("artworkUrl100", "")
                )
                if key in seen:
                    continue
                seen.add(key)

                result_artist = result.get("artistName", "")
                artwork = result.get("artworkUrl100")
                if not result_artist or not artwork:
                    continue

                # Only releases credited to the same artist (exact name match).
                if not artist_names_match(artist, result_artist):
                    continue

                score = artist_similarity(artist, result_artist)

                # Prefer useful artist-representative releases when several
                # otherwise-equivalent releases are returned.
                collection = normalize_music_text(
                    result.get("collectionName", "")
                )
                if any(word in collection for word in (
                    "essentials", "best of", "greatest", "greatest hits",
                    "anthology", "collection", "hits", "the best"
                )):
                    score += 4

                candidates.append((score, result))

    if not candidates:
        return None

    candidates.sort(key=lambda item: item[0], reverse=True)
    best_score, best = candidates[0]

    if log_callback:
        log_callback(
            "  -> Artist artwork fallback candidate: "
            + best.get("artistName", "")
            + " - "
            + best.get("collectionName", "")
        )
        log_callback(
            f"  -> Artist artwork match score: {best_score:.1f}"
        )

    # Require a strong artist identity, but intentionally ignore song/album
    # identity from this point onward.
    if best_score < 70:
        return None

    image_url = itunes_large_artwork_url(best.get("artworkUrl100"))
    if not image_url:
        return None

    try:
        image_data = http_download(image_url)
    except Exception:
        original_url = best.get("artworkUrl100")
        if not original_url:
            return None
        try:
            image_data = http_download(original_url)
        except Exception:
            return None

    saved = artwork_temp_file(image_data)
    if saved and log_callback:
        log_callback(
            "  -> Artist artwork downloaded from another Apple release."
        )
    return saved


def search_itunes_artwork(
    artist,
    title,
    log_callback=None
):
    results = itunes_search(
        artist,
        title,
        log_callback
    )

    result = choose_itunes_result(
        results,
        artist,
        title,
        log_callback
    )

    if not result:
        return None

    image_url = itunes_large_artwork_url(
        result.get("artworkUrl100")
    )

    if not image_url:
        return None

    if log_callback:
        log_callback("  -> Apple artwork URL found.")

    try:
        image_data = http_download(image_url)
    except Exception:
        original_url = result.get("artworkUrl100")
        if not original_url:
            return None
        try:
            image_data = http_download(original_url)
        except Exception:
            return None

    saved = artwork_temp_file(image_data)

    if saved and log_callback:
        log_callback("  -> Apple artwork downloaded to temporary storage.")

    return saved


# ============================================================
# ARTWORK SOURCES: iTunes / MusicBrainz+CAA / Deezer / TheAudioDB
# ============================================================

SRC_AUTO = "Auto (try all sources)"
SRC_ITUNES = "Apple / iTunes"
SRC_MB = "MusicBrainz / Cover Art Archive"
SRC_DEEZER = "Deezer"
SRC_AUDIODB = "TheAudioDB"
SRC_MANUAL = "Manual only"

# Auto is the first choice and the default for new installations.
# Keep Manual only as the final menu option.
DEFAULT_ARTWORK_SOURCE = SRC_AUTO
ARTWORK_SOURCES = [SRC_AUTO, SRC_DEEZER, SRC_ITUNES, SRC_MB, SRC_AUDIODB, SRC_MANUAL]

# Names saved by older versions of the app (Discogs and Spotify were removed).
LEGACY_SOURCE_NAMES = {"Discogs": SRC_DEEZER, "Discogs (free token needed)": SRC_DEEZER,
                       "Spotify (free keys needed)": SRC_DEEZER}

# Order used by "Auto".
# Also the "next source" order.
AUTO_ORDER = [SRC_DEEZER, SRC_ITUNES, SRC_MB, SRC_AUDIODB]

APP_VERSION = "4.5.3"
# MusicBrainz requires a descriptive User-Agent with a version
# and a contact/URL; generic agents are rejected or throttled.
LOOKUP_UA = (
    f"Audio-Normalizer/{APP_VERSION} "
    "( https://github.com/danielmoldovanapps/audio-normalizer )"
)

THEAUDIODB_KEY = "123"  # public test key published by TheAudioDB

_json_cache = {}   # small in-memory cache so repeated passes do not repeat requests
_mb_lock = threading.Lock()
_mb_last_call = [0.0]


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
            os.chmod(path, 0o600)  # may contain an API token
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

def clean_lookup_title(title):
    """Remove noise that stops catalogue searches from matching."""
    t = str(title or "")
    t = re.sub(
        r"[\(\[][^\)\]]*\b(official|video|audio|lyrics?|lyric video|hd|hq|4k|remaster(ed)?|"
        r"radio edit|single version|album version|explicit|clean|visuali[sz]er|feat\.?|ft\.?|featuring)\b[^\)\]]*[\)\]]",
        " ", t, flags=re.I)
    t = re.sub(r"\s+-\s+(remaster(ed)?(\s+\d{4})?|\d{4}\s+remaster(ed)?|radio edit|single version)\s*$", "", t, flags=re.I)
    t = re.sub(r"\b(feat\.?|ft\.?|featuring)\b.*$", "", t, flags=re.I)
    t = re.sub(r"\s+", " ", t).strip(" -_")
    return t or str(title or "").strip()


def lookup_artist_variants(artist):
    """Full credit first, then the first credited artist (Unicode-safe)."""
    first = re.split(
        r"\s*(?:,|;|&|\+|\band\b|\bfeat\.?(?=\s|$)|\bft\.?(?=\s|$)|\bfeaturing\b|\bwith\b|\bvs\.?(?=\s|$))\s*",
        str(artist or ""), flags=re.I)
    out = []
    for v in [artist, next((x for x in first if x.strip()), "")]:
        v = (v or "").strip()
        if v and v not in out:
            out.append(v)
    return out


def lucene_escape(text):
    return re.sub(r'([+\-&|!(){}\[\]^"~*?:\\/])', r"\\\1", str(text))


def http_get_json_retry(url, headers=None, tries=3):
    """GET JSON; retry on 429/5xx with back-off. Raises on final failure."""
    import time
    hdrs = {"User-Agent": LOOKUP_UA, "Accept": "application/json"}
    hdrs.update(headers or {})
    cached = _json_cache.get(url)
    if cached is not None:
        return cached
    last = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers=hdrs)
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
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


def download_image(url, headers=None):
    """Download an image; return bytes only if it is a real JPEG/PNG."""
    if not url:
        return None
    if url.startswith("//"):
        url = "https:" + url
    hdrs = {"User-Agent": LOOKUP_UA, "Accept": "image/jpeg,image/png,image/*;q=0.8"}
    hdrs.update(headers or {})
    try:
        req = urllib.request.Request(url, headers=hdrs)
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
            data = resp.read(15_000_000)
    except Exception:
        return None
    return data if (is_jpeg(data) or is_png(data)) and len(data) >= 1024 else None


def _describe_error(exc):
    if isinstance(exc, urllib.error.HTTPError):
        return f"HTTP {exc.code} {exc.reason}"
    return f"{type(exc).__name__}: {exc}"


def _pair_score(want_artist, want_title, got_artist, got_title):
    a = artist_similarity(want_artist, got_artist)
    t = text_similarity(want_title, got_title) if want_title else 60
    return a * 0.55 + t * 0.45, a, t


# ---------- strict matching (artist must be right; never use another artist's art) ----------

def strict_norm(text):
    """Accent-insensitive, case-insensitive, Unicode-aware normalisation (keeps Cyrillic, Greek...)."""
    t = unicodedata.normalize("NFKD", str(text or ""))
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.casefold().replace("&", " and ")
    t = re.sub(r"[\W_]+", " ", t).strip()
    t = re.sub(r"^the\s+", "", t)
    return t


def strict_artist_parts(text):
    """Split a credit like 'A feat. B & C' into normalised names (no fuzzy matching)."""
    parts = re.split(
        r"\s*(?:,|;|&|\+|\band\b|\bfeat\.?(?=\s|$)|\bft\.?(?=\s|$)|\bfeaturing\b|\bwith\b|\bvs\.?(?=\s|$))\s*",
        str(text or ""), flags=re.I)
    out = []
    for p in parts:
        n = strict_norm(p)
        if n and n not in out:
            out.append(n)
    return out


_GENERIC_ARTISTS = {"various artists", "various", "unknown", "unknown artist", "va", "soundtrack", "n a"}


def artist_names_match(wanted, actual):
    """
    True only when the actual credit contains one of the wanted artists as an
    EXACT (normalised) name. 'Daft Punk Tribute' does not match 'Daft Punk'.
    """
    w_full, a_full = strict_norm(wanted), strict_norm(actual)
    if not w_full or not a_full or a_full in _GENERIC_ARTISTS:
        return False
    if w_full.replace(" ", "") == a_full.replace(" ", ""):
        return True
    w = {x.replace(" ", "") for x in strict_artist_parts(wanted)} - {x.replace(" ", "") for x in _GENERIC_ARTISTS}
    a = {x.replace(" ", "") for x in strict_artist_parts(actual)}
    return bool(w & a)


def title_match(wanted, actual):
    """Same song: equal after cleaning (feat./remaster/video tags removed), or near-identical words."""
    w = strict_norm(clean_lookup_title(wanted))
    a = strict_norm(clean_lookup_title(actual))
    if not w or not a:
        return False
    if w.replace(" ", "") == a.replace(" ", ""):
        return True
    ws, as_ = set(w.split()), set(a.split())
    return len(ws & as_) / max(len(ws | as_), 1) >= 0.85


def most_common_url(urls):
    from collections import Counter
    urls = [u for u in urls if u]
    if not urls:
        return None
    counts = Counter(urls)
    best = max(counts.values())
    return next(u for u in urls if counts[u] == best)


# ---------- MusicBrainz / Cover Art Archive ----------

def _mb_get(path, params):
    """Rate-limited (1 request/second) MusicBrainz call."""
    import time
    with _mb_lock:
        wait = 1.1 - (time.monotonic() - _mb_last_call[0])
        if wait > 0:
            time.sleep(wait)
        try:
            return http_get_json_retry(
                "https://musicbrainz.org/ws/2/" + path + "?" + urllib.parse.urlencode(params),
                tries=4)
        finally:
            _mb_last_call[0] = time.monotonic()


def _caa_front(kind, mbid):
    for size in ("front-500", "front-1200", "front"):
        data = download_image(f"https://coverartarchive.org/{kind}/{mbid}/{size}")
        if data:
            return data
    return None


def _mb_credit(entry):
    return " & ".join(
        (c.get("name") or (c.get("artist") or {}).get("name") or "")
        for c in entry.get("artist-credit", []) if isinstance(c, dict))


def search_musicbrainz_artwork(artist, title, log_callback=None, exact_only=False):
    log = log_callback or (lambda _m: None)
    clean = clean_lookup_title(title)
    try:
        # 1) the exact recording by the exact artist -> releases it appears on
        exact = []
        for art in lookup_artist_variants(artist):
            data = _mb_get("recording/", {
                "query": f'recording:"{lucene_escape(clean)}" AND artist:"{lucene_escape(art)}"',
                "fmt": "json", "limit": 15})
            for rec in data.get("recordings", []):
                if int(rec.get("score", 0)) < 80:
                    continue
                if not (artist_names_match(artist, _mb_credit(rec)) and title_match(clean, rec.get("title", ""))):
                    continue
                for rel in rec.get("releases", []):
                    if rel.get("id"):
                        exact.append(("release", rel["id"]))
                    gid = (rel.get("release-group") or {}).get("id")
                    if gid:
                        exact.append(("release-group", gid))
            if exact:
                break
        for kind, mbid in list(dict.fromkeys(exact))[:12]:
            img = _caa_front(kind, mbid)
            if img:
                log("  -> MusicBrainz: exact track match.")
                return artwork_temp_file(img)
        if exact_only:
            log("  -> MusicBrainz: no exact track match with cover art.")
            return None

        # 2) any album by the same artist
        groups = []
        for art in lookup_artist_variants(artist):
            data = _mb_get("release-group/", {
                "query": f'artist:"{lucene_escape(art)}" AND primarytype:album',
                "fmt": "json", "limit": 25})
            for rg in data.get("release-groups", []):
                if int(rg.get("score", 0)) >= 80 and artist_names_match(artist, _mb_credit(rg)):
                    groups.append(rg["id"])
            if groups:
                break
        for gid in groups[:10]:
            img = _caa_front("release-group", gid)
            if img:
                log("  -> MusicBrainz: no exact track; using another release by the same artist.")
                return artwork_temp_file(img)
        log("  -> MusicBrainz: nothing found for this artist with cover art.")
    except Exception as exc:
        log(f"  -> MusicBrainz lookup error: {_describe_error(exc)}")
    return None


# ---------- Deezer (no key needed) ----------

def search_deezer_artwork(artist, title, log_callback=None, exact_only=False):
    log = log_callback or (lambda _m: None)
    clean = clean_lookup_title(title)

    def tracks(query, limit):
        data = http_get_json_retry(
            "https://api.deezer.com/search?" + urllib.parse.urlencode({"q": query, "limit": limit}))
        if isinstance(data, dict) and data.get("error"):
            raise RuntimeError(str(data["error"]))
        for item in data.get("data", []):
            album = item.get("album") or {}
            if album.get("md5_image"):   # empty hash = Deezer's "no cover" placeholder
                yield item, album.get("cover_xl") or album.get("cover_big") or album.get("cover_medium")

    try:
        variants = lookup_artist_variants(artist)
        # 1) exact song by the exact artist
        queries = [f'artist:"{a}" track:"{clean}"' for a in variants] + [f"{variants[-1]} {clean}"]
        for q in queries:
            for item, cover in tracks(q, 25):
                if (artist_names_match(artist, (item.get("artist") or {}).get("name", ""))
                        and title_match(clean, item.get("title", ""))):
                    img = download_image(cover)
                    if img:
                        log("  -> Deezer: exact track match.")
                        return artwork_temp_file(img)
        if exact_only:
            log("  -> Deezer: no exact track match.")
            return None

        # 2) any release by the same artist
        pool = []
        for a in variants:
            for item, cover in tracks(f'artist:"{a}"', 50):
                if artist_names_match(artist, (item.get("artist") or {}).get("name", "")):
                    pool.append(cover)
            if pool:
                break
        url = most_common_url(pool)
        if url:
            img = download_image(url)
            if img:
                log("  -> Deezer: no exact track; using another release by the same artist.")
                return artwork_temp_file(img)

        # 3) the artist's own picture
        for a in variants:
            data = http_get_json_retry(
                "https://api.deezer.com/search/artist?" + urllib.parse.urlencode({"q": a, "limit": 5}))
            for ar in data.get("data", []):
                pic = ar.get("picture_xl") or ""
                if artist_names_match(artist, ar.get("name", "")) and pic and "/artist//" not in pic:
                    img = download_image(pic)
                    if img:
                        log("  -> Deezer: using the artist's picture.")
                        return artwork_temp_file(img)
        log("  -> Deezer: nothing found for this artist.")
    except Exception as exc:
        log(f"  -> Deezer lookup error: {_describe_error(exc)}")
    return None


# ---------- TheAudioDB ----------

def search_theaudiodb_artwork(artist, title, log_callback=None, exact_only=False):
    log = log_callback or (lambda _m: None)
    clean = clean_lookup_title(title)
    base = f"https://www.theaudiodb.com/api/v1/json/{THEAUDIODB_KEY}/"
    try:
        variants = lookup_artist_variants(artist)
        for art in variants:
            data = http_get_json_retry(
                base + "searchtrack.php?" + urllib.parse.urlencode({"s": art, "t": clean}))
            for tr in (data or {}).get("track") or []:
                if not (artist_names_match(artist, tr.get("strArtist", ""))
                        and title_match(clean, tr.get("strTrack", ""))):
                    continue
                urls = []
                if tr.get("idAlbum"):
                    alb = http_get_json_retry(base + "album.php?" + urllib.parse.urlencode({"m": tr["idAlbum"]}))
                    urls += [a.get("strAlbumThumb") for a in (alb or {}).get("album") or []]
                urls.append(tr.get("strTrackThumb"))
                for u in urls:
                    img = download_image(u)
                    if img:
                        log("  -> TheAudioDB: exact track match.")
                        return artwork_temp_file(img)
        if exact_only:
            log("  -> TheAudioDB: no exact track match.")
            return None
        for art in variants:
            data = http_get_json_retry(base + "searchalbum.php?" + urllib.parse.urlencode({"s": art}))
            urls = [a.get("strAlbumThumb") for a in (data or {}).get("album") or []
                    if artist_names_match(artist, a.get("strArtist", ""))]
            url = most_common_url(urls)
            if url:
                img = download_image(url)
                if img:
                    log("  -> TheAudioDB: no exact track; using another release by the same artist.")
                    return artwork_temp_file(img)
        log("  -> TheAudioDB: nothing found for this artist.")
    except Exception as exc:
        log(f"  -> TheAudioDB lookup error: {_describe_error(exc)}")
    return None


# ============================================================
# ARTWORK PIPELINE
# ============================================================

ARTWORK_NEXT_SOURCE = "__next_source__"   # returned by the "not found" dialog


def available_artwork_sources():
    """Concrete sources in the order they are tried."""
    return list(AUTO_ORDER)


def sources_covered_by(source):
    """Which concrete sources a selection has already tried."""
    source = LEGACY_SOURCE_NAMES.get(source, source)
    if source in (SRC_AUTO, SRC_MANUAL):
        return available_artwork_sources()
    return [source]


def remaining_artwork_sources(tried):
    return [n for n in available_artwork_sources() if n not in tried]


def search_artwork_source(name, artist, title, log_callback, exact_only=False):
    """
    Run exactly one concrete source. Returns a temp image path or None.
    exact_only=True: only accept the same song by the same artist.
    Otherwise: same song, else any release by the SAME artist (never another artist).
    """
    providers = {
        SRC_DEEZER: lambda: search_deezer_artwork(artist, title, log_callback, exact_only),
        SRC_ITUNES: lambda: (
            search_itunes_artwork(artist, title, log_callback)
            or (None if exact_only else search_itunes_artist_artwork(artist, log_callback))),
        SRC_MB: lambda: search_musicbrainz_artwork(artist, title, log_callback, exact_only),
        SRC_AUDIODB: lambda: search_theaudiodb_artwork(artist, title, log_callback, exact_only),
    }
    log_callback(f"  -> Searching artwork source: {name}" + (" (exact track)" if exact_only else "") + "...")
    try:
        result = providers[name]()
    except Exception as exc:
        log_callback(f"  -> {name} failed: {_describe_error(exc)}")
        result = None
    if result:
        log_callback(f"  -> Artwork found via {name}.")
    return result


def find_artwork(
    artist,
    title,
    log_callback,
    source=None
):
    source = LEGACY_SOURCE_NAMES.get(source, source)
    if source not in ARTWORK_SOURCES:
        source = DEFAULT_ARTWORK_SOURCE

    if source == SRC_MANUAL:
        log_callback("  -> Manual-only mode selected; online artwork lookup skipped.")
        return None

    if source == SRC_AUTO:
        # Pass 1: the exact song on any source. Pass 2: any release by the same artist.
        for exact_only in (True, False):
            for name in available_artwork_sources():
                result = search_artwork_source(name, artist, title, log_callback, exact_only)
                if result:
                    return result
        log_callback("  ! No artwork found via any source.")
        return None

    result = search_artwork_source(source, artist, title, log_callback)
    if result:
        return result
    nxt = remaining_artwork_sources([source])
    log_callback(
        f"  ! No artwork found via {source}."
        + (f" Next available source: {nxt[0]}." if nxt else "")
    )
    return None


# ============================================================
# FLAC ARTWORK
# ============================================================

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
        ttk.Label(frm, text="Auto tries every source; if none are found, you can add artwork manually.",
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
            sticky="we",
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
            sticky="we",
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
                cached_path = cache_manual_artist_artwork(
                    artist,
                    manual_path
                )
                if cached_path:
                    self.append_log(
                        f"  -> Saved manual artwork for future files by: {artist}"
                    )
                else:
                    self.append_log(
                        "  ! Could not save artwork to the artist cache; "
                        "this selection will still be used for the current file."
                    )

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
                        "dar artwork automat nu poate "
                        "fi căutat fără ARTIST + TITLE."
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
                    if (
                        artist is not None
                        and title is not None
                    ):
                        artwork_path = artist_artwork_cache_path(artist)
                        if artwork_path:
                            self.append_log(
                                f"  -> Reusing saved manual artwork for artist: {artist}"
                            )
                        else:
                            artwork_path = find_artwork(
                                artist,
                                title,
                                self.append_log,
                                source=self.artwork_source_var.get()
                            )

                        if artwork_path is None:
                            selected_source = self.artwork_source_var.get()
                            self.append_log(
                                "  ! No artwork was found automatically."
                                if selected_source != SRC_MANUAL
                                else "  -> Manual-only mode: waiting for manual artwork selection."
                            )
                            tried = sources_covered_by(selected_source)
                            while True:
                                remaining = ([] if selected_source == SRC_MANUAL
                                             else remaining_artwork_sources(tried))
                                artwork_path = self.ask_artwork_action(
                                    artist=artist,
                                    reason=(
                                        f"Artist: {artist}\n"
                                        f"Title: {title}\n"
                                        + ("Manual-only mode is active; online sources were not searched."
                                           if selected_source == SRC_MANUAL
                                           else f"Already tried: {', '.join(tried)}")
                                    ),
                                    next_source=remaining[0] if remaining else None
                                )
                                if artwork_path != ARTWORK_NEXT_SOURCE:
                                    break
                                name = remaining[0]
                                tried.append(name)
                                artwork_path = search_artwork_source(
                                    name, artist, title, self.append_log
                                )
                                if artwork_path:
                                    break
                    else:
                        self.append_log(
                            "  ! Automatic artwork search is not possible."
                        )
                        artwork_path = self.ask_artwork_action(
                            artist=None,
                            reason=(
                                "Artist and title metadata are unavailable for this track."
                            )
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
