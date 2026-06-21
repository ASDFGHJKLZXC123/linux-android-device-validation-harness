import pytest

from validator.runner import PROJECT_ROOT, load_config


def test_load_config_reads_yaml_mapping(tmp_path):
    config_path = tmp_path / "config.yaml"
    config_path.write_text("target:\n  name: test-target\n", encoding="utf-8")

    assert load_config(config_path)["target"]["name"] == "test-target"


def test_load_config_rejects_non_mapping_yaml(tmp_path):
    config_path = tmp_path / "config.yaml"
    config_path.write_text("- not\n- a\n- mapping\n", encoding="utf-8")

    with pytest.raises(ValueError):
        load_config(config_path)


def test_project_configs_are_valid_yaml_mappings():
    for config_path in (PROJECT_ROOT / "configs").glob("*.yaml"):
        assert isinstance(load_config(config_path), dict)
