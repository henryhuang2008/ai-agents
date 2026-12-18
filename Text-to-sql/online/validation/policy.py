"""Apply a restricted PostgreSQL policy to a Stage 4 proposal."""

from datetime import date, datetime
from decimal import Decimal
import re

from sqlglot import exp
from sqlglot.errors import ErrorLevel, SqlglotError
from sqlglot.optimizer.qualify import qualify
from sqlglot.optimizer.scope import traverse_scope

from generation.contract import ProposalError, check_sql_contract, relation_parts


class QueryDenied(ValueError):
    """A proposal failed the execution policy."""


class MetricScopeError(ValueError):
    """The proposal does not preserve a deterministically checkable business cohort."""


# Explicit expression families for the pilot's reporting queries.
ALLOWED = frozenset({
    "Select", "With", "CTE", "Subquery", "From", "Table", "TableAlias", "Join",
    "Column", "Identifier", "Alias", "Literal", "Null", "Boolean", "Star",
    "Parameter", "DataType", "DataTypeParam", "Var", "Paren",
    "Where", "Group", "Having", "Order", "Ordered", "Limit", "Offset", "Distinct",
    "EQ", "NEQ", "GT", "GTE", "LT", "LTE", "Is", "In", "Between", "Like", "ILike",
    "And", "Or", "Not", "Add", "Sub", "Mul", "Div", "Mod", "Neg",
    "Case", "If", "Cast", "Coalesce", "Nullif", "Greatest", "Least", "Round",
    "Count", "Sum", "Avg", "Min", "Max", "Filter", "TimestampTrunc", "Extract",
    "Window", "RowNumber", "Rank", "DenseRank",
})
SELECT_ARGS = frozenset({
    "expressions", "from_", "joins", "with_", "where", "group", "having",
    "order", "limit", "offset", "distinct",
})
CASTS = frozenset({
    "BOOLEAN", "SMALLINT", "INT", "BIGINT", "DECIMAL", "FLOAT", "DOUBLE",
    "TEXT", "DATE", "TIMESTAMP", "TIMESTAMPTZ",
})
UNITS = frozenset({"YEAR", "QUARTER", "MONTH", "WEEK", "DAY", "HOUR", "MINUTE", "SECOND", "DOW", "ISODOW"})
PARAMETER_CASTS = {
    "text": {"TEXT"},
    "integer": {"SMALLINT", "INT", "BIGINT"},
    "numeric": {"DECIMAL", "FLOAT", "DOUBLE"},
    "boolean": {"BOOLEAN"},
    "date": {"DATE"},
    "timestamp": {"TIMESTAMP"},
    "timestamptz": {"TIMESTAMPTZ"},
}


def populated_args(node):
    return {key for key, value in node.args.items() if value}


def validate_expressions(tree, parameters):
    for node in tree.walk():
        if node.comments:
            raise QueryDenied("Query comments are outside the reporting policy.")
        if type(node).__name__ not in ALLOWED:
            raise QueryDenied("The query contains an operation outside the reporting policy.")
        if isinstance(node, exp.Select) and populated_args(node) - SELECT_ARGS:
            raise QueryDenied("The SELECT contains an unsupported clause.")
        if isinstance(node, exp.Table) and populated_args(node) - {"this", "db", "alias"}:
            raise QueryDenied("The relation contains an unsupported clause.")
        if isinstance(node, exp.TableAlias) and node.columns:
            raise QueryDenied("Rename columns in the SELECT list, outside the relation alias.")
        if isinstance(node, exp.With) and node.args.get("recursive"):
            raise QueryDenied("Recursive CTEs are outside the reporting policy.")
        if isinstance(node, exp.Join) and (
            not node.args.get("on") or node.kind not in ("", "INNER", "OUTER")
            or populated_args(node) - {"this", "on", "kind", "side"}
        ):
            raise QueryDenied("JOIN requires an explicit ON condition and an approved join type.")
        if isinstance(node, exp.Star) and (not isinstance(node.parent, exp.Count) or populated_args(node)):
            raise QueryDenied("Use explicit projected columns. COUNT(*) is permitted.")
        if isinstance(node, exp.Var) and (
            not isinstance(node.parent, (exp.TimestampTrunc, exp.Extract)) or node.name.upper() not in UNITS
        ):
            raise QueryDenied("The query contains an unsupported date unit.")
        if isinstance(node, exp.DataType) and node.this.name not in CASTS:
            raise QueryDenied("The query contains a cast outside the reporting policy.")
        if isinstance(node, exp.DataTypeParam):
            if not isinstance(node.this, exp.Literal) or not node.this.is_int or not 0 <= int(node.this.this) <= 1000:
                raise QueryDenied("The cast contains an unsupported type modifier.")
        if isinstance(node, exp.Parameter):
            cast = node.parent
            parameter = parameters[int(node.name) - 1]
            if (not isinstance(cast, exp.Cast) or not isinstance(cast.to, exp.DataType)
                    or cast.to.this.name not in PARAMETER_CASTS[parameter.type]):
                raise QueryDenied("Each parameter must be explicitly cast to its declared type.")


def approved_schema(context):
    schema = {}
    for obj in context["objects"].values():
        # Object IDs are schema-qualified, with PostgreSQL identifier quoting when necessary.
        table = exp.to_table(obj["id"], dialect="postgres")
        if not table.db or not table.name:
            raise QueryDenied("The published relation identifier is invalid.")
        schema.setdefault(table.db, {})[table.name] = {
            column["name"]: column["type"] for column in obj["columns"]
        }
    return schema


