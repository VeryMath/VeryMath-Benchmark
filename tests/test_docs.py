from pathlib import Path
from urllib.parse import unquote, urlsplit
import unittest

from markdown_it import MarkdownIt

from vmbench.suite import ROOT


class Documentation(unittest.TestCase):
    def test_relative_links(self):
        parser=MarkdownIt().enable("table")
        paths=[*ROOT.glob("README*.md"),*(ROOT/"docs").rglob("*.md"),*(ROOT/"results").rglob("*.md")]
        for page in paths:
            tokens=parser.parse(page.read_text(encoding="utf-8"))
            for child in (c for token in tokens for c in token.children or [] if c.type=="link_open"):
                url=urlsplit(child.attrGet("href"))
                if url.scheme or not url.path:
                    continue
                path=(page.parent/unquote(url.path)).resolve()
                with self.subTest(page=page.name,link=url.path):
                    self.assertTrue(path.is_relative_to(ROOT))
                    self.assertTrue(path.exists())

    def test_private_material_excluded(self):
        import subprocess
        tracked=subprocess.check_output(["git","ls-files","-z"],cwd=ROOT)
        for name in tracked.split(b"\0"):
            if name:
                item=Path(name.decode())
                self.assertFalse(set(item.parts)&{".work",".venv","local-runs","private","models"})
                self.assertNotIn(item.suffix,{".gguf",".safetensors"})
                self.assertNotIn(item.name,{"submissions.json","keep-private.json","marks.csv"})
