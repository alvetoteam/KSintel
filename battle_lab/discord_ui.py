"""Explicit private upload, with one sequential OCR job at a time."""
import asyncio
import io
import logging
import hashlib
import discord
from PIL import Image
from .ocr import read_boxes, MAX_IMAGE
from .interpret import interpret, format_report

log=logging.getLogger(__name__)
slots=asyncio.Semaphore(1)
MAX_FILES=8
MAX_TOTAL=40*1024*1024
MAX_PIXELS=16_000_000

class UploadReport(discord.ui.Modal):
    def __init__(self,callback):
        super().__init__(title="Battle or Scout Report",timeout=300)
        self.callback=callback
        self.upload=discord.ui.FileUpload(required=True,min_values=1,max_values=MAX_FILES)
        self.add_item(discord.ui.Label(text="Upload 1–8 report screenshots",description="One report per upload. PNG, JPEG or WebP; sent to the configured OCR service.",component=self.upload))
    async def on_submit(self,interaction):
        await self.callback(interaction,list(self.upload.values))

def verify_image(payload):
    with Image.open(io.BytesIO(payload)) as img:
        if img.format not in ("PNG","JPEG","WEBP") or img.width*img.height>MAX_PIXELS:
            raise ValueError("Unsupported image or image dimensions too large")
        img.verify()

async def analyze_upload(i,attachments,available):
    if not 1<=len(attachments)<=MAX_FILES or sum(a.size for a in attachments)>MAX_TOTAL or any(a.size>MAX_IMAGE for a in attachments):
        return await i.response.send_message("Upload 1–8 screenshots, up to 10 MiB each and 40 MiB combined.",ephemeral=True)
    if slots.locked():
        return await i.response.send_message("Battle Lab is busy. Try again when the current report finishes.",ephemeral=True)
    async with slots:
        await i.response.defer(ephemeral=True,thinking=True)
        pages=[]
        seen=set()
        errors=0
        for index,a in enumerate(attachments,1):
            if not available():
                return await i.edit_original_response(content="Battle Lab paused.")
            try:
                payload=await asyncio.wait_for(a.read(),timeout=25)
                if len(payload)>MAX_IMAGE:
                    raise ValueError("Image too large")
                digest=hashlib.sha256(payload).digest()
                if digest in seen:
                    continue
                await asyncio.to_thread(verify_image,payload)
                boxes=await read_boxes(payload)
                seen.add(digest)
                pages.append(interpret(boxes))
                del boxes,payload
            except Exception as exc:
                errors+=1
                log.warning("Battle Lab page %s failed: %s",index,type(exc).__name__)
            if index<len(attachments):
                await i.edit_original_response(content=f"Reading report pages: {index}/{len(attachments)}…")
        if not pages:
            return await i.edit_original_response(content="No pages could be read. Check image format and OCR settings.")
        desc=format_report(pages,total=len(attachments),errors=errors)
        await i.edit_original_response(content=None,embed=discord.Embed(title="⚔️ KSintel | Battle Analyzer",description=desc,color=0xD4AF37).set_footer(text="Experimental OCR • No validated combat forecast"),allowed_mentions=discord.AllowedMentions.none())
