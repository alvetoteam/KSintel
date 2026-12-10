import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from battle_lab.discord_ui import split_report,deliver_report

class DeliveryTests(unittest.IsolatedAsyncioTestCase):
    def test_chunk_bounds(self):
        text="🧪"*3000+"x"*5000
        chunks=split_report(text)
        self.assertEqual("".join(chunks),text)
        self.assertTrue(all(len(x.encode("utf-16-le"))//2<=1700 for x in chunks))
    async def test_primary(self):
        i=SimpleNamespace(edit_original_response=AsyncMock(),followup=SimpleNamespace(send=AsyncMock()))
        self.assertTrue(await deliver_report(i,"OCR result","AI result"))
        kwargs=i.edit_original_response.await_args.kwargs
        self.assertIn("AI result",kwargs["embeds"][0].description)
        self.assertEqual(kwargs["attachments"],[])
        i.followup.send.assert_not_awaited()
    async def test_embed_failure(self):
        i=SimpleNamespace(edit_original_response=AsyncMock(side_effect=[RuntimeError("embed"),None]),followup=SimpleNamespace(send=AsyncMock()))
        self.assertTrue(await deliver_report(i,"OCR result","AI result"))
        self.assertIn("AI result",i.edit_original_response.await_args.kwargs["content"])
    async def test_original_failure(self):
        i=SimpleNamespace(edit_original_response=AsyncMock(side_effect=RuntimeError("original")),followup=SimpleNamespace(send=AsyncMock()))
        self.assertTrue(await deliver_report(i,"OCR result","AI result"))
        self.assertTrue(i.followup.send.await_args.kwargs["ephemeral"])
    async def test_large_private(self):
        i=SimpleNamespace(edit_original_response=AsyncMock(),followup=SimpleNamespace(send=AsyncMock()))
        self.assertTrue(await deliver_report(i,"x"*3900,"y"*3900))
        embeds=i.edit_original_response.await_args.kwargs["embeds"]
        self.assertLessEqual(sum(len(x.description.encode("utf-16-le"))//2+len(x.title) for x in embeds),6000)
        self.assertTrue(all(call.kwargs["ephemeral"] for call in i.followup.send.await_args_list))
