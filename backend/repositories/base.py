"""
Lyra AI OS — Generic Base Repository
Implements the Repository Pattern with async SQLAlchemy.
All concrete repositories inherit from this.
"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import Base

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository(Generic[ModelT]):
    """
    Generic async repository providing standard CRUD operations.
    Concrete repositories extend this and add domain-specific queries.
    """

    def __init__(self, model: type[ModelT], session: AsyncSession) -> None:
        self._model = model
        self._session = session

    async def get_by_id(self, record_id: str) -> ModelT | None:
        """Fetch a single record by primary key."""
        return await self._session.get(self._model, record_id)

    async def get_all(
        self,
        skip: int = 0,
        limit: int = 50,
        order_by: Any = None,
    ) -> list[ModelT]:
        """Fetch all records with optional pagination and ordering."""
        stmt = select(self._model)
        if order_by is not None:
            stmt = stmt.order_by(order_by)
        stmt = stmt.offset(skip).limit(limit)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def count(self, where_clause: Any = None) -> int:
        """Count records, optionally filtered."""
        stmt = select(func.count()).select_from(self._model)
        if where_clause is not None:
            stmt = stmt.where(where_clause)
        result = await self._session.execute(stmt)
        return result.scalar_one()

    async def create(self, instance: ModelT) -> ModelT:
        """Persist a new instance."""
        self._session.add(instance)
        await self._session.flush()
        await self._session.refresh(instance)
        return instance

    async def update(self, instance: ModelT, **kwargs: Any) -> ModelT:
        """Update fields on an existing instance."""
        for key, value in kwargs.items():
            if hasattr(instance, key):
                setattr(instance, key, value)
        self._session.add(instance)
        await self._session.flush()
        await self._session.refresh(instance)
        return instance

    async def delete(self, instance: ModelT) -> None:
        """Hard-delete a record."""
        await self._session.delete(instance)
        await self._session.flush()

    async def exists(self, where_clause: Any) -> bool:
        """Check if at least one record matches the clause."""
        stmt = select(func.count()).select_from(self._model).where(where_clause)
        result = await self._session.execute(stmt)
        return result.scalar_one() > 0
