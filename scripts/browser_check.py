"""Run the real WebGL page with a synthetic video input. No cloud calls or microphone."""

import argparse
import json
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser()
parser.add_argument("--url", default="http://127.0.0.1:8000/")
parser.add_argument(
    "--vulkan", action="store_true", help="Use hardware-accelerated Vulkan on compatible Linux hosts"
)
args = parser.parse_args()
out = Path("artifacts")
out.mkdir(exist_ok=True)
errors = []
with sync_playwright() as p:
    backend = (
        [
            "--enable-gpu",
            "--use-gl=angle",
            "--use-angle=vulkan",
            "--enable-features=Vulkan",
            "--ignore-gpu-blocklist",
        ]
        if args.vulkan
        else ["--enable-unsafe-swiftshader", "--use-angle=swiftshader"]
    )
    browser = p.chromium.launch(
        args=[
            *backend,
            "--use-fake-device-for-media-stream",
            "--use-fake-ui-for-media-stream",
        ]
    )
    size = {"width": 1280, "height": 800}
    context = browser.new_context(viewport=size, locale="zh-CN")
    page = context.new_page()
    page.set_default_timeout(20000)
    page.on("dialog", lambda d: d.accept(os.environ.get("ACCESS_PASSPHRASE", "")))
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.add_init_script("""
      window.wsTrace=[]
      const Native=WebSocket
      window.WebSocket=class extends Native {
        constructor(...args){
          super(...args)
          window.link=this
          this.addEventListener('message',e=>{
            const item=JSON.parse(e.data)
            if(item.type==='robot.command'||item.type==='robot.stop'){
              wsTrace.push({kind:item.type,at:performance.now(),data:item.payload})
            }
          })
        }
      }
    """)
    page.goto(args.url)
    loc = page.locator
    expect(loc("#connection")).to_have_text("已连接", timeout=30000)
    page.wait_for_timeout(900)
    print("Ready", flush=True)
    page.screenshot(path=out / "workbench.png")
    if loc("#cloud").is_checked():
        loc("#cloud").uncheck()

    def command(text, expected):
        loc("#text").fill(text)
        page.evaluate("""()=>{
           window.sentAt=performance.now()
           wsTrace.length=0
           document.querySelector('#send').click()
        }""")
        page.wait_for_function("()=>wsTrace.some(e=>e.kind==='robot.command')")
        first = page.evaluate("wsTrace.find(e=>e.kind==='robot.command')")
        assert first["data"]["action"]["type"] == expected, first
        print(text, round(first["at"] - page.evaluate("sentAt"), 1), "ms", flush=True)

    def idle():
        expect(loc("#state")).to_have_text("待机", timeout=15000)

    command("你好，挥挥手", "expression")
    page.wait_for_timeout(600)
    page.screenshot(path=out / "wave.png")
    idle()
    command("前进20厘米", "move")
    expect(loc("#x")).to_have_text("0.20", timeout=10000)
    idle()
    command("先左转90度，再后退20厘米，最后挥手说再见", "rotate")
    expect(loc("#heading")).to_have_text("90", timeout=10000)
    expect(loc("#y")).to_have_text("-0.20", timeout=10000)
    idle()
    assert page.evaluate("wsTrace.map(e=>e.data.action?.type)") == [
        "rotate",
        "move",
        "expression",
        "gesture",
        "speech",
    ]
    command("右转90度", "rotate")
    idle()
    command("欢呼", "expression")
    page.wait_for_timeout(600)
    page.screenshot(path=out / "cheer.png")
    idle()
    command("我今天实验数据跑崩了，能安慰我一下吗？", "expression")
    page.wait_for_timeout(750)
    page.screenshot(path=out / "comfort.png")
    idle()
    assert page.evaluate("wsTrace[1].data.action.gesture_id") == "comfort"
    command("前进1米", "move")
    page.wait_for_timeout(800)
    value = page.evaluate("""()=>{
      const x=document.querySelector('#x').textContent
      const t=performance.now()
      document.querySelector('#stop').click()
      return {x,ms:performance.now()-t}
    }""")
    page.wait_for_function("()=>wsTrace.some(e=>e.kind==='robot.stop')")
    idle()
    page.wait_for_timeout(400)
    assert value["x"] == loc("#x").inner_text() and float(value["x"]) < 1.2
    print("STOP synchronous handler", value, flush=True)
    command("前进1米", "move")
    page.wait_for_timeout(400)
    loc("#obstacle").click()
    expect(loc("#state")).to_have_text("前方障碍")
    page.wait_for_timeout(800)
    page.screenshot(path=out / "obstacle.png")
    still = loc("#x").inner_text()
    page.wait_for_timeout(500)
    assert still == loc("#x").inner_text()
    loc("#obstacle").click()
    idle()
    loc('[data-lang="en-US"]').click()
    expect(loc("#state")).to_have_text("Idle")
    loc('[data-lang="ja-JP"]').click()
    expect(loc("#state")).to_have_text("待機")
    loc('[data-lang="zh-CN"]').click()
    loc("#camToggle").click()
    page.wait_for_function("()=>document.querySelector('video').videoWidth>0")
    loc("#camToggle").click()
    command("向后移动1米", "move")
    page.keyboard.press("Escape")
    idle()
    with page.expect_download() as dl:
        loc("#export").click()
    events = [json.loads(row) for row in dl.value.path().read_text().splitlines()]
    assert any(e["type"] == "safety.stop" and e["priority"] == 90 for e in events)
    assert any(e["type"] == "safety.stop" and e["priority"] == 100 for e in events)
    print("JSONL", len(events), "events", flush=True)
    page.evaluate("window.link.close()")
    expect(loc("#x")).to_have_text("0.00")
    expect(loc("#connection")).to_have_text("已连接")
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(500)
    page.screenshot(path=out / "mobile.png", full_page=True)
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    collisions = page.evaluate("""async ()=>{
        const {Motion} = await import('/js/motion.js')
        const obstacle={visible:false, position:{x:0,z:1.2}}
        const motion=new Motion({obstacle,wheels:[]},()=>{},{radius_m:.38,field_size_m:8})
        obstacle.visible=true
        const result=[]
        function complete(distance){
          const tick=motion.run({type:'move',distance_m:distance,speed_mps:.5},(status,reason)=>result.push(reason))
          tick(performance.now()+5000)
        }
        complete(2)
        obstacle.visible=false
        motion.pose.x_m=3.6
        complete(.2)
        return result
    }""")
    assert collisions == ["obstacle", "boundary"]
    page.close()
    context.close()
    browser.close()
    assert not errors, errors
    print("Browser checks passed")
