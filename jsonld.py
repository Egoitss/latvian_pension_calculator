"""The simulator's structured data.

One block, WebApplication, on the simulator itself. The names and the
description are the page's own title and meta description, so the
machine-readable copy says exactly what the visible page says.

No FAQPage: there is no FAQ on this site. FAQPage is a claim that the
questions and answers are on the page a visitor lands on, and
declaring one without them is a false statement that Google treats as
spam. Add the block when the FAQ block exists, not before.

40203754767 is the Latvian commercial register number, so it goes in
``identifier``. SIA OATS is a VAT payer (LV40203754767), but the
publisher block follows the Organization block on oatscheck.com,
which carries the register number and no VAT field.

The publisher has no ``email``: an address printed in the page source
is harvested for spam, so the block points at the contact page, as
oatscheck.com does.
"""
from __future__ import annotations

import json

ORIGIN = "https://pension.oats.lv"
LEGAL_NAME = 'SIA "OATS"'
REG_NR = "40203754767"
CONTACT_URL = "https://oatscheck.com/contact"
# What OATS is, in the words of the Organization block on
# oatscheck.com for each language. AI tools read it to say who runs
# the simulator.
PUBLISHER_ABOUT = {
    "en": ("A free website check in a minute: security gaps, technical "
           "SEO errors and how AI assistants read your page. You choose "
           "which findings OATS fixes."),
    "lv": ("OATS bez maksas pārbauda mājaslapas drošību, tehnisko SEO un "
           "MI uztveramību. Pārskats ir gatavs minūtes laikā, un jūs "
           "izvēlaties, kurus trūkumus novērst."),
}
# The registered address, as printed on oatscheck.com.
ADDRESS = {
    "@type": "PostalAddress",
    "streetAddress": "Hallartes iela 16",
    "addressLocality": "Valmiermuiža",
    "addressRegion": "Valmieras pag., Valmieras nov.",
    "postalCode": "LV-4219",
    "addressCountry": "LV",
}

# Routes that describe an application. /loans is a separate tool and
# says nothing about itself yet.
APP_PATHS = ("/", "/en")


def publisher(lang: str) -> dict:
    """SIA OATS as the organisation behind the simulator, described
    in the language of the page. Carries the fields an AI tool needs
    to name and reach the company: description, address and a contact
    page."""
    return {
        "@type": "Organization",
        "name": LEGAL_NAME,
        "url": "https://oats.lv/",
        "description": PUBLISHER_ABOUT[lang],
        # The brand mark, 192x192 PNG. Google wants a raster logo of
        # at least 112px; the SVG favicon does not qualify.
        "logo": {
            "@type": "ImageObject",
            "url": "https://oats.lv/favicon-192.png",
            "width": 192,
            "height": 192,
        },
        "identifier": {
            "@type": "PropertyValue",
            "name": "Latvijas komercreģistra numurs",
            "value": REG_NR,
        },
        "address": ADDRESS,
        "contactPoint": {
            "@type": "ContactPoint",
            "contactType": "customer support",
            "url": CONTACT_URL,
            "availableLanguage": ["lv", "en"],
        },
    }


def web_application(lang: str, path: str, name: str,
                    description: str) -> dict:
    """The simulator as an application: free, browser-based, in the
    language of the page it is served on."""
    return {
        "@context": "https://schema.org",
        "@type": "WebApplication",
        "name": name,
        "description": description,
        "url": f"{ORIGIN}{path}",
        "applicationCategory": "FinanceApplication",
        "operatingSystem": "Web browser",
        "browserRequirements": "Requires JavaScript",
        "inLanguage": lang,
        "isAccessibleForFree": True,
        "offers": {
            "@type": "Offer",
            "price": "0",
            "priceCurrency": "EUR",
        },
        "publisher": publisher(lang),
    }


def to_script(block: dict) -> str:
    """One JSON-LD body. ``<`` is escaped so a value containing
    ``</script>`` cannot close the tag early; the escape is still
    valid JSON."""
    return json.dumps(block, ensure_ascii=False,
                      indent=2).replace("<", "\\u003c")


def blocks_for(path: str, lang: str, name: str,
               description: str) -> list[str]:
    """Serialised blocks for one route; empty where nothing applies."""
    if path not in APP_PATHS:
        return []
    return [to_script(web_application(lang, path, name, description))]
