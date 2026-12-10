import io,unittest
from PIL import Image,ImageDraw
from battle_lab.visual_refs import fingerprint,match,coverage

class VisualTests(unittest.TestCase):
    def test_match(self):
        im=Image.new("RGB",(64,64),"black")
        ImageDraw.Draw(im).rectangle((0,0,30,63),fill="white")
        b=io.BytesIO(); im.save(b,"PNG"); raw=b.getvalue()
        im2=Image.new("RGB",(64,64),"white")
        ImageDraw.Draw(im2).rectangle((0,0,30,63),fill="black")
        b2=io.BytesIO();im2.save(b2,"PNG")
        rows=[{"kind":"hero","label":"a","fingerprint":fingerprint(raw)},{"kind":"hero","label":"b","fingerprint":fingerprint(b2.getvalue())}]
        self.assertEqual(coverage(rows)["hero"],2)
        self.assertEqual(match(raw,"hero",rows)[0],"a")
        self.assertEqual(match(raw,"hero",rows)[1],0)
        self.assertIsNone(match(raw,"charm",rows))
        rows.append(dict(rows[0],label="c"))
        self.assertFalse(match(raw,"hero",rows)[3])
