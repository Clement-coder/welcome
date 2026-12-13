"""
WELCOME HOME AI  -  personal greeter for Clement Raymond
=================================================
Notices when your phone comes home (into Bluetooth range of this computer)
and greets you out loud with a natural AI voice.

COMMANDS
  python3 welcome_home.py --setup    pick the device that tells it you're home
  python3 welcome_home.py --list     show paired devices and whether yours is in range
  python3 welcome_home.py --test     hear a greeting right now
  python3 welcome_home.py --test all hear every greeting (or: --test morning / afternoon /
                                     evening / night)
  python3 welcome_home.py --gmail    connect Gmail, for a brief on new emails after the greeting
  python3 welcome_home.py --test email   hear just the Gmail brief (emails from the last 24 hours)
  python3 welcome_home.py            watch for you coming home (Ctrl+C to stop)

SETUP ON LINUX (Ubuntu)
  1. Pair your phone with this computer (Settings > Bluetooth).
  2. python3 welcome_home.py --setup    and choose your phone.
  3. python3 welcome_home.py --test     to hear it.
  The voice libraries live in the .venv folder next to this file and are used
  automatically. It starts by itself when you log in (a "welcome-home" service):
      systemctl --user status welcome-home          is it running?
      journalctl --user -u welcome-home -f          see what it's doing
      systemctl --user disable --now welcome-home   switch it off

GMAIL BRIEF (optional)
  Right after the greeting, Sonia tells you about unread emails that reached your
  Primary inbox while you were away: how many, who the newest 5 are from and what
  they're about - or "No new emails while you were away."
  1. Turn on 2-Step Verification:  https://myaccount.google.com/security
  2. Create an app password (name it "Welcome Home"):
         https://myaccount.google.com/apppasswords
  3. python3 welcome_home.py --gmail      and paste the app password when asked.
  It's saved in gmail_login.txt next to this file (private, never uploaded to GitHub).
  This program only reads who emailed you and the subject; it never changes,
  deletes or sends anything, and your emails stay unread. To disconnect, delete
  gmail_login.txt, or remove the app password on the page in step 2.

SETUP ON WINDOWS / macOS
  1. Install Python 3.9+  (python.org - tick "Add Python to PATH" on Windows)
  2. pip install edge-tts pygame pyttsx3 numpy
  3. Pair your phone, then:  python welcome_home.py --setup
  4. python welcome_home.py --test,  then  python welcome_home.py
  Windows autostart: Win+R, shell:startup, add a shortcut to
      pythonw "C:\\path\\to\\welcome_home.py"

HOW IT KNOWS YOU'RE HOME
  It watches one Bluetooth device (DEVICE_NAME): your phone, or a speaker you
  switch on when you get in. Once that device has been gone AWAY_MINUTES, the
  next time it shows up you get greeted.
  Linux: every few seconds it asks the device for its Bluetooth name, so it only
  needs Bluetooth on - it doesn't have to be connected. If the device is a
  speaker, it's connected and the welcome plays through it.
  Windows/macOS: it waits for the device to connect to the computer.

VOICE
  Microsoft neural voices via edge-tts (free). Every greeting is downloaded
  once and kept in voice_cache, so it plays instantly and works without
  internet. If a line isn't cached and there's no internet, it falls back to
  the computer's built-in voice.
  The lab sound (chime, echoes, reverb, hum - see LAB_ settings) is added on
  this computer and saved as a .wav next to the downloaded voice.
"""

import asyncio
import datetime
import hashlib
import os
import platform
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave

# ============================ YOUR SETTINGS ============================

YOUR_NAME = "Clement Raymond"

# The device that tells it you're home: your phone, or a Bluetooth speaker you switch
# on when you get in (the welcome then plays through that speaker). Part of its name
# (case doesn't matter) or its Bluetooth address. Easiest: python3 welcome_home.py --setup
DEVICE_NAME = '41:42:0D:7F:29:19'  # JACK MASTER SP-6347

# The AI voice. Some cool options:
#   "en-US-GuyNeural"         deep, confident American male
#   "en-US-AndrewNeural"      warm, smooth American male
#   "en-GB-RyanNeural"        crisp British male (Jarvis vibe)
#   "en-GB-SoniaNeural"       polished British female (sleek AI assistant)
#   "en-GB-LibbyNeural"       warm British female
#   "en-US-AriaNeural"        confident American female
#   "en-US-AvaNeural"         expressive, caring American female
#   "en-US-JennyNeural"       calm, soothing American female
#   "en-NG-AbeoNeural"        Nigerian English male
#   "en-NG-EzinneNeural"      Nigerian English female
VOICE = "en-GB-SoniaNeural"
VOICE_RATE = "-5%"     # slower = more dramatic, e.g. "-10%"; faster e.g. "+10%"
VOICE_PITCH = "+0Hz"   # lower = deeper, e.g. "-4Hz"

