"""MySQL helpers.

Every route uses these three functions:
    query_all(sql, params)  -> list of rows (each row is a dict)
    query_one(sql, params)  -> one row (dict) or None
    execute(sql, params)    -> runs INSERT / UPDATE / DELETE, returns the new row id

Always pass user input through `params` (the %s placeholders).
PyMySQL escapes it, which protects against SQL injection.
"""
import pymysql
from flask import g

import config


def get_connection():
    """One connection per request, stored in Flask's `g` object."""
    if "db" not in g:
        g.db = pymysql.connect(
            host=config.MYSQL_HOST,
            port=config.MYSQL_PORT,
            user=config.MYSQL_USER,
            password=config.MYSQL_PASSWORD,
            database=config.MYSQL_DATABASE,
            cursorclass=pymysql.cursors.DictCursor,  # rows come back as dicts
            autocommit=True,                         # save every change right away
        )
    return g.db


def close_connection(error=None):
    """Called by Flask at the end of every request."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query_all(sql, params=()):
    with get_connection().cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchall()


def query_one(sql, params=()):
    with get_connection().cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchone()


def execute(sql, params=()):
    with get_connection().cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.lastrowid
