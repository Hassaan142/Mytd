# -*- coding: utf-8 -*-
from django.db.models import Expression, F, Func, IntegerField


class ArrayPosition(Func):
    function = "ARRAY_POSITION"
    arity = 2
    output_field = IntegerField()


class ArrayAt(Expression):
    template = "(%(expression)s)[%(index_expression)s]"
    arity = 2

    def __init__(self, expression, index_expression, output_field):
        super().__init__(output_field=output_field)
        if not hasattr(expression, "resolve_expression"):
            raise TypeError("%r is not an Expression" % expression)
        if not hasattr(index_expression, "resolve_expression"):
            raise TypeError("%r is not an Expression" % index_expression)
        self.expressions = [expression, index_expression]

    def resolve_expression(
        self, query=None, allow_joins=True, reuse=None, summarize=False, for_save=False
    ):
        c = self.copy()
        c.is_summary = summarize
        for pos, expression in enumerate(self.expressions):
            c.expressions[pos] = expression.resolve_expression(
                query, allow_joins, reuse, summarize, for_save
            )
        return c

    def as_sql(self, compiler, connection, template=None):
        sql_expressions, sql_params = [], []
        for expression in self.expressions:
            sql, params = compiler.compile(expression)
            sql_expressions.append(sql)
            sql_params.extend(params)
        template = template or self.template
        data = {
            "expression": sql_expressions[0],
            "index_expression": sql_expressions[1],
        }
        return template % data, sql_params


class CustomF(Expression):
    """
    Simple, doesn't validate anything. Just returns the targeted column name.
    Useful to address temporary or dynamic fields in custom functions
    """

    def __init__(self, target, output_field=None):
        super().__init__(output_field=output_field)
        self.target = target

    def as_sql(self, compiler, connection):
        sql = compiler.quote_name_unless_alias(self.target)
        return sql, []


class ArrayTransform(Expression):
    """
    Could be made more generic for wider use cases but there is very little time
    so no need to over-engineer.
    """

    template = (
        "(SELECT ARRAY_AGG(%(transform_expression)s) FROM UNNEST(%(field_expression)s))"
    )
    arity = 2

    def __init__(self, transform_expression, field_expression, output_field):
        super().__init__(output_field=output_field)
        if not hasattr(transform_expression, "resolve_expression"):
            raise TypeError("%r is not an Expression" % transform_expression)
        if not hasattr(field_expression, "resolve_expression"):
            raise TypeError("%r is not an Expression" % field_expression)
        if not isinstance(field_expression, F):
            raise TypeError("%r is not an F expression" % field_expression)
        self.expressions = [transform_expression, field_expression]

    def resolve_expression(
        self, query=None, allow_joins=True, reuse=None, summarize=False, for_save=False
    ):
        c = self.copy()
        c.is_summary = summarize
        for pos, expression in enumerate(self.expressions):
            c.expressions[pos] = expression.resolve_expression(
                query, allow_joins, reuse, summarize, for_save
            )
        return c

    def as_sql(self, compiler, connection, template=None):
        sql_expressions, sql_params = [], []
        for expression in self.expressions:
            sql, params = compiler.compile(expression)
            sql_expressions.append(sql)
            sql_params.extend(params)
        template = template or self.template
        data = {
            "transform_expression": sql_expressions[0],
            "field_expression": sql_expressions[1],
        }
        return template % data, sql_params
