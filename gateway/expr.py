"""A small expression language for one ledger row.

A condition can name a field with eq, present, lte, gte, or in. An expression
can also compare arithmetic, combine checks with and, or, and not, and test
membership. Only connector fields are names. There is no function besides
present.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation


class ExprError(Exception):
    """The expression cannot be parsed, or it names a field the connector does not have."""


def parse(source: str):
    parser = _Parser(source)
    tree = parser.parse()
    if parser.token is not None:
        raise ExprError("the expression has trailing text")
    return tree


def names(tree) -> set[str]:
    kind = tree[0]
    if kind == "name":
        return {tree[1]}
    if kind == "present":
        return {tree[1]}
    if kind in {"not", "neg"}:
        return names(tree[1])
    if kind == "list":
        found: set[str] = set()
        for item in tree[1]:
            found.update(names(item))
        return found
    if kind == "bin":
        return names(tree[2]) | names(tree[3])
    return set()


def is_bool(tree) -> bool:
    kind = tree[0]
    if kind in {"present", "not"}:
        return True
    return kind == "bin" and tree[1] in {"and", "or", "==", "!=", "<", "<=", ">", ">=", "in"}


def holds(tree, row: dict) -> bool:
    try:
        value = _value(tree, row)
    except (InvalidOperation, ExprError):
        return False
    return value is True


def _value(tree, row: dict):
    kind = tree[0]
    if kind == "num":
        return tree[1]
    if kind == "str":
        return tree[1]
    if kind == "name":
        return row.get(tree[1])
    if kind == "present":
        value = row.get(tree[1])
        return value is not None and str(value) != ""
    if kind == "list":
        return [_value(item, row) for item in tree[1]]
    if kind == "not":
        return not _value(tree[1], row)
    if kind == "neg":
        return -_number(_value(tree[1], row))
    op = tree[1]
    if op == "and":
        return bool(_value(tree[2], row)) and bool(_value(tree[3], row))
    if op == "or":
        return bool(_value(tree[2], row)) or bool(_value(tree[3], row))
    left, right = _value(tree[2], row), _value(tree[3], row)
    if op == "+":
        return _number(left) + _number(right)
    if op == "-":
        return _number(left) - _number(right)
    if op == "*":
        return _number(left) * _number(right)
    if op == "/":
        divisor = _number(right)
        if divisor == 0:
            raise ExprError("division by zero")
        return _number(left) / divisor
    if op == "in":
        if not isinstance(right, list):
            return False
        return any(_same(left, item) for item in right)
    if op == "==":
        return _same(left, right)
    if op == "!=":
        return not _same(left, right)
    left_n, right_n = _number(left), _number(right)
    if op == "<":
        return left_n < right_n
    if op == "<=":
        return left_n <= right_n
    if op == ">":
        return left_n > right_n
    if op == ">=":
        return left_n >= right_n
    raise ExprError(f"unknown operator {op}")


def _number(value) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool) or value is None:
        raise ExprError("not a number")
    if isinstance(value, (int, float)):
        return Decimal(str(value))
    try:
        return Decimal(str(value))
    except InvalidOperation as exc:
        raise ExprError("not a number") from exc


def _same(left, right) -> bool:
    if left is None or right is None:
        return left is None and right is None
    try:
        return _number(left) == _number(right)
    except ExprError:
        return str(left) == str(right)


class _Parser:
    def __init__(self, source: str) -> None:
        self.source = source
        self.pos = 0
        self.token = None
        self._next()

    def parse(self):
        if self.token is None:
            raise ExprError("the expression is empty")
        return self._or()

    def _or(self):
        node = self._and()
        while self._is("or"):
            self._next()
            node = ("bin", "or", node, self._and())
        return node

    def _and(self):
        node = self._not()
        while self._is("and"):
            self._next()
            node = ("bin", "and", node, self._not())
        return node

    def _not(self):
        if self._is("not"):
            self._next()
            return ("not", self._not())
        return self._cmp()

    def _cmp(self):
        node = self._sum()
        if self._is("in") or (self.token is not None and self.token[0] == "op" and self.token[1] in {"==", "!=", "<", "<=", ">", ">="}):
            op = "in" if self._is("in") else self.token[1]
            self._next()
            return ("bin", op, node, self._sum())
        return node

    def _sum(self):
        node = self._product()
        while self.token is not None and self.token[0] == "op" and self.token[1] in {"+", "-"}:
            op = self.token[1]
            self._next()
            node = ("bin", op, node, self._product())
        return node

    def _product(self):
        node = self._unary()
        while self.token is not None and self.token[0] == "op" and self.token[1] in {"*", "/"}:
            op = self.token[1]
            self._next()
            node = ("bin", op, node, self._unary())
        return node

    def _unary(self):
        if self.token is not None and self.token[0] == "op" and self.token[1] == "-":
            self._next()
            return ("neg", self._unary())
        return self._primary()

    def _primary(self):
        token = self.token
        if token is None:
            raise ExprError("the expression ended early")
        if token[0] == "num":
            self._next()
            return ("num", token[1])
        if token[0] == "str":
            self._next()
            return ("str", token[1])
        if token[0] == "name":
            name = token[1]
            self._next()
            if name == "present" and self._is_punct("("):
                self._next()
                if self.token is None or self.token[0] != "name":
                    raise ExprError("present needs a field")
                field = self.token[1]
                if field in {"and", "or", "not", "in", "present"}:
                    raise ExprError("present needs a field")
                self._next()
                if not self._is_punct(")"):
                    raise ExprError("present needs a closing parenthesis")
                self._next()
                return ("present", field)
            if name in {"and", "or", "not", "in", "present"}:
                raise ExprError(f"{name} is not a field")
            return ("name", name)
        if self._is_punct("("):
            self._next()
            node = self._or()
            if not self._is_punct(")"):
                raise ExprError("a parenthesis is not closed")
            self._next()
            return node
        if self._is_punct("["):
            self._next()
            items = []
            if not self._is_punct("]"):
                items.append(self._or())
                while self._is_punct(","):
                    self._next()
                    items.append(self._or())
            if not self._is_punct("]"):
                raise ExprError("a list is not closed")
            self._next()
            return ("list", items)
        raise ExprError("the expression has an unexpected token")

    def _is(self, word: str) -> bool:
        return self.token is not None and self.token[0] == "name" and self.token[1] == word

    def _is_punct(self, mark: str) -> bool:
        return self.token is not None and self.token[0] == "punct" and self.token[1] == mark

    def _next(self) -> None:
        text = self.source
        length = len(text)
        while self.pos < length and text[self.pos].isspace():
            self.pos += 1
        if self.pos >= length:
            self.token = None
            return
        char = text[self.pos]
        if char == '"':
            end = text.find('"', self.pos + 1)
            if end < 0:
                raise ExprError("a string is not closed")
            self.token = ("str", text[self.pos + 1:end])
            self.pos = end + 1
            return
        if char.isdigit() or (char == "." and self.pos + 1 < length and text[self.pos + 1].isdigit()):
            start = self.pos
            self.pos += 1
            while self.pos < length and (text[self.pos].isdigit() or text[self.pos] == "."):
                self.pos += 1
            try:
                self.token = ("num", Decimal(text[start:self.pos]))
            except InvalidOperation as exc:
                raise ExprError("not a number") from exc
            return
        if char.isalpha() or char == "_":
            start = self.pos
            self.pos += 1
            while self.pos < length and (text[self.pos].isalnum() or text[self.pos] == "_"):
                self.pos += 1
            self.token = ("name", text[start:self.pos])
            return
        two = text[self.pos:self.pos + 2]
        if two in {"==", "!=", "<=", ">="}:
            self.token = ("op", two)
            self.pos += 2
            return
        if char in "+-*/<>":
            self.token = ("op", char)
            self.pos += 1
            return
        if char in "()[],":
            self.token = ("punct", char)
            self.pos += 1
            return
        raise ExprError("the expression has an unexpected token")