# Lab sound: makes it sound like an AI speaking to you inside a high-tech lab.
LAB_ECHO = 0.3         # echo + room: 0 = plain voice, 0.3 light, 0.6 strong, 1 huge hall
LAB_CHIME = True       # soft "system online" chime before it speaks
LAB_HUM = False        # True = very faint machine hum in the background

CHECK_EVERY_SECONDS = 2   # how often to check the device
AWAY_MINUTES = 0          # how long the device must be gone before its return gets a greeting.
                          # 0 = greet every time it comes back (speaker). For a phone use 10,
                          # so Bluetooth blips don't set it off.

# Gmail brief after the greeting (connect with:  python3 welcome_home.py --gmail)
GMAIL_BRIEF = True        # False = no email brief
GMAIL_READ_OUT = 5        # read out sender + subject of this many of the newest; the rest are counted

# The greeting for each time of day. Add more lines to a time of day and one is
# picked at random (never the same twice in a row). {name} becomes YOUR_NAME.
#   morning 5am-12pm, afternoon 12pm-5pm, evening 5pm-10pm, night 10pm-5am
GREETINGS = {
    "morning": [
        "Good morning, {name}. A fresh day, a fresh opportunity to build something meaningful. "
        "Your systems are online, your workspace is ready, and there's a whole day of "
        "possibilities ahead. Keep your vision clear, your coffee close, and your curiosity "
        "alive. Remember, greatness is built one consistent step at a time. "
        "Let's make today count, developer.",
    ],
    "afternoon": [
        "Good afternoon, {name}. Welcome back to your command centre. I hope the day has been "
        "treating you well. Your terminal is waiting, your projects are calling, and those "
        "ideas aren't going to build themselves. Take a moment to reset, refocus, and get "
        "comfortable. Don't worry about doing everything at once; just make meaningful "
        "progress. Let's turn some coffee-fuelled ideas into working software.",
    ],
    "evening": [
        "Good evening, {name}. Welcome home, developer. The day's noise can finally fade into "
        "the background. Your workspace is ready, your systems are standing by, and there's "
        "room for another great idea to come alive. Take a breath, settle in, and give "
        "yourself credit for how far you've come. Every bug you solve and every feature you "
        "ship is another step forward. Let's build something worth remembering.",
    ],
    "night": [
        "Still awake, {name}? Welcome back, my favourite builder. The world might be sleeping, "
        "but your little corner of innovation is alive and well. All systems are operational, "
        "your terminal is ready, and your ideas have a place to breathe. Whether you're "
        "debugging, deploying, experimenting, or chasing that one stubborn error, remember "
        "that progress matters more than perfection. Don't forget to take breaks, though. "
        "Even the best machines need a little downtime. Now, what are we building tonight?",
    ],
}

# ======================================================================

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(HERE, "voice_cache")
VENV_DIR = os.path.join(HERE, ".venv")
SYSTEM = platform.system()  # "Windows", "Darwin" (macOS), "Linux"
SERVICE = "welcome-home"    # Linux autostart service name
GMAIL_FILE = os.path.join(HERE, "gmail_login.txt")  # address + app password (kept private)
HOME_CHECK_SECONDS = 30     # while your phone is home, check it less often (easier on its battery)
HCITOOL = shutil.which("hcitool")
AUDIO_RATE = 44100
LAB_VERSION = 2            # bump when the lab effect changes, so saved .wav files are redone
_audio_lock = threading.Lock()  # one pygame mixer user at a time
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")


def log(msg):
    print(f"[{datetime.datetime.now():%H:%M:%S}] {msg}", flush=True)


# ---------------------------- greeting text ----------------------------

_last_line = None


def time_of_day():
    hour = datetime.datetime.now().hour
    if 5 <= hour < 12:
        return "morning"
    if 12 <= hour < 17:
        return "afternoon"
    if 17 <= hour < 22:
        return "evening"
    return "night"


def build_greeting():
    global _last_line
    lines = GREETINGS[time_of_day()]
    _last_line = random.choice([line for line in lines if line != _last_line] or lines)
    return _last_line.format(name=YOUR_NAME)


def all_greetings():
    return sorted({line.format(name=YOUR_NAME) for lines in GREETINGS.values() for line in lines})


# ------------------------------- voice ---------------------------------

def _cache_path(text):
    key = hashlib.md5(f"{VOICE}|{VOICE_RATE}|{VOICE_PITCH}|{text}".encode()).hexdigest()
    return os.path.join(CACHE_DIR, key + ".mp3")


