import tempfile
import unittest
from pathlib import Path

from app import create_app


class MapTilesTest(unittest.TestCase):
    url = "/api/maps/terrain/tiles"

    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def test_serves_all_bundled_tiles(self):
        tile_dir = Path(self.app.config["TERRAIN_TILE_DIR"])
        tiles = list(tile_dir.rglob("*_satellite.png"))
        self.assertEqual(len(tiles), 85)

        for tile in tiles:
            with self.subTest(code=tile.stem):
                code = tile.stem.removesuffix("_satellite")
                with self.client.get(f"{self.url}/{code}.png") as response:
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.mimetype, "image/png")
                    self.assertEqual(response.data, tile.read_bytes())

    def test_invalid_codes_return_not_found(self):
        for code in ("ROOT", "a", "E", "ABCD", "A/B", "DBC_height"):
            with self.subTest(code=code):
                with self.client.get(f"{self.url}/{code}.png") as response:
                    self.assertEqual(response.status_code, 404)

    def test_serves_requested_layers(self):
        tile_dir = Path(self.app.config["TERRAIN_TILE_DIR"])
        for layer, suffix, count in (
            ("satellite", "satellite", 85),
            ("topographic", "topographic", 85),
            ("height", "height", 85),
        ):
            tiles = list(tile_dir.rglob(f"*_{suffix}.png"))
            self.assertEqual(len(tiles), count)
            for tile in tiles:
                code = tile.stem.removesuffix(f"_{suffix}")
                with self.subTest(layer=layer, code=code):
                    with self.client.get(f"{self.url}/{code}.png?layer={layer}") as response:
                        self.assertEqual(response.status_code, 200)
                        self.assertEqual(response.mimetype, "image/png")
                        self.assertEqual(response.data, tile.read_bytes())

    def test_unsupported_layer_returns_bad_request(self):
        for layer in ("", "unknown", "../../satellite"):
            with self.subTest(layer=layer):
                with self.client.get(f"{self.url}/DBC.png", query_string={"layer": layer}) as response:
                    self.assertEqual(response.status_code, 400)

    def test_missing_height_layer_does_not_fall_back_to_satellite(self):
        with tempfile.TemporaryDirectory() as directory:
            self.app.config["TERRAIN_TILE_DIR"] = Path(directory)
            (Path(directory) / "root_satellite.png").write_bytes(b"satellite tile")
            with self.client.get(f"{self.url}/root.png?layer=height") as response:
                self.assertEqual(response.status_code, 404)

    def test_serves_legacy_height_tile_from_configured_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            self.app.config["TERRAIN_TILE_DIR"] = Path(directory)
            (Path(directory) / "root_heigtht.png").write_bytes(b"legacy height tile")
            with self.client.get(f"{self.url}/root.png?layer=height") as response:
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data, b"legacy height tile")

    def test_missing_tile_returns_not_found(self):
        with tempfile.TemporaryDirectory() as directory:
            self.app.config["TERRAIN_TILE_DIR"] = Path(directory)
            with self.client.get(f"{self.url}/DBC.png") as response:
                self.assertEqual(response.status_code, 404)

    def test_serves_legacy_tile_from_configured_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            self.app.config["TERRAIN_TILE_DIR"] = directory
            root = Path(directory) / "root.png"
            root.write_bytes(b"legacy tile")
            with self.client.get(f"{self.url}/root.png") as response:
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data, b"legacy tile")

    def test_supports_conditional_requests(self):
        url = f"{self.url}/root.png"
        with self.client.get(url) as response:
            etag = response.headers["ETag"]

        with self.client.get(url, headers={"If-None-Match": etag}) as response:
            self.assertEqual(response.status_code, 304)
            self.assertEqual(response.data, b"")
