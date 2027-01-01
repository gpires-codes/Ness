"""Pesquisa na internet, por um serviço que a pessoa escolhe nas Configurações."""

from .base import Found, SearchError, Source
from .factory import search, use_search

__all__ = ["Found", "SearchError", "Source", "search", "use_search"]