def _lab_path(text):
    key = hashlib.md5(f"{VOICE}|{VOICE_RATE}|{VOICE_PITCH}|{text}|lab{LAB_VERSION}|"
                      f"{LAB_ECHO}|{LAB_CHIME}|{LAB_HUM}".encode()).hexdigest()
    return os.path.join(CACHE_DIR, key + ".wav")


def _lab_on():
    return LAB_ECHO > 0 or LAB_CHIME or LAB_HUM


def _save_atomically(path, write):
    # write to a temporary file; it only becomes the saved copy once complete
    os.makedirs(CACHE_DIR, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=CACHE_DIR, suffix=".part")
    os.close(fd)
    try:
        write(tmp)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _make_ai_voice(text, path):
    import edge_tts
    _save_atomically(path, lambda tmp: asyncio.run(
        edge_tts.Communicate(text, VOICE, rate=VOICE_RATE, pitch=VOICE_PITCH).save(tmp)))


# ----------------------------- lab sound -------------------------------

def _samples(path):
    """Decode with the audio mixer that's already open -> mono samples (-1..1), rate."""
    import numpy as np
    import pygame
    rate = pygame.mixer.get_init()[0]
    samples = pygame.sndarray.array(pygame.mixer.Sound(path)).astype(np.float32) / 32768
    return (samples.mean(axis=1) if samples.ndim == 2 else samples), rate


def _decode(path):
    """mp3 -> mono samples between -1 and 1, plus the sample rate."""
    import pygame
    with _audio_lock:
        pygame.mixer.init(frequency=AUDIO_RATE, size=-16, channels=2)
        try:
            return _samples(path)
        finally:
            pygame.mixer.quit()


def _convolve(x, h):
    import numpy as np
    size = 1 << int(np.ceil(np.log2(len(x) + len(h))))
    return np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(h, size), size)[:len(x)]


def _chime(rate):
    """A soft three-note 'system online' chime."""
    import numpy as np
    out = np.zeros(int(1.2 * rate))
    t = np.arange(int(0.7 * rate)) / rate
    env = np.minimum(t / 0.004, 1) * np.exp(-t / 0.13)
    for i, f in enumerate((587.3, 880.0, 1174.7)):
        tone = env * (np.sin(2 * np.pi * f * t) + 0.25 * np.sin(4 * np.pi * f * t)
                      + 0.1 * np.sin(6.02 * np.pi * f * t))
        start = int(i * 0.14 * rate)
        out[start:start + len(t)] += tone[:len(out) - start]
    return out / np.abs(out).max()


def _lab_effect(voice, rate, chime=True):
    """Plain voice in, 'AI in a lab' stereo out."""
    import numpy as np
    rng = np.random.default_rng(7)

    def sec(s):
        return int(s * rate)

    def delayed(x, s):
        return np.concatenate([np.zeros(sec(s)), x[:-sec(s)]])

    def soften(x, width):  # low-pass: average of the last `width` samples
        c = np.cumsum(np.concatenate([np.zeros(width), x]))
        return (c[width:] - c[:-width]) / width

    def rms(x):
        return np.sqrt(np.mean(x ** 2))

    # AI shimmer: a slightly wobbling copy of the voice layered underneath
    n = np.arange(len(voice))
    wobble = sec(0.018) + sec(0.004) * np.sin(2 * np.pi * 0.5 * n / rate)
    voice = voice + 0.3 * np.interp(n - wobble, n, voice, left=0)
    voice = voice / np.abs(voice).max()

    # the scene: [chime] voice [room for the echoes to ring out]
    start = sec(1.1) if chime else sec(0.2)
    dry = np.zeros(start + len(voice) + sec(1.8))
    dry[start:start + len(voice)] = voice
    if chime:
        dry[:sec(1.2)] += 0.3 * _chime(rate)

    # metallic ring of a hard-walled room, then one soft echo bouncing
    # left -> right and a short room reverb, for a wide, clean space
    metal = 0.4 * sum(0.6 ** k * delayed(dry, 0.009 * k) for k in range(1, 7))
    sides = []
    for d, gain in ((0.15, 0.45), (0.30, 0.3)):
        echo = gain * delayed(dry, d)
        tail = soften(rng.standard_normal(sec(1.6)), 4) * np.exp(-6.9 * np.arange(sec(1.6)) / sec(1.1))
        tail[:sec(0.02)] = 0
        hall = _convolve(dry + echo, tail)
        hall -= soften(hall, 150)  # drop the boom, keep the room bright and airy
        hall *= 0.6 * rms(dry + echo) / rms(hall)
        sides.append(dry + LAB_ECHO * (echo + hall + metal))
    mix = np.stack(sides, axis=1)
    mix *= 0.85 / np.abs(mix).max()

    if LAB_HUM:  # a very faint machine hum, fading in and out
        t = np.arange(len(mix)) / rate
        hum = (np.sin(2 * np.pi * 110 * t) + 0.5 * np.sin(2 * np.pi * 220.6 * t)
               + 0.25 * np.sin(2 * np.pi * 330.9 * t)) * (1 + 0.25 * np.sin(2 * np.pi * 0.25 * t))
        fade = np.clip(np.minimum(t / 0.8, (t[-1] - t) / 1.5), 0, 1)
        mix += (0.003 * hum * fade)[:, None]

    mix[-sec(0.3):] *= np.linspace(1, 0, sec(0.3))[:, None]
    return np.clip(mix, -1, 1)


