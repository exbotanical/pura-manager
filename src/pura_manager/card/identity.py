import os
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Annotated

from music_manager_runtime.processes import capture
from pydantic import BaseModel, Field, ValidationError

from pura_manager.errors import CardError
from pura_manager.tools import Tool

if TYPE_CHECKING:
    from collections.abc import Callable

    from music_manager_runtime.processes import CommandRunner, ToolSet

    from pura_manager.config.model import CardSettings


EXFAT = "exfat"
LSBLK_ARGUMENTS = (
    "--json",
    "--list",
    "-o",
    "PATH,PKNAME,MAJ:MIN,FSTYPE,UUID,MOUNTPOINTS,TRAN,VENDOR,MODEL",
)


class BlockDevice(BaseModel):
    path: str
    pkname: str | None = None
    maj_min: Annotated[str, Field(alias="maj:min")]
    fstype: str | None = None
    uuid: str | None = None
    mountpoints: list[str | None] = []
    tran: str | None = None
    vendor: str | None = None
    model: str | None = None


class BlockDevices(BaseModel):
    blockdevices: list[BlockDevice]


@dataclass(frozen=True, slots=True)
class MountedCard:
    partition: str
    disk: str
    mount: Path
    uuid: str
    transport: str
    vendor: str
    model: str

    def describe(self) -> str:
        hardware = " ".join(
            part.strip() for part in (self.transport, self.vendor, self.model) if part
        )
        return f"{self.partition} ({hardware or 'unknown device'}) at {self.mount}"


def device_of(path: Path) -> int:
    return path.stat().st_dev


class CardLocator:
    """Finds the mounted card by its filesystem UUID and verifies that it is exFAT."""

    def __init__(
        self,
        runner: CommandRunner,
        tools: ToolSet[Tool],
        settings: CardSettings,
        stat_device: Callable[[Path], int] = device_of,
    ) -> None:
        self._runner: CommandRunner = runner
        self._lsblk: str = tools.path(Tool.LSBLK)
        self._settings: CardSettings = settings
        self._stat_device: Callable[[Path], int] = stat_device

    def locate(self) -> MountedCard:
        devices = self._devices()
        uuid = self._settings.uuid
        matching = [device for device in devices if device.uuid == uuid]
        if len(matching) != 1:
            found = sorted(device.uuid for device in devices if device.uuid)
            message = (
                f"no filesystem has UUID {uuid}; found {', '.join(found) or 'none'}"
            )
            raise CardError(message)
        partition = matching[0]
        if partition.fstype != EXFAT:
            message = f"{partition.path} (UUID {uuid}) is {partition.fstype}, not exFAT"
            raise CardError(message)
        mount = self._mount(partition)
        disk = next(
            (
                device
                for device in devices
                if PurePosixPath(device.path).name == partition.pkname
            ),
            partition,
        )
        return MountedCard(
            partition=partition.path,
            disk=disk.path,
            mount=mount,
            uuid=uuid,
            transport=disk.tran or "",
            vendor=disk.vendor or "",
            model=disk.model or "",
        )

    def _devices(self) -> list[BlockDevice]:
        result = capture(self._runner, (self._lsblk, *LSBLK_ARGUMENTS))
        if result.returncode != 0:
            message = f"lsblk failed: {result.stderr.decode(errors='replace').strip()}"
            raise CardError(message)
        try:
            return BlockDevices.model_validate_json(result.stdout).blockdevices
        except ValidationError as error:
            message = f"cannot read the lsblk output: {error}"
            raise CardError(message) from None

    def _mount(self, partition: BlockDevice) -> Path:
        mounts = [Path(point) for point in partition.mountpoints if point]
        if len(mounts) != 1:
            message = f"{partition.path} has {len(mounts)} mount points; mount it once"
            raise CardError(message)
        major, minor = (int(part) for part in partition.maj_min.split(":"))
        if self._stat_device(mounts[0]) != os.makedev(major, minor):
            message = f"{mounts[0]} is not the filesystem on {partition.path}"
            raise CardError(message)
        return mounts[0]
