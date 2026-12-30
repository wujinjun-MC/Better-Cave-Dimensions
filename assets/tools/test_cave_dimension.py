"""Regression checks for the standalone cave dimension and its opt-in overlays."""

import json
import unittest
from pathlib import Path

PACK = Path(__file__).resolve().parents[2] / "Better_Cave_Dimensions"
NS = "better_cave_dimensions"
DATA = PACK / "data" / NS


def read(path):
    return json.loads(path.read_bytes())


def objects(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from objects(child)
    elif isinstance(value, list):
        for child in value:
            yield from objects(child)


class CaveDimensionTests(unittest.TestCase):
    def test_isolation(self):
        meta = read(PACK / "pack.mcmeta")
        self.assertEqual(meta["pack"]["min_format"], 129)
        self.assertEqual(meta["pack"]["max_format"], 129)
        overlays = {entry["directory"] for entry in meta["overlays"]["entries"]}
        self.assertEqual(overlays, {path.name for path in PACK.glob("overlay_*")})
        for entry in meta["overlays"]["entries"]:
            self.assertGreater(entry["min_format"], 129)
        for root in [PACK, *(PACK / name for name in overlays)]:
            for path in (root / "data/minecraft").rglob("*.json"):
                self.assertTrue(path.is_relative_to(root / "data/minecraft/tags"), path)
        for path in (PACK / "data/minecraft/tags").rglob("*.json"):
            self.assertFalse(read(path).get("replace"), path)

    def test_biome_source(self):
        cave = read(DATA / "dimension/cave.json")
        self.assertEqual(cave["type"], f"{NS}:cave")
        self.assertEqual(cave["generator"]["settings"], f"{NS}:cave")
        source = cave["generator"]["biome_source"]["biomes"]
        selected = {entry["biome"] for entry in source}
        known = {f"{NS}:{p.stem}" for p in (DATA / "worldgen/biome").glob("*.json")}
        self.assertFalse(selected - known)
        self.assertEqual(set(read(DATA / "tags/worldgen/biome/all_biome.json")["values"]), known)
        for name in ("nether_wastes", "plains", "ice_caves", "dappled_forest"):
            self.assertIn(f"{NS}:{name}", selected)
        for path in (DATA / "worldgen/biome").glob("*.json"):
            biome = read(path)
            self.assertNotIn("spawners", biome, path)
            for group in biome["features"]:
                for key in group:
                    if key.startswith(NS + ":"):
                        self.assertTrue((DATA / "worldgen/placed_feature" / (key.split(":")[1] + ".json")).is_file(), key)

    def test_terrain(self):
        for root, ceiling in [(DATA, 256), (PACK / "overlay_addon_height_extend/data" / NS, 384)]:
            with self.subTest(ceiling=ceiling):
                settings = read(root / "worldgen/noise_settings/cave.json")
                self.assertEqual(settings["noise"], {"min_y": -64, "height": ceiling + 64})
                self.assertEqual(settings["sea_level"], 32)
                self.assertEqual(settings["aquifers"]["surface_level"], f"{NS}:cave/preliminary_surface_level")
                density = read(root / "worldgen/density_function/cave/final_density.json")
                self.assertTrue(any(n.get("type") == "minecraft:beardifier" for n in objects(density)))
                self.assertTrue(any(n.get("to_coordinate") == ceiling for n in objects(density)))
                rules = settings["material_rule"]["sequence"]
                for metal in ("copper", "iron"):
                    rule = f"cave/{metal}_ore_vein"
                    self.assertIn(f"{NS}:{rule}", rules)
                    self.assertEqual(read(DATA / f"worldgen/material_rule/{rule}.json")["type"], "minecraft:ore_vein")
                ice = next(n for n in rules if isinstance(n, dict)
                           and n.get("then_run") == "minecraft:overworld/ice_cave_bands")
                self.assertEqual(ice["if_true"]["biome_is"], f"{NS}:ice_caves")
                deepslate = next(n for n in rules if isinstance(n, dict)
                                 and n.get("if_true", {}).get("random_name") == "minecraft:deepslate")
                self.assertLess(rules.index(ice), rules.index(deepslate))
                self.assertEqual(rules[-1]["result_state"], "minecraft:stone")

    def test_water_sources(self):
        for kind in ("clay", "gravel", "sand"):
            feature = read(DATA / f"worldgen/placed_feature/disk_{kind}.json")
            filters = [n for n in objects(feature) if n.get("type") == "minecraft:matching_fluids"]
            self.assertEqual(len(filters), 1)
            self.assertEqual(filters[0]["fluids"], "minecraft:water")
            self.assertEqual(filters[0]["state"]["source"], "true")

    def test_structure_placement(self):
        # Minecraft indexes structure seeds across every namespace in a decoration step.
        vanilla_steps = {"underground_structures", "surface_structures", "underground_decoration"}
        for root in [DATA, PACK / "overlay_addon_unlimited_vanilla_structures/data" / NS]:
            structures = {f"{NS}:{p.stem}" for p in (root / "worldgen/structure").glob("*.json")}
            referenced = set()
            for path in (root / "worldgen/structure_set").glob("*.json"):
                referenced.update(item["structure"] for item in read(path)["structures"])
            self.assertEqual(structures, referenced)
            for path in (root / "worldgen/structure").glob("*.json"):
                structure = read(path)
                self.assertNotIn(structure["step"], vanilla_steps, path)
                self.assertTrue(structure["biomes"].startswith(f"#{NS}:"), path)


if __name__ == "__main__":
    unittest.main()
