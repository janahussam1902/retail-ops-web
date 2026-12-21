from typing import Annotated

from pydantic import BeforeValidator


def normalise_code(value: object) -> object:
    return value.strip().upper() if isinstance(value, str) else value


# normalised first, so the length limits apply to the stored value
Code = Annotated[str, BeforeValidator(normalise_code)]
