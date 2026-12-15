import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "sitemap_freshness.py"


class SitemapFreshnessTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.run_command("git", "init", "-q")
        self.run_command("git", "config", "user.name", "Test")
        self.run_command("git", "config", "user.email", "test@example.com")
        (self.root / "scripts").mkdir()
        (self.root / "scripts/sitemap_freshness.py").write_bytes(SCRIPT.read_bytes())
        self.page = self.root / "index.html"
        self.page.write_text('<link rel="canonical" href="https://www.beaverlyai.com/">'
                             '<script type="application/ld+json">'
                             '{"datePublished":"2026-01-01","dateModified":"2026-01-01"}'
                             '</script><p>Original</p>')
        (self.root / "alias.html").write_text('<meta name="robots" content="noindex,follow">')
        self.commit("2026-01-01")
        self.cli("--write")

    def run_command(self, *args, env=None, check=True):
        return subprocess.run(args, cwd=self.root, env=env, check=check,
                              capture_output=True, text=True)

    def commit(self, date):
        self.run_command("git", "add", ".")
        env = dict(os.environ, GIT_AUTHOR_DATE=date + "T12:00:00Z",
                   GIT_COMMITTER_DATE=date + "T12:00:00Z")
        self.run_command("git", "commit", "-qm", "Fixture", env=env)

    def cli(self, mode, check=True):
        return self.run_command("python3", "scripts/sitemap_freshness.py", mode, check=check)

    def test_metadata_only_commit_does_not_advance_date(self):
        self.page.write_text(self.page.read_text().replace(
            '"dateModified":"2026-01-01"', '"dateModified":"2026-02-01"'))
        self.commit("2026-02-01")
        self.assertNotEqual(self.cli("--check", check=False).returncode, 0)
        self.cli("--write")
        self.assertIn('"dateModified":"2026-01-01"', self.page.read_text())
        self.assertIn('"datePublished":"2026-01-01"', self.page.read_text())
        self.assertNotIn("alias.html", (self.root / "sitemap.xml").read_text())
        self.cli("--check")

    def test_content_change_and_new_page(self):
        self.page.write_text(self.page.read_text().replace("Original", "Updated"))
        extra = self.root / "new.html"
        extra.write_text('<link rel="canonical" href="https://www.beaverlyai.com/new.html">')
        self.commit("2026-03-01")
        self.assertNotEqual(self.cli("--check", check=False).returncode, 0)
        self.cli("--write")
        self.assertIn('"dateModified":"2026-03-01"', self.page.read_text())
        sitemap = (self.root / "sitemap.xml").read_text()
        self.assertIn("https://www.beaverlyai.com/new.html", sitemap)
        self.assertIn("<lastmod>2026-03-01</lastmod>", sitemap)
        self.cli("--check")


if __name__ == "__main__":
    unittest.main()
