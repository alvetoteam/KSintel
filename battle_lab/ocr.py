"""Read a report using an operator-authorized OCR service. Preserve boxes."""
import argparse
import asyncio
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
import aiohttp

MAX_IMAGE = 10 * 1024 * 1024
MAX_RESPONSE = 8 * 1024 * 1024

async def read_boxes(image: bytes, lang="en"):
    if not image or len(image) > MAX_IMAGE:
        raise ValueError("Image empty or larger than 10 MiB")
    url = os.environ.get("BATTLE_OCR_URL","").rstrip("/")
    token = os.environ.get("BATTLE_OCR_TOKEN","")
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment or not token:
        raise ValueError("Configure an authorized HTTPS OCR endpoint and token")
    form = aiohttp.FormData()
    form.add_field("lang",lang)
    form.add_field("image",image,filename="report",content_type="application/octet-stream")
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=60)) as session:
        async with session.post(url+"/ocr/boxes",headers={"X-API-Key":token},data=form,allow_redirects=False) as response:
            if response.status != 200:
                raise RuntimeError(f"OCR service HTTP {response.status}")
            payload = bytearray()
            async for chunk in response.content.iter_chunked(65536):
                payload.extend(chunk)
                if len(payload)>MAX_RESPONSE:
                    raise ValueError("OCR response too large")
    result = json.loads(payload)
    if not isinstance(result,dict) or not isinstance(result.get("results"),list):
        raise ValueError("Unexpected OCR response structure")
    return [{"text":r["text"],"box":r.get("box"),"confidence":r.get("confidence")} for r in result["results"] if isinstance(r,dict) and isinstance(r.get("text"),str)]

async def main():
    parser=argparse.ArgumentParser(description="OCR intake; not a combat verdict")
    parser.add_argument("image",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--lang",default="en")
    args=parser.parse_args()
    if args.image.stat().st_size>MAX_IMAGE:
        raise ValueError("Image too large")
    boxes=await read_boxes(args.image.read_bytes(),args.lang)
    args.output.write_text(json.dumps({"status":"ocr_only_unverified","boxes":boxes},ensure_ascii=False,indent=2),encoding="utf-8")

if __name__=="__main__":
    asyncio.run(main())
