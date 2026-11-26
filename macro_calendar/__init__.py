"""Külön futtatható makronaptár: közelség, várakozás, esemény utáni meglepetés."""

from .analyze import analyze_events
from .pipeline import run_calendar

__all__ = ["analyze_events", "run_calendar"]
