"""20 + 10 browser scenarios. Model use requires an explicit --cloud flag."""

import argparse
import json
import os
import statistics
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from tests.scenarios import CASES, SIMPLE

parser = argparse.ArgumentParser()
parser.add_argument("--url", default="http://127.0.0.1:8000")
parser.add_argument(
    "--cloud", action="store_true", help="Send multi-step instructions to the configured LLM"
)
args = parser.parse_args()
report = []
trace = """
const NativeSocket=WebSocket
window.WebSocket=class extends NativeSocket {
  constructor(...args){
    super(...args)
    this.addEventListener('message',e=>{
      const {type,payload}=JSON.parse(e.data)
      const run=window.run
      if(!run)return
      if(type==='robot.command'){
        run.actions.push(payload.action)
        run.first??=performance.now()-run.start
        run.pending.push(payload.action_id)
      }
      if(type!=='dashboard.update')return
      const ev=payload.event
      if(ev.type==='intent.detected')run.route=payload.world_state.route
      if(ev.type==='action.completed'){
        run.pending=run.pending.filter(id=>id!==ev.payload.action_id)
        if(ev.payload.reason==='caption_only')run.caption=true
      }
      if(['action.failed','action.cancelled','planning.failed','behavior.rejected','input.rejected'].includes(ev.type)){
        run.error=ev.type
      }
    })
  }
}
"""
with sync_playwright() as p:
    browser = p.chromium.launch(args=["--enable-unsafe-swiftshader", "--use-angle=swiftshader"])
    page = browser.new_page(viewport={"width": 1100, "height": 740})
    page.add_init_script(trace)
    page.on("dialog", lambda d: d.accept(os.environ.get("ACCESS_PASSPHRASE", "")))
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(args.url)
    expect(page.locator("#connection")).to_have_text("已连接", timeout=30000)
    cloud = page.locator("#cloud")
    if args.cloud and cloud.is_disabled():
        raise SystemExit("DEEPSEEK_API_KEY is required on the server for --cloud")
    if cloud.is_checked() != args.cloud:
        cloud.set_checked(args.cloud)
    for i, (text, expected) in enumerate(SIMPLE + CASES):
        expected = expected if isinstance(expected, list) else [expected]
        page.evaluate(
            """text=>{
          document.querySelector('#text').value=text
          window.run={start:performance.now(), actions:[],pending:[]}
          document.querySelector('#send').click()
        }""",
            text,
        )
        page.wait_for_function(
            """count=>run.error||(!run.pending.length&&
           run.actions.filter(a=>['move','rotate','gesture'].includes(a.type)).length>=count)""",
            arg=len(expected),
            timeout=30000,
        )
        page.wait_for_timeout(120)
        data = page.evaluate("window.run")
        actions = data["actions"]
        got = [a[key] for a in actions for key in ("distance_m", "angle_deg", "gesture_id") if key in a]
        success = got == expected and not data["pending"] and not data.get("error")
        if i >= 20 and args.cloud:
            success &= data.get("route") == "system2"
        if i < 20:
            success &= data.get("route") == "system1"
        result = dict(
            input=text,
            expected=expected,
            actual=got,
            ok=success,
            route=data.get("route"),
            first_ms=round(data.get("first", 0), 2),
            captions_only=data.get("caption", False),
        )
        report.append(result)
        print(i + 1, text, result["ok"], result["first_ms"], flush=True)
        if not success:
            page.locator("#stop").click()
            page.wait_for_timeout(300)
    browser.close()
    folder = Path("artifacts")
    folder.mkdir(exist_ok=True)
    output = folder / ("acceptance-cloud.json" if args.cloud else "acceptance-local.json")
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    times = [row["first_ms"] for row in report[:20]]
    print("System 1 median", statistics.median(times), "max", max(times), flush=True)
    assert not errors, errors
    assert all(row["ok"] for row in report)
