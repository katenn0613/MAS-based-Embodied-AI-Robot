import re
import unicodedata
from time import monotonic

from backend.core.agent import BaseAgent

EXPLICIT_VISION = re.compile(
    r"这是什么|看看|手里|手上|面前|识别|看一下|看见|看到了什么|what (?:is|do you see|am i holding)|look at|これ[は何]|見て",
    re.I,
)
CONTEXT_VISION = re.compile(
    r"这个|那个|好看不|颜色|像什么|长什么样|我看起来|气色|拿的|桌上|which one|how do i look|what color|どう見え|何色",
    re.I,
)
BARGE_IN = re.compile(
    r"停止|停下|别动|别说了|等一下|打住|先停|急停|^停[!。]?$|\b(?:stop|wait|hold on|quiet)\b|止まって|止めて|ちょっと待って|ストップ",
    re.I,
)
WAKE_PREFIX = re.compile(
    r"^(?:(?:嘿|嗨|黑|喂|hey|hi)[\s,，、!！。.]*(?:机器人|小\s*r|robot)|(?:ねえ|ヘイ)[\s,，、!！。.]*ロボット)[\s,，、!！。.]*",
    re.I,
)


class AudioAgent(BaseAgent):
    name = "audio"

    def __init__(self, bus):
        super().__init__(bus)
        self._last_interim_cue = 0.0

    def normalize(self, text, speaking):
        if speaking:
            self.bus.emit(self.name, "audio.suppressed")
            return ""
        self.status("running")
        text = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).strip()
        self.status("idle")
        return text

    def is_barge_in(self, text):
        return bool(BARGE_IN.search(text))

    def strip_wake_word(self, text):
        cleaned = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).strip()
        match = WAKE_PREFIX.match(cleaned)
        if not match:
            return False, cleaned
        remainder = cleaned[match.end() :].strip(" ,，。!！?？、")
        return True, remainder

    def detect_vision_cue(self, text, camera_active=False):
        if EXPLICIT_VISION.search(text):
            return "explicit"
        if camera_active and CONTEXT_VISION.search(text):
            return "context"
        return None

    def emit_vision_cue(self, text, camera_active, turn="", is_interim=False):
        reason = self.detect_vision_cue(text, camera_active)
        if not reason:
            return None
        now = monotonic()
        if is_interim and now - self._last_interim_cue < 1.5:
            return reason
        if is_interim:
            self._last_interim_cue = now
        self.bus.emit(
            self.name,
            "audio.vision_cue",
            {"reason": reason, "is_interim": is_interim, "camera_active": camera_active},
            correlation_id=turn,
        )
        return reason
