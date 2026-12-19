from importlib.metadata import distribution


def test_installed_distribution_exposes_vassilflow_extension_entry_point() -> None:
    entry_points = [entry_point for entry_point in distribution("vassilflow-extension-example").entry_points if entry_point.group == "vassilflow.extensions"]

    assert [(entry_point.name, entry_point.value) for entry_point in entry_points] == [("example", "vassilflow_extension_example:install")]

    install = entry_points[0].load()
    assert install.__vassilflow_api__ == "0.2.0"
    assert install.__vassilflow_name__ == "example"
