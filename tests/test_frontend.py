"""The dashboard is served correctly and its Spanish/English catalogues agree.

Spanish is the primary language; English is the secondary one, reachable
through the switcher. These tests guard against the two failure modes of a
hand-written catalogue: a key used in the markup that nobody translated, and a
key that drifted out of one of the two languages.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"
INDEX = FRONTEND / "index.html"
I18N = FRONTEND / "i18n.js"

LANGUAGES = ("es", "en")


def _language_block(source: str, language: str) -> str:
    """Extract one language object literal from i18n.js."""
    start = re.search(rf"^    {language}: {{$", source, re.MULTILINE)
    assert start is not None, f"language block '{language}' not found in i18n.js"
    end = source.index("\n    },", start.end())
    return source[start.end() : end]


def catalogue(language: str) -> dict[str, str]:
    source = I18N.read_text(encoding="utf-8")
    block = _language_block(source, language)
    return dict(re.findall(r'"([\w.]+)":\s*"((?:[^"\\]|\\.)*)"', block))


@pytest.fixture(scope="module")
def catalogues() -> dict[str, dict[str, str]]:
    return {language: catalogue(language) for language in LANGUAGES}


# ---------------------------------------------------------------------------
# Static assets
# ---------------------------------------------------------------------------
def test_dashboard_is_served_in_spanish(client):
    response = client.get("/")
    assert response.status_code == 200
    assert 'lang="es"' in response.text
    assert "Estado de la infraestructura" in response.text


def test_static_assets_are_served(client):
    for asset, marker in (
        ("/static/i18n.js", "InfraPilotI18n"),
        ("/static/app.js", "InfraPilotI18n"),
        ("/static/styles.css", "button.lang"),
    ):
        response = client.get(asset)
        assert response.status_code == 200, asset
        assert marker in response.text, asset


def test_language_switcher_offers_both_languages(client):
    markup = client.get("/").text
    assert 'data-language="es"' in markup
    assert 'data-language="en"' in markup


# ---------------------------------------------------------------------------
# Translation catalogues
# ---------------------------------------------------------------------------
def test_catalogues_are_not_empty(catalogues):
    for language, table in catalogues.items():
        assert len(table) > 40, language


def test_both_languages_define_the_same_keys(catalogues):
    spanish, english = catalogues["es"], catalogues["en"]
    missing_in_english = sorted(set(spanish) - set(english))
    missing_in_spanish = sorted(set(english) - set(spanish))
    assert missing_in_english == [], f"untranslated into English: {missing_in_english}"
    assert missing_in_spanish == [], f"untranslated into Spanish: {missing_in_spanish}"


def test_every_markup_key_is_translated(catalogues):
    markup = INDEX.read_text(encoding="utf-8")
    used = set(re.findall(r'data-i18n(?:-\w+)?="([\w.]+)"', markup))
    assert used, "the markup declares no data-i18n keys"
    for language, table in catalogues.items():
        missing = sorted(used - set(table))
        assert missing == [], f"missing {language} translations: {missing}"


def test_placeholders_match_between_languages(catalogues):
    """`{value}`-style placeholders must survive translation."""
    spanish, english = catalogues["es"], catalogues["en"]
    for key, text in spanish.items():
        assert set(re.findall(r"\{(\w+)\}", text)) == set(
            re.findall(r"\{(\w+)\}", english[key])
        ), key


def test_spanish_is_the_default_language():
    source = I18N.read_text(encoding="utf-8")
    assert 'const DEFAULT_LANGUAGE = "es";' in source


@pytest.mark.parametrize(
    "status", ["online", "warning", "critical", "offline", "unknown"]
)
def test_every_server_status_is_translated(catalogues, status):
    """The status values the API can return must all have a label."""
    from api.models import ServerStatus

    assert status in {item.value for item in ServerStatus}
    for language, table in catalogues.items():
        assert f"status.{status}" in table, language


def test_every_alert_type_and_severity_is_translated(catalogues):
    from api.models import AlertSeverity, AlertType

    for alert_type in AlertType:
        for language, table in catalogues.items():
            assert f"alertType.{alert_type.value}" in table, (language, alert_type)
            assert f"alertMsg.{alert_type.value}" in table, (language, alert_type)
    for severity in AlertSeverity:
        for language, table in catalogues.items():
            assert f"severity.{severity.value}" in table, (language, severity)


def test_every_dashboard_counter_is_translated(catalogues):
    """Each field of InfrastructureCounters needs a label in both languages."""
    from api.schemas.dashboard import InfrastructureCounters

    for field in InfrastructureCounters.model_fields:
        camel = "".join(
            part if index == 0 else part.capitalize()
            for index, part in enumerate(field.split("_"))
        )
        for language, table in catalogues.items():
            assert f"counter.{camel}" in table, (language, field)
