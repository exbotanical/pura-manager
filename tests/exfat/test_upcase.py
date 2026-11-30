from importlib.resources import files

from pura_manager.exfat.upcase import RECOMMENDED_CHECKSUM, UpcaseTable, table_checksum


def test_checksum() -> None:
    data = files("pura_manager.exfat").joinpath("upcase.bin").read_bytes()
    table = UpcaseTable.load()
    assert (table_checksum(data), len(data), len(table.units)) == (
        RECOMMENDED_CHECKSUM,
        5836,
        65536,
    )


def test_maps_latin_and_keeps_sharp_s() -> None:
    table = UpcaseTable.load()
    assert [table.upcase_unit(ord(c)) for c in "aéßZ"] == [
        ord("A"),
        ord("É"),
        ord("ß"),
        ord("Z"),
    ]
