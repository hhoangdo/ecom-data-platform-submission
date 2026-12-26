"""Spark batch pipeline that builds the Silver and Gold Iceberg tables."""

from vina_bim_shop.lakehouse.spark.constants import REQUIRED_GOLD_TABLES
from vina_bim_shop.lakehouse.spark.window import BatchWindow

__all__ = ["BatchWindow", "REQUIRED_GOLD_TABLES"]
