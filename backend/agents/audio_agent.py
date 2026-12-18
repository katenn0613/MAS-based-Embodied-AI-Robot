import re
import unicodedata

from backend.core.agent import BaseAgent


class AudioAgent(BaseAgent):
    name = "audio"

    def normalize(self, text, speaking):
        if speaking:
            self.bus.emit(self.name, "audio.suppressed")
            return ""
        self.status("running")
        text = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).strip()
        self.status("idle")
        return text
