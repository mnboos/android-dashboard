from typing import Any

from ..terminal import list_tabs
from . import provider


@provider("terminal.tabs")
async def tabs(params: dict[str, Any], settings: dict[str, Any], session: Any) -> list[dict[str, Any]]:
    return await list_tabs()
