from html import unescape
from html.parser import HTMLParser
from pathlib import Path
import re
from urllib.parse import urlsplit
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOPICS = {
    "getting-started.html": ["How do I get started?", "What is the difference between Demo and live trading?"],
    "chilla-basics.html": ["How do I send a voice message?", "How do I send a picture or screenshot?"],
    "connected-accounts.html": ["How do I connect a trading account?", "How do I connect Deriv?", "How do I connect cTrader?", "How do I reconnect or disconnect?"],
    "behaviors-markets.html": ["Where are my open trades?", "Where are my completed trades?", "What do open profits and losses mean?"],
    "instructions-and-comfort.html": ["How much do I risk on one trade?", "What is a monthly loss limit?", "What are stop loss, take profit and trailing stop?"],
    "automation-capacity.html": ["What uses my Work Capacity?", "What happens when I reach my chat limit?", "What happens when trading reaches its limit?"],
    "plans-billing-usage.html": ["Compare prices", "I paid but still see Free. What should I do?", "How do I cancel my subscription or stop renewal?", "How do I ask for a refund?"],
    "troubleshooting.html": ["My microphone or voice message does not work", "My picture or screenshot will not upload", "How do I turn on notifications?", "My Plan will not activate", "I cannot see an open trade or its profit or loss"],
    "flow.html": ["How do I ask for a report?", "How do I see the actual trades?"],
    "deposits.html": ["How do I deposit into my trading account?", "Can I deposit into Chilla Demo?"],
    "withdrawals.html": ["How do I withdraw from my trading account?", "Can I withdraw my Demo profit?"],
    "contact.html": ["How do I contact support?", "How do I get help from Bernard?", "When should I email Beaverly?"],
}

def page(name):
    return (ROOT / "support" / name).read_text()

def plain(content):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", content)).split())

def rows(content):
    tbody = re.search(r"<tbody>(.*?)</tbody>", content, re.S).group(1)
    return [[plain(x) for x in re.findall(r"<(?:td|th)\b[^>]*>(.*?)</(?:td|th)>", row, re.S)]
            for row in re.findall(r"<tr>(.*?)</tr>", tbody, re.S)]

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and "href" in attrs:
            self.links.append(attrs["href"])

