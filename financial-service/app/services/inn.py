"""Проверка ИНН по контрольным суммам ФНС (чистые функции, только stdlib)."""

_W10 = (2, 4, 10, 3, 5, 9, 4, 6, 8)
_W12_1 = (7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
_W12_2 = (3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8)


def _check_digit(digits: list[int], weights: tuple[int, ...]) -> int:
    return sum(d * w for d, w in zip(digits, weights, strict=False)) % 11 % 10


def inn_error(inn: str) -> str | None:
    """Возвращает текст ошибки или None, если ИНН корректен."""
    if not inn.isascii() or not inn.isdigit():
        return "ИНН должен состоять только из цифр"
    digits = [int(c) for c in inn]
    if len(digits) in (10, 12) and not any(digits):
        return "Некорректный ИНН"
    if len(digits) == 10:
        if _check_digit(digits[:9], _W10) != digits[9]:
            return "Неверная контрольная сумма ИНН"
        return None
    if len(digits) == 12:
        if _check_digit(digits[:10], _W12_1) != digits[10]:
            return "Неверная контрольная сумма ИНН"
        if _check_digit(digits[:11], _W12_2) != digits[11]:
            return "Неверная контрольная сумма ИНН"
        return None
    return "ИНН должен содержать 10 (организация) или 12 (ИП/физлицо) цифр"


def is_valid_inn(inn: str) -> bool:
    return inn_error(inn) is None
