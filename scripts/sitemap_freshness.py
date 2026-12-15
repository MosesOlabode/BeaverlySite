#!/usr/bin/env python3
"""Maintain the public sitemap and JSON-LD modification dates from Git history."""
import argparse
import datetime as dt
import difflib
import html
from html.parser import HTMLParser
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
HOST = "https://www.beaverlyai.com/"
LD = re.compile(r"(<script\b[^>]*\btype=[\"']application/ld\+json[\"'][^>]*>)(.*?)(</script\s*>)", re.I | re.S)
MODIFIED = re.compile(r'("dateModified"\s*:\s*")([^"]+)(")')
NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}


def git(*args, required=True):
    result = subprocess.run(["git", *args], cwd=ROOT, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    if result.returncode and required:
        raise RuntimeError(result.stderr.decode(errors="replace").strip())
    return result.stdout if result.returncode == 0 else None


class Page(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.canonical = None
        self.noindex = False
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "link" and "canonical" in (attrs.get("rel") or "").lower().split():
            self.canonical = attrs.get("href")
        if tag == "meta" and (attrs.get("name") or "").lower() == "robots":
            self.noindex = bool(re.search(r"\bnoindex\b", attrs.get("content") or "", re.I))


def normalize(source):
    return LD.sub(lambda m: m[1] + MODIFIED.sub(r"\g<1>DATE\g<3>", m[2]) + m[3], source)


def content_date(path):
    """Ignore commits that only update generated dateModified values."""
    source = (ROOT / path).read_bytes().decode("utf-8")
    history = git("log", "--format=%H%x09%cI", "--", path).decode().splitlines()
    if not history and git("show", f"HEAD:{path}", required=False) is None:
        return dt.datetime.now(dt.timezone.utc).date().isoformat()
    if not history:
        raise RuntimeError(f"No Git history for {path}; fetch full history and add new pages to Git")
    current = git("show", f"HEAD:{path}", required=False)
    if current is not None and normalize(source) != normalize(current.decode("utf-8")):
        return dt.datetime.now(dt.timezone.utc).date().isoformat()
    for row in history:
        sha, timestamp = row.split("\t")
        version = git("show", f"{sha}:{path}", required=False)
        parent = git("show", f"{sha}^:{path}", required=False)
        if version is not None and (parent is None or
                normalize(version.decode("utf-8")) != normalize(parent.decode("utf-8"))):
            return dt.datetime.fromisoformat(timestamp).astimezone(dt.timezone.utc).date().isoformat()
    raise RuntimeError(f"Could not determine content date for {path}")


def expected():
    paths = git("ls-files", "-z", "--", "*.html").decode().split("\0")
    urls = {}
    changes = {}
    for path in sorted(filter(None, paths)):
        if path == "404.html" or path.startswith(("includes/", "_")):
            continue
        source = (ROOT / path).read_bytes().decode("utf-8")
        page = Page(source)
        if page.noindex:
            continue
        url = HOST + re.sub(r"index\.html$", "", path)
        if page.canonical != url:
            raise RuntimeError(f"Missing or unexpected canonical URL in {path}")
        date = content_date(path)
        urls[url] = date
        updated = LD.sub(lambda m: m[1] + MODIFIED.sub(
            lambda d: d[1] + date + d[3], m[2]) + m[3], source)
        if updated != source:
            changes[path] = updated

    sitemap = ROOT / "sitemap.xml"
    existing = []
    if sitemap.exists():
        tree = ET.fromstring(sitemap.read_bytes())
        existing = [item.text for item in tree.findall("s:url/s:loc", NS)]
    ordered = list(dict.fromkeys(url for url in existing if url in urls))
    ordered.extend(sorted(set(urls) - set(ordered)))
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    lines.extend(f"  <url><loc>{html.escape(url)}</loc><lastmod>{urls[url]}</lastmod></url>"
                 for url in ordered)
    lines.append("</urlset>")
    changes["sitemap.xml"] = "\n".join(lines) + "\n"
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    stale = []
    for path, content in expected().items():
        target = ROOT / path
        if not target.exists() or target.read_bytes() != content.encode("utf-8"):
            stale.append(path)
            if args.check and path == "sitemap.xml" and target.exists():
                print("".join(difflib.unified_diff(target.read_text().splitlines(keepends=True),
                      content.splitlines(keepends=True), fromfile=path, tofile="expected")))
            if args.write:
                target.write_bytes(content.encode("utf-8"))
    if stale:
        print(("Updated" if args.write else "Stale") + ": " + ", ".join(stale))
    else:
        print("Sitemap and structured dates are current.")
    return int(bool(stale) and args.check)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, ValueError, ET.ParseError) as error:
        sys.exit(str(error))