def _render_lab(mp3, wav, chime=None):
    voice, rate = _decode(mp3)
    pcm = (_lab_effect(voice, rate, LAB_CHIME if chime is None else chime) * 32767).astype("<i2")

    def write(tmp):
        with wave.open(tmp, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(pcm.tobytes())

    _save_atomically(wav, write)


# --------------------------- prepare & play ----------------------------

def _prepare(text):
    """Make sure this greeting's audio exists, and return the file to play."""
    mp3 = _cache_path(text)
    if not os.path.exists(mp3):
        _make_ai_voice(text, mp3)
    if not _lab_on():
        return mp3
    wav = _lab_path(text)
    if not os.path.exists(wav):
        try:
            _render_lab(mp3, wav)
        except Exception as e:
            log(f"  (lab sound failed: {e} - using the plain voice)")
            return mp3
    return wav


def precache():
    """Prepare every greeting ahead of time: instant at the door, and works offline."""
    texts = all_greetings()
    for text in texts:
        try:
            _prepare(text)
        except Exception:
            return  # probably offline - lines still get saved as they're used
    for text in EMAIL_LINES:
        try:
            if not os.path.exists(_cache_path(text)):
                _make_ai_voice(text, _cache_path(text))
        except Exception:
            return
    # tidy away recordings of old greetings and old settings, and any email brief
    # left over from a run that was stopped mid-way
    keep = {_cache_path(t) for t in texts + list(EMAIL_LINES)} | {_lab_path(t) for t in texts}
    for name in os.listdir(CACHE_DIR):
        path = os.path.join(CACHE_DIR, name)
        if name.endswith((".mp3", ".wav")) and path not in keep:
            os.remove(path)
        elif os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)


FOLLOW_ON = 1.5  # the email brief starts this many seconds before the greeting's echo ends
NO_NEW_EMAIL = "No new emails while you were away."
EMAIL_UNREACHABLE = "I couldn't check your email just now."
EMAIL_LINES = (NO_NEW_EMAIL, EMAIL_UNREACHABLE)  # saved ahead like the greetings: work offline


def _play(path, after=None):
    """Play `path` (or nothing if None), then the email brief `after` if there's one.
    The brief is made while the greeting plays and starts as its echo fades, in the
    same audio session, so it all flows on as one announcement.
    Returns True if the brief was played."""
    import pygame
    with _audio_lock:
        pygame.mixer.init(frequency=AUDIO_RATE, size=-16, channels=2)
        try:
            time.sleep(1)  # Bluetooth speakers drop the first moment of sound - wake them first
            follow = None  # the brief's sound, once made; False = nothing to say
            if path:
                length = pygame.mixer.Sound(path).get_length()
                pygame.mixer.music.load(path)
                pygame.mixer.music.play()
                follow_at = time.time() + length - FOLLOW_ON
                while pygame.mixer.music.get_busy() and (follow is None or time.time() < follow_at):
                    if after is not None and follow is None and after.done():
                        follow = after.sound() or False
                    time.sleep(0.05)
            if after is not None and follow is None:
                after.wait(30)
                follow = after.sound() or False
            if follow:
                log("[AI] (Gmail brief)")  # not the subjects: they'd end up in the log
                follow.play()
            while pygame.mixer.get_busy() or pygame.mixer.music.get_busy():
                time.sleep(0.05)
            return bool(follow)
        finally:
            pygame.mixer.quit()


def _offline_voice(text):
    if SYSTEM == "Linux" and shutil.which("spd-say"):
        subprocess.run(["spd-say", "--wait", text], timeout=60)
        return
    import pyttsx3
    engine = pyttsx3.init()
    engine.setProperty("rate", 165)
    engine.say(text)
    engine.runAndWait()


