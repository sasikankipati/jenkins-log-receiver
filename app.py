import os
import re
import json
from datetime import datetime, timezone

from flask import Flask, request, jsonify
from sqlalchemy import create_engine, text

app = Flask(__name__)

# Example:
DATABASE_URL="postgresql+psycopg://postgres:9440212044@localhost:5432/jenkins"
#DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL env var is required, e.g. postgresql+psycopg2://user:pass@host:5432/db")

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
)

# --- Log cleanup (ANSI + OSC + ha artifacts) ---
CSI_RE = re.compile(r"\x1B\[[0-?]*[ -/]*[@-~]")          # ESC [ ... cmd
OSC_RE = re.compile(r"\x1B\][^\x07]*(?:\x07|\x1B\\)")   # ESC ] ... (BEL or ESC\)
HA_RE  = re.compile(r"ha:////\S+")                      # leftover hyperlink payloads

def clean_log(s: str) -> str:
    if not isinstance(s, str):
        return ""
    s = OSC_RE.sub("", s)
    s = CSI_RE.sub("", s)
    s = HA_RE.sub("", s)
    return s

INSERT_SQL = text("""
INSERT INTO jenkins_build_events (
  received_at,
  job_full_name, job_path, build_number, job_url, build_url,
  start_time_epoch_ms, start_time_iso, duration_ms, duration_human, status,
  log_tail,
  raw_payload
) VALUES (
  :received_at,
  :job_full_name, :job_path, :build_number, :job_url, :build_url,
  :start_time_epoch_ms, :start_time_iso, :duration_ms, :duration_human, :status,
  :log_tail,
  CAST(:raw_payload AS JSONB)
)
RETURNING id;
""")

@app.post("/jenkins/logs")
def jenkins_logs():
    payload = request.get_json(silent=True) or {}

    # Clean log tail (if present)
    if "log_tail" in payload:
        payload["log_tail"] = clean_log(payload["log_tail"])

    row = {
        "received_at": datetime.now(timezone.utc),

        "job_full_name": payload.get("job_full_name"),
        "job_path": payload.get("job_path"),
        "build_number": payload.get("build_number"),
        "job_url": payload.get("job_url"),
        "build_url": payload.get("build_url"),

        "start_time_epoch_ms": payload.get("start_time_epoch_ms"),
        "start_time_iso": payload.get("start_time_iso"),
        "duration_ms": payload.get("duration_ms"),
        "duration_human": payload.get("duration_human"),
        "status": payload.get("status"),

        "log_tail": payload.get("log_tail", ""),

        # Store the original (cleaned) payload as JSONB too
        "raw_payload": json.dumps(payload, ensure_ascii=False),
    }

    try:
        with engine.begin() as conn:
            new_id = conn.execute(INSERT_SQL, row).scalar_one()

        # Print a concise summary
        print(
            f"[OK] stored id={new_id} job={row['job_full_name']} "
            f"#{row['build_number']} status={row['status']} duration_ms={row['duration_ms']}"
        )

        return jsonify({"ok": True, "id": new_id}), 200

    except Exception as e:
        print("[ERROR] DB insert failed:", str(e))
        return jsonify({"ok": False, "error": str(e)}), 500


# Optional: accept POST / as well (if you configured root endpoint earlier)
@app.post("/")
def root_alias():
    return jenkins_logs()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000)