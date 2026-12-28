"""Keep the homepage FAQ and its search metadata in sync."""

import json
import re
from pathlib import Path
from xml.etree import ElementTree


def test_faq_matches_visible_questions_and_answers():
    html = (Path(__file__).parents[1] / "docs/index.html").read_text(encoding="utf-8")
    scripts = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    schemas = [json.loads(script) for script in scripts]
    [faq] = [schema for schema in schemas if schema["@type"] == "FAQPage"]

    assert faq["@context"] == "https://schema.org"
    [markup] = re.findall(r'<section id="faq">.*?</section>', html, re.S)
    section = ElementTree.fromstring(markup)
    headings = section.findall(".//h3")
    answers = section.findall(".//p")
    assert 3 <= len(headings) <= 5
    assert faq["mainEntity"] == [
        {
            "@type": "Question",
            "name": "".join(heading.itertext()),
            "acceptedAnswer": {"@type": "Answer", "text": "".join(answer.itertext())},
        }
        for heading, answer in zip(headings, answers, strict=True)
    ]