def speak(text, after=None):
    """Say `text` (None = no greeting), then the email brief `after`, if any."""
    if text:
        log(f"[AI] {text}")
    brief_played = False
    try:
        brief_played = _play(_prepare(text) if text else None, after)
    except Exception as e:
        log(f"  (AI voice unavailable: {e} - using built-in voice)")
        if text:
            _say_offline(text)
    if after is not None:
        if not brief_played:
            after.wait(30)
            if after.text:  # there's news but no AI voice for it
                _say_offline(after.text)
        after.cleanup()


def _say_offline(text):
    try:
        _offline_voice(text)
    except Exception as e:
        log(f"  (built-in voice failed too: {e})")


# ------------------------------- gmail ---------------------------------

def _gmail_login():
    """(address, app password) from gmail_login.txt, or None if Gmail isn't connected."""
    try:
        with open(GMAIL_FILE, encoding="utf-8") as f:
            pairs = dict(line.split(":", 1) for line in f if ":" in line)
    except OSError:
        return None
    address = pairs.get("address", "").strip()
    password = pairs.get("app password", "").replace(" ", "").strip()
    return (address, password) if address and password else None


def _speakable(text, limit):
    """Text the voice can read: no emojis or odd symbols, not too long."""
    import unicodedata
    text = "".join(ch for ch in text if ord(ch) <= 0xFFFF and unicodedata.category(ch) != "So")
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0] + "..."
    return text


def _gmail_check(address, password, since=None):
    """Unread Primary emails (after `since`, a timestamp): (count, [(sender, subject), ...newest])."""
    import email
    import imaplib
    import socket
    from email.header import decode_header, make_header
    from email.utils import parseaddr

    class IMAP(imaplib.IMAP4_SSL):
        def _create_socket(self, *args):  # with a timeout, so a bad network can't hang us
            sock = socket.create_connection((self.host, self.port), 20)
            return self.ssl_context.wrap_socket(sock, server_hostname=self.host)

    def header(msg, name):
        try:
            return str(make_header(decode_header(msg.get(name, ""))))
        except Exception:
            return msg.get(name, "")

    query = "category:primary is:unread" + (f" after:{int(since)}" if since else "")
    m = IMAP("imap.gmail.com", 993)
    try:
        m.login(address, password)
        m.select("INBOX", readonly=True)  # read-only: emails stay unread
        ids = m.search(None, "X-GM-RAW", f'"{query}"')[1][0].split()
        newest = []
        for num in reversed(ids[-GMAIL_READ_OUT:] if GMAIL_READ_OUT > 0 else []):
            raw = m.fetch(num, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT)])")[1][0][1]
            msg = email.message_from_bytes(raw)
            name, addr = parseaddr(header(msg, "From"))
            sender = name.strip('" ') or addr.split("@")[0].replace(".", " ").replace("_", " ")
            # drop "Re:", "Fwd:" and "[tag]" prefixes - they sound clumsy read aloud
            subject = re.sub(r"^(\s*(re|fwd?|fw)\s*:|\s*\[[^\]]*\])+\s*", "", header(msg, "Subject"),
                             flags=re.I)
            newest.append((_speakable(sender, 40), _speakable(subject, 90)))
        return len(ids), newest
    finally:
        try:
            m.logout()
        except Exception:
            pass


def email_brief(since):
    """What to say about new Gmail (None if Gmail isn't connected)."""
    login = _gmail_login()
    if not GMAIL_BRIEF or not login:
        return None
    try:
        count, newest = _gmail_check(*login, since)
    except Exception as e:
        log(f"Couldn't check Gmail: {e}")
        return EMAIL_UNREACHABLE
    log(f"Gmail: {count} new email{'s' if count != 1 else ''}")
    if count == 0:
        return NO_NEW_EMAIL
    parts = ["You have one new email." if count == 1 else f"You have {count} new emails."]
    for sender, subject in newest:
        subject = subject.rstrip()
        if subject and subject[-1] not in ".?!":
            subject += "."
        parts.append(f"From {sender}: {subject}" if subject else f"From {sender}.")
    if count > len(newest) > 0:
        parts.append(f"And {count - len(newest)} more.")
    return " ".join(parts)