class CustomerSupportTests(unittest.TestCase):
    def test_questions_are_visible_html(self):
        for filename, topics in TOPICS.items():
            headings = [plain(x) for x in re.findall(r"<h2>(.*?)</h2>", page(filename), re.S)]
            for question in topics:
                with self.subTest(page=filename, question=question):
                    self.assertIn(question, headings)

    def test_support_home_links_every_topic(self):
        parser = Links()
        parser.feed(page("index.html"))
        for filename in TOPICS:
            with self.subTest(page=filename):
                self.assertIn(filename, parser.links)

    def test_internal_links_and_canonical_urls(self):
        for path in (ROOT / "support").glob("*.html"):
            content = path.read_text()
            parser = Links()
            parser.feed(content)
            for href in parser.links:
                url = urlsplit(href)
                if url.scheme or url.netloc or not url.path:
                    continue
                local = (ROOT / url.path[1:]) if url.path.startswith("/") else path.parent / url.path
                with self.subTest(page=path.name, href=href):
                    self.assertTrue(local.exists(), href)
            if "noindex" not in content:
                route = "/support/" + ("" if path.name == "index.html" else path.name)
                self.assertIn(f'rel="canonical" href="https://www.beaverlyai.com{route}"', content)
                self.assertEqual(content.count("<h1 "), 1)

    def test_pricing_matches_all_public_rows(self):
        support = rows(page("plans-billing-usage.html"))
        pricing = rows((ROOT / "pricing.html").read_text())
        self.assertEqual(support, pricing)
        self.assertEqual(len(support), 7)
        limits = {row[0]: row[-1] for row in support}
        self.assertEqual({row[0]: row[-1] for row in rows(page("connected-accounts.html"))},limits)

    def test_fixed_fee_and_four_public_capacity_factors(self):
        for filename in ("automation-capacity.html", "plans-billing-usage.html"):
            doc = plain(page(filename))
            self.assertIn("Your tier has a fixed price.", doc)
            self.assertIn("Using more does not raise your bill.", doc)
            for factor in ("How long Chilla works.", "How much work Chilla does.",
                           "How many accounts Chilla works on.", "How much money is in each account."):
                self.assertIn(factor, doc)

    def test_activation_and_risk_are_not_confused(self):
        plan = plain(page("instructions-and-comfort.html"))
        self.assertIn("Approve Plan", plan)
        self.assertIn("Activate", plan)
        self.assertIn("1% of $100 is $1", plan)
        self.assertIn("pause new trades", plan)
        self.assertIn("It does not close all open trades", plan)

    def test_customer_data_and_broker_boundary(self):
        accounts = plain(page("connected-accounts.html"))
        self.assertIn("Never type your broker password", accounts)
        self.assertIn("Linking your account does not start a trade", accounts)
        self.assertIn("Never send", plain(page("account-security.html")))
        self.assertIn("No. Chilla Demo uses practice money", plain(page("withdrawals.html")))
        billing = page("plans-billing-usage.html")
        self.assertIn('href="/refund.html"',billing)
        self.assertIn("Do not pay again just to test it", plain(billing))

    def test_account_help_links_to_existing_verified_customer_pages(self):
        account = page("account-security.html")
        parser = Links()
        parser.feed(account)
        for route in ("forgot-password.html", "change-email.html", "change-password.html"):
            self.assertIn("https://chilla.beaverlyai.com/" + route, parser.links)
        self.assertIn("How do I correct my name?", plain(account))
        self.assertIn("Confirm the correct name before he changes it.", plain(account))

    def test_expected_limit_and_trade_results(self):
        capacity = plain(page("automation-capacity.html"))
        self.assertIn("pauses new trades and keeps looking after trades already open", capacity)
        trades = plain(page("behaviors-markets.html"))
        self.assertIn("It is not a completed gain", trades)
        self.assertIn("If an amount is missing, it does not mean zero", trades)

    def test_bernard_is_the_first_signed_in_help_path(self):
        contact = page("contact.html")
        article = lambda heading: plain(re.search(
            rf"<article[^>]*><h2>{re.escape(heading)}</h2>(.*?)</article>",
            contact, re.S).group(1))
        entry = article("How do I contact support?")
        self.assertIn("Settings and choose Get help", entry)
        self.assertIn("new chat with Bernard", entry)
        self.assertIn("hand you over to Bernard", entry)
        self.assertNotIn("support@beaverlyai.com", entry)
        help_text = article("How do I get help from Bernard?")
        for copy in ("microphone or attach a picture", "support request",
                     "request reference", "End support", "return to Chilla",
                     "Support is free", "too many requests at once"):
            self.assertIn(copy, help_text)

    def test_routine_support_flows_use_bernard_but_policy_email_survives(self):
        contact = page("contact.html")
        self.assertIn('href="mailto:support@beaverlyai.com"', contact)
        self.assertIn('href="mailto:security@beaverlyai.com"', contact)
        self.assertIn("cannot sign in or open Chilla", contact)
        self.assertIn('href="/refund.html"', contact)
        for filename in ("troubleshooting.html", "chilla-basics.html",
                         "deposits.html", "withdrawals.html"):
            with self.subTest(page=filename):
                doc = page(filename)
                self.assertIn("Get help", plain(doc))
                self.assertNotIn('href="mailto:support@beaverlyai.com"', doc)
        billing = page("plans-billing-usage.html")
        wrong_tier = re.search(r"<h2>I paid but still see Free.*?</article>", billing, re.S).group(0)
        self.assertIn("Get help", plain(wrong_tier))
        self.assertNotIn("mailto:", wrong_tier)
        refund = re.search(r"<h2>How do I ask for a refund\?</h2>.*?</article>", billing, re.S).group(0)
        self.assertIn('href="mailto:support@beaverlyai.com"', refund)
        for policy_copy in ("within 30 days", "up to 10 business days", "5–15 business days"):
            self.assertIn(policy_copy, plain(refund))

if __name__ == "__main__":
    unittest.main()
