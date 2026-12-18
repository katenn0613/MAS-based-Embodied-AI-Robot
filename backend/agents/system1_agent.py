import re
from time import monotonic

from backend.core.agent import BaseAgent
from backend.core.schemas import ActionPlan

LANGS = ["zh-CN", "ja-JP", "en-US"]
STOP = re.compile(r"停止|停下|别动|急停|^停[!。]?$|\bstop\b|止まって|止めて|ストップ", re.I)
VISION = re.compile(
    r"这是什么|看看|手里|手上|面前|识别|看一下|看见|看到了什么|what (?:is|do you see|am i holding)|look at|これ[は何]|見て",
    re.I,
)
STEPS = re.compile(
    r"然后|接着|并且|最后|再(?!见)|之后|\b(?:and then|then|finally)\b|それから|次に", re.I
)
NUMBER = r"(?:[+-]?\d+(?:\.\d+)?|[零〇一二两三四五六七八九十百半]+)"
MOVE = re.compile(
    rf"(前进|后退|向前|向后(?!转)|(?:go |move )?(?:forward|backwards?)|前進|後退|前に|後ろに)(?:移动|走|する)?\s*({NUMBER})?\s*(厘米|公分|センチ|cm|centimeters?|米|m|meters?|メートル)?",
    re.I,
)
TURN = re.compile(rf"(?:向|turn )?(左转|右转|\bleft\b|\bright\b|左に|右に)\s*({NUMBER})?", re.I)

RESPONSES = {
    "comfort": (
        "concerned",
        "comfort",
        "辛苦了。先歇一会儿吧，等你准备好了，我们再一起想办法。",
        "お疲れさまです。少し休んで、一緒に考えましょう。",
        "Take a breather. We can work through it together.",
    ),
    "sad": ("sad", "sad", "我也有点难过。", "少し悲しいです。", "I feel a little sad too."),
    "hello": (
        "happy",
        "wave",
        "你好！我是具身智能虚拟机器人，很高兴见到你。",
        "こんにちは！お会いできて嬉しいです。",
        "Hello! Nice to meet you.",
    ),
    "wave": ("happy", "wave", "好的，向你挥挥手！", "手を振ります！", "Here’s a wave!"),
    "bye": ("happy", "wave", "再见，下次见！", "またね！", "See you next time!"),
    "cheer": ("happy", "cheer", "太棒啦！", "やった！", "Great!"),
    "shrug": ("curious", "shrug", "嗯？有什么我可以帮忙的吗？", "どうしましたか？", "How can I help?"),
    "offline": (
        "curious",
        "shrug",
        "当前处于离线规则模式，我只能执行移动、转向、挥手和停止等基础指令。",
        "オフラインです。移動、回転、挨拶、停止ができます。",
        "Offline. I can move, turn, wave or stop.",
    ),
    "camera": (
        "curious",
        "shrug",
        "没有获取到画面，请先开启摄像头。",
        "カメラをオンにしてください。",
        "Please enable the camera first.",
    ),
    "wake": (
        "curious",
        "wave",
        "我在，请说。",
        "はい、なんでしょう？",
        "I'm here, go ahead.",
    ),
    "seen_wave": (
        "happy",
        "wave",
        "嗨！看到你在向我挥手啦！",
        "手を振ってくれてありがとう！",
        "Hi! I saw you waving!",
    ),
    "seen_thumb": (
        "happy",
        "cheer",
        "收到你的点赞，太开心啦！",
        "いいねをありがとう！",
        "Thanks for the thumbs up!",
    ),
    "seen_victory": (
        "happy",
        "cheer",
        "耶！看起来今天状态不错呢！",
        "イェーイ！調子よさそうですね！",
        "Yay! Looking great today!",
    ),
}
LOCAL_GESTURE_MAP = {
    "Open_Palm": "seen_wave",
    "Thumb_Up": "seen_thumb",
    "Victory": "seen_victory",
}
SOCIAL = {
    "bye": r"再见|さようなら|\bbye\b",
    "hello": r"你好|哈喽|嗨|打个招呼|\b(?:hello|hi)\b|こんにちは",
    "wave": r"挥(?:一?下|挥)?手|招手|wave|手を振",
    "cheer": r"举起双手|欢呼|开心一点|太棒了|cheer|万歳",
    "shrug": r"疑惑|摊手|耸肩|怎么了|shrug|肩をすくめ",
}


