"""อ่าน YAML ด้วย PyYAML แบบปฏิเสธ key ซ้ำ ใช้ร่วมกันโดย check-doc-change.py และ check-id-links.py
PyYAML ปกติเก็บ key ตัวหลังเงียบ ๆ ทำให้รายการ `code:` ตัวแรกหายโดยไม่มีใครเห็น"""

from __future__ import annotations

from pathlib import Path

import yaml


class DuplicateKeyLoader(yaml.SafeLoader):
    pass


def _construct_mapping(loader: DuplicateKeyLoader, node: yaml.MappingNode, deep: bool = False) -> dict:
    loader.flatten_mapping(node)
    seen: set[object] = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in seen:
            raise yaml.constructor.ConstructorError(
                None, None, f"key {key!r} ซ้ำ", key_node.start_mark
            )
        seen.add(key)
    return loader.construct_mapping(node, deep=deep)


DuplicateKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping)

YAMLError = yaml.YAMLError


def load(path: Path) -> object:
    if path.is_symlink():
        raise yaml.YAMLError(f"{path.name} เป็น symlink feature map ต้องเป็นไฟล์จริง")
    return yaml.load(path.read_text(encoding="utf-8"), Loader=DuplicateKeyLoader)  # noqa: S506


def feature_map_files(root: Path) -> list[Path]:
    folder = root / "feature-map"
    return sorted(p for p in folder.iterdir() if (p.is_file() or p.is_symlink()) and p.suffix.lower() in (".yaml", ".yml")) if folder.is_dir() else []
