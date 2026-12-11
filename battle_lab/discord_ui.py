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
from . import knowledge_store as knowledge
from . import lab_client
from .joiner_select import JoinerSelection, candidates, ordered_roles
from .hero_grid import HeroGrid
from .preflight import check_report, format_check
from .training_cases import save_case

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
        self.add_item(discord.ui.Label(text="Report screenshots (1–10)",description="Standard training: 5 pages — Overview, Heroes/Gear/Charms, Masters, Troops/Stats, Special Bonuses.",component=self.upload))
        self.add_item(discord.ui.Label(text="Additional screenshots (optional, up to 5)",description="Up to 15 images and 40 MiB combined across both fields.",component=self.extra_upload))
        self.simulation=discord.ui.TextInput(style=discord.TextStyle.paragraph,required=False,max_length=3500,placeholder="Optional confirmed profile JSON; see Battle Lab README")
        self.add_item(discord.ui.Label(text="Experimental simulation profile (optional)",component=self.simulation))
        self.ai_mode=None
        if ai_allowed:
            self.ai_mode=discord.ui.Select(required=True,placeholder="Select report mode",options=[
                discord.SelectOption(label="5-page training — choose Joiners",value="five",default=True),
                discord.SelectOption(label="Optional 9-page — Attacker first",value="attacker"),
                discord.SelectOption(label="9-page battle — Defender pages 6–7",value="defender"),
                discord.SelectOption(label="Other reports — AI ON",value="general"),
                discord.SelectOption(label="OCR only — AI OFF",value="off")])
            self.add_item(discord.ui.Label(text="Report mode",description="AI sends images to the configured AI service, spends tokens and saves a report summary. OCR only does not.",component=self.ai_mode))
    async def on_submit(self,interaction):
        mode=self.ai_mode.values[0] if self.ai_mode and self.ai_mode.values else "off"
        report=list(self.upload.values or [])+list(self.extra_upload.values or [])
        simulation=str(self.simulation.value or "").strip()
        roles={}
        five=mode=="five"
        if five and len(report)!=5:
            return await interaction.response.send_message("Upload exactly five ordered report pages. No Joiner screenshots required.",ephemeral=True)
        if mode in ("attacker","defender"):
            if len(report)!=9:return await interaction.response.send_message("Optional nine-page mode needs nine images.",ephemeral=True)
            roles=ordered_roles(9,mode)
        if (five or roles) and simulation:
            return await interaction.response.send_message("Leave experimental JSON empty in guided mode.",ephemeral=True)
        await self.callback(interaction,report,simulation,mode!="off",joiner_roles=roles,manual_joiners=five)

def verify_image(payload):
    with Image.open(io.BytesIO(payload)) as img:
        if img.format not in ("PNG","JPEG","WEBP") or img.width*img.height>MAX_PIXELS:
            raise ValueError("Unsupported image or image dimensions too large")
        width=img.width
        img.verify()
        return width

def split_report(text,limit=1700):
    """Discord-safe chunks, including UTF-16 characters such as emoji."""
    chunks=[]
    start=0
    units=0
    for pos,ch in enumerate(text):
        width=2 if ord(ch)>0xffff else 1
        if units+width>limit:
            chunks.append(text[start:pos])
            start=pos
            units=0
        units+=width
    if start<len(text):
        chunks.append(text[start:])
    return chunks

async def deliver_report(i,desc,detail=None):
    """Keep the primary result private and visible without file uploads.
    Fall back to text if Discord rejects embeds; never repeat paid AI calls."""
    chunks=split_report("**AI Vision | Experimental**\n"+detail) if detail else []
    chunks+=split_report("**KSintel | Battle Analyzer | OCR**\n"+desc)
    mentions=discord.AllowedMentions.none()
    def embeds(parts,offset):
        return [discord.Embed(title=f"Battle Analyzer | Part {offset+n+1}",description=part,color=0xD4AF37) for n,part in enumerate(parts)]
    try:
        await i.edit_original_response(content=None,embeds=embeds(chunks[:3],0),attachments=[],allowed_mentions=mentions)
    except Exception as exc:
        log.warning("Battle Lab embed delivery failed: %s status=%s code=%s",type(exc).__name__,getattr(exc,"status",None),getattr(exc,"code",None))
        try:
            await i.edit_original_response(content=chunks[0],embeds=[],attachments=[],allowed_mentions=mentions)
        except Exception as fallback:
            log.warning("Battle Lab original response failed: %s status=%s code=%s",type(fallback).__name__,getattr(fallback,"status",None),getattr(fallback,"code",None))
            try:
                await i.followup.send(chunks[0],ephemeral=True,allowed_mentions=mentions)
            except Exception as final:
                log.error("Battle Lab private delivery failed: %s status=%s code=%s",type(final).__name__,getattr(final,"status",None),getattr(final,"code",None))
                return False
        sent=1
    else:
        sent=min(3,len(chunks))
    try:
        for chunk in chunks[sent:]:
            await i.followup.send(chunk,ephemeral=True,allowed_mentions=mentions)
    except Exception as exc:
        log.error("Battle Lab partial delivery: %s status=%s code=%s",type(exc).__name__,getattr(exc,"status",None),getattr(exc,"code",None))
        return False
    log.info("Battle Lab result delivered privately (%s parts)",len(chunks))
    return True