class _EmailJob:
    """Checks Gmail and downloads the brief's AI voice in the background."""

    def __init__(self, since):
        self.text = self.mp3 = self.folder = None
        self._thread = threading.Thread(target=self._work, args=(since,), daemon=True)
        self._thread.start()

    def _work(self, since):
        self.text = email_brief(since)
        if self.text in EMAIL_LINES:  # saved voice, so it works offline too
            try:
                if not os.path.exists(_cache_path(self.text)):
                    _make_ai_voice(self.text, _cache_path(self.text))
                self.mp3 = _cache_path(self.text)
            except Exception as e:
                log(f"  (AI voice unavailable for the email brief: {e})")
        elif self.text:
            try:
                os.makedirs(CACHE_DIR, exist_ok=True)
                self.folder = tempfile.mkdtemp(dir=CACHE_DIR)
                mp3 = os.path.join(self.folder, "brief.mp3")
                _make_ai_voice(self.text, mp3)
                self.mp3 = mp3
            except Exception as e:
                log(f"  (AI voice unavailable for the email brief: {e})")

    def done(self):
        return not self._thread.is_alive()

    def wait(self, seconds):
        self._thread.join(seconds)

    def sound(self):
        """The brief as a ready-to-play sound with the lab echo (no chime).
        Call while the audio mixer is open. None if there's nothing to play."""
        if not self.mp3:
            return None
        import numpy as np
        import pygame
        try:
            voice, rate = _samples(self.mp3)
            mix = _lab_effect(voice, rate, chime=False) if _lab_on() else np.stack([voice, voice], 1)
            pcm = np.ascontiguousarray((np.clip(mix, -1, 1) * 32767).astype(np.int16))
            return pygame.sndarray.make_sound(pcm)
        except Exception as e:
            log(f"  (couldn't prepare the email brief: {e})")
            return None

    def cleanup(self):
        if self.folder:
            shutil.rmtree(self.folder, ignore_errors=True)


def email_job(since):
    """Start checking Gmail for emails since `since`; None if Gmail isn't connected."""
    return _EmailJob(since) if GMAIL_BRIEF and _gmail_login() else None


def gmail_setup():
    import getpass
    print("Connect Gmail - the greeter will tell you about new emails when you get home.")
    print("You need an app password: https://myaccount.google.com/apppasswords")
    print("(2-Step Verification must be on: https://myaccount.google.com/security)\n")
    try:
        address = input("Your Gmail address: ").strip()
        password = getpass.getpass("App password (16 letters, hidden as you type): ").replace(" ", "")
    except (EOFError, KeyboardInterrupt):
        address = password = ""
    if not address or not password:
        print("Nothing changed.")
        return
    print("Checking...")
    try:
        count, _ = _gmail_check(address, password)
    except Exception as e:
        if "Application-specific password required" in str(e):
            print("Google refused it because that's your normal Gmail password.")
            print("Programs need an app password instead - a separate 16-letter code:")
            print("  1. Open https://myaccount.google.com/apppasswords")
            print('  2. Type a name, e.g. "Welcome Home", and click Create.')
            print("  3. Copy the 16-letter code Google shows, run --gmail again and paste it.")
        elif "Invalid credentials" in str(e):
            print("Google says the address or app password is wrong. Copy the 16-letter code")
            print("again (spaces don't matter), or create a new one at")
            print("https://myaccount.google.com/apppasswords")
        else:
            print(f"Couldn't sign in: {e}")
            print("Check the address and app password. Your normal Gmail password won't work here.")
        return
    fd = os.open(GMAIL_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(f"address: {address}\napp password: {password}\n")
    os.chmod(GMAIL_FILE, 0o600)
    print(f"Connected. You have {count} unread email{'s' if count != 1 else ''} in Primary right now.")
    if SYSTEM == "Linux" and _run(["systemctl", "--user", "is-enabled", SERVICE]).strip() == "enabled":
        _run(["systemctl", "--user", "restart", SERVICE])
        print("Restarted the background greeter so it uses Gmail.")


# ----------------------- bluetooth detection ---------------------------
# Each *_list() returns paired devices as dicts: name, address (or None), connected.

def _run(cmd, shell=False):
    try:
        return subprocess.run(cmd, shell=shell, capture_output=True, text=True,
                              timeout=20, **_no_window()).stdout
    except Exception:
        return ""


def _no_window():
    # stops a black console window flashing on Windows
    if SYSTEM == "Windows":
        return {"creationflags": 0x08000000}
    return {}


def _ps(script):
    return _run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script])


# --- Windows ---
WIN_CONNECTED_KEY = "{83DA6326-97A6-4088-9453-A1923F573B29} 15"


def win_list():
    out = _ps(
        "Get-PnpDevice -Class Bluetooth | ForEach-Object { "
        f"$c=(Get-PnpDeviceProperty -InstanceId $_.InstanceId -KeyName '{WIN_CONNECTED_KEY}' "
        "-ErrorAction SilentlyContinue).Data; \"$($_.FriendlyName)|$c\" }"
    )
    devices = {}
    for line in out.splitlines():
        if "|" in line:
            name, state = line.rsplit("|", 1)
            if name.strip():
                devices[name.strip()] = devices.get(name.strip(), False) or state.strip() == "True"
    return [{"name": n, "address": None, "connected": c, "speaker": False}
            for n, c in devices.items()]


