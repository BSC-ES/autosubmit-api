from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel
from sqlalchemy import Engine, Table, create_engine
from sqlalchemy.schema import CreateTable

from autosubmit_api.config.basicConfig import APIBasicConfig
from autosubmit_api.database import tables
from autosubmit_api.database.common import create_autosubmit_db_engine, execute_upsert


class ExperimentDetailsModel(BaseModel):
    exp_id: Any
    user: Any
    created: Any
    model: Any
    branch: Any
    hpc: Any


class ExperimentDetailsRepository(ABC):
    @abstractmethod
    def get_all(self) -> list[ExperimentDetailsModel]:
        """Select all rows from the details table."""

    @abstractmethod
    def insert_many(self, values: list[dict[str, Any]]) -> int:
        """Insert many rows into the details table."""

    @abstractmethod
    def delete_all(self) -> int:
        """Clear the details table."""

    @abstractmethod
    def get_by_exp_id(self, exp_id: int) -> ExperimentDetailsModel:
        """Get the experiment details by exp_id.

        :param exp_id: The numerical experiment id
        :return experiment: The experiment details
        :raises ValueError: If the experiment detail is not found
        """

    @abstractmethod
    def upsert_many_details(self, details: list[ExperimentDetailsModel]) -> int:
        """Upsert the details of many experiments in a single transaction.

        ``created`` is only written when the experiment row is inserted. It is
        never updated.

        :param details: The experiment details to upsert
        :return: The number of rows affected
        """


class ExperimentDetailsSQLRepository(ExperimentDetailsRepository):
    def __init__(self, engine: Engine, table: Table):
        self.engine = engine
        self.table = table

        with self.engine.connect() as conn:
            conn.execute(CreateTable(self.table, if_not_exists=True))
            conn.commit()

    def get_all(self) -> list[ExperimentDetailsModel]:
        with self.engine.connect() as conn:
            statement = self.table.select()
            result = conn.execute(statement).all()
        return [
            ExperimentDetailsModel(
                exp_id=row.exp_id,
                user=row.user,
                created=row.created,
                model=row.model,
                branch=row.branch,
                hpc=row.hpc,
            )
            for row in result
        ]

    def insert_many(self, values: list[dict[str, Any]]) -> int:
        with self.engine.connect() as conn:
            statement = self.table.insert()
            result = conn.execute(statement, values)
            conn.commit()
        return result.rowcount

    def delete_all(self) -> int:
        with self.engine.connect() as conn:
            statement = self.table.delete()
            result = conn.execute(statement)
            conn.commit()
        return result.rowcount

    def get_by_exp_id(self, exp_id: int):
        with self.engine.connect() as conn:
            statement = self.table.select().where(self.table.c.exp_id == exp_id)
            result = conn.execute(statement).first()
        if not result:
            raise ValueError(f"Experiment detail with exp_id {exp_id} not found")
        return ExperimentDetailsModel(
            exp_id=result.exp_id,
            user=result.user,
            created=result.created,
            model=result.model,
            branch=result.branch,
            hpc=result.hpc,
        )

    def upsert_many_details(self, details: list[ExperimentDetailsModel]) -> int:
        rowcount = 0
        with self.engine.begin() as conn:
            for detail in details:
                values = detail.model_dump()
                # ``created`` is set only on insert
                set_ = {
                    key: value
                    for key, value in values.items()
                    if key not in ("exp_id", "created")
                }
                # keep ``execute_upsert`` call as ``details`` table has a primary
                # key on ``exp_id`` in the hubs
                rowcount += execute_upsert(
                    conn,
                    self.table,
                    values,
                    index_elements=["exp_id"],
                    set_=set_,
                )
        return rowcount


def create_experiment_details_repository() -> ExperimentDetailsRepository:
    if APIBasicConfig.DATABASE_BACKEND == "postgres":
        # PostgreSQL
        _engine = create_engine(APIBasicConfig.DATABASE_CONN_URL)
    else:
        _engine = create_autosubmit_db_engine()
    _table = tables.DetailsTable
    return ExperimentDetailsSQLRepository(_engine, _table)