async def analyze_upload(i,attachments,available,simulation=None,use_ai=False,joiner_roles=None,manual_joiners=False):
    joiner_roles=joiner_roles or {}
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
        hits=0
        scope=(i.guild_id,i.user.id)
        ai_status=None
        stop_reason=None
        use_ai=bool(use_ai and ai_vision.ready())
        ai_active=use_ai
        seen=set()
        errors=0
        loop=asyncio.get_running_loop()
        deadline=loop.time()+REPORT_TIMEOUT
        selected_joiners=None
        image_digests=[]
        if manual_joiners:
            if len(attachments)!=5 or not use_ai or not available():
                return await i.edit_original_response(content="Five-page training requires five images and available AI analysis.",view=None)
            view=HeroGrid(i.user.id,i.guild_id,available)
            try:
                await i.edit_original_response(content=view.message(),embeds=[],view=view,allowed_mentions=discord.AllowedMentions.none())
                await asyncio.wait_for(view.done.wait(),timeout=120)
                selected_joiners=view.result
            except (asyncio.TimeoutError,discord.HTTPException):pass
            finally:
                view.stop()
                try:await i.edit_original_response(view=None)
                except discord.HTTPException:pass
            if not selected_joiners or not available():
                return await i.edit_original_response(content="Not complete: confirm four Joiners and skill levels for both sides. No AI image requests or simulation started.",view=None)
            await i.edit_original_response(content="Joiners confirmed. Reading all five pages…",view=None)
        for index,a in enumerate(attachments,1):
            if not available():
                stop_reason="Resource protection or manual pause; returning completed pages."
                break
            if loop.time()>=deadline:
                errors+=len(attachments)-index+1
                stop_reason="Report time limit reached; returning completed pages."
                break
            try:
                payload=await asyncio.wait_for(a.read(),timeout=min(25,deadline-loop.time()))
                if len(payload)>MAX_IMAGE:
                    raise ValueError("Image too large")
                digest=hashlib.sha256(payload).digest()
                image_digests.append((index,digest.hex()))
                if digest in seen:
                    continue
                image_width=await asyncio.to_thread(verify_image,payload)
                seen.add(digest)
                ocr_page=None
                try:
                    boxes=await asyncio.wait_for(read_boxes(payload),timeout=min(60,max(0,deadline-loop.time())))
                    ocr_page=interpret(boxes,image_width)
                    ocr_page["page_index"]=index
                    pages.append(ocr_page)
                    del boxes
                except Exception as exc:
                    errors+=1
                    log.warning("Battle Lab OCR page %s failed: %s",index,type(exc).__name__)
                if ai_active and available() and deadline-loop.time()>2:
                    try:
                        focus="participants_"+joiner_roles[index] if index in joiner_roles else ai_vision.ordered_focus(index) if joiner_roles or manual_joiners else ai_vision.page_focus(ocr_page,index)
                        reference=await asyncio.to_thread(knowledge.knowledge,i.guild_id,"battle "+focus+" "+" ".join((ocr_page or {}).get("heroes",[]))+" "+" ".join((ocr_page or {}).get("preview",[]))[:500],1600)
                        cache_digest=hashlib.sha256(digest+b"hero-compare-v6-training:"+focus.encode()+reference.encode()).digest()
                        page=ai_vision.cached(scope,cache_digest)
                        if page is not None:
                            hits+=1
                            vision.append(dict(page,page_index=index))
                        else:
                            encoded=await asyncio.to_thread(ai_vision.image_data,payload,focus)
                            calls+=1
                            page,tokens=await asyncio.wait_for(ai_vision.inspect(encoded,focus,reference),timeout=min(45,max(0,deadline-loop.time())))
                            usage=[a+b for a,b in zip(usage,tokens)]
                            if page is not None:
                                vision.append(dict(page,page_index=index))
                                ai_vision.remember(scope,cache_digest,page)
                            else:
                                ai_status="Some AI pages returned invalid or incomplete JSON."
                                log.warning("Battle Lab AI page %s: JSON not usable (focus=%s)",index,focus)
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
                try:
                    await i.edit_original_response(content=f"Reading report pages: {index}/{len(attachments)} | OCR: {len(pages)} | AI: {len(vision)}…")
                except Exception as exc:
                    log.warning("Battle Lab progress delivery failed: %s status=%s code=%s",type(exc).__name__,getattr(exc,"status",None),getattr(exc,"code",None))
                    stop_reason="Progress delivery failed; no further AI requests were sent."
                    break
        if not available() and not stop_reason:
            stop_reason="Resource protection or manual pause; returning completed pages."
        # Do not run expensive what-if optimization while protected. Deliver the
        # collected observations and actual AI usage even if work was interrupted.
        try:
            desc=await asyncio.to_thread(format_report,pages,len(attachments),errors,simulation if not stop_reason else None) if pages else "OCR unavailable or no reliable OCR pages."
        except Exception as exc:
            log.warning("Battle Lab OCR formatting failed: %s",type(exc).__name__)
            desc=f"OCR pages read: {len(pages)}/{len(attachments)}. Report formatting failed."
        if stop_reason:
            desc="**Partial report:** "+stop_reason+"\n\n"+desc
        detail=None
        if use_ai and joiner_roles and not manual_joiners and available() and not stop_reason:
            # Reserve time for report delivery inside the original interaction token lifetime.
            wait=min(120,max(0,deadline-loop.time()-55))
            if wait>=10:
                view=JoinerSelection(i.user.id,i.guild_id,candidates(vision),available,timeout=wait)
                try:
                    await i.edit_original_response(content=view.message(),embeds=[],view=view,allowed_mentions=discord.AllowedMentions.none())
                    await asyncio.wait_for(view.done.wait(),timeout=wait)
                    selected_joiners=view.result
                except (asyncio.TimeoutError,discord.HTTPException):
                    pass
                finally:
                    view.stop()
                    try:await i.edit_original_response(view=None)
                    except discord.HTTPException:pass
            if not selected_joiners:
                ai_status=(ai_status+"; " if ai_status else "")+"Joiner selection not confirmed; observations only."
        gate=None
        if manual_joiners:
            gate=check_report(vision,pages,selected_joiners,stop_reason)
            if selected_joiners and available() and not stop_reason and deadline-loop.time()>35:
                from .hypothesis import from_report
                try:
                    gate["hypotheses"]=await asyncio.to_thread(from_report,vision,pages,selected_joiners)
                except (ValueError,KeyError,TypeError,OverflowError) as exc:
                    gate["hypotheses"]={"blocked":str(exc)[:180]}
            try:
                case=await asyncio.to_thread(save_case,i.guild_id,i.user.id,image_digests,pages,vision,selected_joiners,gate)
                desc="**Training case:** "+case[:12]+" | observations saved; no validated prediction.\n\n"+desc
            except Exception as exc:
                log.warning("Training case save failed: %s",type(exc).__name__)
                desc="Training case could not be saved.\n\n"+desc
        if use_ai:
            try:
                detail=await asyncio.to_thread(ai_vision.format_vision,vision,pages,usage,calls,ai_status,bool(simulation or stop_reason or (joiner_roles and not selected_joiners) or (gate and not gate["ready"])),selected_joiners)
                if gate:
                    if gate.get("hypotheses"):
                        from .hypothesis import format_hypotheses
                        detail=format_hypotheses(gate["hypotheses"])+"\n\n"+detail
                    detail=format_check(gate)+"\n\n"+detail
            except Exception as exc:
                log.warning("Battle Lab AI formatting failed: %s",type(exc).__name__)
                detail=f"AI pages: {len(vision)}/{calls}. Model tokens: {sum(usage)}. Report formatting failed."
            explanations=0
            if pages and available() and not stop_reason and ai_active and deadline-loop.time()>45 and (gate is None or gate["ready"] or gate.get("hypotheses",{}).get("selection",{}).get("adopted")):
                try:
                    answer,a,b,finish=await asyncio.wait_for(lab_client.explain_battle(i.guild_id,desc,detail),timeout=42)
                    usage[0]+=a; usage[1]+=b; explanations=1
                    detail="**AI explanation (provisional):**\n"+answer+("\nResponse truncated." if finish=="length" else "")+"\n\n"+detail
                except Exception as exc:
                    log.warning("Battle Lab explanation unavailable: %s",type(exc).__name__)
            detail="**New image requests:** "+str(calls)+" | cache hits: "+str(hits)+" | explanation calls: "+str(explanations)+"\n**Total model tokens this run:** "+str(sum(usage))+"\n\n"+detail
            log.info("Battle Lab AI: calls=%d cache=%d parsed=%d input=%d output=%d",calls+explanations,hits,len(vision),*usage)
            calls+=explanations
        if use_ai:
            try:
                await asyncio.to_thread(knowledge.record_usage,i.guild_id,*usage,calls)
                # Admin AI reports only, no images and no automatic ground-truth labels.
                await asyncio.to_thread(knowledge.save_battle,i.guild_id,desc+"\n\n"+(detail or ""))
            except Exception as exc:
                log.warning("AI Lab memory write failed: %s",type(exc).__name__)
        await deliver_report(i,desc,detail)
