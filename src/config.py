"""Paths and settings shared across the app."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE_FILE = ROOT / "data" / "domain_cache.json"
RESEARCH_DOMAINS_FILE = ROOT / "config" / "research_domains.json"
SOCIAL_DOMAINS_FILE = ROOT / "config" / "social_domains.json"
