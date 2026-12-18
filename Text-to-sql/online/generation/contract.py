"""Validate the response shape and PostgreSQL binding contract."""

import json
import re
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel, ConfigDict, Field, TypeAdapter, model_validator,
)
from sqlglot import exp, parse
from sqlglot.errors import SqlglotError
from sqlglot.optimizer.scope import traverse_scope


class ProposalError(ValueError):
    """A model response cannot be accepted as a proposal."""


class ProposalPolicyError(ProposalError):
    """A proposal requests SQL or relations outside the approved scope."""


class ClosedModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class BoundParameter(ClosedModel):
    type: Literal["text", "integer", "numeric", "boolean", "date", "timestamp", "timestamptz"]
    value: str | int | bool | None

    @model_validator(mode="after")
    def check_value(self):
        value = self.value
        if value is None:
            return self
        if self.type == "integer":
            if type(value) is not int or not -(2**63) <= value < 2**63:
                raise ValueError("Invalid signed 64-bit integer parameter.")
        elif self.type == "boolean":
            if type(value) is not bool:
                raise ValueError("Invalid boolean parameter.")
        elif not isinstance(value, str) or len(value) > 4096 or "\x00" in value:
            raise ValueError("Invalid string parameter.")
        elif self.type == "numeric" and not re.fullmatch(r"[+-]?[0-9]+(?:\.[0-9]+)?", value):
            raise ValueError("Invalid decimal parameter.")
        elif self.type == "date" and date.fromisoformat(value).isoformat() != value:
            raise ValueError("Use the ISO YYYY-MM-DD date format.")
        elif self.type in ("timestamp", "timestamptz"):
            if len(value) < 16 or value[10] not in ("T", " "):
                raise ValueError("Use a complete ISO timestamp.")
            parsed = datetime.fromisoformat(value)
            if (parsed.utcoffset() is not None) != (self.type == "timestamptz"):
                raise ValueError("Timestamp time zone does not match its type.")
        return self


ShortText = Annotated[str, Field(min_length=1, max_length=400)]


class SQLProposal(ClosedModel):
    status: Literal["proposal"]
    sql: Annotated[str, Field(min_length=1, max_length=16000)]
    parameters: Annotated[list[BoundParameter], Field(max_length=32)]
    referenced_objects: Annotated[list[ShortText], Field(min_length=1, max_length=20)]
    assumptions: Annotated[list[ShortText], Field(max_length=6)]


class NonProposal(ClosedModel):
    status: Literal["clarification", "unsupported"]
    message: ShortText


RESPONSE = TypeAdapter(Annotated[SQLProposal | NonProposal, Field(discriminator="status")])


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key.")
        result[key] = value
    return result


def relation_parts(table):
    name, schema, catalog = (table.args.get(key) for key in ("this", "db", "catalog"))
    if catalog or not isinstance(schema, exp.Identifier) or not isinstance(name, exp.Identifier):
        raise ProposalPolicyError("SQL must use schema-qualified relations from the selected context.")

    def postgres_identifier(identifier):
        return identifier.name if identifier.quoted else identifier.name.lower()

    return postgres_identifier(schema), postgres_identifier(name)


def check_sql_contract(proposal, approved):
    declared = set(proposal.referenced_objects)
    if not declared <= approved:
        raise ProposalPolicyError("The proposed relation list does not match the approved context.")
    if len(declared) != len(proposal.referenced_objects):
        raise ProposalError("List each referenced relation only once.")
    try:
        statements = parse(proposal.sql, read="postgres")
        if len(statements) != 1 or not isinstance(statements[0], exp.Query):
            raise ProposalPolicyError("The proposal must be a single PostgreSQL query.")
        tree = statements[0]
        if next(tree.find_all(exp.Placeholder), None) is not None:
            raise ProposalError("Use only PostgreSQL positional parameters such as $1.")
        markers = {parameter.name for parameter in tree.find_all(exp.Parameter)}
        if markers != {str(number) for number in range(1, len(proposal.parameters) + 1)}:
            raise ProposalError("The placeholder positions do not match the parameter list.")
        approved_parts = {relation_parts(exp.to_table(name, dialect="postgres")): name for name in approved}
        actual_parts = {
            relation_parts(source)
            for scope in traverse_scope(tree)
            for _, source in scope.selected_sources.values()
            if isinstance(source, exp.Table)
        }
    except SqlglotError:
        raise ProposalError("The proposal could not be parsed as PostgreSQL.") from None
    if not actual_parts <= approved_parts.keys():
        raise ProposalPolicyError("The SQL references a relation outside the approved context.")
    if {approved_parts[parts] for parts in actual_parts} != declared:
        raise ProposalError("The SQL relations do not match the declared approved relations.")
    return tree


def parse_response(content, approved):
    if not isinstance(content, str) or len(content.encode("utf-8")) > 32768:
        raise ProposalError("DeepSeek returned no response or exceeded the response limit.")
    try:
        value = json.loads(content, object_pairs_hook=unique_object)
        result = RESPONSE.validate_python(value)
    except (ValueError, RecursionError):
        raise ProposalError("DeepSeek returned an invalid proposal response.") from None
    if isinstance(result, SQLProposal):
        check_sql_contract(result, approved)
    return result