# --- macOS ---
def mac_list():
    out = _run(["system_profiler", "SPBluetoothDataType"])
    devices, section = {}, None
    for raw in out.splitlines():
        line = raw.strip()
        if line in ("Connected:", "Not Connected:"):
            section = line == "Connected:"
            continue
        if section is not None and line.endswith(":") and raw.startswith(" " * 10) \
                and not raw.startswith(" " * 12):
            devices[line[:-1]] = section
    return [{"name": n, "address": None, "connected": c, "speaker": False}
            for n, c in devices.items()]


# --- Linux ---
def linux_list():
    devices = []
    for line in _run(["bluetoothctl", "devices"]).splitlines():
        parts = line.split(" ", 2)
        if len(parts) == 3 and parts[0] == "Device":
            info = _run(["bluetoothctl", "info", parts[1]])
            if "Paired: yes" in info:
                devices.append({"name": parts[2], "address": parts[1],
                                "connected": "Connected: yes" in info,
                                "speaker": "Icon: audio" in info})
    return devices


def list_devices():
    if SYSTEM == "Windows":
        return win_list()
    if SYSTEM == "Darwin":
        return mac_list()
    return linux_list()


def _norm(s):
    return s.replace("\u2019", "'").replace("\u2018", "'").strip().lower()


def find_phone(devices):
    target = _norm(DEVICE_NAME)
    if not target:
        return None
    for d in devices:
        if (d["address"] or "").lower() == target or target in _norm(d["name"]):
            return d
    return None


def refresh(dev):
    """The device's current state - on Linux by asking about just this one device."""
    if SYSTEM == "Linux" and dev["address"]:
        info = _run(["bluetoothctl", "info", dev["address"]])
        return dict(dev, connected="Connected: yes" in info) if "Paired: yes" in info else None
    return find_phone(list_devices())


def phone_nearby(phone, ask=True):
    if phone["connected"]:
        return True
    if ask and SYSTEM == "Linux" and HCITOOL and phone["address"]:
        # a name request reaches a device with Bluetooth on, connected or not
        return bool(_run([HCITOOL, "name", phone["address"]]).strip())
    return False


def use_speaker(dev):
    """Make sure the speaker is connected and the sound goes to it."""
    if SYSTEM != "Linux" or not dev["address"] or not shutil.which("pactl"):
        return
    sink = "bluez_sink." + dev["address"].replace(":", "_")
    for second in range(20):
        sinks = [line.split("\t")[1] for line in
                 _run(["pactl", "list", "short", "sinks"]).splitlines() if "\t" in line]
        found = next((name for name in sinks if name.startswith(sink)), None)
        if found:
            _run(["pactl", "set-default-sink", found])
            time.sleep(2)  # let the speaker finish its own "connected" sound
            return
        if second in (4, 12):  # it didn't reconnect by itself - connect it
            log(f"Connecting to {dev['name']}...")
            _run(["bluetoothctl", "connect", dev["address"]])
        time.sleep(1)
    log(f"Couldn't connect to {dev['name']} - playing on this computer instead.")


# ------------------------------- main ----------------------------------

def watch():
    log(f"Welcome Home AI is running. Watching for '{DEVICE_NAME}'. (Ctrl+C to stop)")
    if SYSTEM == "Linux" and not HCITOOL:
        log("hcitool isn't installed, so I'll only notice your device when it connects.")
    threading.Thread(target=precache, daemon=True).start()

    home = None          # None = don't know yet
    last_seen = listed_at = 0.0
    missing = False
    phone, checks = None, 0
    while True:
        if phone is None or time.time() - listed_at > 60:
            phone, listed_at = find_phone(list_devices()), time.time()
        else:
            phone = refresh(phone)
        if phone is None:
            if not missing:
                log(f"No paired device matches '{DEVICE_NAME}'. Pair it, then run: "
                    f"python3 {os.path.basename(__file__)} --setup")
                missing = True
            time.sleep(30)
            continue
        if missing:
            log(f"Found {phone['name']}.")
            missing = False

        speaker = phone.get("speaker")
        checks += 1
        # A switched-off speaker is noticed the moment it reconnects; asking it by name
        # (slow) is only needed now and then, or to confirm it really went away.
        ask = not speaker or home is not False or checks % 5 == 0
        if phone_nearby(phone, ask):
            if home is None:
                log(f"{phone['name']} is already here - I'll greet you next time you come home.")
            elif not home:
                log(f"{phone['name']} is back.")
                if phone.get("speaker"):
                    use_speaker(phone)
                # greeting, then any new emails since you were last seen
                speak(build_greeting(), after=email_job(since=last_seen))
            home, last_seen = True, time.time()
        elif home is None:
            home, last_seen = False, time.time()  # away when I started: emails from now on
            log(f"{phone['name']} is off or out of range - I'll greet you when you get home.")
        elif home and time.time() - last_seen >= AWAY_MINUTES * 60:
            home = False
            log(f"{phone['name']} is gone. See you soon.")

        time.sleep(HOME_CHECK_SECONDS if home and not speaker else CHECK_EVERY_SECONDS)


