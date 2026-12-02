"""Normalized parameter and image-parameter repository operations."""

from __future__ import annotations

from typing import cast

from ...domain.ports.repository import (
    ImageParameterRow,
    ParameterLink,
    ParameterRow,
    ParameterType,
)
from .database import get_db_connection


def set_image_parameters(
    filename: str, parameters: list[ParameterLink]
) -> bool:
    with get_db_connection() as conn:
        conn.execute(
            "DELETE FROM image_parameters WHERE id_image=?", (filename,)
        )
        for name, parameter_type, weight in parameters:
            conn.execute(
                "INSERT OR IGNORE INTO parameters(name, type) VALUES (?, ?)",
                (name, parameter_type),
            )
            row = conn.execute(
                "SELECT id FROM parameters WHERE name=? AND type=?",
                (name, parameter_type),
            ).fetchone()
            if row is None:
                continue
            conn.execute(
                "INSERT OR REPLACE INTO image_parameters(id_image, id_parameter, weight) "
                "VALUES (?, ?, ?)",
                (filename, int(row["id"]), float(weight)),
            )
        conn.commit()
    return True


def list_parameters(
    parameter_type: ParameterType | None = None, prefix: str = ""
) -> list[ParameterRow]:
    query = "SELECT id, name, type FROM parameters WHERE 1=1"
    values: list[object] = []
    if parameter_type is not None:
        query += " AND type=?"
        values.append(parameter_type)
    if prefix:
        query += " AND instr(lower(name), lower(?)) = 1"
        values.append(prefix)
    query += " ORDER BY type, name"
    with get_db_connection() as conn:
        rows = conn.execute(query, values).fetchall()
        return cast(list[ParameterRow], [dict(row) for row in rows])


def list_image_parameters(filename: str) -> list[ImageParameterRow]:
    with get_db_connection() as conn:
        rows = conn.execute(
            "SELECT id_image, id_parameter, weight FROM image_parameters WHERE id_image=?",
            (filename,),
        ).fetchall()
        return cast(list[ImageParameterRow], [dict(row) for row in rows])


def list_image_parameter_links(filename: str) -> list[ParameterLink]:
    with get_db_connection() as conn:
        rows = conn.execute(
            """
            SELECT p.name, p.type, ip.weight
            FROM image_parameters ip
            JOIN parameters p ON p.id = ip.id_parameter
            WHERE ip.id_image=?
            ORDER BY p.type, p.name
            """,
            (filename,),
        ).fetchall()
        return [
            (
                str(row["name"]),
                cast(ParameterType, row["type"]),
                float(row["weight"]),
            )
            for row in rows
        ]


def find_images_for_parameter(
    name: str,
    parameter_type: ParameterType,
    min_weight: float,
    max_weight: float,
) -> set[str]:
    with get_db_connection() as conn:
        rows = conn.execute(
            """
            SELECT ip.id_image
            FROM image_parameters ip
            JOIN parameters p ON p.id = ip.id_parameter
            WHERE p.type=? AND instr(lower(p.name), lower(?)) > 0
              AND ip.weight BETWEEN ? AND ?
            """,
            (parameter_type, name, min_weight, max_weight),
        ).fetchall()
        return {str(row["id_image"]) for row in rows}


class SQLiteParameterRepository:
    """Implement the parameter port with SQLite."""

    def set_image_parameters(
        self, filename: str, parameters: list[ParameterLink]
    ) -> bool:
        return set_image_parameters(filename, parameters)

    def list_parameters(
        self, parameter_type: ParameterType | None = None, prefix: str = ""
    ) -> list[ParameterRow]:
        return list_parameters(parameter_type, prefix)

    def list_image_parameters(self, filename: str) -> list[ParameterLink]:
        return list_image_parameter_links(filename)

    def find_images_for_parameter(
        self,
        name: str,
        parameter_type: ParameterType,
        min_weight: float,
        max_weight: float,
    ) -> set[str]:
        return find_images_for_parameter(name, parameter_type, min_weight, max_weight)
