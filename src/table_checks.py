"""Checks for the hand-edited tables in data/master/. data_loader.load_master runs them.

pandas quietly drops, merges or truncates bad cells, so a typing mistake would otherwise
change an order without any message.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

CATEGORIES = ("pizza", "drink")


@dataclass(frozen=True)
class Schema:
    key: tuple[str, ...]  # no two rows may share these
    text: tuple[str, ...]  # must not be blank
    numbers: tuple[str, ...]  # finite, 0 or more
    whole: tuple[str, ...] = ()  # numbers that must also be whole


SCHEMAS = {
    "menu": Schema(("item",), ("item", "category"), ("price", "share_of_orders")),
    "recipes": Schema(("item", "ingredient"), ("item", "ingredient", "unit"), ("quantity",)),
    "inventory": Schema(("ingredient",), ("ingredient", "unit"),
                        ("current_stock", "shelf_life_days"), ("shelf_life_days",)),
    "suppliers": Schema(("ingredient",), ("ingredient", "supplier", "email"),
                        ("lead_time_days", "min_order"), ("lead_time_days",)),
}


def check_table(name: str, table: pd.DataFrame) -> pd.DataFrame:
    """Return a cleaned copy, or raise ValueError naming the table, the row and the problem."""
    schema = SCHEMAS[name]
    missing = [column for column in schema.text + schema.numbers if column not in table.columns]
    if missing:
        raise ValueError(f"{name}.csv is missing column(s): {', '.join(missing)}")
    table = _clean(table)
    for column in schema.text:
        _refuse(name, schema, table, table[column].isna(), f"{column} is blank")
    for column in schema.numbers:
        table = _check_numbers(name, schema, table, column)
    repeated = table.duplicated(list(schema.key), keep=False)
    _refuse(name, schema, table, repeated, "is listed more than once")
    if name == "recipes":
        mixed = table.groupby("ingredient")["unit"].transform("nunique") > 1
        _refuse(name, schema, table, mixed, "has different units for one ingredient")
    if name == "menu":
        _check_menu(schema, table)
    return table


def _clean(table: pd.DataFrame) -> pd.DataFrame:
    """Trim spaces, treat empty cells as missing and drop wholly blank rows."""
    def trim(value: object) -> object:
        return (value.strip() or np.nan) if isinstance(value, str) else value

    return table.apply(lambda column: column.map(trim)).dropna(how="all")


def _check_numbers(name: str, schema: Schema, table: pd.DataFrame, column: str) -> pd.DataFrame:
    values = pd.to_numeric(table[column], errors="coerce")
    bad = ~(np.isfinite(values) & (values >= 0))
    _refuse(name, schema, table, bad, f"{column} must be a number of 0 or more")
    if column in schema.whole:
        _refuse(name, schema, table, values % 1 != 0, f"{column} must be a whole number")
        values = values.astype(int)
    return table.assign(**{column: values})


def _check_menu(schema: Schema, table: pd.DataFrame) -> None:
    unknown = ~table["category"].isin(CATEGORIES)
    _refuse("menu", schema, table, unknown, f"category must be one of {', '.join(CATEGORIES)}")
    for category in CATEGORIES:
        total = table.loc[table["category"] == category, "share_of_orders"].sum()
        if abs(total - 1) > 0.001:
            raise ValueError(f"menu.csv: the {category} shares add up to {total:.4g}, not 1")


def _refuse(name: str, schema: Schema, table: pd.DataFrame, bad: pd.Series, problem: str) -> None:
    if bad.any():
        first = table.loc[bad].iloc[0]
        label = " / ".join(str(first[column]) for column in schema.key)
        raise ValueError(f"{name}.csv, {label}: {problem}")