def number(token, default):
    if not token:
        return default
    if token == "半":
        return 0.5
    if token[0] in "+-0123456789":
        return float(token)
    total = digit = 0
    for ch in token.replace("两", "二").replace("〇", "零"):
        if ch in "百十":
            total += (digit or 1) * (100 if ch == "百" else 10)
            digit = 0
        else:
            digit = "零一二三四五六七八九".index(ch)
    return total + digit


class System1Agent(BaseAgent):
    name = "system1"

    def __init__(self, bus):
        super().__init__(bus)
        self._gesture_cooldowns: dict[str, float] = {}

    def social(self, intent, lang):
        emotion, gesture, *texts = RESPONSES[intent]
        return ActionPlan(
            intent=intent,
            emotion=emotion,
            actions=[
                dict(
                    type="parallel",
                    actions=[
                        dict(type="expression", name=emotion),
                        dict(type="gesture", gesture_id=gesture),
                        dict(type="speech", text=texts[LANGS.index(lang)], language=lang),
                    ],
                )
            ],
        )

    def react_local_gesture(self, gesture, lang="zh-CN", cooldown_sec=12.0):
        intent = LOCAL_GESTURE_MAP.get(gesture)
        if not intent:
            return None
        now = monotonic()
        if now - self._gesture_cooldowns.get(gesture, 0.0) < cooldown_sec:
            return None
        self._gesture_cooldowns[gesture] = now
        return self.social(intent, lang)

    def match(self, text, lang="zh-CN"):
        if (
            STEPS.search(text)
            or VISION.search(text)
            or re.search(r"别|不要|不许|禁止|不能|don't|do not|never", text, re.I)
        ):
            return None
        # Match whole motion requests only. A mention in a question is not a command.
        request = re.sub(
            r"^(?:先|请你?|麻烦你?|帮我|机器人|please\s+|first\s+)+", "", text.strip(), flags=re.I
        ).strip()
        request = re.sub(r"(?:一下|吧|ください|[.!。！,，\s])+$", "", request)
        if re.fullmatch(r"转身|向后转|turn around|振り向いて?", request, re.I):
            return ActionPlan(intent="rotate", actions=[dict(type="rotate", angle_deg=180)])
        if m := MOVE.fullmatch(request):
            direction, token, unit = m.groups()
            if token and token.startswith("-"):
                raise ValueError("distance magnitude must be non-negative")
            cm = (unit or "").lower() in ("厘米", "公分", "センチ", "cm", "centimeter", "centimeters")
            d = number(token, 20 if cm else 0.2) / (100 if cm else 1)
            if re.search("后|back|後", direction, re.I):
                d *= -1
            return ActionPlan(intent="move", actions=[dict(type="move", distance_m=d)])
        if m := TURN.fullmatch(re.sub(r"\s*(?:度|°|degrees?|回転|曲がって)$", "", request, flags=re.I)):
            if m[2] and m[2].startswith("-"):
                raise ValueError("angle magnitude must be non-negative")
            angle = number(m[2], 90) * (-1 if re.search("右|right", m[1], re.I) else 1)
            return ActionPlan(intent="rotate", actions=[dict(type="rotate", angle_deg=angle)])
        for key, pattern in SOCIAL.items():
            if re.search(pattern, text, re.I):
                return self.social(key, lang)
        return None

    def fallback(self, text, lang):
        # Offline rehearsal only. Never execute a partial sequence.
        parts = [s.strip(" ,，。") for s in STEPS.split(text)]
        if 1 < len(parts) <= 12 and not VISION.search(text):
            plans = [self.match(s, lang) for s in parts]
            if all(plans):
                return ActionPlan(intent="offline_sequence", actions=[p.actions[0] for p in plans])
        if len(parts) == 1 and not VISION.search(text):
            if re.search(r"安慰我|慰めて|comfort me", text, re.I):
                return self.social("comfort", lang)
            if re.fullmatch(r"(?:做个)?(?:难过|伤心|悲伤)(?:的表情)?|悲しい顔|look sad", text, re.I):
                return self.social("sad", lang)
        return self.social("offline", lang)
