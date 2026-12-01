"""Unit conversion with no network: "5 miles to km", "72 F in C"."""

from __future__ import annotations

import re

_ASK = re.compile(
    r"(-?\d[\d,]*(?:\.\d+)?)\s*°?\s*([a-z]+(?:/[a-z]+)?)\s+(?:to|in|into|as)\s+°?([a-z]+(?:/[a-z]+)?)\b",
    re.I,
)
# kind -> (base-unit factor, names). One row per unit: the factor to the kind's base.
_ROWS = (
    ("length", 0.001, "mm millimeter millimeters millimetre millimetres"),
    ("length", 0.01, "cm centimeter centimeters centimetre centimetres"),
    ("length", 1, "m meter meters metre metres"),
    ("length", 1000, "km kilometer kilometers kilometre kilometres"),
    ("length", 0.0254, "in inch inches"),
    ("length", 0.3048, "ft foot feet"),
    ("length", 0.9144, "yd yard yards"),
    ("length", 1609.344, "mi mile miles"),
    ("mass", 0.001, "g gram grams"),
    ("mass", 1, "kg kilogram kilograms kilo kilos"),
    ("mass", 0.028349523, "oz ounce ounces"),
    ("mass", 0.45359237, "lb lbs pound pounds"),
    ("mass", 6.35029318, "stone"),
    ("volume", 0.001, "ml milliliter milliliters millilitre millilitres"),
    ("volume", 1, "l liter liters litre litres"),
    ("volume", 0.0049289, "tsp teaspoon teaspoons"),
    ("volume", 0.0147868, "tbsp tablespoon tablespoons"),
    ("volume", 0.236588, "cup cups"),
    ("volume", 0.473176, "pint pints"),
    ("volume", 3.785412, "gal gallon gallons"),
    ("speed", 1, "mps m/s"),
    ("speed", 0.44704, "mph"),
    ("speed", 0.277778, "kph kmh km/h"),
    ("speed", 0.514444, "knot knots kn"),
    ("temperature", 0, "c celsius centigrade"),
    ("temperature", 0, "f fahrenheit"),
    ("temperature", 0, "k kelvin"),
)
_UNITS = {
    name: (kind, factor, names[0])
    for kind, factor, text in _ROWS
    for names in [text.split()]
    for name in names
}
_LABEL = {"c": "°C", "f": "°F", "k": "K"}


def _kelvin(value: float, unit: str) -> float:
    if unit == "f":
        return (value - 32) * 5 / 9 + 273.15
    return value + 273.15 if unit == "c" else value


def _from_kelvin(value: float, unit: str) -> float:
    if unit == "f":
        return (value - 273.15) * 9 / 5 + 32
    return value - 273.15 if unit == "c" else value


def _unit(word: str):
    return _UNITS.get(word.lower())


def asks(text: str) -> bool:
    """The line is a number, a unit, and another unit of the same kind."""
    match = _ASK.search(text or "")
    if not match:
        return False
    one, two = _unit(match[2]), _unit(match[3])
    return bool(one and two and one[0] == two[0])


def convert(text: str) -> str:
    """The converted amount as a sentence, or "" when the line is not one."""
    match = _ASK.search(text or "")
    if not match or not asks(text):
        return ""
    amount = float(match[1].replace(",", ""))
    (kind, factor, from_name), (_k, to_factor, to_name) = (
        _unit(match[2]),
        _unit(match[3]),
    )
    if kind == "temperature":
        result = _from_kelvin(_kelvin(amount, from_name), to_name)
        return f"{amount:g}{_LABEL[from_name]} = {result:.1f}{_LABEL[to_name]}"
    result = amount * factor / to_factor
    return f"{amount:g} {from_name} = {result:.6g} {to_name}"
