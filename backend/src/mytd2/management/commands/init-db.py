# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

from django.core.management import BaseCommand
from django.db import DEFAULT_DB_ALIAS, connections


class Command(BaseCommand):
    help = "Initialize default database."
    requires_migrations_checks = False
    requires_system_checks = []

    def handle(self, *args, **options):
        db_name = connections[DEFAULT_DB_ALIAS].settings_dict["NAME"]
        # use template1 database as temporary connect for creating the "real" database
        connections[DEFAULT_DB_ALIAS].settings_dict["NAME"] = "template1"

        with connections[DEFAULT_DB_ALIAS].cursor() as cursor:
            cursor.execute("SELECT 1 FROM pg_database WHERE datname=%s", [db_name])
            if not cursor.fetchone():
                cursor.execute(
                    "CREATE DATABASE {} "
                    "ENCODING 'UTF8' "
                    "LC_COLLATE = 'en_US.UTF-8'"
                    "LC_CTYPE = 'en_US.UTF-8'"
                    "TEMPLATE template0;".format(db_name)
                )
                self.stdout.write(
                    self.style.SUCCESS(
                        "init-db: created database {}...".format(db_name)
                    )
                )

        # use "real" database
        connections[DEFAULT_DB_ALIAS].close()
        connections[DEFAULT_DB_ALIAS].settings_dict["NAME"] = db_name

        with connections[DEFAULT_DB_ALIAS].cursor() as cursor:
            cursor.execute(
                """
                CREATE EXTENSION IF NOT EXISTS postgis;
                CREATE EXTENSION IF NOT EXISTS fuzzystrmatch;
                CREATE EXTENSION IF NOT EXISTS postgis_tiger_geocoder;
                CREATE EXTENSION IF NOT EXISTS postgis_topology;
            """
            )
            self.stdout.write(
                self.style.SUCCESS("init-db: creating POSTGIS extensions")
            )

            cursor.execute("SELECT 1 FROM pg_roles WHERE rolname='rds_superuser';")

            if cursor.fetchone():
                cursor.execute(
                    """
                    ALTER SCHEMA tiger owner to datacollect;
                    ALTER SCHEMA tiger_data owner to datacollect;
                    ALTER SCHEMA topology owner to datacollect;
                    CREATE OR REPLACE FUNCTION exec(text) 
                    RETURNS text LANGUAGE plpgsql VOLATILE AS $f$ 
                    BEGIN 
                        EXECUTE $1; 
                        RETURN $1; 
                    END; 
                    $f$;      
                    SELECT exec('ALTER TABLE ' || quote_ident(s.nspname) || '.' || 
                                quote_ident(s.relname) || ' OWNER TO datacollect;')
                      FROM (
                        SELECT nspname, relname
                        FROM pg_class c 
                        JOIN pg_namespace n ON (c.relnamespace = n.oid) 
                        WHERE nspname IN ('tiger', 'topology') AND
                              relkind IN ('r', 'S', 'v') 
                        ORDER BY relkind = 'S'
                      ) s; 
                    """  # noqa
                )

                self.stdout.write(
                    self.style.SUCCESS(
                        "init-db: rds_superuser role found. Transferred ownership..."
                    )
                )
