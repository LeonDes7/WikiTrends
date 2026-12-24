"""Wikimedia HTTP access. All Wikimedia traffic must go through :class:`WikimediaClient`."""

from wikitrends.http.client import BudgetExhaustedError, Result, WikimediaClient

__all__ = ["BudgetExhaustedError", "Result", "WikimediaClient"]
