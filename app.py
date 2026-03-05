from flask import Flask, request, jsonify
import json
import re

app = Flask(__name__)

CSI_RE = re.compile(r"\x1B\[[0-?]*[ -/]*[@-~]")                 # ESC [ ... cmd
OSC_RE = re.compile(r"\x1B\][^\x07]*(?:\x07|\x1B\\)")          # ESC ] ... (BEL or ESC\)
HA_RE = re.compile(r"ha:////[^\s]+")

def clean_ansi(s: str) -> str:
    if not isinstance(s, str):
        return ""
    s = OSC_RE.sub("", s)
    s = CSI_RE.sub("", s)
    s = HA_RE.sub("", s) 
    return s

@app.post("/jenkins/logs")
def root():
    payload = request.get_json(silent=True) or {}

    # Clean BEFORE dumping/printing
    if "log_tail" in payload:
        payload["log_tail"] = clean_ansi(payload["log_tail"])

    print("\n=== Jenkins Webhook Received ===")
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    print("=== End ===\n")

    # Also print log tail alone (easy to verify it’s clean)
    print("\n--- log_tail (clean) ---\n")
    print(payload.get("log_tail", ""))
    print("\n--- end log_tail ---\n")
    lt = payload.get("log_tail","")
    print("len:", len(lt), "contains ESC:", ("\x1b" in lt))
    return jsonify({"ok": True}), 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000)