import json
import os
from pathlib import Path

import pytest
from music_manager_runtime.testing import RecordedRunner, Recording

from pura_manager.card.identity import LSBLK, CardLocator, MountedCard
from pura_manager.config.model import CardSettings
from pura_manager.errors import CardError

UUID = "9C33-6BBD"
SETTINGS = CardSettings(
    uuid=UUID,
    music_root="Music",
    playlist_dir="_explaylist_data",
    protect=(),
    write_chunk_bytes=4096,
    managed_file_warning=20000,
)
MOUNT = "/run/media/user/9C33-6BBD"
DISK = {
    "path": "/dev/sda",
    "pkname": None,
    "maj:min": "8:0",
    "fstype": None,
    "uuid": None,
    "mountpoints": [None],
    "tran": "usb",
    "vendor": "TS-RDF5 ",
    "model": "Transcend",
}


def _partition(**changes: object) -> dict[str, object]:
    partition: dict[str, object] = {
        "path": "/dev/sda1",
        "pkname": "sda",
        "maj:min": "8:1",
        "fstype": "exfat",
        "uuid": UUID,
        "mountpoints": [MOUNT],
        "tran": None,
        "vendor": None,
        "model": None,
    }
    partition.update(changes)
    return partition


def _locator(
    partitions: list[dict[str, object]], device: int, code: int = 0
) -> CardLocator:
    output = json.dumps({"blockdevices": [DISK, *partitions]}).encode()
    runner = RecordedRunner([(LSBLK, Recording(returncode=code, stdout=output))])
    return CardLocator(runner, SETTINGS, lambda _: device)


def test_matching_exfat() -> None:
    card = _locator([_partition()], os.makedev(8, 1)).locate()
    assert card == MountedCard(
        "/dev/sda1", "/dev/sda", Path(MOUNT), UUID, "usb", "TS-RDF5 ", "Transcend"
    )


@pytest.mark.parametrize(
    ("partitions", "device", "code"),
    [
        ([_partition(fstype="vfat")], os.makedev(8, 1), 0),
        ([_partition(uuid="1234-ABCD")], os.makedev(8, 1), 0),
        ([], os.makedev(8, 1), 0),
        ([_partition(), _partition(path="/dev/sdb1")], os.makedev(8, 1), 0),
        ([_partition(mountpoints=[MOUNT, "/mnt"])], os.makedev(8, 1), 0),
        ([_partition(mountpoints=[None])], os.makedev(8, 1), 0),
        ([_partition()], os.makedev(8, 2), 0),
        ([_partition()], os.makedev(8, 1), 1),
    ],
    ids=[
        "vfat",
        "other-uuid",
        "absent",
        "two-devices",
        "two-mounts",
        "unmounted",
        "st-dev-mismatch",
        "lsblk-fails",
    ],
)
def test_refused(partitions: list[dict[str, object]], device: int, code: int) -> None:
    with pytest.raises(CardError):
        _ = _locator(partitions, device, code).locate()


def test_describe_names_the_hardware() -> None:
    card = _locator([_partition()], os.makedev(8, 1)).locate()
    assert card.describe() == f"/dev/sda1 (usb TS-RDF5 Transcend) at {MOUNT}"
