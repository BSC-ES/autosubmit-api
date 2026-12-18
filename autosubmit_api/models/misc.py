from typing import Annotated

from pydantic import BaseModel, Field


class RouteInfo(BaseModel):
    path: Annotated[
        str, Field(description="Path of the route", json_schema_extra={"example": "/"})
    ]
    methods: Annotated[
        list[str],
        Field(
            description="HTTP methods supported by the route",
            json_schema_extra={"example": ["GET"]},
        ),
    ]