def _join_equalities(expression):
    if isinstance(expression, exp.And):
        return _join_equalities(expression.this) | _join_equalities(expression.expression)
    if isinstance(expression, exp.Paren):
        return _join_equalities(expression.this)
    if not isinstance(expression, exp.EQ) or not all(isinstance(side, exp.Column) for side in (expression.this, expression.expression)):
        raise QueryDenied("A join must use the exact approved key equalities.")
    return {frozenset((side.table, side.name) for side in (expression.this, expression.expression))}


def validate_joins(tree, context):
    """Enforce declared join keys on directly joined physical reporting objects."""
    approved = {relation_parts(exp.to_table(name, dialect="postgres")): name for name in context["objects"]}
    for scope in traverse_scope(tree):
        joins = scope.expression.args.get("joins") or []
        if not joins:
            continue
        physical = {alias: approved.get(relation_parts(source)) for alias, (_, source) in scope.selected_sources.items()
                    if isinstance(source, exp.Table)}
        first = scope.expression.args["from_"].this.alias_or_name
        left_aliases = {first}
        for join in joins:
            right = join.this.alias_or_name
            actual = _join_equalities(join.args["on"])
            matched = False
            for left in left_aliases:
                for edge in context.get("relationships", []):
                    if (physical.get(left), physical.get(right)) == (edge["from_object"], edge["to_object"]):
                        left_columns, right_columns = edge["from_columns"], edge["to_columns"]
                    elif (physical.get(left), physical.get(right)) == (edge["to_object"], edge["from_object"]):
                        left_columns, right_columns = edge["to_columns"], edge["from_columns"]
                    else:
                        continue
                    expected = {frozenset(((left, a), (right, b))) for a, b in zip(left_columns, right_columns, strict=True)}
                    if actual == expected:
                        matched = True
            if not matched:
                raise QueryDenied("The join does not match an approved relationship and its key columns.")
            left_aliases.add(right)


def _delivered_value(expression, parameters):
    if isinstance(expression, exp.Literal):
        return expression.is_string and expression.this == "delivered"
    if isinstance(expression, exp.Cast) and isinstance(expression.this, exp.Parameter):
        position = int(expression.this.name) - 1
        return parameters[position].type == "text" and parameters[position].value == "delivered"
    return False


def _has_delivered_filter(predicate, parameters):
    if isinstance(predicate, exp.Paren):
        return _has_delivered_filter(predicate.this, parameters)
    if isinstance(predicate, exp.And):
        return _has_delivered_filter(predicate.this, parameters) or _has_delivered_filter(predicate.expression, parameters)
    if isinstance(predicate, exp.EQ):
        return any(isinstance(column, exp.Column) and column.name.lower() == "order_status"
                   and _delivered_value(value, parameters)
                   for column, value in ((predicate.this, predicate.expression), (predicate.expression, predicate.this)))
    if isinstance(predicate, exp.In):
        return (isinstance(predicate.this, exp.Column) and predicate.this.name.lower() == "order_status"
                and len(predicate.expressions) == 1 and _delivered_value(predicate.expressions[0], parameters))
    return False


def validate_metric_scope(tree, proposal, context, question):
    """Check the eligible group population for an explicitly requested item-sales measure."""
    if not question or not re.search(r"\b(item sales|merchandise sales|delivered merchandise value)\b", question, re.I):
        return
    if not any("item_sales" in obj.get("business", {}).get("metrics", {}) for obj in context["objects"].values()):
        return
    if re.search(r"\b(compare|versus|by (?:order )?status|including undelivered)\b", question, re.I):
        return
    filtered = any(isinstance(where.parent, exp.Select) and _has_delivered_filter(where.this, proposal.parameters)
                   for where in tree.find_all(exp.Where))
    if filtered:
        return
    for query in tree.find_all(exp.Select):
        aggregates = list(query.find_all(exp.AggFunc))
        if (query.args.get("group") and len(aggregates) == 1 and isinstance(aggregates[0], exp.Sum)
                and isinstance(aggregates[0].this, exp.Column) and aggregates[0].this.name.lower() == "price"):
            raise MetricScopeError("Grouped delivered item sales require a delivered-order cohort filter before aggregation.")


def compile_query(proposal, context, *, question=None):
    if any(context["objects"].get(name, {}).get("kind") not in ("view", "materialized_view")
           for name in proposal.referenced_objects):
        raise QueryDenied("Only current, approved reporting views can be queried.")
    try:
        tree = check_sql_contract(proposal, set(context["objects"]))
        validate_expressions(tree, proposal.parameters)
        # Scope resolution works on a copy so alias rewrites cannot alter query behavior.
        qualified = qualify(tree.copy(), dialect="postgres", schema=approved_schema(context),
                            expand_stars=False, infer_schema=False, quote_identifiers=False, identify=False)
        validate_joins(qualified, context)
        validate_metric_scope(tree, proposal, context, question)
        return tree.sql(dialect="postgres", comments=False, unsupported_level=ErrorLevel.RAISE)
    except (ProposalError, SqlglotError, RecursionError):
        raise QueryDenied("SQL, bound parameters, or column references failed validation.") from None


def bind_value(parameter):
    value = parameter.value
    if value is None:
        return None
    convert = {
        "date": date.fromisoformat, "numeric": Decimal, "timestamp": datetime.fromisoformat,
        "timestamptz": datetime.fromisoformat,
    }.get(parameter.type)
    return convert(value) if convert else value
