"""Test the cover endpoint without importing the production server."""
import ast
import asyncio
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unittest

from aiohttp import web


def load_handle_art(**extra):
    source = (Path(__file__).resolve().parents[1] / "src/engine").joinpath("server.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    handler = next(node for node in tree.body
                   if isinstance(node, ast.AsyncFunctionDef) and node.name == "handle_art")
    module = ast.fix_missing_locations(ast.Module(body=[handler], type_ignores=[]))
    namespace = {"re": re, "web": web, **extra}
    exec(compile(module, "server.py", "exec"), namespace)
    return namespace["handle_art"]


class CoverHashTests(unittest.TestCase):
    def test_rejects_traversal_and_invalid_hashes_before_accessing_files(self):
        handler = load_handle_art()
        for value in ("../../tmp/test", "/tmp/test", "a" * 31, "g" * 32, "A" * 32):
            with self.subTest(value=value):
                request = SimpleNamespace(query={"h": value})
                response = asyncio.run(handler(request))
                self.assertEqual(response.status, 400)

    def test_valid_hash_returns_cached_cover(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cover_hash = "a" * 32
            (root / (cover_hash + ".jpg")).write_bytes(b"x" * 501)
            handler = load_handle_art(SITE_COVERS_DIR=root, COVERS_DIR=root)
            response = asyncio.run(handler(SimpleNamespace(query={"h": cover_hash})))
            self.assertIsInstance(response, web.FileResponse)


if __name__ == "__main__":
    unittest.main()
