"""SQLAlchemy models. Import every model here so Base.metadata knows about it."""

from models.book import Book

__all__ = ["Book"]
