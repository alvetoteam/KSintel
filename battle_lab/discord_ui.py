"""Explicit private upload, with one sequential OCR job at a time."""
import asyncio
import io
import logging
import hashlib
import discord
from PIL import Image
from .ocr import read_boxes, MAX_IMAGE
from .interpret import interpret, format_report
from . import ai_vision

log=logging.getLogger(__name__)
slots=asyncio.Semaphore(1)
MAX_FILES=15
FIRST_UPLOAD_MAX=10
REPORT_TIMEOUT=13*60
MAX_TOTAL=40*1024*1024
MAX_PIXELS=16_000_000

class UploadReport(discord.ui.Modal):
    def __init__(self,callback,ai_allowed=False):
        super().__init__(title="Battle or Scout Report",timeout=300)
        self.callback=callback
        self.upload=discord.ui.FileUpload(required=True,min_values=1,max_values=FIRST_UPLOAD_MAX)
        self.extra_upload=discord.ui.FileUpload(required=False,min_values=0,max_values=MAX_FILES-FIRST_UPLOAD_MAX)
        self.add_item(discord.ui.Label(text="Report screenshots (1–10)",description="One report. PNG, JPEG or WebP. Upload here first.",component=self.upload))
        self.add_item(discord.ui.Label(text="Additional screenshots (optional, up to 5)",description="Up to 15 images and 40 MiB combined across both fields.",component=self.extra_upload))
        self.simulation=discord.ui.TextInput(style=discord.TextStyle.paragraph,required=False,max_length=3500,placeholder="Optional confirmed profile JSON; see Battle Lab README")
        self.add_item(discord.ui.Label(text="Experimental simulation profile (optional)",component=self.simulation))
        self.ai_mode=None
        if ai_allowed:
            self.ai_mode=discord.ui.TextInput(default="ON",required=True,max_length=3)
            self.add_item(discord.ui.Label(text="AI analysis (ON / OFF)",description="ON sends screenshots to Bot-Hosting AI and spends paid tokens. OFF uses OCR only.",component=self.ai_mode))
    async def on_submit(self,interaction):
        mode=str(self.ai_mode.value).strip().upper() if self.ai_mode else "OFF"
        if mode not in ("ON","OFF"):
            return await interaction.response.send_message("Enter ON or OFF for AI analysis.",ephemeral=True)
        await self.callback(interaction,list(self.upload.values or [])+list(self.extra_upload.values or []),str(self.simulation.value or "").strip(),mode=="ON")

def verify_image(payload):
    with Image.open(io.BytesIO(payload)) as img:
        if img.format not in ("PNG","JPEG","WEBP") or img.width*img.height>MAX_PIXELS:
            raise ValueError("Unsupported image or image dimensions too large")
        width=img.width
        img.verify()
        return width

async def analyze_upload(i,attachments,available,simulation=None,use_ai=False):
    if not 1<=len(attachments)<=MAX_FILES or sum(a.size for a in attachments)>MAX_TOTAL or any(a.size>MAX_IMAGE for a in attachments):
        return await i.response.send_message(f"Upload 1–{MAX_FILES} screenshots, up to 10 MiB each and 40 MiB combined.",ephemeral=True)
    if slots.locked():
        return await i.response.send_message("Battle Lab is busy. Try again when the current report finishes.",ephemeral=True)
    async with slots:
        await i.response.defer(ephemeral=True,thinking=True)
        pages=[]
        vision=[]
        usage=[0,0]
        calls=0
        ai_status=None
        use_ai=bool(use_ai and ai_vision.ready())
        ai_active=use_ai
        seen=set()
        errors=0
        loop=asyncio.get_running_loop()
        deadline=loop.time()+REPORT_TIMEOUT
        for index,a in enumerate(attachments,1):
            if not available():
                return await i.edit_original_response(content="Battle Lab paused.")
            if loop.time()>=deadline:
                errors+=len(attachments)-index+1
                break
            try:
                payload=await asyncio.wait_for(a.read(),timeout=min(25,deadline-loop.time()))
                if len(payload)>MAX_IMAGE:
                    raise ValueError("Image too large")
                digest=hashlib.sha256(payload).digest()
                if digest in seen:
                    continue
                image_width=await asyncio.to_thread(verify_image,payload)
                seen.add(digest)
                try:
                    boxes=await asyncio.wait_for(read_boxes(payload),timeout=min(60,max(0,deadline-loop.time())))
                    pages.append(interpret(boxes,image_width))
                    del boxes
                except Exception as exc:
                    errors+=1
                    log.warning("Battle Lab OCR page %s failed: %s",index,type(exc).__name__)
                if ai_active and available() and deadline-loop.time()>2:
                    try:
                        encoded=await asyncio.to_thread(ai_vision.image_data,payload)
                        calls+=1
                        page,tokens=await asyncio.wait_for(ai_vision.inspect(encoded),timeout=min(45,max(0,deadline-loop.time())))
                        usage=[a+b for a,b in zip(usage,tokens)]
                        if page is not None: vision.append(page)
                        else: ai_status="Some AI pages returned invalid or incomplete JSON."
                    except Exception as exc:
                        ai_active=False
                        ai_status=(str(exc) if isinstance(exc,ai_vision.VisionError) else type(exc).__name__)+"; remaining pages use OCR only."
                        log.warning("Battle Lab AI stopped: %s",ai_status)
                    finally:
                        if "encoded" in locals(): del encoded
                del payload
            except Exception as exc:
                errors+=1
                log.warning("Battle Lab page %s failed: %s",index,type(exc).__name__)
            if index<len(attachments):
                await i.edit_original_response(content=f"Reading report pages: {index}/{len(attachments)}…")
        if not pages and not use_ai:
            return await i.edit_original_response(content="No pages could be read. Check image format and OCR settings.")
        desc=await asyncio.to_thread(format_report,pages,len(attachments),errors,simulation) if pages else "OCR unavailable or no reliable OCR pages."
        embeds=[discord.Embed(title="⚔️ KSintel | Battle Analyzer",description=desc,color=0xD4AF37).set_footer(text="Experimental OCR • No validated combat forecast")]
        files=[]
        if use_ai:
            if not available():
                return await i.edit_original_response(content="Battle Lab paused.")
            detail=await asyncio.to_thread(ai_vision.format_vision,vision,pages,usage,calls,ai_status,bool(simulation))
            log.info("Battle Lab AI: calls=%d parsed=%d input=%d output=%d",calls,len(vision),*usage)
            if len(detail)>1800:
                files.append(discord.File(io.BytesIO(detail.encode("utf-8")),filename="battle_ai_report.txt"))
                detail=detail[:1700]+"\n… Full AI report attached."
            embeds.append(discord.Embed(title="AI Vision | Experimental",description=detail,color=0x5865F2))
        await i.edit_original_response(content=None,embeds=embeds,attachments=files,allowed_mentions=discord.AllowedMentions.none())
