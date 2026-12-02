"""端到端验收：登录 -> 调用 AI 报告流式接口 -> 汇总输出。

用法（在 epilepsy_portal 目录下）：
    python _verify_ai_report.py
"""

import json
import re
import sys

import requests

BASE = "http://127.0.0.1"
USERNAME = "admin"
PASSWORD = "NxNmEKZebUD4GynB@2026"
PATIENT_ID = 1

session = requests.Session()
session.headers.update({"User-Agent": "deploy-verify"})

login_page = session.get(f"{BASE}/accounts/login/", timeout=20)
match = re.search(r'name="csrfmiddlewaretoken"\s+value="([^"]+)"', login_page.text)
if not match:
    sys.exit("登录页未找到 CSRF token")
csrf = match.group(1)

resp = session.post(
    f"{BASE}/accounts/login/",
    data={
        "username": USERNAME,
        "password": PASSWORD,
        "csrfmiddlewaretoken": csrf,
        "next": "/epilepsy/",
    },
    headers={"Referer": f"{BASE}/accounts/login/"},
    timeout=30,
    allow_redirects=False,
)
print(f"登录: HTTP {resp.status_code} -> {resp.headers.get('Location')}")

url = f"{BASE}/epilepsy/patients/{PATIENT_ID}/generate-report/"
print(f"开始流式生成报告: {url}\n")

thinking_parts = []
output_parts = []
errors = []
events = 0
raw_chunks = 0

with session.get(url, stream=True, timeout=300) as stream:
    print(f"HTTP {stream.status_code}, content-type={stream.headers.get('Content-Type')}")
    for raw in stream.iter_lines(decode_unicode=False):
        if not raw:
            continue
        line = raw.decode("utf-8", errors="replace").strip()
        if not line.startswith("data:"):
            continue
        try:
            obj = json.loads(line[len("data:"):].strip())
        except json.JSONDecodeError:
            continue
        events += 1
        kind = obj.get("type")
        if kind == "raw":
            raw_chunks += 1
        elif kind == "thinking":
            thinking_parts.append(obj.get("text", ""))
        elif kind == "output":
            output_parts.append(obj.get("text", ""))
        elif kind == "error":
            errors.append(obj.get("text", ""))
        elif kind == "done":
            break

report = "".join(output_parts)
thinking = "".join(thinking_parts)

print(f"\nSSE 事件数={events}  raw 块={raw_chunks}  思考字符={len(thinking)}  报告字符={len(report)}")
if errors:
    print(f"\n!!! 错误 {len(errors)} 条:")
    for e in errors:
        print(e[:1500])
    sys.exit(1)

print("\n" + "=" * 70)
print("生成报告（前 1500 字）")
print("=" * 70)
print(report[:1500])
print("=" * 70)
print(f"报告总长 {len(report)} 字符")

with open("logs/last_report_sample.md", "w", encoding="utf-8") as fh:
    fh.write(report)
print("已保存到 logs/last_report_sample.md")
