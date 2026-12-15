"""Apply a restricted PostgreSQL policy to a Stage 4 proposal."""

from datetime import date, datetime
from decimal import Decimal

from sqlglot import exp
from sqlglot.errors import ErrorLevel, SqlglotError
from sqlglot.optimizer.qualify import qualify

from text_to_sql.catalog.postgres import qualified_name
from text_to_sql.generation.contract import ProposalError, check_sql_contract


class QueryDenied(ValueError):
    """A proposal failed the execution policy."""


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
        if qualified_name(table.db, table.name) != obj["id"]:
            raise QueryDenied("The published relation identifier is invalid.")
        schema.setdefault(table.db, {})[table.name] = {
            column["name"]: column["type"] for column in obj["columns"]
        }
    return schema


def compile_query(proposal, context):
    if any(context["objects"].get(name, {}).get("kind") not in ("view", "materialized_view")
           for name in proposal.referenced_objects):
        raise QueryDenied("Only current, approved reporting views can be queried.")
    try:
        tree = check_sql_contract(proposal, set(context["objects"]))
        validate_expressions(tree, proposal.parameters)
        # Scope resolution works on a copy so alias rewrites cannot alter query behavior.
        qualify(tree.copy(), dialect="postgres", schema=approved_schema(context),
                expand_stars=False, infer_schema=False, quote_identifiers=False, identify=False)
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
