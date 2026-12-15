# SEO freshness

The sitemap lists canonical, indexable HTML pages. Its last-modified dates and existing JSON-LD `dateModified` fields come from the most recent content-changing Git commit. Changes to `dateModified` alone do not advance the date. Publication dates stay unchanged.

After editing pages, stage any new HTML files and run `python3 scripts/sitemap_freshness.py --write`. Commit the generated sitemap and any updated HTML with the page changes. For a new page, the generated date uses the current UTC day until the first commit. Run `python3 scripts/sitemap_freshness.py --check` with full Git history to verify. CI runs the same check on pull requests and main pushes.

The existing IndexNow workflow notifies participating search engines on pushes to main. Search engines decide when to crawl and index the URLs.
