"""MySQL 连接池管理。"""

from __future__ import annotations

import mysql.connector
from mysql.connector import pooling
from config import MYSQL_CONFIG

_pool: pooling.MySQLConnectionPool | None = None


def get_pool() -> pooling.MySQLConnectionPool:
    global _pool
    if _pool is None:
        _pool = pooling.MySQLConnectionPool(
            pool_name="fin_pool",
            pool_size=5,
            pool_reset_session=True,
            **MYSQL_CONFIG,
        )
    return _pool


def get_connection():
    return get_pool().get_connection()


def execute_query(sql: str, params: tuple = ()) -> list[dict]:
    """执行查询并返回字典列表。"""
    conn = get_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(sql, params)
        rows = cursor.fetchall()
        return rows
    finally:
        conn.close()


def execute_update(sql: str, params: tuple = ()) -> int:
    """执行写操作并返回受影响的行数。"""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        conn.commit()
        return cursor.rowcount
    finally:
        conn.close()


def execute_many(sql: str, data: list[tuple]) -> int:
    """批量执行写操作。"""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.executemany(sql, data)
        conn.commit()
        return cursor.rowcount
    finally:
        conn.close()
