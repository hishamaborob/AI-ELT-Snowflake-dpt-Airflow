import time

from extract_load import write_source_files


def test_generated_files_are_identical_on_every_run(tmp_path):
    first = write_source_files(tmp_path / "first")
    time.sleep(1.1)  # Faker dates have one-second precision, so let the clock move on.
    second = write_source_files(tmp_path / "second")

    assert [path.read_bytes() for path in first] == [path.read_bytes() for path in second]
