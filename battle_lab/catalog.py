"""Download licensed data only, preserving metadata and explicit missing status."""
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
NAMES = json.loads((ROOT / "data" / "sources.json").read_text())["licensed_source"]["datasets"]
LIMIT = 12_000_000

def fetch(name):
    url = f"https://kingshotpro.com/data/{name}.json"
    try:
        with urlopen(Request(url, headers={"User-Agent":"KSintel-BattleLab/0.1"}), timeout=20) as response:
            payload = response.read(LIMIT + 1)
        if len(payload) > LIMIT:
            raise ValueError("oversize dataset")
        obj = json.loads(payload)
        meta = obj.get("_meta") if isinstance(obj, dict) else None
        if not isinstance(meta, dict) or "CC-BY-4.0" not in str(meta.get("license","")):
            raise ValueError("license metadata missing or changed")
        dest = RAW / f"{name}.json"
        tmp = dest.with_suffix(".tmp")
        tmp.write_bytes(payload)
        tmp.replace(dest)
        return {"name":name,"status":"downloaded","url":url,"sha256":hashlib.sha256(payload).hexdigest(),"metadata":meta}
    except Exception as exc:
        return {"name":name,"status":"failed","url":url,"reason":str(exc)}

def main():
    RAW.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        items = list(pool.map(fetch,NAMES))
    report = {"retrieved_at":datetime.now(timezone.utc).isoformat(),"attribution":"KingshotPro (https://kingshotpro.com), CC BY 4.0","datasets":items}
    (RAW / "import_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    for i in items:
        print(i["name"], i["status"])
    return int(any(i["status"] != "downloaded" for i in items))

if __name__ == "__main__":
    raise SystemExit(main())
