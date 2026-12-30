"""Offline English analysis. Findings contain offsets only, never matched strings."""
from functools import lru_cache
from threading import Lock

import spacy
from fastapi import HTTPException
from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
from presidio_analyzer.nlp_engine import SpacyNlpEngine
from presidio_analyzer.predefined_recognizers import SpacyRecognizer

from .injection import signals
from .recognizers import recognizers
from .redaction import SECRETS

_lock = Lock()


@lru_cache(maxsize=1)
def engine():
    nlp = SpacyNlpEngine()
    # Explicit local load avoids Presidio's automatic model download path.
    nlp.nlp = {"en": spacy.load("en_core_web_sm")}
    registry = RecognizerRegistry(supported_languages=["en"])
    registry.add_recognizer(SpacyRecognizer(supported_entities=["PERSON", "LOCATION", "ORGANIZATION"]))
    for item in recognizers():
        registry.add_recognizer(item)
    return AnalyzerEngine(registry=registry, nlp_engine=nlp, supported_languages=["en"])


def inspect(text, *, organizations=False, locations=False):
    try:
        with _lock:
            detector = engine()
            with detector.nlp_engine.nlp["en"].memory_zone():
                results = detector.analyze(text=text, language="en")
                hits = [{"type": r.entity_type, "start": r.start, "end": r.end}
                        for r in results if (organizations or r.entity_type != "ORGANIZATION")
                        and (locations or r.entity_type != "LOCATION")]
    except Exception:
        raise HTTPException(503, "Privacy analysis unavailable") from None
    hits.sort(key=lambda h: (h["start"], -h["end"], h["type"]))
    labels = {h["type"] for h in hits}
    classification = "personal" if labels else "unclassified"
    if "CONFIDENTIAL" in labels:
        classification = "confidential"
    if labels & SECRETS:
        classification = "restricted"
    return {"classification": classification, "findings": hits, "signals": signals(text)}

