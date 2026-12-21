"""Inspect the local catalog and existing index without changing records."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from service.admin_index import ChromaAdminIndex
from service.admin_workspace import AdminWorkspace
from service.knowledge_catalog import local_records


class ReadOnlyCatalog:
    def list(self, kind):
        return local_records(kind)

    def get(self, kind, key):
        return next((record for record in self.list(kind) if record["id"] == key), None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", choices=("documents", "machines"))
    args = parser.parse_args()
    workspace = AdminWorkspace(ReadOnlyCatalog(), ChromaAdminIndex())
    result = getattr(workspace, args.list)() if args.list else workspace.overview()
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