def show_list():
    devices = list_devices()
    if not devices:
        print("No paired Bluetooth devices found. Pair your device first.")
        return
    phone = find_phone(devices)
    for d in devices:
        state = "CONNECTED    " if d["connected"] else "not connected"
        addr = f"  [{d['address']}]" if d["address"] else ""
        mark = "   <- watching this one" if d is phone else ""
        print(f"  {state}  {d['name']}{addr}{mark}")
    if phone is None:
        print(f"\nNone of these matches DEVICE_NAME ('{DEVICE_NAME}'). Run --setup to pick one.")
    else:
        print(f"\nChecking whether {phone['name']} is in range...")
        print("  In range." if phone_nearby(phone) else "  Not in range (or its Bluetooth is off).")


def setup():
    devices = list_devices()
    if not devices:
        print("No paired Bluetooth devices found. Pair your device with this computer first.")
        return
    print("Paired devices:")
    for i, d in enumerate(devices, 1):
        print(f"  {i}. {d['name']}")
    try:
        choice = input("Which number should tell me you're home? ").strip()
    except (EOFError, KeyboardInterrupt):
        choice = ""
    if not choice.isdigit() or not 1 <= int(choice) <= len(devices):
        print("Nothing changed.")
        return
    d = devices[int(choice) - 1]
    line = f"DEVICE_NAME = {d['address']!r}  # {d['name']}" if d["address"] \
        else f"DEVICE_NAME = {d['name']!r}"
    me = os.path.abspath(__file__)
    with open(me, encoding="utf-8") as f:
        src = f.read()
    src = re.sub(r"^DEVICE_NAME = .*$", lambda m: line, src, count=1, flags=re.M)
    with open(me, "w", encoding="utf-8") as f:
        f.write(src)
    print(f"Saved. I'll watch for {d['name']}.")
    if SYSTEM == "Linux" and _run(["systemctl", "--user", "is-enabled", SERVICE]).strip() == "enabled":
        _run(["systemctl", "--user", "restart", SERVICE])
        print("Restarted the background greeter so it uses it.")


def test(which):
    """Play greetings now: the current one, one time of day's, all of them, or the email brief."""
    day_ago = time.time() - 24 * 3600
    if not which:
        speak(build_greeting(), after=email_job(since=day_ago))
        return
    if which == "email":
        job = email_job(since=day_ago)
        if job is None:
            print(f"Gmail isn't connected yet. Run: python3 {os.path.basename(__file__)} --gmail")
            return
        speak(None, after=job)
        return
    slots = list(GREETINGS) if which == "all" else [which]
    if slots[0] not in GREETINGS:
        print(f"Unknown time of day '{which}'. Use one of: {', '.join(GREETINGS)}, all, email")
        return
    for slot in slots:
        for line in GREETINGS[slot]:
            print(f"\n--- {slot} ---")
            speak(line.format(name=YOUR_NAME))


def _use_venv():
    # Re-run with the voice libraries in .venv (if present), so plain python3 works.
    venv_py = os.path.join(VENV_DIR, "bin", "python")
    if SYSTEM != "Windows" and os.path.exists(venv_py) and not os.environ.get("WELCOME_HOME_VENV") \
            and os.path.realpath(sys.prefix) != os.path.realpath(VENV_DIR):
        os.environ["WELCOME_HOME_VENV"] = "1"
        os.execv(venv_py, [venv_py, os.path.abspath(__file__)] + sys.argv[1:])


def main():
    _use_venv()
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg == "--list":
        show_list()
    elif arg == "--setup":
        setup()
    elif arg == "--gmail":
        gmail_setup()
    elif arg == "--test":
        try:
            test(sys.argv[2].lower() if len(sys.argv) > 2 else "")
        except KeyboardInterrupt:
            print("\nStopped.")
    elif arg == "":
        try:
            watch()
        except KeyboardInterrupt:
            print("\nGoodbye.")
    else:
        print(__doc__.split("SETUP ON LINUX")[0].strip())


if __name__ == "__main__":
    main()
