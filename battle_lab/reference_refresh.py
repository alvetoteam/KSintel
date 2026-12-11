"""Explicit reference snapshot import. No live bot changes or runtime fetching."""
import argparse,hashlib,json
from pathlib import Path
from . import combat_sources,combat_properties,loadout_reference

ROOT=Path(__file__).resolve().parent/"data"
MODULES={"combat_sources":combat_sources,"combat_properties":combat_properties,"loadout_reference":loadout_reference}
def main():
    p=argparse.ArgumentParser()
    p.add_argument("dataset",choices=MODULES)
    args=p.parse_args()
    module=MODULES[args.dataset]
    result=module.refresh()
    path=module.DEST
    payload=path.read_bytes()
    if not payload:raise ValueError("Empty reference")
    print(json.dumps({"dataset":args.dataset,"path":str(path),"bytes":len(payload),"sha256":hashlib.sha256(payload).hexdigest(),"coverage":result},ensure_ascii=False))
if __name__=="__main__":main()
