"""Example plugin: a custom data source.

Reference it in config.yaml:

    plugins:
      - examples/plugin_example.py

and use it in a screen:

    - source: example.todo
      params: { file: ~/todo.txt }
      tile: { icon: "☑️", label: "{text}", action: { run: "xdg-open ~/todo.txt" } }
"""

from pathlib import Path

from deskdash.providers import provider


@provider("example.todo")
async def todo(params, settings, session):
    path = Path(params.get("file", "~/todo.txt")).expanduser()
    if not path.exists():
        return []
    lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines()]
    return [{"text": line, "index": i} for i, line in enumerate(lines) if line]
