"""Exercise PTT, JPEG capture, single-call planning and the TTS watchdog.
Uses a synthetic camera, local speech stubs and a loopback OpenAI-compatible stub.
No credentials or external model are used.
"""

import base64
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from playwright.sync_api import expect, sync_playwright

calls = []


class Completion(BaseHTTPRequestHandler):
    def do_POST(self):
        assert self.path == "/chat/completions"
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        calls.append(data)
        assert data["response_format"]["type"] == "json_object"
        content = data["messages"][-1]["content"]
        if len(content) > 1:
            image = content[1]["image_url"]["url"].split(",")[1]
            assert base64.b64decode(image).startswith(b"\xff\xd8\xff")
        if "网络测试" in content[0]["text"]:
            self.send_error(503)
            return
        plan = dict(
            intent="test",
            detected_objects=["模拟画面"],
            scene_summary="测试",
            actions=[dict(type="speech", text="测试回答", language="zh-CN")],
        )
        body = json.dumps(
            dict(
                id="test",
                created=123,
                model=data["model"],
                object="chat.completion",
                choices=[
                    dict(
                        index=0,
                        finish_reason="stop",
                        message=dict(role="assistant", content=json.dumps(plan)),
                    )
                ],
            )
        )
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body.encode())


class StubServer(ThreadingHTTPServer):
    allow_reuse_address = True


SPEECH_STUBS = """
window.recognitions=0
window.spoken=[]
window.cancelCount=0
window.SpeechRecognition=class {
  start(){window.recognitions++;window.recognitionLang=this.lang}
  stop(){
    this.onresult({results:[[{transcript:"我手里拿的是什么"}]]})
    this.onend()
  }
  abort(){this.onend()}
}
window.SpeechSynthesisUtterance=class { constructor(text){this.text=text} }
Object.defineProperty(window,'speechSynthesis',{value:{
  speak(utter){spoken.push(utter.text);this.speaking=!!window.stuck},
  cancel(){this.speaking=false;window.cancelCount++}
}})
const NativeSocket=WebSocket
window.WebSocket=class extends NativeSocket {
  send(raw){
    const msg=JSON.parse(raw)
    if(msg.type==='vision.frame'){
      const {width,height,trigger}=msg.payload
      window.framesSeen.push({width,height,trigger})
    }
    super.send(raw)
  }
}
window.framesSeen=[]
"""


def check(url):
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(
            args=[
                "--enable-unsafe-swiftshader",
                "--use-angle=swiftshader",
                "--use-fake-device-for-media-stream",
                "--use-fake-ui-for-media-stream",
            ]
        )
        page = browser.new_page(viewport=dict(width=1024, height=720))
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.add_init_script(SPEECH_STUBS)
        page.goto(url)
        loc = page.locator
        expect(loc("#connection")).to_have_text("已连接", timeout=30000)
        loc("#camToggle").click()
        page.wait_for_function("()=>document.querySelector('video').videoWidth>0")
        page.evaluate("window.stuck=true")
        loc("#talk").dispatch_event("keydown", {"code": "Space"})
        loc("#talk").dispatch_event("keyup", {"code": "Space"})
        expect(loc("#objects")).to_have_text("模拟画面", timeout=12000)
        page.wait_for_function("()=>spoken.length===1")
        assert len(calls) == 1
        assert page.evaluate("recognitionLang") == "zh-CN"
        assert page.evaluate("framesSeen[0].trigger") == "auto"
        assert page.evaluate("Math.max(framesSeen[0].width,framesSeen[0].height)") == 512
        assert loc("#talk").is_disabled()
        loc("#talk").dispatch_event("keydown", {"code": "Space"})
        assert page.evaluate("recognitions") == 1
        assert page.evaluate("spoken[0]") == "测试回答"
        latency = page.evaluate("""()=>{
          const start=performance.now()
          document.querySelector('#stop').click()
          return performance.now()-start
        }""")
        assert page.evaluate("cancelCount===1 && !speechSynthesis.speaking")
        print("TTS cancel handler ms", latency, flush=True)
        expect(loc("#state")).to_have_text("待机")
        page.evaluate("window.stuck=false")
        loc("#observe").click()
        page.wait_for_function("()=>spoken.length===2")
        assert page.evaluate("framesSeen[1].trigger") == "manual"
        expect(loc("#talk")).to_be_enabled(timeout=6000)
        expect(loc("#state")).to_have_text("待机")
        assert len(calls) == 2
        loc("#text").fill("网络测试")
        loc("#send").click()
        expect(loc("#route")).to_have_text("离线规则", timeout=10000)
        assert len(calls) == 3
        assert len(calls[-1]["messages"][-1]["content"]) == 1
        loc("#cloud").uncheck()
        loc("#text").fill("左转90度")
        loc("#send").click()
        expect(loc("#heading")).to_have_text("90", timeout=10000)
        assert len(calls) == 3
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    with StubServer(("127.0.0.1", 0), Completion) as stub, tempfile.TemporaryDirectory() as tmp:
        threading.Thread(target=stub.serve_forever, daemon=True).start()
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        env = dict(
            os.environ,
            HOST="127.0.0.1",
            PORT=str(port),
            DEEPSEEK_API_KEY="local-test",
            DEEPSEEK_BASE_URL=f"http://127.0.0.1:{stub.server_port}",
            LOG_DIR=tmp,
            ACCESS_PASSPHRASE="",
            DEFAULT_LANGUAGE="zh-CN",
            RATE_LIMIT_PER_MIN="0",
        )
        app = subprocess.Popen(
            [sys.executable, "-m", "backend.main"], env=env, stdout=subprocess.DEVNULL
        )
        try:
            for _ in range(50):
                try:
                    with urllib.request.urlopen(url + "/health", timeout=1):
                        break
                except OSError:
                    time.sleep(0.2)
            check(url)
            print("Media integration passed")
        finally:
            app.terminate()
            app.wait(timeout=10)
            stub.shutdown()
